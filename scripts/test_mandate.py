"""End-to-end tests for MandatePay on a local EVM (eth-tester / py-evm).

Run: python3 scripts/test_mandate.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import qdaylib as q
from eth_account import Account
from web3 import EthereumTesterProvider, Web3
from web3.exceptions import ContractLogicError

PASS, FAIL = [], []


def b32(s: str) -> bytes:
    return s.encode().ljust(32, b"\0")


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"  [{detail}]" if detail and not cond else ""))


ERRORS = {
    "55e97b0d": "AmountMismatch", "5fcb45ee": "ApprovalRequired", "5cd5d233": "BadSignature",
    "be576683": "CapExceeded", "8b4f38da": "InvoiceCanceledAlready", "d088d971": "InvoiceExists",
    "f04e9cf0": "InvoiceExpired", "f082fcaf": "InvoicePaid", "91111cb7": "InvoiceUnknown",
    "84d9e4ff": "MerchantNotAllowed", "a598aebe": "NotFunder", "3b6405f4": "NotMerchant",
    "8d8d689b": "PolicyActive", "9c5bebca": "PolicyExpired", "7a9204f4": "PolicyInactive",
    "8727a7f9": "QuoteExpired", "ed4caa9c": "QuoteUsedAlready", "399fb631": "QuoteWrongMerchant",
    "ab143c06": "Reentrancy", "020123b0": "RefundTooLarge", "1b07ef22": "StaleDeadline",
    "90b8ec18": "TransferFailed", "d92e233d": "ZeroAddress",
}


def expect_revert(name, fn, sender, expect_substr=""):
    try:
        fn.call({"from": sender})
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        for sel, err in ERRORS.items():
            if repr(bytes.fromhex(sel))[2:-1] in msg:
                msg = msg + " " + err
                break
        ok = expect_substr.lower() in msg.lower() if expect_substr else True
        check(name, ok, msg[:200])
        return
    check(name, False, "did not revert")


def main():
    art = q.compile_contracts()
    w3 = Web3(EthereumTesterProvider())
    deployer = w3.eth.accounts[0]

    funder = Account.create()
    agent = Account.create()
    relayer = Account.create()
    merchant = Account.create()
    evil = Account.create()

    for a in (funder, agent, relayer, merchant, evil):
        w3.eth.send_transaction({"from": deployer, "to": a.address, "value": 10**18})

    r = q.send(w3, w3.eth.contract(abi=art["MockERC20"]["abi"], bytecode=art["MockERC20"]["bin"]).constructor(), deployer)
    token = w3.eth.contract(address=r.contractAddress, abi=art["MockERC20"]["abi"])

    r = q.send(
        w3,
        w3.eth.contract(abi=art["MandatePay"]["abi"], bytecode=art["MandatePay"]["bin"]).constructor(token.address),
        deployer,
    )
    mp = w3.eth.contract(address=r.contractAddress, abi=art["MandatePay"]["abi"])

    chain_id = w3.eth.chain_id
    addr = mp.address

    q.send(w3, token.functions.mint(funder.address, 100 * q.ONE), deployer)
    q.send(w3, token.functions.approve(addr, 50 * q.ONE), funder.key.hex())

    now = int(w3.eth.get_block("latest")["timestamp"])
    expires = now + 30 * 24 * 3600

    print("\n[policies]")
    expect_revert(
        "rejects a mandate expiring in the past",
        mp.functions.setPolicy(agent.address, (10 * q.ONE, 20 * q.ONE, 50 * q.ONE, 5 * q.ONE, now - 10, True)),
        funder.address,
        "PolicyExpired",
    )
    expect_revert(
        "rejects a per-tx cap above the daily cap",
        mp.functions.setPolicy(agent.address, (30 * q.ONE, 20 * q.ONE, 50 * q.ONE, 5 * q.ONE, expires, True)),
        funder.address,
        "CapExceeded",
    )
    r = q.send(
        w3,
        mp.functions.setPolicy(agent.address, (10 * q.ONE, 20 * q.ONE, 50 * q.ONE, 5 * q.ONE, expires, True)),
        funder.key.hex(),
    )
    pol = mp.functions.policyOf(agent.address).call()
    check("funder sets a mandate (per-tx $10 / day $20 / total $50 / auto under $5)", r.status == 1 and pol[10] is True)
    check("policy is bound to the funder", pol[0] == funder.address)
    q.send(w3, mp.functions.setMerchant(agent.address, merchant.address, True), funder.key.hex())
    check("merchant allowlist set", mp.functions.merchantAllowed(agent.address, merchant.address).call() is True)

    print("\n[invoices]")
    q.send(w3, mp.functions.createInvoice(b32("INV-1001"), 3 * q.ONE, now + 3600, b32("api-credits")), merchant.key.hex())
    order_id = mp.functions.invoiceId(merchant.address, b32("INV-1001")).call()
    inv = mp.functions.invoiceOf(order_id).call()
    check("merchant creates an invoice", inv[0] == merchant.address and inv[2] == 3 * q.ONE)

    q.send(w3, mp.functions.createInvoice(b32("EVIL-1"), 3 * q.ONE, now + 3600, b32("x")), evil.key.hex())
    evil_order = mp.functions.invoiceId(evil.address, b32("EVIL-1")).call()
    expect_revert(
        "invoice from a merchant outside the allowlist is rejected",
        mp.functions.payInvoice(evil_order),
        agent.address,
        "MerchantNotAllowed",
    )

    bal_merchant = token.functions.balanceOf(merchant.address).call()
    bal_funder = token.functions.balanceOf(funder.address).call()
    r = q.send(w3, mp.functions.payInvoice(order_id), agent.key.hex())
    check("agent pays the $3 invoice", r.status == 1)
    check(
        "tUSD8 moved from the funder's wallet to the merchant",
        token.functions.balanceOf(merchant.address).call() == bal_merchant + 3 * q.ONE
        and token.functions.balanceOf(funder.address).call() == bal_funder - 3 * q.ONE,
    )
    pol = mp.functions.policyOf(agent.address).call()
    check("mandate records the spend (total and today)", pol[5] == 3 * q.ONE and pol[6] == 3 * q.ONE, str(pol))
    check("headroomToday reflects the day cap minus spend", mp.functions.headroomToday(agent.address).call() == 17 * q.ONE)
    expect_revert(
        "the same invoice cannot be paid twice",
        mp.functions.payInvoice(order_id),
        agent.address,
        "InvoicePaid",
    )

    print("\n[caps]")
    q.send(w3, mp.functions.createInvoice(b32("BIG"), 11 * q.ONE, now + 3600, b32("over")), merchant.key.hex())
    big = mp.functions.invoiceId(merchant.address, b32("BIG")).call()
    expect_revert("payment above the per-tx cap is rejected", mp.functions.payInvoice(big), agent.address, "CapExceeded")

    print("\n[human approval above the auto-approve threshold]")
    q.send(w3, mp.functions.createInvoice(b32("APPR"), 8 * q.ONE, now + 3600, b32("approval-demo")), merchant.key.hex())
    appr = mp.functions.invoiceId(merchant.address, b32("APPR")).call()
    expect_revert(
        "an $8 payment needs the funder's approval first",
        mp.functions.payInvoice(appr),
        agent.address,
        "ApprovalRequired",
    )
    q.send(w3, mp.functions.approvePayment(agent.address, appr, now + 3600), funder.key.hex())
    check("funder approval recorded", mp.functions.approval(agent.address, appr).call() > now)
    r = q.send(w3, mp.functions.payInvoice(appr), agent.key.hex())
    check("after approval the agent's payment settles", r.status == 1)
    check("approval is single-use", mp.functions.approval(agent.address, appr).call() == 0)

    print("\n[signed quotes — pay per API call, no merchant transaction]")
    quote = (merchant.address, 2 * q.ONE, b32("GET /v1/report"), now + 600, 1)
    msg = {
        "merchant": merchant.address,
        "amount": 2 * q.ONE,
        "resource": quote[2],
        "validUntil": quote[3],
        "nonce": quote[4],
    }
    sig = q.sign_typed(merchant.key.hex(), chain_id, addr, q.QUOTE_TYPES, msg)
    r = q.send(w3, mp.functions.payQuote(quote, sig), agent.key.hex())
    check("agent pays a merchant-signed quote", r.status == 1)
    expect_revert(
        "the same quote cannot be replayed",
        mp.functions.payQuote(quote, sig),
        agent.address,
        "QuoteUsedAlready",
    )
    quote2 = (merchant.address, 2 * q.ONE, quote[2], now + 600, 2)
    bad_sig = q.sign_typed(
        evil.key.hex(), chain_id, addr, q.QUOTE_TYPES,
        {"merchant": merchant.address, "amount": 2 * q.ONE, "resource": quote[2], "validUntil": now + 600, "nonce": 2},
    )
    expect_revert("a quote signed by someone else is rejected", mp.functions.payQuote(quote2, bad_sig), agent.address, "BadSignature")
    old_quote = (merchant.address, 1 * q.ONE, b32("old"), now - 5, 3)
    old_sig = q.sign_typed(
        merchant.key.hex(), chain_id, addr, q.QUOTE_TYPES,
        {"merchant": merchant.address, "amount": 1 * q.ONE, "resource": old_quote[2], "validUntil": old_quote[3], "nonce": 3},
    )
    expect_revert("an expired quote is rejected", mp.functions.payQuote(old_quote, old_sig), agent.address, "QuoteExpired")

    print("\n[gasless relay — the agent never sends a transaction]")
    q.send(w3, mp.functions.createInvoice(b32("RELAY"), 1 * q.ONE, now + 3600, b32("relayed")), merchant.key.hex())
    relay_order = mp.functions.invoiceId(merchant.address, b32("RELAY")).call()
    deadline = now + 600
    agent_sig = q.sign_typed(
        agent.key.hex(), chain_id, addr, q.INVOICE_INTENT_TYPES, {"orderId": relay_order, "deadline": deadline}
    )
    forged = q.sign_typed(
        evil.key.hex(), chain_id, addr, q.INVOICE_INTENT_TYPES, {"orderId": relay_order, "deadline": deadline}
    )
    expect_revert(
        "a forged agent signature is rejected",
        mp.functions.payInvoiceFor((relay_order, deadline), agent.address, forged),
        relayer.address,
        "BadSignature",
    )
    r = q.send(w3, mp.functions.payInvoiceFor((relay_order, deadline), agent.address, agent_sig), relayer.key.hex())
    check("relayer settles the agent's signed intent (agent paid no gas)", r.status == 1)
    expect_revert(
        "a stale intent is rejected",
        mp.functions.payInvoiceFor((b32("nothing"), deadline - 10_000), agent.address, agent_sig),
        relayer.address,
        "",
    )

    print("\n[refunds restore budget]")
    before_total = mp.functions.policyOf(agent.address).call()[5]
    q.send(w3, token.functions.approve(addr, 10 * q.ONE), merchant.key.hex())
    r = q.send(w3, mp.functions.refund(order_id, 1 * q.ONE), merchant.key.hex())
    after_total = mp.functions.policyOf(agent.address).call()[5]
    check("merchant refunds $1 and the agent's budget comes back", r.status == 1 and after_total == before_total - q.ONE)
    expect_revert("a refund larger than the payment is rejected", mp.functions.refund(order_id, 5 * q.ONE), merchant.address, "RefundTooLarge")

    print("\n[revocation is instant]")
    q.send(w3, mp.functions.revokePolicy(agent.address), funder.key.hex())
    q.send(w3, mp.functions.createInvoice(b32("KILL"), 1 * q.ONE, now + 3600, b32("after-kill")), merchant.key.hex())
    kill_order = mp.functions.invoiceId(merchant.address, b32("KILL")).call()
    expect_revert("no payment goes through after revocation", mp.functions.payInvoice(kill_order), agent.address, "PolicyInactive")

    print("\n[policy re-issue cannot reset the lifetime budget]")
    q.send(
        w3,
        mp.functions.setPolicy(agent.address, (10 * q.ONE, 20 * q.ONE, 50 * q.ONE, 5 * q.ONE, expires, True)),
        funder.key.hex(),
    )
    pol = mp.functions.policyOf(agent.address).call()
    check("re-issued mandate keeps spentTotal", pol[5] == after_total, str(pol[5]))

    print("\n[time: mandate expiry]")
    w3.provider.ethereum_tester.time_travel(now + 31 * 24 * 3600)
    w3.provider.ethereum_tester.mine_blocks(1)
    q.send(w3, mp.functions.createInvoice(b32("LATE"), 1 * q.ONE, 0, b32("late")), merchant.key.hex())
    late = mp.functions.invoiceId(merchant.address, b32("LATE")).call()
    expect_revert("payments stop after the mandate expires", mp.functions.payInvoice(late), agent.address, "PolicyExpired")
    check("headroomToday is zero once the mandate expires", mp.functions.headroomToday(agent.address).call() == 0)

    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    if FAIL:
        print("failed:", FAIL)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
