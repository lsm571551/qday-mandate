"""Verify MandatePay on the Aevum explorer (Blockscout standard-JSON verification).

Usage: python3 scripts/verify.py
"""
import json
import sys
from pathlib import Path

import requests
import solcx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

DEP = json.loads((ROOT / "build" / "deployment.json").read_text())
EXPLORER = DEP["explorer"]
CONTRACT = DEP["mandate"]
SRC = ROOT / "contracts" / "src" / "MandatePay.sol"
SOLC = "v0.8.24+commit.e11b9ed9"


def standard_input() -> dict:
    return {
        "language": "Solidity",
        "sources": {"MandatePay.sol": {"content": SRC.read_text()}},
        "settings": {
            "optimizer": {"enabled": True, "runs": 200},
            "evmVersion": "shanghai",
            "outputSelection": {"*": {"*": ["abi", "evm.bytecode.object", "evm.deployedBytecode.object"]}},
        },
    }


def main():
    payload = standard_input()
    files = {
        "files[0]": ("MandatePay.json", json.dumps(payload), "application/json"),
    }
    data = {
        "compiler_version": SOLC,
        "contract_name": "MandatePay",
        "license_type": "mit",
        "autodetect_constructor_args": "true",
    }
    url = f"{EXPLORER}/api/v2/smart-contracts/{CONTRACT}/verification/via/standard-input"
    r = requests.post(url, files=files, data=data, timeout=120)
    print(r.status_code)
    try:
        print(json.dumps(r.json(), indent=2)[:1500])
    except Exception:  # noqa: BLE001
        print(r.text[:1500])
    return 0 if r.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
