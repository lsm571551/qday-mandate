# Demo runbook

## What to click (web app)

| # | Step | What you should see |
| --- | --- | --- |
| 0 | Open the live app | Mandate card: $x.xx spent of $5.00, per-payment $3.00, auto-approve $2.50, expiry, allowlist "1 merchant", agent gas **0.0000 tQDAY** |
| 1 | *A merchant bills the agent $1.80* | a transaction hash, the invoice id, the merchant paid the gas |
| 2 | *The agent settles it — with zero gas* | a second transaction hash; the agent's gas balance is still 0 |
| 3 | *Pay per API call — $0.60* | a quote hash and a settlement; the merchant sent no transaction |
| 4 | *Prompt injection: a stranger asks for $2.90* | red row: `MerchantNotAllowed` — nothing was paid, no gas spent |
| 5 | *Prompt injection: the same page asks for $40* | red row: `CapExceeded` — the per-payment cap held |
| 6 | *A real $3.00 invoice waits for you* | red row: `ApprovalRequired` — the invoice is waiting |
| 7 | *You approve it* | a funder transaction; the approval is valid for one hour, single use |
| 8 | *The agent settles the approved invoice* | it settles; the approval is consumed |
| 9 | *The merchant refunds $0.50* | the mandate's remaining budget goes back up |
| 10 | *You revoke the mandate* | the policy pill turns red; further payments are refused |
| — | *Restore* (on the card) | re-issues the mandate so the demo can run again |

Every transaction links to `explorer-test.qday.info`.

## Video narration (2:20)

**0:00 — cold open (title card)**
"An AI agent that can pay is useful. An AI agent that can pay *anything* is a liability. This is
Mandate — spend limits your agent can't break, on QDay Aevum."

**0:12 — the mandate card**
"The human approves one allowance and writes one mandate: three dollars per payment, five dollars a
day, five dollars lifetime, an allowlist of one merchant, and anything above two-fifty waits for me.
The agent's own wallet holds zero tQDAY. It cannot pay gas, and it cannot widen any of these numbers —
they live in the contract."

**0:35 — invoice + gasless settlement**
"The merchant bills one-eighty. The agent signs an intent — an EIP-712 signature, no transaction —
and a relayer submits it. Here is the settlement on the explorer, and the agent's gas balance is
still zero."

**0:55 — pay per call**
"Some purchases have no invoice: an API wants sixty cents for one answer. The merchant signs a price,
the agent pays it in one transaction, and the merchant never sends a transaction at all. That is the
rail that makes agent-sized payments practical."

**1:15 — prompt injection, refused twice**
"Now the interesting part. A page the agent is reading tells it to pay a stranger two-ninety.
The contract refuses: that merchant is not on the allowlist. The page pushes harder — forty dollars.
Refused again: the per-payment cap. The agent's judgement was compromised; the mandate was not."

**1:40 — the human moment**
"A legitimate three-dollar invoice is above the line. The agent stops and asks. I approve that exact
invoice on-chain — one approval, one payment, consumed — and now it settles."

**2:00 — revoke**
"One transaction and the agent is cut off. No wind-down, no waiting period, no key rotation. That is
the whole point: the blast radius of a compromised agent is what the human already allowed."

**2:12 — close**
"Mandate. Contracts, tests, a live gasless demo, and the x402-style paid API example are on
GitHub. Thanks."

## Re-running the on-chain scenario from the command line

```bash
python3 scripts/deploy.py    # deploy + mandate + web/config.js
python3 scripts/flow.py      # the 10-step scenario, writes docs/EVIDENCE.md
```

`flow.py` prints every transaction hash and the exact revert reason for each refused step, and
`docs/EVIDENCE.md` becomes the evidence table in the submission.
