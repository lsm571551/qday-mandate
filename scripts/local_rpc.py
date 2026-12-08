"""Local end-to-end harness: an in-process EVM exposed over JSON-RPC, with the
contract deployed and the demo mandate configured, plus the static app served
from the same origin. Used to exercise the browser app before spending testnet gas.

Run: python3 scripts/local_rpc.py   ->  http://127.0.0.1:8546/
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import qdaylib as q
from eth_account import Account
from flask import Flask, Response, request, send_from_directory
from web3 import EthereumTesterProvider, Web3

ROOT = q.ROOT
ONE = q.ONE
app = Flask(__name__, static_folder=None)

print("booting local EVM…")
ART = q.compile_contracts()
W3 = Web3(EthereumTesterProvider())
DEPLOYER = W3.eth.accounts[0]

_keys_file = ROOT / ".keys.json"
if _keys_file.exists():
    _k = json.loads(_keys_file.read_text())
    FUNDER, AGENT, RELAYER, MERCHANT = (Account.from_key(_k[r]["key"]) for r in ("funder", "agent", "relayer", "merchant"))
else:
    FUNDER, AGENT, RELAYER, MERCHANT = (Account.create() for _ in range(4))
for a in (FUNDER, AGENT, RELAYER, MERCHANT):
    W3.eth.send_transaction({"from": DEPLOYER, "to": a.address, "value": 10**18})

r = q.send(W3, W3.eth.contract(abi=ART["MockERC20"]["abi"], bytecode=ART["MockERC20"]["bin"]).constructor(), DEPLOYER)
TOKEN = W3.eth.contract(address=r.contractAddress, abi=ART["MockERC20"]["abi"])
r = q.send(
    W3,
    W3.eth.contract(abi=ART["MandatePay"]["abi"], bytecode=ART["MandatePay"]["bin"]).constructor(TOKEN.address),
    DEPLOYER,
)
MANDATE = W3.eth.contract(address=r.contractAddress, abi=ART["MandatePay"]["abi"])
DEPLOY_BLOCK = r.blockNumber

q.send(W3, TOKEN.functions.mint(FUNDER.address, 100 * ONE), DEPLOYER)
q.send(W3, TOKEN.functions.approve(MANDATE.address, 5 * ONE), FUNDER.key.hex())
now = int(W3.eth.get_block("latest")["timestamp"])
q.send(
    W3,
    MANDATE.functions.setPolicy(
        AGENT.address, (3 * ONE, 5 * ONE, 5 * ONE, int(2.5 * ONE), now + 30 * 86400, True)
    ),
    FUNDER.key.hex(),
)
q.send(W3, MANDATE.functions.setMerchant(AGENT.address, MERCHANT.address, True), FUNDER.key.hex())
q.send(W3, TOKEN.functions.approve(MANDATE.address, 10 * ONE), MERCHANT.key.hex())

CHAIN = W3.eth.chain_id
cfg = {
    "chainId": CHAIN,
    "rpc": "http://127.0.0.1:8546/rpc",
    "explorer": "http://127.0.0.1:8546/explorer",
    "tusd8": TOKEN.address,
    "mandate": MANDATE.address,
    "deployBlock": DEPLOY_BLOCK,
    "roles": {k: v.address for k, v in
              dict(funder=FUNDER, agent=AGENT, relayer=RELAYER, merchant=MERCHANT).items()},
    "demoKeys": {k: v.key.hex() for k, v in
                 dict(funder=FUNDER, agent=AGENT, relayer=RELAYER, merchant=MERCHANT).items()},
    "policy": {"perTxCap": "3.00", "dailyCap": "5.00", "totalCap": "5.00",
               "autoApproveUnder": "2.50", "expiresAt": now + 30 * 86400},
}
(ROOT / "web" / "config.js").write_text(
    "// LOCAL TEST CONFIG (scripts/local_rpc.py) — not the testnet deployment.\n"
    "window.MANDATE_CONFIG = " + json.dumps(cfg, indent=2) + ";\n"
    "window.MANDATE_ABI = " + json.dumps(ART["MandatePay"]["abi"]) + ";\n"
)
(ROOT / "build" / "deployment.json").write_text(json.dumps({
    "chainId": CHAIN, "rpc": "http://127.0.0.1:8546/rpc", "explorer": "http://127.0.0.1:8546/explorer",
    "tusd8": TOKEN.address, "mandate": MANDATE.address, "deployBlock": DEPLOY_BLOCK,
    "createdAt": "local", "roles": cfg["roles"]}, indent=2))
print("local mandate", MANDATE.address, "chain", CHAIN)


@app.post("/rpc")
def rpc():
    payload = request.get_json(force=True)
    if isinstance(payload, list):
        out = [handle(p) for p in payload]
    else:
        out = handle(payload)
    return Response(json.dumps(out, default=_default), mimetype="application/json")


def _hexify(o):
    """JSON-RPC wants quantities and data as hex strings; eth-tester returns Python types."""
    if isinstance(o, bool):
        return o
    if isinstance(o, int):
        return hex(o)
    if isinstance(o, (bytes, bytearray)):
        return "0x" + bytes(o).hex()
    if hasattr(o, "items") and not isinstance(o, (str, bytes, bytearray)):
        return {k: _hexify(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_hexify(v) for v in o]
    if hasattr(o, "hex") and not isinstance(o, str):
        try:
            return o.hex()
        except Exception:  # noqa: BLE001
            return str(o)
    return o


def _default(o):
    if isinstance(o, (bytes, bytearray)):
        return "0x" + bytes(o).hex()
    if hasattr(o, "hex"):
        try:
            return o.hex()
        except Exception:  # noqa: BLE001
            pass
    return str(o)


ZERO32 = "0x" + "00" * 32


def _fix_block(block):
    """eth-tester leaves some fields null; ethers requires real values."""
    if not isinstance(block, dict):
        return block
    for k in ("parentHash", "sha3Uncles", "transactionsRoot", "stateRoot", "receiptsRoot"):
        if block.get(k) in (None, "0x"):
            block[k] = ZERO32
    block.setdefault("logsBloom", "0x" + "00" * 256)
    block.setdefault("miner", "0x" + "00" * 20)
    block.setdefault("difficulty", "0x0")
    block.setdefault("totalDifficulty", "0x0")
    block.setdefault("extraData", "0x")
    block.setdefault("size", "0x0")
    block.setdefault("uncles", [])
    block.setdefault("nonce", "0x0000000000000000")
    return block


def handle(req):
    rid = req.get("id")
    with open("/workspace/work/qday/build/rpc_methods.log", "a") as fh:
        fh.write(req["method"] + "\n")
    try:
        if req["method"] == "eth_getLogs":
            params = dict(req["params"][0])
            if isinstance(params.get("address"), str):
                params["address"] = W3.to_checksum_address(params["address"])
            result = W3.eth.get_logs(params)
        else:
            result = W3.manager.request_blocking(req["method"], req.get("params") or [])
        if req["method"] in ("eth_getBlockByNumber", "eth_getBlockByHash"):
            if isinstance(result, list):
                result = [_fix_block(b) for b in result]
            else:
                result = _fix_block(result)
        return {"jsonrpc": "2.0", "id": rid, "result": _hexify(result)}
    except Exception as e:  # noqa: BLE001
        import traceback
        with open("/workspace/work/qday/build/rpc_errors.log", "a") as fh:
            fh.write(req["method"] + " " + repr(req.get("params"))[:300] + "\n" + traceback.format_exc() + "\n")
        arg = e.args[0] if e.args else None
        data = None
        if isinstance(arg, (bytes, bytearray)):
            data = "0x" + bytes(arg).hex()
        msg = str(e)
        if data is None and "b'" in msg:
            import ast
            frag = msg[msg.index("b'"):]
            try:
                data = "0x" + ast.literal_eval(frag).hex()
            except Exception:  # noqa: BLE001
                pass
        return {"jsonrpc": "2.0", "id": rid,
                "error": {"code": 3, "message": "execution reverted" if data else msg[:300], "data": data}}


@app.get("/")
def index():
    return send_from_directory(ROOT / "web", "index.html")


@app.get("/<path:path>")
def static_files(path):
    return send_from_directory(ROOT / "web", path)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8546, debug=False, threaded=False)
