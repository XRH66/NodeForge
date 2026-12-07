"""Exercise the shared close core with owned filesystem fixtures, never a live lease."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import threading
import uuid

parser = argparse.ArgumentParser()
parser.add_argument('--plugin-directory', required=True)
parser.add_argument('--out', required=True)
args = parser.parse_args()
plugin = Path(args.plugin_directory).resolve()
out = Path(args.out).resolve()
assert out.is_relative_to(Path('X:/NodeForge/Reports/20261016LeaseHandoff'))
out.mkdir(parents=True, exist_ok=False)
sys.path.insert(0, str(plugin / 'Scripts'))
from NodeForgeMcpBridge import Bridge

def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True) + '\n').encode('utf-8')

def fixture(name):
    b = Bridge.__new__(Bridge)
    b.discovery = False
    b.run_root = out / name
    b.run_root.mkdir()
    b.lease_path = b.run_root / 'Bridge.lock'
    b.lease = {'pid': os.getpid(), 'instance': uuid.uuid4().hex}
    b.lease_path.write_bytes(encoded(b.lease))
    b.owns_lease = True
    b.identity = {'fixture': True, 'controlSessionId': '1' * 32}
    b.handle = uuid.uuid4().hex
    b.reports = {}; b.calls = {}; b.pending_cli = []; b.unknown = set()
    b.client_peer = None; b.presence_slot = None; b.cli_active = 0
    b.client_disconnected = False
    b.presence_lock = threading.Lock(); b.connection_lock = threading.Lock(); b.business_lock = threading.Lock()
    return b

checks = []
for name in ('IdleOwner', 'PendingJournal', 'ReviewRequired', 'UnknownCall', 'PendingCli', 'LiveCli',
             'NotOwner', 'NotOwnerPresence', 'ChangedLease', 'ConnectionBusy', 'BusinessBusy'):
    b = fixture(name)
    if name in ('PendingJournal', 'ReviewRequired'):
        p = b.run_root / 'Calls/OriginalCall.json'
        p.parent.mkdir()
        p.write_bytes(encoded({'callId': 'OriginalCall', 'operation': 'rules.query',
                              'state': 'pending' if name == 'PendingJournal' else 'finished', 'requiresReview': True}))
    if name == 'UnknownCall': b.unknown.add('OriginalUnknown')
    if name == 'PendingCli': b.pending_cli.append({'fixture': True})
    if name == 'LiveCli': b.cli_active = 1
    if name == 'NotOwner': b.owns_lease = False
    if name == 'NotOwnerPresence':
        b.owns_lease = False
        b.client_peer = (b.run_root / 'OwnedPresenceResource.txt').open('w', encoding='utf-8')
        presence_resource = b.client_peer
    if name == 'ChangedLease': b.lease_path.write_bytes(encoded({'pid': os.getpid(), 'instance': uuid.uuid4().hex}))
    if name == 'ConnectionBusy': b.connection_lock.acquire()
    if name == 'BusinessBusy': b.business_lock.acquire()
    lease_before = b.lease_path.read_bytes()
    evidence_before = {str(p): p.read_bytes() for p in (b.run_root / 'Calls').glob('*.json')}
    old_handle = b.handle
    try:
        value = b.close()
        assert isinstance(value, dict), 'Normal close must explicitly return its release verdict'
        if name == 'IdleOwner':
            assert value['status'] == 'finished' and value['released'] is True and value['leaseReleased'] is True
            assert value['handleInvalidated'] is True and not b.lease_path.exists()
            assert b.handle is None and b.identity is None and b.client_disconnected
        else:
            assert value['released'] is False and value['leaseReleased'] is False
            assert value['status'] in ('environmentBlocked', 'unknown')
            expected = {'PendingJournal': 'NFMCP_UNRESOLVED_CALL', 'ReviewRequired': 'NFMCP_UNRESOLVED_CALL', 'UnknownCall': 'NFMCP_UNRESOLVED_CALL',
                'PendingCli': 'NFMCP_UNRESOLVED_CALL', 'NotOwner': 'NFMCP_NOT_LEASE_OWNER', 'NotOwnerPresence': 'NFMCP_NOT_LEASE_OWNER',
                'ChangedLease': 'NFMCP_LEASE_CHANGED'}.get(name, 'NFMCP_BUSY')
            assert value['errors'][0]['code'] == expected
            if name in ('PendingJournal','ReviewRequired'): assert value['unresolvedCalls'] == ['OriginalCall']
            if name == 'UnknownCall': assert value['unresolvedCalls'] == ['OriginalUnknown']
            assert b.lease_path.read_bytes() == lease_before and b.handle == old_handle
            if name == 'NotOwnerPresence': assert presence_resource.closed and b.client_peer is None
        assert all(Path(p).read_bytes() == data for p, data in evidence_before.items())
        checks.append({'case': name, 'passed': True, 'result': value, 'originalCallBytesPreserved': True})
    except (AssertionError, KeyError, TypeError, AttributeError) as error:
        checks.append({'case': name, 'passed': False, 'error': str(error), 'type': type(error).__name__})
result = {'status': 'passed' if all(r['passed'] for r in checks) else 'failed', 'checks': checks,
          'coreImplementation': str(plugin / 'Scripts/NodeForgeMcpBridge.py'),
          'liveUeOrLeaseModified': False, 'fixtureScope': str(out)}
(out / 'Summary.json').write_bytes(encoded(result))
print(json.dumps({'status': result['status'], 'checks': len(checks), 'failed': [r['case'] for r in checks if not r['passed']]}))
raise SystemExit(0 if result['status'] == 'passed' else 2)
