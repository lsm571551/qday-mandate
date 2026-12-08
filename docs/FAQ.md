# Questions a judge might ask

**Why not just give the agent a funded wallet?**
Because then the agent *is* the wallet. A prompt injection, a retry loop or a leaked key can move
everything in it. Mandate keeps the money in the funder's wallet and limits what the agent's key can
authorise to the mandate: a per-payment cap, a daily cap, a lifetime cap, an allowlist and an
expiry. The blast radius of a compromised agent is what the human already allowed.

**Why a relayer if the agent could pay gas itself?**
Two reasons. First, an agent that never holds a native token is a smaller target: it cannot be
drained of gas, and it cannot pay for anything outside the mandate. Second, the relayer is
replaceable and untrusted — it supplies gas, nothing else. The agent's EIP-712 intent carries the
order id or the quote hash, so a relayer cannot change what is paid. Anyone can run a relayer.

**Why not ERC-4337?**
Session keys are the natural home for this, and QDay's paymaster is ERC-4337-only. The mandate is
written to be that module later: `policyOf(agent)` is already the shape a session key needs, and the
relay path already carries signed intents. We kept it out of this build because the paymaster and
the ERC-8004 registry are still documented as "to be published" on Aevum testnet, and a hackathon
entry that depends on unpublished endpoints demos badly.

**What stops the agent from approving its own payment?**
The approval is a transaction from the funder's address (`approvePayment`). The agent has no key to
that wallet. The check in `_settle` compares `approval[agent][actionHash]` against `block.timestamp`,
and the entry is zeroed when consumed.

**What stops a merchant from charging twice?**
An invoice's `orderId` is `keccak(merchant, merchantRef)` and is payable once; a quote's `quoteHash`
is marked used once. Amounts are exact — `payInvoice` moves exactly `invoice.amount`, so
overpayment and partial payment are both impossible.

**How do refunds work, and can they be abused?**
Only the merchant can refund, only up to what it was paid, and it pulls the tokens back into the
funder's wallet while restoring the agent's spent counters. A refund loop cannot create spending
power because every refund is backed by a real prior payment.

**Why does the agent need a session key at all if the funder approves everything?**
It doesn't approve everything — the auto-approve threshold is the point. Payments below it settle
autonomously; payments above it wait. That line is the product.

**What happens on mainnet?**
The contract has no owner, no proxy and no upgrade key, so it can be deployed as-is. QDay's payment
network (paymaster, x402 facilitator, ERC-8004) is scheduled for Q1 2027; at that point the relayer
becomes optional and the mandate becomes a session-key module.

**Is the source verified?**
Yes — `MandatePay` is verified on `explorer-test.qday.info` (standard JSON input, solc 0.8.24,
optimizer 200 runs, EVM Shanghai). `scripts/verify.py` performs the verification.

**Can I run it myself?**
```bash
pip install web3 py-solc-x flask requests
python3 scripts/test_mandate.py && python3 scripts/test_edges.py   # 47 checks on a local EVM
python3 -m http.server -d web 8080                                  # the app
```
The app needs `web/config.js` from `scripts/deploy.py`; the committed one is a placeholder until the
deployed addresses are in.
