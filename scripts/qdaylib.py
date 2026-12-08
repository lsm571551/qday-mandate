"""Shared helpers: compile contracts, build typed-data signatures, send txs."""
import json
import os
from pathlib import Path

import solcx
from eth_account import Account
from eth_account.messages import encode_typed_data
from web3 import Web3

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "contracts" / "src"
TEST = ROOT / "contracts" / "test"
BUILD = ROOT / "build"
SOLC_VERSION = "0.8.24"

DOMAIN_NAME = "MandatePay"
DOMAIN_VERSION = "1"

ONE = 10**6  # tUSD8 has 6 decimals


# --------------------------------------------------------------------------
# compile
# --------------------------------------------------------------------------
def compile_contracts() -> dict:
    if solcx.get_installed_solc_versions() .__len__() == 0:
        solcx.install_solc(SOLC_VERSION)
    solcx.set_solc_version(SOLC_VERSION)
    files = sorted(str(p) for p in list(SRC.glob("*.sol")) + list(TEST.glob("*.sol")))
    compiled = solcx.compile_files(
        files,
        output_values=["abi", "bin"],
        solc_version=SOLC_VERSION,
        evm_version="shanghai",
        optimize=True,
        optimize_runs=200,
        allow_paths=[str(ROOT)],
    )
    out = {}
    for name, data in compiled.items():
        key = name.split(":")[-1]
        out[key] = {"abi": data["abi"], "bin": data["bin"]}
    BUILD.mkdir(exist_ok=True)
    (BUILD / "contracts.json").write_text(json.dumps(out, indent=2))
    return out


def artifact(name: str) -> dict:
    path = BUILD / "contracts.json"
    if not path.exists():
        return compile_contracts()[name]
    return json.loads(path.read_text())[name]


# --------------------------------------------------------------------------
# signatures (EIP-712)
# --------------------------------------------------------------------------
def domain(chain_id: int, verifying: str) -> dict:
    return {
        "name": DOMAIN_NAME,
        "version": DOMAIN_VERSION,
        "chainId": chain_id,
        "verifyingContract": Web3.to_checksum_address(verifying),
    }


QUOTE_TYPES = {
    "Quote": [
        {"name": "merchant", "type": "address"},
        {"name": "amount", "type": "uint128"},
        {"name": "resource", "type": "bytes32"},
        {"name": "validUntil", "type": "uint64"},
        {"name": "nonce", "type": "uint256"},
    ]
}

INVOICE_INTENT_TYPES = {
    "InvoiceIntent": [
        {"name": "orderId", "type": "bytes32"},
        {"name": "deadline", "type": "uint64"},
    ]
}

QUOTE_INTENT_TYPES = {
    "QuoteIntent": [
        {"name": "quoteHash", "type": "bytes32"},
        {"name": "deadline", "type": "uint64"},
    ]
}

POLICY_TYPES = {
    "Policy": [
        {"name": "agent", "type": "address"},
        {"name": "perTxCap", "type": "uint128"},
        {"name": "dailyCap", "type": "uint128"},
        {"name": "totalCap", "type": "uint128"},
        {"name": "autoApproveUnder", "type": "uint128"},
        {"name": "expiresAt", "type": "uint64"},
        {"name": "allowlistOnly", "type": "bool"},
    ]
}


def sign_typed(private_key: str, chain_id: int, verifying: str, types: dict, message: dict) -> bytes:
    signable = encode_typed_data(
        domain_data=domain(chain_id, verifying), message_types=types, message_data=message
    )
    signed = Account.sign_message(signable, private_key=private_key)
    return signed.signature


# --------------------------------------------------------------------------
# tx helper
# --------------------------------------------------------------------------
def send(w3, fn, private_key: str, gas: int = 3_000_000, value: int = 0):
    # A 42-character value is treated as an unlocked account (local tester nodes).
    if isinstance(private_key, str) and len(private_key) == 42:
        tx = fn.build_transaction(
            {
                "from": Web3.to_checksum_address(private_key),
                "nonce": w3.eth.get_transaction_count(private_key),
                "gas": gas,
                "value": value,
                "chainId": w3.eth.chain_id,
                "gasPrice": w3.eth.gas_price,
            }
        )
        h = w3.eth.send_transaction(tx)
        return w3.eth.wait_for_transaction_receipt(h)
    acct = Account.from_key(private_key)
    tx = fn.build_transaction(
        {
            "from": acct.address,
            "nonce": w3.eth.get_transaction_count(acct.address),
            "gas": gas,
            "value": value,
            "chainId": w3.eth.chain_id,
        }
    )
    if "gasPrice" not in tx and "maxFeePerGas" not in tx:
        tx["gasPrice"] = w3.eth.gas_price
    signed = Account.sign_transaction(tx, private_key)
    h = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(h)
    if receipt.status != 1:
        raise RuntimeError(f"transaction reverted: {h.hex()}")
    return receipt
