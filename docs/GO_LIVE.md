# Go-live runbook (once testnet tokens land)

The only thing missing is tQDAY + tUSD8 on the four testnet wallets in `.keys.json`.
Everything else is built, tested and pushed.

```bash
cd /workspace/work/qday

# 0. confirm the funds arrived
python3 - <<'EOF'
import json
from web3 import Web3
k = json.load(open('.keys.json'))
w3 = Web3(Web3.HTTPProvider('https://rpc-test.qday.info'))
abi = [{"name":"balanceOf","type":"function","stateMutability":"view","inputs":[{"name":"a","type":"address"}],"outputs":[{"name":"","type":"uint256"}]}]
t = w3.eth.contract(address=Web3.to_checksum_address('0x456569838f1d43009A91ebA4263147Afd7233483'), abi=abi)
for r, v in k.items():
    print(r, w3.eth.get_balance(v['address'])/1e18, t.functions.balanceOf(v['address']).call()/1e6)
EOF

# 1. deploy the contract + write the mandate + web/config.js      (~2 min)
python3 scripts/deploy.py

# 2. run the on-chain demo, produce docs/EVIDENCE.md              (~4 min)
python3 scripts/flow.py

# 3. verify the source on the explorer (Blockscout standard JSON) (~1 min)
python3 scripts/verify.py

# 4. capture the live app and build the video                     (~8 min)
python3 scripts/video_shots.py https://lsm571551.github.io/qday-mandate/ build/video_shots
python3 scripts/build_video.py build/slides.json

# 5. publish: docs filled with the live address, gh-pages updated with demo.mp4
python3 scripts/publish.py --video build/video/mandate-demo.mp4
```

Then submit on DoraHacks:

1. `https://dorahacks.io/hackathon/qday/detail` → **Submit Build** → *Create new Build*.
2. Paste from `docs/SUBMISSION.md`: name, tagline, description, track
   (*Native AI Assistants*), GitHub URL, live demo URL, video URL
   (`https://lsm571551.github.io/qday-mandate/demo.mp4`), and the contract address.
3. **Submit for Review** before 2026-12-11 17:00 KST.

## Resetting the live demo

After a run (or after a visitor has spent the demo budget) the agent's mandate is revoked by
step 10 and the demo needs a clean slate:

```bash
python3 scripts/restore_demo.py     # refunds what is paid, sweeps the merchant, rotates the
                                    # agent key, writes a fresh mandate, rewrites web/config.js
python3 scripts/publish.py --video build/video/mandate-demo.mp4   # push the new key to gh-pages
```

## Things to keep an eye on

- The live app's demo keys are public (testnet only). If a visitor drains the demo wallet,
  `scripts/flow.py` step 9 rotates the agent key and re-funds the flow; otherwise top the
  funder up from the faucet and run `python3 scripts/deploy.py` again.
- After any local harness run (`scripts/local_rpc.py`), `web/config.js` is overwritten with a
  localhost config — always finish with `python3 scripts/publish.py` or restore it from
  `build/config.placeholder.js`.
- The RPC caps `eth_getLogs` at 1000 blocks; the app's ledger scans in 900-block windows and
  `scripts/restore_demo.py` does the same.
- `docs/EVIDENCE.md` is generated; do not hand-edit it.
