"""An autonomous buyer: asks a paid API, hits 402, pays the signed price on
Aevum testnet through the relayer, and retries with proof of payment.

Run:  python3 examples/agent_client.py
"""
import json
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import qdaylib as q  # noqa: E402
from web3 import Web3  # noqa: E402

DEP = json.loads((ROOT / "build" / "deployment.json").read_text())
KEYS = json.loads((ROOT / ".keys.json").read_text())
ABI = q.artifact("MandatePay")["abi"]
W3 = Web3(Web3.HTTPProvider(DEP["rpc"], request_kwargs={"timeout": 30}))
MANDATE = W3.eth.contract(address=DEP["mandate"], abi=ABI)

URL = "http://127.0.0.1:8402/v1/market-report"
agent, relayer = KEYS["agent"], KEYS["relayer"]


def main():
    print("agent: GET", URL)
    r = requests.get(URL, timeout=20)
    if r.status_code != 402:
        print("unexpected", r.status_code, r.text[:300])
        return
    terms = r.json()["accepts"]
    quote = terms["quote"]
    print(f"402 Payment Required — {int(quote['amount']) / 1e6:.2f} tUSD8 for one response")

    quote_struct = (
        quote["merchant"], quote["amount"], bytes.fromhex(quote["resource"].removeprefix("0x")),
        quote["validUntil"], quote["nonce"],
    )
    qhash = MANDATE.functions.quoteHash(quote_struct).call()
    deadline = int(time.time()) + 300
    asig = q.sign_typed(agent["key"], DEP["chainId"], DEP["mandate"], q.QUOTE_INTENT_TYPES,
                        {"quoteHash": qhash, "deadline": deadline})
    tx = q.send(
        W3,
        MANDATE.functions.payQuoteFor(
            quote_struct, bytes.fromhex(terms["signature"].removeprefix("0x")),
            agent["address"], (qhash, deadline), asig,
        ),
        relayer["key"],
        gas=1_500_000,
    )
    print("agent: paid on Aevum 0x" + tx.transactionHash.hex().removeprefix("0x"), f"(block {tx.blockNumber})")
    print("agent: the agent wallet sent 0 transactions; the relayer paid the gas")

    r = requests.get(
        URL,
        headers={"X-PAYMENT-QUOTE": "0x" + qhash.hex(), "X-PAYMENT-TX": "0x" + tx.transactionHash.hex().removeprefix("0x")},
        timeout=20,
    )
    print("agent: retry ->", r.status_code)
    print(json.dumps(r.json(), indent=2)[:800])


if __name__ == "__main__":
    main()
