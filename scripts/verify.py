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
    solcx.set_solc_version("0.8.24")
    payload = standard_input()
    out = solcx.compile_standard(payload, solc_version="0.8.24")
    version = "0.8.24+commit.e11b9ed9"  # official solc 0.8.24 build used by py-solc-x
    runtime = out["contracts"]["MandatePay.sol"]["MandatePay"]["evm"]["deployedBytecode"]["object"]
    print(f"solc {version}, runtime {len(runtime)//2} bytes")

    files = {"files[0]": ("MandatePay.json", json.dumps(payload), "application/json")}
    data = {
        "compiler_version": "v" + version,
        "contract_name": "MandatePay",
        "license_type": "mit",
        "autodetect_constructor_args": "true",
    }
    url = f"{EXPLORER}/api/v2/smart-contracts/{CONTRACT}/verification/via/standard-input"
    r = requests.post(url, files=files, data=data, timeout=180)
    print("HTTP", r.status_code)
    try:
        body = r.json()
        print(json.dumps(body, indent=2)[:1200])
    except Exception:  # noqa: BLE001
        print(r.text[:800])
    return 0 if r.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
