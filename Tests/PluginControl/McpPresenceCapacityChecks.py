"""Regression for idle MCP presence starving the real CLI connection pool.

Uses the production Bridge methods and real Windows slot ownership. The bounded
pipe peer and CLI process are simulated; actual UE acceptance is recorded apart.
"""
import argparse
import ctypes
import json
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Scripts'))
import NodeForgeMcpBridge as module
from NodeForgeMcpBridge import Bridge, encoded
from NodeForgeEditorTransport import TransportError


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    out = Path(args.out).resolve()
    assert out.is_relative_to(ROOT / 'Reports') and not out.exists()
    out.mkdir(parents=True)
    pool, rows = [], []
    client = {'id': '1' * 32, 'name': 'codex-mcp-client', 'version': 'test'}

    class Peer:
        def __init__(self, *args):
            if len(pool) == 4:
                raise TransportError('NFEDITOR_CONNECT_DEADLINE', 5)
            pool.append(self)
            self.deadline = 0
        def request(self, *args):
            return {'result': {'state': 'idle'}}
        def close(self):
            if self in pool:
                pool.remove(self)

    def context(index):
        bridge = object.__new__(Bridge)
        bridge.discovery = False
        bridge.handle = str(index)
        bridge.identity = {'sessionFile': 'NotReadBySimulatedPeer', 'limits': {'connections': 4}}
        bridge.project = ROOT / 'ValidationProject/Stability1/NFCStable1/NFCStable1.uproject'
        bridge.stage = ROOT / 'Plugins/NodeForge'
        bridge.report_root = out / 'Session'
        bridge.report_root.mkdir(exist_ok=True)
        bridge.run_root = bridge.report_root / 'Bridge'
        bridge.run_root.mkdir(exist_ok=True)
        bridge.client_peer = None
        bridge.client_disconnected = False
        bridge.presence_slot = None
        bridge.presence_lock = threading.Lock()
        bridge.cli_active = 0
        bridge.pending_cli = []
        bridge.unknown = set()
        bridge.connections = threading.BoundedSemaphore(2)
        bridge.manifest = {'cliFiles': {}}
        bridge._public = lambda: {'sessionFile': 'NotReadBySimulatedCli', 'controlSessionId': 'a' * 32}
        return bridge

    def check(name, ok):
        rows.append({'case': name, 'passed': bool(ok)})
        (out / 'Checks.json').write_text(json.dumps(rows, indent=2) + '\n')
        assert ok, name

    contexts = [context(i) for i in range(8)]
    try:
        with patch.object(module, 'Session', Peer):
            for bridge in contexts:
                bridge.client_presence_tick(client)
            check('EightIdleClientsReserveTwoNativeConnectionsForBusiness',
                  len(pool) == 2 and not any(b.client_disconnected for b in contexts))
            owner = next(b for b in contexts if b.client_peer is not None)
            class Process:
                returncode = 0
                def __init__(self, *args, **kwargs):
                    # A real business call must not compete with its own peer.
                    check('CliYieldsOwnPresenceBeforeOpeningPipe', owner.client_peer is None)
                    owner.client_presence_tick(client)
                    check('BackgroundTickCannotReclaimWhileCliIsActive', owner.client_peer is None)
                def communicate(self, timeout):
                    return encoded({'cliExitCode': 0, 'executionState': 'finished'}), b''
            with patch.object(module.subprocess, 'Popen', Process):
                result = owner._cli('editor-describe')
            check('OriginalCliResultIsPreserved', result['cliExitCode'] == 0 and owner.cli_active == 0)
            contexts[-1].client_presence_tick(client)
            check('ReleasedSlotCanBeUsedByAnotherClient', len(pool) == 2 and contexts[-1].client_peer is not None)
            with patch.object(module.subprocess, 'Popen', side_effect=OSError('expected process refusal')):
                refused = contexts[-1]._cli('editor-describe')
            check('CliFailureReleasesCapacityWithoutClaimingSuccess',
                  refused['executionState'] == 'unknown' and contexts[-1].cli_active == 0)
            contexts[-1].client_presence_tick(client)
            check('PresenceRecoversAfterDefiniteCliProcessFailure', len(pool) == 2)
    finally:
        for bridge in contexts:
            if hasattr(bridge, '_close_presence'):
                with bridge.presence_lock:
                    bridge._close_presence()
            elif bridge.client_peer is not None:
                bridge.client_peer.close()
        check('AllOwnedPeersAndSlotHandlesReleased', not pool)
    print(json.dumps({'passed': all(r['passed'] for r in rows), 'checks': len(rows)}))


if __name__ == '__main__':
    main()
