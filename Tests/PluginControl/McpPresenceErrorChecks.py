"""Reloaded application errors must not terminate the SDK presence task group."""
import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace
import anyio

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Scripts'))
from NodeForgeMcp import ServerRuntime


async def main(out):
    out.mkdir(parents=True,exist_ok=False)
    rows=[]
    # ApplicationLoader creates new module/class identities on an actual reload.
    class ReloadedBridgeError(Exception):
        code='NFMCP_REBIND_REQUIRED'
    class ReloadedTransportError(Exception):
        code='NFEDITOR_SESSION_CLOSED'
    for error in [ReloadedBridgeError,ReloadedTransportError]:
        runtime=object.__new__(ServerRuntime)
        runtime.client_info={'id':'1'*32,'name':'codex-mcp-client','version':'test'}
        runtime.presence_started=True;runtime.presence_error=None
        runtime.application=SimpleNamespace(BridgeError=ReloadedBridgeError,TransportError=ReloadedTransportError)
        def tick(client): raise error()
        runtime.bridge=SimpleNamespace(run_root=out/error.__name__,client_presence_tick=tick)
        failure=None
        try:
            with anyio.move_on_after(0.1): await runtime.presence()
        except Exception as exception:
            failure=type(exception).__name__
        record={'case':error.__name__,'passed':failure is None and runtime.presence_error==error.code,'escapedError':failure}
        rows.append(record)
        (out/'Checks.json').write_text(json.dumps(rows,indent=2)+'\n')
    assert all(r['passed'] for r in rows),rows
    print(json.dumps({'passed':True,'checks':len(rows)}))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True);args=parser.parse_args()
    out=Path(args.out).resolve();assert out.is_relative_to(ROOT/'Reports')
    anyio.run(main,out)
