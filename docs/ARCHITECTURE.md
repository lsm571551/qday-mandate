# Architecture

## One contract, three roles

`MandatePay` is a single, non-upgradeable contract. It holds no money of its own: it is a policy
engine between a funder's wallet, an agent key and a merchant.

```
funder  ──approve(MandatePay, lifetime budget)──▶ tUSD8
funder  ──setPolicy(agent, caps, expiry, allowlistOnly)──▶ MandatePay.policies[agent]
funder  ──setMerchant(agent, merchant, true)──▶ MandatePay.merchantAllowed[agent][merchant]
funder  ──approvePayment(agent, actionHash, validUntil)──▶ MandatePay.approval[agent][actionHash]
agent   ──payInvoice(orderId) / payQuote(quote, sig)──▶ MandatePay ──transferFrom(funder → merchant)──▶ tUSD8
relayer ──payInvoiceFor(intent, agent, sig) / payQuoteFor(...)──▶ same path, relayer pays the gas
merchant──createInvoice(ref, amount, dueAt, memo) / refund(orderId, amount)
```

### Data model

| storage | key | holds |
| --- | --- | --- |
| `_policies` | `agent` | funder, four caps, spent totals, day window, expiry, allowlist flag, active flag |
| `merchantAllowed` | `agent → merchant` | allowlist entry |
| `approval` | `agent → actionHash` | unix time the funder's approval is valid until (single use) |
| `_invoices` | `orderId = keccak(merchant, merchantRef)` | merchant, payer, amount, refunded, dueAt, paid, canceled, memo |
| `quoteUsed` | `quoteHash` | replay protection for merchant-signed quotes |
| `totalSettled` | — | lifetime volume, for reporting |

`actionHash` is the invoice `orderId` for the invoice rail and the `quoteHash` for the quote rail, so
one approval mechanism covers both.

### Settlement order (`_settle`)

```
policy active?  →  not expired?  →  amount > 0?  →  amount ≤ perTxCap?
  →  allowlist (if enabled)  →  rolling day window reset  →  spentToday + amount ≤ dailyCap?
  →  spentTotal + amount ≤ totalCap?  →  amount > autoApproveUnder ? approval valid? (consume it)
  →  write spend counters, emit PaymentSettled, transferFrom(funder → merchant)
```

Every check is before the transfer, and the transfer is the last thing that happens. A revert rolls
back the invoice's `paid` flag, the approval consumption and the counters with it.

### Two rails

**Invoice (pull).** A merchant registers a bill with a `bytes32 merchantRef` of its own choosing;
the global id is derived as `keccak(merchant, merchantRef)`, so two merchants can never collide and
a payer cannot be tricked into paying a different merchant's bill with the same reference.
Amounts are exact: partial payment and overpayment are not accepted, so the invoice is the whole
truth of what is owed. A bill is payable once, before `dueAt`, and the merchant can cancel it while
it is unpaid.

**Signed quote (pay per call).** The merchant signs

```
Quote(address merchant, uint128 amount, bytes32 resource, uint64 validUntil, uint256 nonce)
```

off-chain — typically in the body of an `HTTP 402` response. Paying it is one transaction that
verifies the signature, marks the quote used and transfers the tokens. The merchant pays no gas and
has nothing to clean up; an unpaid quote simply expires. This is the rail that makes agent-native
micro-payments practical: a price quote costs the API provider nothing.

### Relayed (gasless) settlement

The agent signs EIP-712 intents:

```
InvoiceIntent(bytes32 orderId, uint64 deadline)
QuoteIntent(bytes32 quoteHash, uint64 deadline)
```

domain `{name: "MandatePay", version: "1", chainId, verifyingContract}`. A relayer submits them and
pays tQDAY. The relayer cannot modify the payment — the order id or quote hash is inside the signed
payload — so relaying is a delivery service, not a trust anchor. `deadline` bounds how long a
signature can be replayed, and the underlying order or quote is single-use anyway.

### Refunds

A merchant can refund up to the amount it was paid. The refund goes back to the funder's wallet and
the agent's `spentTotal` / `spentToday` are reduced by the same amount, so returned money is spendable
again — without letting a refund loop create spending power, because each refund must be funded by a
payment that really happened.

### Design decisions

| decision | why |
| --- | --- |
| funds stay in the funder's wallet, one allowance | no contract balance to drain, no withdrawal surface, one approval to revoke |
| policy keyed by agent, not by funder+agent | an agent key has exactly one funder; keeps the payment path to one storage read and makes "which funder pays?" unambiguous |
| `setPolicy` keeps `spentTotal` | re-issuing a mandate (e.g. after revocation) must not reset the lifetime budget |
| caps in token base units (`uint128`) | tUSD8 has 6 decimals; `uint128` is plenty and packs with the rest of the struct |
| fixed UTC-day window | cheap, predictable; a rolling 24h window costs more storage writes than it is worth at testnet scale |
| custom errors | cheaper than revert strings and readable in the UI when decoded |
| no owner, no pause, no upgrade | the funder *is* the admin of its own mandate; nothing global can freeze a user's payments |
| one contract, not a proxy+modules | the whole attack surface is one readable file |

### Gas

Deploying `MandatePay` costs well under 0.01 tQDAY. A settlement is ~90–110k gas (~1 gwei gas price
on Aevum), so 1 tQDAY covers hundreds of payments. The agent itself needs none.

## Front end

`web/` is static: `index.html`, `styles.css`, `app.js`, a vendored `ethers.umd.min.js` and a
generated `config.js` (addresses + demo keys). It talks to `https://rpc-test.qday.info` directly
(CORS is open), signs locally, and rebuilds the ledger from contract events, so the page shows the
chain's state rather than its own optimistic memory.

## Tests

`scripts/test_mandate.py` and `scripts/test_edges.py` run a real EVM (py-evm via eth-tester): policy validation, exact-amount
invoices, double payment, per-payment / daily / lifetime caps, allowlist, approval above the line and
its single use, quote signatures, quote replay, expired quotes, relayed settlement with a forged
signature, refunds and budget restoration, revocation, budget preservation on re-issue, and mandate
expiry through time travel.

## Test inventory

`scripts/test_mandate.py` (30 checks): mandate validation, invoice creation and payment, balance
movement, spend accounting, `headroomToday`, double payment, per-payment cap, approval above the
line and its single use, merchant-signed quotes, quote replay, forged and expired quotes, relayed
settlement, forged and stale intents, refunds and budget restoration, revocation, re-issue keeping
the lifetime budget, expiry via time travel.

`scripts/test_edges.py` (17 checks): second-funder takeover, non-funder revocation / allowlist /
approval, past-expiry approval, merchant-reference reuse, zero-amount invoice, overdue invoice,
cancel by non-merchant and payment after cancel, daily cap across a day, refund by non-merchant,
refund accounting in both counters, lifetime cap, under-spent lifetime cap rejection, and a quote
whose amount was tampered with after signing.
