"""Distribute faucet tokens from the funder wallet to the demo wallets.

The Discord faucet pays 1 tQDAY + 5 tUSD8 to one address, once per account and
address. The funder deploys and funds the mandate, so it keeps the tUSD8 and
most of the gas; the agent, relayer and merchant each need a little tQDAY to
send their own transactions.

Usage:
  python3 scripts/fund_split.py            # show balances only
  python3 scripts/fund_split.py --send     # move the gas split
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import qdaylib as q
from web3 import Web3

ROOT = q.ROOT
import os
RPC = os.environ.get("QDAY_RPC", "https://rpc-test.qday.info")
TUSD8 = Web3.to_checksum_address("0x456569838f1d43009A91ebA4263147Afd7233483")

ERC20_ABI = [
    {"name": "balanceOf", "type": "function", "stateMutability": "view",
     "inputs": [{"name": "a", "type": "address"}], "outputs": [{"name": "", "type": "uint256"}]},
]

# gas each role needs, in tQDAY. Funder keeps the rest for deploy + flow.
GAS_SPLIT = {"agent": 0.15, "relayer": 0.10, "merchant": 0.20}


def main():
    do_send = "--send" in sys.argv
    keys = json.loads((ROOT / ".keys.json").read_text())
    w3 = Web3(Web3.HTTPProvider(RPC, request_kwargs={"timeout": 60}))
    if not w3.is_connected():
        print("RPC unreachable")
        return 1
    print("chain", w3.eth.chain_id, "gas price", w3.eth.gas_price)

    token = w3.eth.contract(address=TUSD8, abi=ERC20_ABI)
    for name in ("funder", "agent", "relayer", "merchant"):
        k = keys[name]
        print(f"{name:9s} {k['address']}  tQDAY={w3.eth.get_balance(k['address']) / 1e18:.6f}"
              f"  tUSD8={token.functions.balanceOf(k['address']).call() / 1e6:.6f}")

    if not do_send:
        return 0

    funder = keys["funder"]
    for name, amount in GAS_SPLIT.items():
        dest = keys[name]["address"]
        have = w3.eth.get_balance(dest)
        want = int(amount * 1e18)
        if have >= want:
            print(f"skip {name}: already {have / 1e18:.6f} tQDAY")
            continue
        r = q.send(w3, _transfer_fn(w3, funder["address"], dest, want - have),
                   funder["key"], gas=30_000)
        print(f"sent {name} {(want - have) / 1e18:.4f} tQDAY  {r.transactionHash.hex()}")
    for name in ("funder", "agent", "relayer", "merchant"):
        k = keys[name]
        print(f"{name:9s} tQDAY={w3.eth.get_balance(k['address']) / 1e18:.6f}"
              f"  tUSD8={token.functions.balanceOf(k['address']).call() / 1e6:.6f}")
    return 0


def _transfer_fn(w3, frm, to, value):
    """A callable that builds a plain value transfer, so q.send can sign it."""
    class _Fn:
        def build_transaction(self, tx):
            tx = dict(tx)
            tx["to"] = Web3.to_checksum_address(to)
            tx["value"] = value
            tx["data"] = b""
            return tx
    return _Fn()


if __name__ == "__main__":
    raise SystemExit(main())
