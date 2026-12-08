# Mandate — spend limits your agent can't break

A stablecoin payment rail for autonomous AI agents, on **QDay Aevum testnet** (chain 44005).
A human sets one on-chain mandate. The agent pays invoices and per-call API prices inside it.
Anything above the approval line waits for a human. Revoking is one transaction.

> Built for **Aevum Builder Challenge #1** (QDay) · track: *Native AI Assistants / Invoice Payments / Decentralized Payments*

---

## The problem

Agents are starting to buy things: a report, a GPU minute, an API response, a licence. Today the
only way to let one pay is to hand it a funded wallet or a card. Then a prompt injection, a buggy
retry loop or a leaked session key can drain the whole balance, and nobody can say afterwards which
payment was authorised by whom.

Card networks solve this with *merchant category codes, per-transaction limits and human approval
above a threshold*. On-chain payments mostly do not. **Mandate puts that control layer in the
contract**, so it holds even when the agent is wrong, compromised or lying:

| Risk | What Mandate does |
| --- | --- |
| Agent overspends | per-payment, daily and lifetime caps checked in `MandatePay` before a token moves |
| Agent pays a stranger after a prompt injection | merchant allowlist, enforced on-chain, that the agent cannot edit |
| Agent self-approves a big purchase | payments above the auto-approve line revert until the **funder** approves that exact order |
| Agent's key leaks | the key can only spend inside the same caps; revocation is one funder transaction |
| Phantom / duplicate charges | an invoice is payable once, a merchant quote is payable once, amounts are exact |
| Agent has no gas | agent signs EIP-712 intents, a relayer submits them; the agent wallet holds 0 tQDAY |

The funder's money never sits in an agent-controlled pot: tUSD8 moves from the funder's wallet
straight to the merchant, only when a payment inside the mandate settles.

---

## How it works

```
    human (funder)                     agent (session key)                merchant
    ──────────────                     ───────────────────                ────────
    approve(MandatePay, 5 tUSD8)  ─┐
    setPolicy(agent, caps, expiry)─┤   sign InvoiceIntent / QuoteIntent   createInvoice()
                                   │            (no gas, no popup)         signQuote()  (no tx)
                                   ▼                   │                        │
                        ┌──────────────────────────────▼────────────────────────▼──────┐
                        │  MandatePay (Aevum 44005)                                    │
                        │  1 policy?  2 cap?  3 allowlist?  4 approval?                │
                        │  then tUSD8.transferFrom(funder → merchant)                  │
                        └──────────────────────────────┬──────────────────────────────┘
                                                       │
                                        relayer submits, pays tQDAY
                                        emits PaymentSettled(orderId, agent, amount, rail)
```

Two payment rails, one policy engine:

1. **Invoice** — the merchant creates the bill on-chain (`createInvoice`), the agent pays exactly
   that amount once, before its due date.
2. **Signed quote (pay per call)** — the merchant signs a price for one resource off-chain, e.g. in
   an `HTTP 402` response; the agent pays it atomically. The merchant never sends a transaction, so
   metered APIs cost nothing on-chain until someone actually pays.

Both rails can be settled **gaslessly**: the agent signs `InvoiceIntent` / `QuoteIntent` as EIP-712
typed data, and a relayer pays the gas (`payInvoiceFor`, `payQuoteFor`). A relayer cannot alter the
payment — the signature covers the order.

### Policy parameters (`setPolicy`)

| field | meaning |
| --- | --- |
| `perTxCap` | most a single payment may move |
| `dailyCap` | rolling UTC-day cap |
| `totalCap` | lifetime cap for this agent |
| `autoApproveUnder` | payments **above** this need a funder approval first |
| `expiresAt` | the mandate dies on its own |
| `allowlistOnly` | when true, only allowlisted merchants can be paid |

### The human moment

The agent tries a $3.00 invoice with a $2.50 auto-approve line → the contract reverts with
`ApprovalRequired`. The funder calls `approvePayment(agent, orderId, validUntil)` → one approval,
one payment, consumed on-chain and visible in the audit trail. No shared secrets, no off-chain
approval service.

---

## Live on Aevum testnet

