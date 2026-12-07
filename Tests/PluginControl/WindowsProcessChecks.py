"""Exercise the real shared discovery/argument parser and fail-closed CLI seam."""
import argparse
from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch


def checks(control):
    records = []
    target = Path('X:/UnrealEngine/Unreal Works/XUEXI/XUEXI.uproject').resolve()
    other = Path('X:/NodeForge/ValidationProject/MaterialRepair1/WTNoRun1/WTNoRun1.uproject').resolve()
    started = time.monotonic()
    items = control.engine_processes()
    assert time.monotonic() - started < 4.5
    assert any(control.process_uses_project(p, target) for p in items), 'Live target must be identified'
    assert not any(control.process_uses_project(p, other) for p in items), 'Other live project is not this project'
    records.append(dict(case='liveSnapshotAndDifferentProject', status='passed', processes=items,
                        diagnostic=control.engine_processes.last_diagnostic))
    for text, path, expected in [
        ('"C:/UE/UnrealEditor.exe" "X:/UnrealEngine/Unreal Works/XUEXI/XUEXI.uproject"', target, True),
        ('"C:/UE/UnrealEditor.exe" -project="X:/UnrealEngine/Unreal Works/XUEXI/XUEXI.uproject"', target, True),
        ('"C:/UE/UnrealEditor.exe" "x:/UNREALENGINE/Unreal Works/XUEXI/./XUEXI.uproject"', target, True),
        ('"C:/UE/UnrealEditor.exe" "X:/Other/XUEXI/XUEXI.uproject"', target, False),
        ('"C:/UE/UnrealEditor.exe" "X:/Other/XUEXI/XUEXI.uproject" -log="X:/UnrealEngine/Unreal Works/XUEXI/XUEXI.uproject.log"', target, False),
        ('"C:/UE/UnrealEditor.exe" "X:/Other/XUEXI/XUEXI.uproject" -log="X:/UnrealEngine/Unreal Works/XUEXI/XUEXI.uproject"', target, False),
        ('"C:/UE/UnrealEditor.exe" -ExecCmds="py X:/UnrealEngine/Unreal Works/XUEXI/XUEXI.uproject"', target, False),
        ('"C:/UE/UnrealEditor.exe" -project "X:/UnrealEngine/Unreal Works/XUEXI/XUEXI.uproject"', target, True),
    ]:
        assert control.process_uses_project(dict(CommandLine=text), path) is expected
        records.append(dict(case='exactWindowsArguments', commandLine=text, expected=expected, status='passed'))
    for text in ['', '"C:/UE/UnrealEditor.exe" relative.uproject',
                 '"C:/UE/UnrealEditor.exe" "X:/One/A.uproject" -project="X:/Two/B.uproject"']:
        try:
            control.process_uses_project(dict(CommandLine=text), target)
        except control.ControlError as error:
            assert error.code == 'NFCLI_PROCESS_QUERY'
            records.append(dict(case='incompleteOrAmbiguousIdentity', commandLine=text, status='passed', error=str(error)))
        else:
            raise AssertionError('Ambiguous identity accepted')
    for result in [subprocess.CompletedProcess([], 3, json.dumps(dict(status='failed', error=dict(stage='commandLine', reason='WinError 5', pid=123))), ''),
                   subprocess.CompletedProcess([], 0, '{"status":"succeeded","processes":[{"ProcessId":123}]}', ''),
                   subprocess.CompletedProcess([], 0, 'not json', '')]:
        with patch.object(control.subprocess, 'run', return_value=result):
            try:
                control.engine_processes()
            except control.ControlError as error:
                assert error.code == 'NFCLI_PROCESS_QUERY'
                records.append(dict(case='workerFailureNeverIdle', status='passed', error=str(error)))
            else:
                raise AssertionError('Failed query accepted as idle')
    with patch.object(control.subprocess, 'run', side_effect=subprocess.TimeoutExpired('readOnlyWorker', 4)):
        try:
            control.engine_processes()
        except control.ControlError as error:
            assert error.code == 'NFCLI_PROCESS_QUERY'
            records.append(dict(case='boundedWorkerTimeout', status='passed', error=str(error)))
        else:
            raise AssertionError('Timeout accepted as idle')
    return records


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--scripts', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    sys.path.insert(0, args.scripts)
    import NodeForgeControl
    result = dict(status='passed', checks=checks(NodeForgeControl))
    Path(args.output).write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(status='passed', checks=len(result['checks']))))
