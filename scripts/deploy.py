"""Deploy MandatePay to QDay Aevum testnet, set the demo mandate, write web/config.js.

Usage: python3 scripts/deploy.py
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import qdaylib as q
from web3 import Web3

ROOT = q.ROOT
KEYS = json.loads((ROOT / ".keys.json").read_text())
TUSD8 = Web3.to_checksum_address(os.environ.get("QDAY_TUSD8", "0x456569838f1d43009A91ebA4263147Afd7233483"))
import os
RPC = os.environ.get("QDAY_RPC", "https://rpc-test.qday.info")
EXPLORER = "https://explorer-test.qday.info"

ERC20_ABI = [
    {"name": "balanceOf", "type": "function", "stateMutability": "view",
     "inputs": [{"name": "a", "type": "address"}], "outputs": [{"name": "", "type": "uint256"}]},
    {"name": "approve", "type": "function", "stateMutability": "nonpayable",
     "inputs": [{"name": "s", "type": "address"}, {"name": "v", "type": "uint256"}],
     "outputs": [{"name": "", "type": "bool"}]},
    {"name": "allowance", "type": "function", "stateMutability": "view",
     "inputs": [{"name": "o", "type": "address"}, {"name": "s", "type": "address"}],
     "outputs": [{"name": "", "type": "uint256"}]},
    {"name": "transfer", "type": "function", "stateMutability": "nonpayable",
     "inputs": [{"name": "to", "type": "address"}, {"name": "v", "type": "uint256"}],
     "outputs": [{"name": "", "type": "bool"}]},
    {"name": "decimals", "type": "function", "stateMutability": "view", "inputs": [],
     "outputs": [{"name": "", "type": "uint8"}]},
]


def main():
    art = q.compile_contracts()
    w3 = Web3(Web3.HTTPProvider(RPC, request_kwargs={"timeout": 60}))
    assert w3.is_connected(), "RPC unreachable"
    if os.environ.get("ALLOW_ANY_CHAIN") != "1":
        assert w3.eth.chain_id == 44005, f"wrong chain {w3.eth.chain_id}"

    token = w3.eth.contract(address=TUSD8, abi=ERC20_ABI)
    funder, agent, relayer, merchant = (
        KEYS["funder"], KEYS["agent"], KEYS["relayer"], KEYS["merchant"]
    )

    print("balances")
    for name, k in (("funder", funder), ("agent", agent), ("relayer", relayer), ("merchant", merchant)):
        gas = w3.eth.get_balance(k["address"])
        usd = token.functions.balanceOf(k["address"]).call()
        print(f"  {name:9s} {k['address']}  tQDAY={gas/1e18:.6f}  tUSD8={usd/1e6:.6f}")
    if token.functions.balanceOf(funder["address"]).call() < 5 * q.ONE:
        print("\n!! the funder wallet has no tUSD8 yet — claim from the faucet first")
    if w3.eth.get_balance(funder["address"]) == 0:
        print("!! the funder wallet has no tQDAY for gas — claim from the faucet first")
        return 1

    mp = w3.eth.contract(abi=art["MandatePay"]["abi"], bytecode=art["MandatePay"]["bin"])
    tx = q.send(w3, mp.constructor(TUSD8), funder["key"], gas=4_000_000)
    addr = tx.contractAddress
    print(f"\nMandatePay deployed at {addr}  ({EXPLORER}/address/{addr})")
    mandate = w3.eth.contract(address=addr, abi=art["MandatePay"]["abi"])

    # Funder approves MandatePay for the lifetime budget, then writes the mandate.
    r = q.send(w3, token.functions.approve(addr, 5 * q.ONE), funder["key"])
    print(f"approve 5 tUSD8 -> {r.transactionHash.hex()}")

    now = int(w3.eth.get_block("latest")["timestamp"])
    expires = now + 30 * 24 * 3600
    # per-tx $3 / day $5 / lifetime $5 / autonomous below $2.50
    r = q.send(
        w3,
        mandate.functions.setPolicy(
            agent["address"], (3 * q.ONE, 5 * q.ONE, 5 * q.ONE, int(2.5 * q.ONE), expires, True)
        ),
        funder["key"],
    )
    print(f"setPolicy      -> {r.transactionHash.hex()}")

    r = q.send(w3, mandate.functions.setMerchant(agent["address"], merchant["address"], True), funder["key"])
    print(f"allowMerchant  -> {r.transactionHash.hex()}")

    deployment = {
        "chainId": 44005,
        "rpc": RPC,
        "explorer": EXPLORER,
        "tusd8": TUSD8,
        "mandate": addr,
        "deployBlock": tx.blockNumber,
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "roles": {k: v["address"] for k, v in KEYS.items()},
        "policy": {
            "perTxCap": 3 * q.ONE,
            "dailyCap": 5 * q.ONE,
            "totalCap": 5 * q.ONE,
            "autoApproveUnder": int(2.5 * q.ONE),
            "expiresAt": expires,
            "allowlistOnly": True,
        },
    }
    (ROOT / "build").mkdir(exist_ok=True)
    (ROOT / "build" / "deployment.json").write_text(json.dumps(deployment, indent=2))

    # config for the static web app
    cfg = {
        "chainId": 44005,
        "rpc": RPC,
        "explorer": EXPLORER,
        "tusd8": TUSD8,
        "mandate": addr,
        "deployBlock": tx.blockNumber,
        "exportedAt": deployment["createdAt"],
        "roles": {k: v["address"] for k, v in KEYS.items()},
        "demoKeys": {k: KEYS[k]["key"] for k in ("funder", "agent", "relayer", "merchant")},
        "policy": {
            "perTxCap": "3.00",
            "dailyCap": "5.00",
            "totalCap": "5.00",
            "autoApproveUnder": "2.50",
            "expiresAt": expires,
        },
    }
    out = ROOT / "web" / "config.js"
    out.write_text(
        "// Generated by scripts/deploy.py — testnet only.\n"
        "// Every key below is a throwaway key for the QDay Aevum testnet (chain 44005).\n"
        "// They hold test tokens with no value; the funder's mandate caps what they can spend.\n"
        "window.MANDATE_CONFIG = "
        + json.dumps(cfg, indent=2)
        + ";\nwindow.MANDATE_ABI = "
        + json.dumps(art["MandatePay"]["abi"])
        + ";\n"
    )
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
