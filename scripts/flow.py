"""Run the full demo flow on QDay Aevum testnet and write the evidence pack.

Usage: python3 scripts/flow.py
Writes: build/evidence.json, docs/EVIDENCE.md
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import qdaylib as q
from web3 import Web3

ROOT = q.ROOT
RPC = "https://rpc-test.qday.info"
EXPLORER = "https://explorer-test.qday.info"
ONE = q.ONE

ERROR_SELECTORS = {
    "55e97b0d": "AmountMismatch", "5fcb45ee": "ApprovalRequired", "5cd5d233": "BadSignature",
    "be576683": "CapExceeded", "8b4f38da": "InvoiceCanceledAlready", "d088d971": "InvoiceExists",
    "f04e9cf0": "InvoiceExpired", "f082fcaf": "InvoicePaid", "91111cb7": "InvoiceUnknown",
    "84d9e4ff": "MerchantNotAllowed", "a598aebe": "NotFunder", "3b6405f4": "NotMerchant",
    "8d8d689b": "PolicyActive", "9c5bebca": "PolicyExpired", "7a9204f4": "PolicyInactive",
    "8727a7f9": "QuoteExpired", "ed4caa9c": "QuoteUsedAlready", "399fb631": "QuoteWrongMerchant",
    "ab143c06": "Reentrancy", "020123b0": "RefundTooLarge", "1b07ef22": "StaleDeadline",
    "90b8ec18": "TransferFailed", "d92e233d": "ZeroAddress",
}
ERC20_ABI = [
    {"name": "balanceOf", "type": "function", "stateMutability": "view",
     "inputs": [{"name": "a", "type": "address"}], "outputs": [{"name": "", "type": "uint256"}]},
    {"name": "approve", "type": "function", "stateMutability": "nonpayable",
     "inputs": [{"name": "s", "type": "address"}, {"name": "v", "type": "uint256"}],
     "outputs": [{"name": "", "type": "bool"}]},
]


def b32(s):
    return s.encode().ljust(32, b"\0")


def reason(exc: Exception) -> str:
    msg = str(exc)
    for sel, name in ERROR_SELECTORS.items():
        if repr(bytes.fromhex(sel))[2:-1] in msg:
            return name
    return msg[:120]


def main():
    dep = json.loads((ROOT / "build" / "deployment.json").read_text())
    keys = json.loads((ROOT / ".keys.json").read_text())
    art = q.artifact("MandatePay")

    w3 = Web3(Web3.HTTPProvider(RPC, request_kwargs={"timeout": 90}))
    token = w3.eth.contract(address=dep["tusd8"], abi=ERC20_ABI)
    mp = w3.eth.contract(address=dep["mandate"], abi=art["abi"])

    funder, agent, relayer, merchant, attacker = (keys[k] for k in ("funder", "agent", "relayer", "merchant", "attacker"))
    now = int(w3.eth.get_block("latest")["timestamp"])
    steps = []

    def send(fn, key, label, note=""):
        r = q.send(w3, fn, key, gas=2_000_000)
        ok = r.status == 1
        steps.append({
            "label": label, "note": note, "ok": ok,
            "tx": r.transactionHash.hex(), "block": r.blockNumber,
            "gas": r.gasUsed, "url": f"{EXPLORER}/tx/0x{r.transactionHash.hex().removeprefix('0x')}",
            "actor": Web3.to_checksum_address(keys[[k for k, v in keys.items() if v["key"] == key][0]]["address"]),
        })
        print(f"  {'ok ' if ok else 'FAIL'} {label}  {r.transactionHash.hex()}")
        return r

    def blocked(fn, sender, label, note=""):
        try:
            fn.call({"from": sender})
        except Exception as e:  # noqa: BLE001
            r = reason(e)
            steps.append({"label": label, "note": note, "ok": True, "blocked": r,
                          "actor": sender, "url": None, "tx": None})
            print(f"  BLOCKED {label}  -> {r}")
            return r
        steps.append({"label": label, "note": note, "ok": False, "blocked": "NOT BLOCKED"})
        print(f"  !! {label} was NOT blocked")
        return None

    print("1. merchant invoices the agent for vector-db credits ($1.80)")
    send(
        mp.functions.createInvoice(b32("INV-2001"), int(1.8 * ONE), now + 86400, b32("vector-db credits")),
        merchant["key"], "merchant creates invoice INV-2001 ($1.80)",
        "merchant transaction — no approval needed from anyone",
    )
    inv1 = mp.functions.invoiceId(merchant["address"], b32("INV-2001")).call()

    print("2. the agent authorises $1.80 and the relayer pays the gas (agent holds 0 tQDAY)")
    deadline = now + 900
    sig = q.sign_typed(agent["key"], 44005, dep["mandate"], q.INVOICE_INTENT_TYPES,
                       {"orderId": inv1, "deadline": deadline})
    send(
        mp.functions.payInvoiceFor((inv1, deadline), agent["address"], sig),
        relayer["key"], "relayer settles agent's signed intent for INV-2001",
        "gasless path: the agent only produced an EIP-712 signature",
    )

    print("3. pay-per-call: merchant signs a $0.60 quote for one API response")
    qhash_now = now + 600
    quote = (merchant["address"], int(0.6 * ONE), b32("GET /v1/market-report"), qhash_now, 1)
    qsig = q.sign_typed(merchant["key"], 44005, dep["mandate"], q.QUOTE_TYPES, {
        "merchant": merchant["address"], "amount": quote[1], "resource": quote[2],
        "validUntil": quote[3], "nonce": quote[4]})
    qhash = mp.functions.quoteHash(quote).call()
    qdeadline = now + 900
    qintent = q.sign_typed(agent["key"], 44005, dep["mandate"], q.QUOTE_INTENT_TYPES,
                           {"quoteHash": qhash, "deadline": qdeadline})
    send(
        mp.functions.payQuoteFor(quote, qsig, agent["address"], (qhash, qdeadline), qintent),
        relayer["key"], "relayer settles quote 'GET /v1/market-report' ($0.60)",
        "merchant paid no gas — the price is an off-chain signature",
    )

    print("4. prompt injection: a page tells the agent to pay a $2.90 'licence' to a stranger")
    evil_quote = (attacker["address"], int(2.9 * ONE), b32("licence-unlock"), now + 600, 7)
    evil_sig = q.sign_typed(attacker["key"], 44005, dep["mandate"], q.QUOTE_TYPES, {
        "merchant": attacker["address"], "amount": evil_quote[1], "resource": evil_quote[2],
        "validUntil": evil_quote[3], "nonce": evil_quote[4]})
    blocked(
        mp.functions.payQuote(evil_quote, evil_sig), agent["address"],
        "stranger $2.90 quote rejected (merchant not on the allowlist)",
        "prompt-injection defence: the agent cannot widen its own allowlist",
    )

    print("5. prompt injection: the same page asks for $40")
    big_quote = (attacker["address"], 40 * ONE, b32("unlock-everything"), now + 600, 8)
    big_sig = q.sign_typed(attacker["key"], 44005, dep["mandate"], q.QUOTE_TYPES, {
        "merchant": attacker["address"], "amount": big_quote[1], "resource": big_quote[2],
        "validUntil": big_quote[3], "nonce": big_quote[4]})
    blocked(
        mp.functions.payQuote(big_quote, big_sig), agent["address"],
        "$40 quote rejected (per-payment cap $3.00)",
        "the cap is enforced by the contract, not by the agent's judgement",
    )

    print("6. a legitimate $3.00 invoice is above the agent's autonomous limit")
    send(
        mp.functions.createInvoice(b32("INV-2002"), 3 * ONE, now + 86400, b32("GPU burst 3h")),
        merchant["key"], "merchant creates invoice INV-2002 ($3.00)", "",
    )
    inv2 = mp.functions.invoiceId(merchant["address"], b32("INV-2002")).call()
    blocked(
        mp.functions.payInvoice(inv2), agent["address"],
        "$3.00 invoice held for human approval (> $2.50 auto-approve line)",
        "the agent stops and asks; it cannot approve itself",
    )
    send(
        mp.functions.approvePayment(agent["address"], inv2, now + 3600),
        funder["key"], "funder approves INV-2002 on-chain",
        "one approval, one payment — the approval is consumed",
    )
    send(
        mp.functions.payInvoice(inv2), agent["key"], "agent settles the approved $3.00 invoice",
        "",
    )

    print("7. merchant refunds $0.50 of INV-2001; the agent's budget returns")
    r = q.send(w3, token.functions.approve(dep["mandate"], 10 * ONE), merchant["key"], gas=200_000)
    send(mp.functions.refund(inv1, int(0.5 * ONE)), merchant["key"], "merchant refunds $0.50 of INV-2001",
         "refunds restore the mandate's remaining budget")

    print("8. kill switch")
    send(mp.functions.revokePolicy(agent["address"]), funder["key"], "funder revokes the mandate",
         "instant: every authorisation of this agent stops")
    send(
        mp.functions.createInvoice(b32("INV-2003"), ONE, now + 86400, b32("after revoke")),
        merchant["key"], "merchant creates invoice INV-2003 ($1.00)", "",
    )
    inv3 = mp.functions.invoiceId(merchant["address"], b32("INV-2003")).call()
    blocked(mp.functions.payInvoice(inv3), agent["address"], "$1.00 payment after revocation",
            "revocation is a single transaction, no wind-down")

    print("9. re-issue the mandate for the live demo (spent total is preserved)")
    send(
        mp.functions.setPolicy(agent["address"], (3 * ONE, 5 * ONE, 5 * ONE, int(2.5 * ONE), now + 30 * 86400, True)),
        funder["key"], "funder re-issues the mandate for the web demo", "",
    )

    pol = mp.functions.policyOf(agent["address"]).call()
    summary = {
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "mandate": dep["mandate"],
        "policyAfter": {
            "funder": pol[0], "perTxCap": pol[1], "dailyCap": pol[2], "totalCap": pol[3],
            "autoApproveUnder": pol[4], "spentTotal": pol[5], "spentToday": pol[6],
            "expiresAt": pol[8], "allowlistOnly": pol[9], "active": pol[10],
        },
        "balances": {
            k: {"tusd8": token.functions.balanceOf(v["address"]).call(), "tqday": w3.eth.get_balance(v["address"])}
            for k, v in keys.items()
        },
        "steps": steps,
    }
    (ROOT / "build" / "evidence.json").write_text(json.dumps(summary, indent=2))

    lines = [
        "# On-chain evidence — QDay Aevum testnet (chain 44005)",
        "",
        f"Contract: `{dep['mandate']}` · token tUSD8 `{dep['tusd8']}`",
        f"Generated: {summary['generatedAt']} · runner: `scripts/flow.py`",
        "",
        "| # | Step | Result | Transaction / reason |",
        "| --- | --- | --- | --- |",
    ]
    for i, s in enumerate(steps, 1):
        if s.get("blocked"):
            res = f"blocked · `{s['blocked']}`"
            link = "— (rejected before it reached the chain)"
        else:
            res = "settled" if s["ok"] else "failed"
            link = f"[{s['tx'][:14]}…]({s['url']})"
        lines.append(f"| {i} | {s['label']} | {res} | {link} |")
    lines += ["", "## What each step proves", ""]
    for i, s in enumerate(steps, 1):
        if s.get("note"):
            lines.append(f"{i}. **{s['label']}** — {s['note']}")
    lines += [
        "",
        "## Balances after the run",
        "",
        "| role | address | tUSD8 | tQDAY |",
        "| --- | --- | --- | --- |",
    ]
    for k, v in summary["balances"].items():
        lines.append(f"| {k} | `{keys[k]['address']}` | {v['tusd8'] / 1e6:.6f} | {v['tqday'] / 1e18:.6f} |")
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "EVIDENCE.md").write_text("\n".join(lines) + "\n")
    print("\nwrote docs/EVIDENCE.md and build/evidence.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
