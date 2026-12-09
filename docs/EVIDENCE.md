# On-chain evidence — QDay Aevum testnet (chain 44005)

Contract: `0x8f37D6920dEeFB7E6b1dca9624Bd8BacA70907e0` · token tUSD8 `0x456569838f1d43009A91ebA4263147Afd7233483`
Generated: 2026-12-09T00:23:42Z · runner: `scripts/flow.py`

| # | Step | Result | Transaction / reason |
| --- | --- | --- | --- |
| 1 | merchant creates invoice INV-2001 ($1.60) | settled | [6d3ea5445fcff5…](https://explorer-test.qday.info/tx/0x6d3ea5445fcff5c9b2dda90e5f92bd1e34050c294d4f7a542f3b2d816e0b5d80) |
| 2 | relayer settles agent's signed intent for INV-2001 | settled | [e67206b654ec2c…](https://explorer-test.qday.info/tx/0xe67206b654ec2c440b37acc9d50ed5d420e57c0b6918ee246eb31fd8577bf262) |
| 3 | relayer settles quote 'GET /v1/market-report' ($0.50) | settled | [19763b297f27a5…](https://explorer-test.qday.info/tx/0x19763b297f27a56dd094f535da76c0d95d85d0f98efc2d835520f45a75967ddd) |
| 4 | stranger $2.90 quote rejected (merchant not on the allowlist) | blocked · `MerchantNotAllowed` | — (rejected before it reached the chain) |
| 5 | $40 quote rejected (per-payment cap $3.00) | blocked · `CapExceeded` | — (rejected before it reached the chain) |
| 6 | merchant creates invoice INV-2002 ($2.80) | settled | [cd6738b75f3d40…](https://explorer-test.qday.info/tx/0xcd6738b75f3d4060806bf7e6cfdc12a53000031181470706aac101af9f015f92) |
| 7 | $2.80 invoice held for human approval (> $2.50 auto-approve line) | blocked · `ApprovalRequired` | — (rejected before it reached the chain) |
| 8 | funder approves INV-2002 on-chain | settled | [0f09e5b1a6746d…](https://explorer-test.qday.info/tx/0x0f09e5b1a6746d12e5c5add5fa06200610c5cf3c933565b947d23ceb174d5098) |
| 9 | agent settles the approved $2.80 invoice | settled | [7ddbc5403099db…](https://explorer-test.qday.info/tx/0x7ddbc5403099db2689000c7398bf4532d2044abc904754f693de11a9d95787ab) |
| 10 | merchant refunds $0.50 of INV-2001 | settled | [8d28d7e04f92d1…](https://explorer-test.qday.info/tx/0x8d28d7e04f92d17c744afb51493b702a76906ba98e7eca784a8b70ad8d91f8d6) |
| 11 | funder revokes the mandate | settled | [7be6d6f9cc9b0a…](https://explorer-test.qday.info/tx/0x7be6d6f9cc9b0a187a6636e12edfa852e3c19ff4df299683d637387a08b3cf7c) |
| 12 | merchant creates invoice INV-2003 ($1.00) | settled | [dab63961b6378f…](https://explorer-test.qday.info/tx/0xdab63961b6378fa2aaae89a0f2d995d81deb9b9d717e29291e91f4557f251b32) |
| 13 | $1.00 payment after revocation | blocked · `PolicyInactive` | — (rejected before it reached the chain) |
| 14 | merchant refunds the rest of INV-2001 | settled | [7889710fe8a5ff…](https://explorer-test.qday.info/tx/0x7889710fe8a5ff54b4b86b958b850c5182e48ac1c5803035e6bb4c8ab120cc5e) |
| 15 | merchant refunds the rest of INV-2002 | settled | [7504f42d1197e3…](https://explorer-test.qday.info/tx/0x7504f42d1197e3b7bd8de5265eca98d544fa4971079956f2c12e49ad5c6ec0ce) |
| 16 | merchant returns the per-call proceeds | settled | [2f5894fdf0af28…](https://explorer-test.qday.info/tx/0x2f5894fdf0af28937f5b26f513e562de114b1d82be884093a559221c2ad9b371) |
| 17 | funder writes a fresh mandate for the demo agent | settled | [cab1ba5d73b15f…](https://explorer-test.qday.info/tx/0xcab1ba5d73b15fc69bb78170f506d39ca02c428e03ae84ac1c4c5a827ed369b3) |
| 18 | merchant allowlisted for the demo agent | settled | [f084ac9ec99749…](https://explorer-test.qday.info/tx/0xf084ac9ec99749ca3d3818a09f3fd3e9febd11151bd87a7ab697136b878a48f0) |
| 19 | funder re-approves 5 tUSD8 for the demo | settled | [b827d6c339069f…](https://explorer-test.qday.info/tx/0xb827d6c339069fa23b2a177784cbd15da6c93a35f50c45993a21e56d07339706) |

## What each step proves

1. **merchant creates invoice INV-2001 ($1.60)** — merchant transaction — no approval needed from anyone
2. **relayer settles agent's signed intent for INV-2001** — gasless path: the agent only produced an EIP-712 signature
3. **relayer settles quote 'GET /v1/market-report' ($0.50)** — merchant paid no gas — the price is an off-chain signature
4. **stranger $2.90 quote rejected (merchant not on the allowlist)** — prompt-injection defence: the agent cannot widen its own allowlist
5. **$40 quote rejected (per-payment cap $3.00)** — the cap is enforced by the contract, not by the agent's judgement
7. **$2.80 invoice held for human approval (> $2.50 auto-approve line)** — the agent stops and asks; it cannot approve itself
8. **funder approves INV-2002 on-chain** — one approval, one payment — the approval is consumed
10. **merchant refunds $0.50 of INV-2001** — refunds restore the mandate's remaining budget
11. **funder revokes the mandate** — instant: every authorisation of this agent stops
13. **$1.00 payment after revocation** — revocation is a single transaction, no wind-down
14. **merchant refunds the rest of INV-2001** — returned money restores the mandate budget
15. **merchant refunds the rest of INV-2002** — returned money restores the mandate budget
16. **merchant returns the per-call proceeds** — quotes have no refund path, so this is a plain transfer
17. **funder writes a fresh mandate for the demo agent** — new key, new budget
19. **funder re-approves 5 tUSD8 for the demo** — the allowance is what the contract can ever pull

## Balances after the run

| role | address | tUSD8 | tQDAY |
| --- | --- | --- | --- |
| funder | `0xFEEac54B5D0e835076F3f823A4092F1EC72dA441` | 5.000000 | 0.497111 |
| agent | `0x7e27A16FaB0BAb1E8947c99357b6BDe86f799D98` | 0.000000 | 0.000000 |
| relayer | `0xE9b073886726921CA95a642cC25A7F87515CF61A` | 0.000000 | 0.499672 |
| merchant | `0x7Ce8Ec0EbeFd801BA4e1a63a46C927E0D1Fa6e82` | 0.000000 | 0.999289 |
| attacker | `0xEE45649dFEdd2ad89c1f0CD5046756f05F3de955` | 0.000000 | 0.000000 |
| agent_evidence | `0x5ea247E2c5b6c48c55D5DDB2DA84a4764C21Ae79` | 0.000000 | 0.999881 |
