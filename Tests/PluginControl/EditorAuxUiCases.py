"""Fixed S4 auxiliary GUI checks; no arbitrary window or business operations."""
from __future__ import annotations
import ctypes
from ctypes import wintypes
import hashlib
import json
import time
from pathlib import Path
from InstalledCaseSupport import (
    classify_panel_target_path,
    REQUIRED_IMPORT_CHECKS,
    make_ref,
    normalization_summary,
    readback_errors,
    sha,
    text_sha256,
    with_asset_path,
    write_new,
)
from RunProcessGuard import process_identity, observed_module
from EditorClipboardMemory import ClipboardMemory


def read_exact_text(path):
    # Match FFileHelper text exactly; read_text silently rewrites CRLF to LF.
    return Path(path).read_bytes().decode('utf-8-sig')


def run_cases(root, out, folder, identity, process, client, guard, asset_snapshot,
              allow_asset, freeze_asset, *, native_root=None, fixture_root=None,
              path_root=None):
    clipboard = ClipboardMemory(out, identity)
    try:
        return run_owned_cases(root, out, folder, identity, process, client, guard,
            asset_snapshot, allow_asset, freeze_asset, clipboard, native_root,
            fixture_root, path_root)
    finally:
        clipboard.finish()


def run_owned_cases(root, out, folder, identity, process, client, guard, asset_snapshot,
                    allow_asset, freeze_asset, clipboard, native_root=None,
                    fixture_root=None, path_root=None):
    rows, results = [], []
    revision = '0'
    reports_root = Path(native_root).resolve() if native_root else (Path(root)/'Reports').resolve()
    fixture_root = Path(fixture_root).resolve() if fixture_root else Path(root).resolve()
    ref = make_ref(path_root or root)
    read = lambda path: json.loads(Path(path).read_text('utf-8-sig'))
    text_digest = lambda text: hashlib.sha256(text.encode('utf-8')).hexdigest()

    def require(case, condition, evidence=None):
        row = {'case': case, 'passed': bool(condition), 'evidence': evidence or {}}
        rows.append(row)
        write_new(out / (case + 'AuxCheck.json'), row)
        if not condition:
            raise RuntimeError('Aux UI gate failed; preserve original evidence and stop writes: ' + case)

    def call(case, method, arguments=None, timeout=30):
        extra = ['--operation', method, '--call-id', case]
        if method != 'draft.get':
            extra += ['--expected-revision', revision]
        if arguments is not None:
            path = out / (case + 'Arguments.json')
            write_new(path, arguments)
            extra += ['--arguments-file', str(path)]
        return client(case, 'editor-call', extra, call_timeout=timeout)['response']['result']

    def draft(case):
        return call(case, 'draft.get')

    def wait_json(path, seconds, observe=None):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if (out / 'AuxUiFailure.json').is_file():
                raise RuntimeError('Native auxiliary failure observed; restore clipboard and do not repeat action')
            if observe:
                observe()
            try:
                return read(path)
            except (OSError, json.JSONDecodeError):
                if process.poll() is not None:
                    raise RuntimeError('Owned editor actually exited; preserve native failure, do not repeat action')
                time.sleep(.1)
        raise RuntimeError('Aux marker missing at bounded deadline; do not replay UI action')

    def dialog_cancel_observer():
        """One WM_CLOSE only on this PID's exact, owned, observed file dialog."""
        user = ctypes.WinDLL('user32', use_last_error=True)
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        user.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
        user.EnumWindows.restype = wintypes.BOOL
        user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user.GetWindowThreadProcessId.restype = wintypes.DWORD
        user.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
        user.GetWindow.restype = wintypes.HWND
        for name in ('GetClassNameW', 'GetWindowTextW'):
            fn = getattr(user, name)
            fn.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
            fn.restype = ctypes.c_int
        user.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user.PostMessageW.restype = wintypes.BOOL
        started, posted = time.monotonic(), False
        poll_log = out / 'FileCancelDialogPolls.jsonl'
        poll_summary = out / 'FileCancelDialogPollSummary.json'
        polls = 0
        saw_any_dialog = False
        max_dialog_windows = 0
        max_owned_matches = 0
        last_windows = []
        summary_written = False

        def finish_summary(status, reason):
            nonlocal summary_written
            if summary_written:
                return
            write_new(poll_summary, {
                'format': 'NodeForgeFileCancelDialogPollSummary1',
                'status': status,
                'reason': reason,
                'pid': process.pid,
                'polls': polls,
                'sawAnySamePidDialogClassWindow': saw_any_dialog,
                'maxDialogClassWindows': max_dialog_windows,
                'maxOwnedMatches': max_owned_matches,
                'lastWindows': last_windows,
                'singleCloseMessagePosted': posted,
            })
            summary_written = True

        def observe():
            nonlocal posted, polls, saw_any_dialog, max_dialog_windows
            nonlocal max_owned_matches, last_windows
            if posted:
                return
            polls += 1
            if time.monotonic() - started > 15:
                finish_summary('deadline', 'exact native dialog not observed')
                raise RuntimeError('Exact owned file dialog not observed before deadline; no window message sent')
            ready_path = out / 'FileCancelDialogReady.json'
            ready = None
            if ready_path.is_file():
                try:
                    ready = read(ready_path)
                except (OSError, json.JSONDecodeError):
                    ready = None
            expected_title = '载入 NodeForge JSON（不会生成资产）'
            parent = 0
            ready_valid = False
            if ready is not None:
                ready_valid = (
                    ready.get('pid') == process.pid
                    and ready.get('controlSessionId') == identity['controlSessionId']
                    and ready.get('title') == expected_title
                    and str(ready.get('parentHwnd', '')).isdigit()
                )
                if ready_valid:
                    parent = int(ready['parentHwnd'])
            windows = []

            @callback_type
            def enum(window, unused):
                pid = wintypes.DWORD()
                if not user.GetWindowThreadProcessId(window, ctypes.byref(pid)) or pid.value != process.pid:
                    return True  # No other process's title/class is read or retained.
                cls, title = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(256)
                user.GetClassNameW(window, cls, len(cls))
                if cls.value != '#32770':
                    return True
                owner = user.GetWindow(window, 4)
                user.GetWindowTextW(window, title, len(title))
                windows.append({
                    'hwnd': str(int(window.value if hasattr(window, 'value') else window)),
                    'ownerHwnd': str(int(owner)) if owner else '0',
                    'title': title.value,
                })
                return True

            if not user.EnumWindows(enum, 0):
                last_windows = windows
                finish_summary('enumerationFailed', 'EnumWindows returned false')
                raise RuntimeError('Owned dialog enumeration failed; no action')
            last_windows = windows
            saw_any_dialog = saw_any_dialog or bool(windows)
            max_dialog_windows = max(max_dialog_windows, len(windows))
            matches = [
                int(item['hwnd'])
                for item in windows
                if parent and item['ownerHwnd'] == str(parent) and item['title'] == expected_title
            ]
            max_owned_matches = max(max_owned_matches, len(matches))
            entry = {
                'poll': polls,
                'elapsedSeconds': time.monotonic() - started,
                'readyMarkerPresent': ready is not None,
                'readyMarkerValid': ready_valid,
                'samePidDialogClassCount': len(windows),
                'ownedMatchCount': len(matches),
                'windows': windows,
            }
            with poll_log.open('a', encoding='utf-8', newline='\n') as stream:
                stream.write(json.dumps(entry, ensure_ascii=False, allow_nan=False) + '\n')
                stream.flush()
            if ready is None:
                return
            if not ready_valid:
                finish_summary('markerMismatch', 'native ownership marker mismatch')
                raise RuntimeError('Native dialog ownership marker mismatch; no action')
            if not parent:
                finish_summary('missingOwner', 'nonzero exact owner HWND required')
                raise RuntimeError('Nonzero exact owner HWND required')
            if not matches:
                return
            if len(matches) != 1:
                finish_summary('multipleMatches', 'unique exact owned dialog required')
                raise RuntimeError('Unique exact owned dialog required; no action')
            guard()
            actual = process_identity(process.pid)
            module = observed_module(process.pid, 'UnrealEditor-NodeForgeEditor.dll')
            window, owner_pid, window_pid = matches[0], wintypes.DWORD(), wintypes.DWORD()
            owner_tid = user.GetWindowThreadProcessId(parent, ctypes.byref(owner_pid))
            window_tid = user.GetWindowThreadProcessId(window, ctypes.byref(window_pid))
            if (actual.get('state') != 'running' or actual.get('createdTicks') != identity['processStart']
                    or module is None or module.resolve() != Path(identity['module']).resolve()
                    or sha(module) != identity['binarySha256'] or not owner_tid or not window_tid
                    or owner_pid.value != process.pid or window_pid.value != process.pid
                    or user.GetWindow(window, 4) != parent):
                finish_summary('identityChanged', 'live pid/start/module/owner changed')
                raise RuntimeError('Live PID/start/module/owner changed; no action')
            posted = bool(user.PostMessageW(window, 0x0010, 0, 0))
            write_new(out / 'OwnedDialogCancellation.json', {'pid': process.pid,
                'processStart': identity['processStart'], 'moduleSha256': identity['binarySha256'],
                'dialogHwnd': str(window), 'parentHwnd': str(parent), 'class': '#32770',
                'title': expected_title, 'singleCloseMessagePosted': posted,
                'cancellationNotYetProven': True})
            finish_summary('posted' if posted else 'postFailed', 'single WM_CLOSE request')
            if not posted:
                raise RuntimeError('Owned WM_CLOSE posting failed; no second attempt')
        return observe

    def gui(case):
        nonlocal revision
        guard()
        before_assets = asset_snapshot()
        current = draft(case + 'BeforeDraft')
        revision = current['draftRevision']
        known_clipboard = None
        if case == 'PasteValid':
            known_clipboard = read_exact_text(fixture_root/'Examples/GraphV2Samples/BlueprintConcat.json')
        elif case == 'PasteReject':
            known_clipboard = ''
        elif case in ('CopyReadOnly', 'CopyReport'):
            known_clipboard = read_exact_text(read(out/'RulesMaterialUiDone.json')['after']['nativeReport'])
        sequence = clipboard.before_write(known_clipboard) if known_clipboard is not None else None
        write_new(out / (case + 'UiReady.json'), {'controlSessionId': identity['controlSessionId'],
            'draftRevision': revision, 'inputDigest': current['digest'], 'clipboardSequence': sequence})
        observer = dialog_cancel_observer() if case == 'FileCancel' else None
        proof = wait_json(out / (case + 'UiDone.json'), 30, observer)
        before, after = proof['before'], proof['after']
        observed_only = case in ('BusyButtons', 'StaleAssets')
        require(case + 'ActualProductionProof', proof['operationStatus'] == 'passed'
            and proof['source'] == 'actualGui' and proof['actualVisibleProductionTab']
            and proof['actualDriverClickCompleted'] == (not observed_only)
            and proof['actionKind'] == ('observeDisabled' if observed_only else 'actualDriverClick')
            and proof['pid'] == process.pid and proof['controlSessionId'] == identity['controlSessionId']
            and before['draftRevision'] == revision and before['inputText'] == current['text']
            and before['inputDigest'] == current['digest'] and Path(proof['screenshot']).stat().st_size > 0)
        actual = draft(case + 'AfterDraft')
        require(case + 'FormalDraftEqualsActualUi', actual['text'] == after['inputText']
            and actual['draftRevision'] == after['draftRevision'] and actual['digest'] == after['inputDigest'])
        revision = actual['draftRevision']
        if known_clipboard is not None:
            clipboard.after_write(known_clipboard)
        require(case + 'NoAssetMutation', asset_snapshot() == before_assets)
        guard()
        return proof

    def preserved(case, proof, except_fields=('resultNotice',)):
        require(case + 'OriginalStatePreserved', {k:v for k,v in proof['before'].items() if k not in except_fields}
            == {k:v for k,v in proof['after'].items() if k not in except_fields})

    def ack(case, proof):
        path = proof['after']['nativeReport']
        value = {'operationStatus': 'passed', 'controlSessionId': identity['controlSessionId'],
            'nativeReportSha256': sha(Path(path)) if path else ''}
        write_new(out / (case + 'UiChecked.json'), value)
        require(case + 'NativeAckBeforeNextMutation', wait_json(out / (case + 'UiCheckedAccepted.json'), 10) == value)

    initial = call('InitialControlledDraft', 'draft.replace', {'text': '{"auxDraft":true}'})
    revision = initial['result']['draft']['draftRevision']
    source = fixture_root / 'Examples/GraphV2Samples/BlueprintConcat.json'
    fixture = read(source)
    paste_asset_path = classify_panel_target_path(fixture['assetPath'], fixture['assetType'])
    expected_paste = with_asset_path(fixture, paste_asset_path)
    expected_paste_notice = normalization_summary(['assetPath (' + paste_asset_path + ')'])
    proof = gui('PasteValid')
    require('PasteExactControlledFileAndOneRevision', json.loads(proof['after']['inputText']) == expected_paste
        and proof['after']['resultText'] == ''
        and proof['after']['resultNotice'] == expected_paste_notice
        and proof['after']['inputDigest'] == text_sha256(proof['after']['inputText'])
        and int(proof['after']['draftRevision']) == int(proof['before']['draftRevision']) + 1)
    ack('PasteValid', proof)
    for case in ('PasteReject', 'FileCancel'):
        proof = gui(case)
        preserved(case, proof)
        require(case + 'ExplicitNotice', bool(proof['after']['resultNotice']))
        if case == 'FileCancel':
            observed = read(out / 'OwnedDialogCancellation.json')
            require('FileDialogActuallyCancelled', observed['singleCloseMessagePosted']
                and observed['pid'] == process.pid and observed['moduleSha256'] == identity['binarySha256']
                and proof['after']['resultNotice'] == '已取消载入；原输入、检查和结果保留。')
        ack(case, proof)
    proof = gui('RulesMaterial')
    native_path = Path(proof['after']['nativeReport'])
    require('RulesActualNativeReadonly', native_path.resolve().is_relative_to(reports_root)
        and read(native_path)['mode'] == 'GraphRules' and read(native_path)['operationStatus'] == 'passed'
        and read(native_path)['pid'] == process.pid and proof['after']['readOnlyLength'] > 0
        and proof['before']['inputText'] == proof['after']['inputText'])
    ack('RulesMaterial', proof)
    for case in ('CopyReadOnly', 'CopyReport'):
        proof = gui(case)
        expected = proof['before']['readOnlyDigest'] if case == 'CopyReadOnly' else text_digest(read_exact_text(proof['before']['nativeReport']))
        require(case + 'ActualClipboardExactControlledData', proof['observations']['clipboardMatchesExpected']
            and proof['observations']['controlledClipboardDigest'] == expected)
        preserved(case, proof, ('resultNotice', 'resultText') if case == 'CopyReport' else ('resultNotice',))
        ack(case, proof)
    proof = gui('BusyButtons')
    require('BusyActualButtonsDisabled', proof['observations'] and all(value is False for value in proof['observations'].values()))
    preserved('BusyButtons', proof)
    ack('BusyButtons', proof)

    before_assets = asset_snapshot()
    pref = call('AuxBaselinePreflight', 'graphs.preflight')['result']
    require('AuxBaselinePreflightNoSave', read(pref['nativeReport']['path'])['mode'] == 'GraphPreflight'
        and asset_snapshot() == before_assets)
    request = expected_paste
    target = folder/'Content'/(request['assetPath'].removeprefix('/Game/')+'.uasset')
    allow_asset(target)
    generated = call('AuxBaselineGenerate', 'graphs.generate', timeout=180)['result']
    native_path, snapshot = Path(generated['nativeReport']['path']), Path(generated['inputSnapshot'])
    native = read(native_path)
    # Freeze confirmed save before checking structure or permitting another step.
    require('AuxBaselineActualSaveBytes', target.is_file() and native['checks']['save']['status'] == 'passed'
        and sha(target) == native['fileSha256'])
    freeze_asset(target, 'AuxBaseline')
    write_new(out/'SavedAssetProtection.json', {ref(target): sha(target)})
    errors = [key for key in REQUIRED_IMPORT_CHECKS if native['checks'][key]['status'] != 'passed']
    for key in ('initialReadback', 'finalReadback', 'publishedReadback'):
        errors += [key + ': ' + error for error in readback_errors(request, native.get(key))]
    require('AuxBaselineOriginalProgramSourceAndFixedReadbacks', not errors and native['mode'] == 'Import'
        and native['inputMethod'] == 'editorProgram' and 'uiInput' not in native
        and native['overallStatus'] == 'waitingPersistence' and native['pid'] == process.pid
        and read(snapshot) == request and native['assetPath'] == request['assetPath']
        and native['requestId'] == request['requestId']
        and sha(snapshot) == native['inputDigest']
        and generated['nativeReport']['sha256'] == sha(native_path)
        and native['executionFingerprint']['binarySha256'] == identity['binarySha256'], {'errors': errors})
    results.append({'case': 'AuxBaseline', 'status': 'passed', 'input': ref(snapshot),
        'inputDigest': sha(snapshot), 'pid': process.pid, 'asset': ref(target), 'assetSha256': sha(target),
        'nativeReport': ref(native_path), 'nativeSha256': sha(native_path), 'source': 'editorProgram'})
    for case, field in [('Locate', 'actualSelectedAssetMatchesCurrentResult'), ('OpenAsset', 'actualAssetEditorOpenWithoutDirtyPackage')]:
        proof = gui(case)
        require(case + 'ActualAssetAction', proof['observations'][field] is True
            and proof['after']['assetPath'] == request['assetPath'] and not proof['after']['resultStale'])
        preserved(case, proof)
        ack(case, proof)
    replaced = call('StaleResultControlledDraft', 'draft.replace', {'text': '{'})
    revision = replaced['result']['draft']['draftRevision']
    proof = gui('StaleAssets')
    require('StaleActualAssetButtonsDisabled', proof['after']['resultStale']
        and all(value is False for value in proof['observations'].values()))
    preserved('StaleAssets', proof)
    ack('StaleAssets', proof)
    guard()
    disabled = client('AuxDisable', 'editor-call', ['--operation', 'control.disable', '--call-id', 'AuxDisable'])
    require('FormalDisableBeforeNormalOwnedExit', disabled['executionState'] == 'stopped'
        and not Path(identity['sessionFile']).exists())
    write_new(out/'AuxChecks.json', {'operationStatus': 'passed', 'checks': rows, 'graphs': results,
        'source': 'actualGui; disabled observations separate from clicks; formal CLI only seeds owned asset',
        'clipboardBackup': 'helper memory only; original opaque formats verified in ClipboardMemoryRestore.json'})
    return results