| | |
| --- | --- |
| App (static, no wallet install needed) | **https://lsm571551.github.io/qday-mandate/** |
| Contract `MandatePay` | deployed on Aevum testnet — address in `docs/EVIDENCE.md` and `build/deployment.json` |
| Token tUSD8 (6 decimals) | `0x456569838f1d43009A91ebA4263147Afd7233483` |
| Chain / RPC / explorer | `44005` · `https://rpc-test.qday.info` · `https://explorer-test.qday.info` |

Every transaction the demo produces is a real one; `docs/EVIDENCE.md` lists them with explorer links.

The page carries throwaway testnet keys so a visitor can click through the whole flow without a
wallet. They hold test tokens only, and the funder's mandate caps what they can ever spend
(see [SECURITY.md](SECURITY.md#the-public-demo-keys)).

## Quickstart

```bash
# 1. dependencies
pip install web3 py-solc-x flask requests

# 2. compile + run the contract tests on a local EVM (no network needed)
python3 scripts/test_mandate.py          # 30 checks
python3 scripts/test_edges.py            # 17 more: authorisation, invoice lifecycle, caps

# 3. put testnet keys in .keys.json (funder/agent/relayer/merchant/attacker), then:
python3 scripts/deploy.py                # deploys MandatePay, sets the mandate, writes web/config.js
python3 scripts/flow.py                  # runs the whole demo on-chain, writes docs/EVIDENCE.md

# 4. the web app — any static file server over the web/ folder
python3 -m http.server -d web 8080

# 5. optional: a real x402-style paid API and an autonomous buyer
python3 examples/x402_server.py &
python3 examples/agent_client.py
```

Faucet: `https://faucet.qday.info` (requires a wallet with a little Ethereum mainnet balance) or
`/faucet <address>` in the QDay Discord.

## Web app

A single static page (`web/`), no build step, ethers.js v6 vendored:

- **Live mandate card** — spent / remaining, per-payment cap, today's usage, expiry, allowlist,
  revoke button, and the agent's own gas balance (0 tQDAY — and it still settles payments).
- **Demo script** — ten steps that each send a real transaction: invoice, gasless settlement,
  pay-per-call quote, two prompt-injection attempts that the contract refuses, a human approval,
  a refund, a revocation.
- **Agent trace** — what the agent "decided" before each step, next to what the chain did.
- **Ledger** — rebuilt from contract events, not from the page's own state.

## Repository map

```
contracts/src/MandatePay.sol     the whole payment + policy engine (single contract, no proxy)
contracts/test/MockERC20.sol     local-EVM stand-in for tUSD8 (tests only)
scripts/qdaylib.py               compile, EIP-712 signing, tx helpers
scripts/test_mandate.py          30 end-to-end checks against a local EVM
scripts/test_edges.py           17 edge-case checks (authorisation, lifecycle, caps, refunds)
scripts/deploy.py                deploy + set the demo mandate + generate web/config.js
scripts/flow.py                  the on-chain demo, writes docs/EVIDENCE.md
web/                             the demo app (index.html, app.js, styles.css, vendored ethers)
examples/x402_server.py          paid API that answers 402 with a signed price
examples/agent_client.py         autonomous buyer: 402 → pay on Aevum → retry
docs/EVIDENCE.md                 generated list of real transactions
docs/ARCHITECTURE.md             contracts, flows, data model, design decisions
docs/SECURITY.md                 threat model, limits, what is not covered yet
```

## Technology

Solidity 0.8.24 (EVM Shanghai, no proxy, no upgrade key) · Foundry/Hardhat-compatible standard
contracts · Python + web3.py for deploy, tests and scripts · vanilla JS + ethers v6 for the app ·
EIP-712 typed data for agent intents and merchant quotes · tUSD8 ERC-20 on QDay Aevum.

## What is next

- ERC-4337 smart-account binding, so the mandate lives inside a session key rather than beside it.
- ERC-8004 agent identity: negotiating caps with an agent's on-chain reputation.
- The x402 facilitator path as a second settlement rail for HTTP-native agents.
- Mainnet once QDay's payment network ships (Q1 2027 per the QDay roadmap).

## License

MIT — see [LICENSE](LICENSE) and [THIRD_PARTY.md](THIRD_PARTY.md).
