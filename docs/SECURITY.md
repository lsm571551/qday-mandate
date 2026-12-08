# Security and trust model

Mandate's job is to be wrong in a safe direction. Everything below is enforced by
`MandatePay.sol`; none of it depends on the agent's honesty or on an off-chain service.

## What the agent can do

Inside its mandate only:

- pay an allowlisted merchant, exactly the amount an invoice says, once, before its due date;
- pay a merchant-signed quote for a stated resource, once, before it expires;
- stop. It cannot change its caps, add a merchant, approve its own payments, raise its budget, or
  move the funder's money anywhere else.

## Threat model

| Threat | Control |
| --- | --- |
| **Prompt injection** — a page or document tells the agent to pay an attacker | Merchant allowlist, per-payment cap, auto-approve threshold. The demo does exactly this twice and the contract refuses both times. |
| **Compromised agent key** | The attacker inherits the mandate and nothing more: same caps, same allowlist, same expiry; the funder's other funds are unreachable because the allowance is exactly the lifetime budget. Revocation is one transaction. |
| **Runaway loop / retry storm** | A day cap and a lifetime cap. Every payment also has to reference a fresh invoice or an unused quote, so a loop cannot keep paying the same bill. |
| **Replay of a payment signature** | Invoices are `paid` once, quotes are `quoteUsed` once, approvals are consumed; the intent signature carries a `deadline`. |
| **Relayer manipulation** | The relayer supplies only gas. Order id / quote hash are inside the EIP-712 payload, so altering them invalidates the agent's signature. A relayer that never submits simply fails to deliver. |
| **Merchant overcharging** | The invoice amount is fixed at creation; payment must match exactly. Overpay is impossible, and the merchant cannot edit an invoice after it exists. |
| **Duplicate invoices / order-id collision** | `orderId = keccak(merchant, merchantRef)`, so a merchant cannot occupy another merchant's id namespace. |
| **Refund abuse** | A refund cannot exceed what was paid, and each refund is backed by a real prior payment, so a refund loop mints no spending power. |
| **Front-running a payment** | Paying an invoice early is not harmful (same amount, same merchant); an attacker who pays it marks it paid and the agent's transaction reverts with `InvoicePaid` — no double charge. |
| **Reentrancy** | `nonReentrant` on every state-changing entry point that moves tokens; checks → effects → transfer; tUSD8 is a plain ERC-20. |
| **Signature malleability** | `ecrecover` result is compared to the expected signer; a signature that does not recover to that exact address is rejected (`BadSignature`), and `v` is normalised. |
| **Integer issues** | Solidity 0.8 checked arithmetic; cap comparisons are widened to `uint256` before adding, so `uint128` counters cannot wrap. |

## Deliberate limits

- **The agent can pay a merchant it was told to pay.** A mandate bounds *how much and to whom*, not
  *whether the purchase was a good idea*. That judgement stays with the allowlist and the approval
  line the human drew.
- **One funder per agent key.** Sharing an agent across funders would need the funder inside the
  signed payload; not modelled.
- **Fixed UTC day window.** A spend at 23:59 and one at 00:01 fall into different days by design.
- **No dispute or escrow.** Payment is final; the refund path is merchant-initiated and voluntary.
  Escrow with delivery proof is the next natural extension.
- **Not audited.** This is a hackathon build on a testnet with test tokens. The two test suites (47 checks) cover
  the behaviours above, but an independent audit is required before any real money.
- **ERC-4337 / ERC-8004** are not integrated. QDay's paymaster and agent-identity registries are
  announced for the payment network; when their docs publish, the mandate becomes a session-key
  module and the relayer becomes optional.

## Known limits a reviewer should see

- **First writer claims an agent key.** `setPolicy` lets any caller become the funder of an agent
  address that has no policy yet. That is deliberate (the funder is whoever pays), but it means a
  griefer who learns an agent address first can occupy it. In practice the agent key is generated
  by the app and rotated on reset; a production build would require the agent key to co-sign its
  first mandate.
- **Anyone may pay any invoice.** Paying an invoice is a gift, not a claim: an attacker who pays
  someone else's bill marks it paid and the merchant receives the money. The funder loses nothing,
  but the intended payer's transaction then reverts with `InvoicePaid`.
- **Approvals survive a failed payment.** An approval is consumed only when the payment settles, so
  a funder approval stays valid until its `validUntil` if the payment never lands.
- **Refunds need a merchant allowance.** A merchant that wants to refund must have approved
  `MandatePay` to pull its tokens back.

## The public demo keys

`web/config.js` contains four throwaway private keys so a visitor can run the whole flow without
installing a wallet. This is a deliberate testnet decision:

- the keys exist only on Aevum testnet (chain 44005) and hold test tokens with no value;
- the funder's allowance to `MandatePay` is exactly the lifetime budget, and the mandate's caps bound
  what any of them can spend, so a stranger who finds the keys cannot spend more than the demo is
  designed to spend;
- the merchant key can only refund and sign quotes; the agent key can only pay inside the mandate;
- nothing here touches the user's real wallets, mainnet, or any account credential.

For a real deployment, the app would connect a browser wallet, the funder's key would never be in
the page, and approvals would be wallet signatures.

## Reporting

Security notes on this build: open an issue on the repository. This is testnet software; do not
deploy it with real funds without an audit.
