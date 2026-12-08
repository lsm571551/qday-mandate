"""Minimal x402-style paid API: the server answers 402 with a signed price,
the agent pays that price on Aevum testnet, then retries and gets the data.

Run:  python3 examples/x402_server.py          (http://127.0.0.1:8402/v1/market-report)
"""
import json
import sys
import time
from pathlib import Path

from flask import Flask, jsonify, request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import qdaylib as q  # noqa: E402
from web3 import Web3  # noqa: E402

DEP = json.loads((ROOT / "build" / "deployment.json").read_text())
KEYS = json.loads((ROOT / ".keys.json").read_text())
ABI = q.artifact("MandatePay")["abi"]

W3 = Web3(Web3.HTTPProvider(DEP["rpc"], request_kwargs={"timeout": 30}))
MANDATE = W3.eth.contract(address=DEP["mandate"], abi=ABI)
MERCHANT = KEYS["merchant"]
PRICE = 600_000  # $0.60

app = Flask(__name__)


def issue_quote(resource: str) -> dict:
    quote = {
        "merchant": MERCHANT["address"],
        "amount": PRICE,
        "resource": Web3.keccak(text=resource),
        "validUntil": int(time.time()) + 300,
        "nonce": int(time.time() * 1000) % 10**9,
    }
    sig = q.sign_typed(MERCHANT["key"], DEP["chainId"], DEP["mandate"], q.QUOTE_TYPES, quote)
    return {
        "quote": {**quote, "resource": quote["resource"].hex()},
        "signature": sig.hex(),
        "chainId": DEP["chainId"],
        "contract": DEP["mandate"],
        "token": DEP["tusd8"],
        "decimals": 6,
    }


@app.get("/v1/market-report")
def market_report():
    paid_quote = request.headers.get("X-PAYMENT-QUOTE")
    tx = request.headers.get("X-PAYMENT-TX")
    if not paid_quote or not tx:
        return jsonify({
            "error": "payment required",
            "accepts": issue_quote("/v1/market-report"),
        }), 402

    quote_hash = bytes.fromhex(paid_quote.removeprefix("0x"))
    # The chain is the source of truth: the quote is used exactly once.
    if not MANDATE.functions.quoteUsed(quote_hash).call():
        return jsonify({"error": "quote not settled on Aevum testnet"}), 402

    return jsonify({
        "resource": "/v1/market-report",
        "paid_with": tx,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "report": [
            {"pair": "tUSD8/USDC", "price": 1.0002, "volume_24h": 184_230},
            {"pair": "tQDAY/USDT", "price": 0.0412, "volume_24h": 41_902},
        ],
    })


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8402, debug=False)
