# DoraHacks submission copy

## Name
Mandate — spend limits your agent can't break

## Tagline (one line)
An on-chain spending mandate for AI agents: caps, allowlist, expiry and human approval above a
threshold — so an agent can pay invoices and per-call API prices with no gas and no access to the
rest of your money.

## Track
Native AI Assistants (fits Invoice Payments and Decentralized Payments equally)

## Links
- Live demo: https://lsm571551.github.io/qday-mandate/
- GitHub: https://github.com/lsm571551/qday-mandate
- Demo video: https://lsm571551.github.io/qday-mandate/demo.mp4
- Contract (Aevum 44005): `0x8f37D6920dEeFB7E6b1dca9624Bd8BacA70907e0`
- Token: tUSD8 `0x456569838f1d43009A91ebA4263147Afd7233483`

## Description

**The problem.** Agents are starting to buy things — a report, a GPU minute, an API response, a
licence. The only way to let one pay today is to hand it a funded wallet or a card. Then a prompt
injection, a retry loop or a leaked session key can drain the balance, and afterwards nobody can say
which payment a human actually authorised. Card networks solved this decades ago with per-transaction
limits, merchant categories and approval above a threshold. On-chain payments mostly haven't.

**What we built.** `MandatePay` is a single non-upgradeable contract on QDay Aevum testnet that sits
between a funder's wallet, an agent key and a merchant.

- The funder approves one allowance and writes one **mandate**: per-payment cap, daily cap, lifetime
  cap, expiry, merchant allowlist, and an auto-approve threshold.
- The agent pays **invoices** (`createInvoice` → `payInvoice`) and **merchant-signed pay-per-call
  quotes** (an x402-style 402 response, paid in one transaction). Both rails go through the same
  policy engine, and both can be settled **gaslessly**: the agent signs EIP-712 intents, a relayer
  submits them and pays tQDAY.
- Anything above the auto-approve threshold reverts with `ApprovalRequired` until the funder
  approves that exact order on-chain. One approval, one payment, consumed and auditable.
- Revocation is a single funder transaction; refunds return money to the funder and restore the
  agent's budget.

**Why it matters.** The money never sits in an agent-controlled pot: tUSD8 moves from the funder's
wallet straight to the merchant, only when a payment inside the mandate settles. A prompt-injected
agent, a leaked key or a runaway loop can only ever spend what the human already allowed.

**What is live on Aevum testnet.** The contract, a static web app that signs and submits real
transactions from the browser (no wallet install), an x402-style paid API plus an autonomous buyer
script, 47 contract tests on a local EVM, and a full on-chain evidence trail with explorer links
(`docs/EVIDENCE.md`).

**Technology.** Solidity 0.8.24 (Shanghai, no proxy), EIP-712 typed data for agent intents and
merchant quotes, tUSD8 ERC-20, Python + web3.py for deploy/tests/scripts, vanilla JS + ethers v6 for
the app. Docker image included.

## Demo video script summary
1. The mandate card: caps, allowlist, expiry, and the agent's 0 tQDAY balance.
2. The agent pays a $1.60 invoice through the relayer — real transaction, agent pays no gas.
3. Pay-per-call: a merchant signs a $0.50 price, the agent settles it in one transaction.
4. Prompt injection: a stranger asks $2.90 → refused (allowlist). Asks $40 → refused (per-payment
   cap). A legitimate $2.80 invoice → held for human approval → the human approves → it settles.
5. Revoke: one transaction, and the agent is cut off.
