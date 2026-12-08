"""Edge-case and authorisation tests for MandatePay (separate fresh deployment).

Run: python3 scripts/test_edges.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import qdaylib as q
from eth_account import Account
from test_mandate import check, expect_revert, PASS, FAIL  # noqa: F401
from web3 import EthereumTesterProvider, Web3


def b32(s: str) -> bytes:
    return s.encode().ljust(32, b"\0")


def main():
    art = q.compile_contracts()
    w3 = Web3(EthereumTesterProvider())
    deployer = w3.eth.accounts[0]

    funder, agent, relayer, merchant, other = (Account.create() for _ in range(5))
    for a in (funder, agent, relayer, merchant, other):
        w3.eth.send_transaction({"from": deployer, "to": a.address, "value": 10**18})

    r = q.send(w3, w3.eth.contract(abi=art["MockERC20"]["abi"], bytecode=art["MockERC20"]["bin"]).constructor(), deployer)
    token = w3.eth.contract(address=r.contractAddress, abi=art["MockERC20"]["abi"])
    r = q.send(
        w3,
        w3.eth.contract(abi=art["MandatePay"]["abi"], bytecode=art["MandatePay"]["bin"]).constructor(token.address),
        deployer,
    )
    mp = w3.eth.contract(address=r.contractAddress, abi=art["MandatePay"]["abi"])

    q.send(w3, token.functions.mint(funder.address, 100 * q.ONE), deployer)
    q.send(w3, token.functions.approve(mp.address, 50 * q.ONE), funder.key.hex())
    now = int(w3.eth.get_block("latest")["timestamp"])
    expires = now + 30 * 86400

    print("\n[authorisation]")
    q.send(w3, mp.functions.setPolicy(agent.address, (5 * q.ONE, 10 * q.ONE, 20 * q.ONE, 5 * q.ONE, expires, False)), funder.key.hex())
    expect_revert(
        "a second funder cannot take over an existing mandate",
        mp.functions.setPolicy(agent.address, (1 * q.ONE, 1 * q.ONE, 1 * q.ONE, 0, expires, False)),
        other.address,
        "NotFunder",
    )
    expect_revert(
        "a non-funder cannot revoke",
        mp.functions.revokePolicy(agent.address),
        other.address,
        "NotFunder",
    )
    expect_revert(
        "a non-funder cannot allow a merchant",
        mp.functions.setMerchant(agent.address, other.address, True),
        other.address,
        "NotFunder",
    )
    expect_revert(
        "a non-funder cannot approve a payment",
        mp.functions.approvePayment(agent.address, b32("x"), now + 600),
        other.address,
        "NotFunder",
    )
    expect_revert(
        "an approval with a past expiry is rejected",
        mp.functions.approvePayment(agent.address, b32("x"), now - 1),
        funder.address,
        "StaleDeadline",
    )

    print("\n[invoices: lifecycle edges]")
    q.send(w3, mp.functions.createInvoice(b32("DUP"), 1 * q.ONE, now + 1000, b32("m")), merchant.key.hex())
    expect_revert(
        "the same merchant reference cannot be reused",
        mp.functions.createInvoice(b32("DUP"), 2 * q.ONE, now + 1000, b32("m2")),
        merchant.address,
        "InvoiceExists",
    )
    q.send(w3, mp.functions.createInvoice(b32("ZERO"), 0, now + 1000, b32("m")), merchant.key.hex())
    zero = mp.functions.invoiceId(merchant.address, b32("ZERO")).call()
    expect_revert("a zero-amount invoice cannot settle", mp.functions.payInvoice(zero), agent.address, "AmountMismatch")

    q.send(w3, mp.functions.createInvoice(b32("LATE"), 1 * q.ONE, now + 10, b32("m")), merchant.key.hex())
    late = mp.functions.invoiceId(merchant.address, b32("LATE")).call()
    w3.provider.ethereum_tester.time_travel(now + 100)
    w3.provider.ethereum_tester.mine_blocks(1)
    expect_revert("an invoice cannot be paid after its due date", mp.functions.payInvoice(late), agent.address, "InvoiceExpired")

    q.send(w3, mp.functions.createInvoice(b32("CANCEL"), 1 * q.ONE, 0, b32("m")), merchant.key.hex())
    cancel = mp.functions.invoiceId(merchant.address, b32("CANCEL")).call()
    expect_revert("only the merchant can cancel its invoice", mp.functions.cancelInvoice(cancel), other.address, "NotMerchant")
    q.send(w3, mp.functions.cancelInvoice(cancel), merchant.key.hex())
    expect_revert("a canceled invoice cannot be paid", mp.functions.payInvoice(cancel), agent.address, "InvoiceCanceledAlready")

    print("\n[caps across the day]")
    now = int(w3.eth.get_block("latest")["timestamp"])
    q.send(w3, mp.functions.setPolicy(agent.address, (5 * q.ONE, 7 * q.ONE, 20 * q.ONE, 10 * q.ONE, now + 30 * 86400, False)), funder.key.hex())
    for i, amt in enumerate((4, 4)):
        q.send(w3, mp.functions.createInvoice(b32(f"DAY{i}"), amt * q.ONE, 0, b32("m")), merchant.key.hex())
    d0 = mp.functions.invoiceId(merchant.address, b32("DAY0")).call()
    d1 = mp.functions.invoiceId(merchant.address, b32("DAY1")).call()
    q.send(w3, mp.functions.payInvoice(d0), agent.key.hex())
    expect_revert("the second payment breaks the daily cap (4 + 4 > 7)", mp.functions.payInvoice(d1), agent.address, "CapExceeded")

    print("\n[refunds and roles]")
    expect_revert("only the merchant can refund", mp.functions.refund(d0, q.ONE), other.address, "NotMerchant")
    q.send(w3, token.functions.approve(mp.address, 10 * q.ONE), merchant.key.hex())
    q.send(w3, mp.functions.refund(d0, 2 * q.ONE), merchant.key.hex())
    pol = mp.functions.policyOf(agent.address).call()
    check("refund lowers today's spend as well as the total",
          pol[5] == 2 * q.ONE and pol[6] == 2 * q.ONE, str((pol[5], pol[6])))
    pol_after = mp.functions.headroomToday(agent.address).call()
    check("headroom grows back to 5 (day cap 7 - 2 spent)", pol_after == 5 * q.ONE, str(pol_after))

    print("\n[lifetime cap]")
    q.send(w3, mp.functions.setPolicy(agent.address, (5 * q.ONE, 7 * q.ONE, 6 * q.ONE, 10 * q.ONE, now + 30 * 86400, False)), funder.key.hex())
    q.send(w3, mp.functions.createInvoice(b32("LIFE"), 5 * q.ONE, 0, b32("m")), merchant.key.hex())
    life = mp.functions.invoiceId(merchant.address, b32("LIFE")).call()
    expect_revert("a payment that breaks the lifetime cap is rejected", mp.functions.payInvoice(life), agent.address, "CapExceeded")
    expect_revert(
        "a lifetime cap below what was spent cannot be written",
        mp.functions.setPolicy(agent.address, (5 * q.ONE, 7 * q.ONE, 1 * q.ONE, 10 * q.ONE, now + 30 * 86400, False)),
        funder.address,
        "CapExceeded",
    )

    print("\n[quote edges]")
    until = now + 600
    quote = (other.address, 1 * q.ONE, b32("res"), until, 11)
    good = q.sign_typed(other.key.hex(), w3.eth.chain_id, mp.address, q.QUOTE_TYPES,
                        {"merchant": other.address, "amount": quote[1], "resource": quote[2],
                         "validUntil": quote[3], "nonce": quote[4]})
    tampered = (other.address, 2 * q.ONE, b32("res"), until, 11)
    expect_revert("a quote whose amount was changed after signing is rejected",
                  mp.functions.payQuote(tampered, good), agent.address, "BadSignature")

    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    if FAIL:
        print("failed:", FAIL)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
