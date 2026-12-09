#!/usr/bin/env python3
"""One-case, one-owned-UE runner for InstalledOnly Batch 5."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path


CASES = (
    "AssetReadNative",
    "AssetReadUi",
    "EditorControlIdentity",
    "InstallationFirstUse",
    "InstallationReopen",
    "UiIntegrationPresentation",
)
CASES_SET = set(CASES)
EXPECTED_PROJECT_SHA256 = (
    "6b93ea8dd3038892422613834b08a084a68d6546a5bdc7e396df0a996082c5bb"
)
EXPECTED_READ_ROOTS = (
    "/Game/NodeForgeTests",
    "/Engine/EngineResources",
    "/Engine/Functions/Engine_MaterialFunctions02",
    "/Engine/Functions/Engine_MaterialFunctions03",
)
FIRST_USE_READ_ROOTS = (
    "/Game/NodeForge",
    "/Engine/EngineResources",
    "/Engine/Functions/Engine_MaterialFunctions02",
)
EXPECTED_ASSET_FIXTURE_SHA256 = (
    "16791bf435b7898dbe05b6cf4ef09d28f54fdb32c9926637bbe8e6781a8caf04"
)
EXPECTED_ASSET_FIXTURE_BYTES = 10367
EXPECTED_ICON_SHA256 = (
    "17890f8028c65bcf2ca02119941e4d92417d059733a0972ae19dbb725c84ad9f"
)
EXPECTED_ICON_BYTES = 121
PANEL_TEMP_SOURCE = "Reports/20261130InstalledOnly/D2/PanelBefore/PanelPreparedState.json"
PANEL_TEMP_SHA256 = (
    "8745b619c2df341bdcb321f5e9bad981ea9a827540cdac30ea13792ce1f4ce6f"
)
PANEL_TEMP_TEXT = """{
  "format": "NodeForgePanelPreferences1",
  "directory": "/Game/NodeForgeTests/UiSettings",
  "client": "codex",
  "clients": []
}"""
GLOBAL_LAYOUT_RESTORE_SUFFIX = ".batch5-restore"
GLOBAL_LAYOUT_RESTORE_ATTEMPTS = 40
GLOBAL_LAYOUT_RESTORE_DELAY_SECONDS = 0.25
GLOBAL_LAYOUT_PROCESS_EXIT_ATTEMPTS = 40
OWNED_EDITOR_CLOSE_EXIT_ATTEMPTS = 240
WINDOWS_FILE_ATTRIBUTE_REPARSE_POINT = 0x400
UI_MODES = {
    "Default": {
        "project": "NFCUiPreview",
        "flags": (),
        "rows": 262,
        "settings": False,
        "clipboard": False,
        "client": False,
    },
    "InputInteraction": {
        "project": "NFCUiPreview",
        "flags": ("-NFUiInputInteractionChecks",),
        "rows": 77,
        "settings": False,
        "clipboard": True,
        "client": False,
    },
    "Settings": {
        "project": "NFCUiPreview",
        "flags": ("-NFUiSettingsChecks",),
        "rows": 118,
        "settings": True,
        "clipboard": False,
        "client": False,
    },
    "Framework": {
        "project": "NFCUiPreview",
        "flags": ("-NFUiFrameworkChecks",),
        "rows": 91,
        "settings": True,
        "clipboard": True,
        "client": False,
    },
    "ReadError": {
        "project": "NFCUiPreview",
        "flags": ("-NFUiReadErrorChecks",),
        "rows": 232,
        "settings": False,
        "clipboard": False,
        "client": False,
    },
    "Client": {
        "project": "NFCUiPreview",
        "flags": ("-NFUiClientChecks",),
        "rows": 68,
        "settings": True,
        "clipboard": False,
        "client": True,
    },
    "Settings+Example": {
        "project": "NFCUiPreview",
        "flags": ("-NFUiSettingsChecks", "-NFUiExampleChecks"),
        "rows": 69,
        "settings": True,
        "clipboard": False,
        "client": False,
    },
    "Peer Settings": {
        "project": "NFCUiPeer",
        "flags": ("-NFUiSettingsChecks", "-NFUiProjectIsolationChecks"),
        "rows": 118,
        "settings": True,
        "clipboard": False,
        "client": False,
    },
}
CONTROL_UI_MODES = {
    "QueryUi": {
        "flag": "-NFEditorControlQueryUiChecks",
        "client": "control-query-ui",
        "nativeChecks": 77,
        "boundaryChecks": 55,
        "moduleChecks": None,
        "handshakes": 12,
        "completion": "BothQueryUiProofsAndBoundariesCompleted",
    },
    "AuxUi": {
        "flag": "-NFEditorControlAuxUiChecks",
        "client": "control-aux-ui",
        "nativeChecks": 112,
        "boundaryChecks": None,
        "moduleChecks": 63,
        "handshakes": 42,
        "completion": "AllFixedAuxUiProofsCompleted",
    },
    "BusinessUi": {
        "flag": "-NFEditorControlBusinessUiChecks",
        "client": "control-business-ui",
        "nativeChecks": 108,
        "boundaryChecks": None,
        "moduleChecks": 79,
        "handshakes": 42,
        "completion": "AllFixedBusinessUiProofsCompleted",
    },
}
EDITOR_CONTROL_FIXTURE_ROOT = (
    "Reports/InstalledOnly/EditorControlIdentity/Fixtures"
)
CONTROL_UI_FIXTURES = {
    "QueryUi": (
        (
            "Examples/GraphV2Samples/StaticColor.json",
            "b2ad54115ccba1f53a50c34034eb4add504d78a06c6f22b7873eae234507883a",
            1097,
        ),
        (
            "Examples/GraphV2Samples/BlueprintConcat.json",
            "2c14c2820ce59a5c7df8ec67bfac4743974865861f2e6f693f900d621db655cf",
            1402,
        ),
        (
            "Docs/PluginControl/ThirdStagePlan.md",
            "7efbc10ef1401125f4764befa5fa8dc0fe9190208d9ed33998720c37573f2532",
            22853,
        ),
    ),
    "AuxUi": (
        (
            "Examples/GraphV2Samples/BlueprintConcat.json",
            "2c14c2820ce59a5c7df8ec67bfac4743974865861f2e6f693f900d621db655cf",
            1402,
        ),
    ),
    "BusinessUi": (
        (
            "Examples/GraphV2Samples/BlueprintConcat.json",
            "2c14c2820ce59a5c7df8ec67bfac4743974865861f2e6f693f900d621db655cf",
            1402,
        ),
    ),
}
TIMEOUTS = {
    "AssetReadNative": 900.0,
    "AssetReadUi": 360.0,
    "EditorControlIdentity": 300.0,
    "InstallationFirstUse": 180.0,
    "InstallationReopen": 180.0,
    "UiIntegrationPresentation": 360.0,
}
IDENTITY_REPORT_LABELS = (
    "ExplicitProductChannelStarted",
    "ActualRestrictedTokenConnectDeniedAndReverted",
    "NativeIdentityMatchesCurrentPidAndModule",
    "FreshPublicReadyWritten",
    "ExternalClientBatchFinishedForThisSession",
    "BoundedChannelStopBeforeOwnedEditorExit",
)
IDENTITY_CLIENT_LABELS = (
    "Describe",
    "OnlyImplementedMethodsAdvertised",
    "State",
    "Draft",
    "FormalClientSameNativePidAndState",
    "ArbitraryOperation",
    "WrongStage",
    "WrongHelloeditorApiVersion",
    "WrongHelloprofile",
    "WrongHellocontrolSessionId",
    "WrongHelloexpectedProject",
    "WrongHelloexpectedPid",
    "WrongHelloexpectedProcessStart",
    "WrongHelloexpectedBinarySha256",
    "WrongHellocredential",
    "UnauthenticatedStateNotDisclosed",
    "CredentialAbsentFromEvidenceAndLogs",
)
ASSET_NATIVE_REQUIRED_LABELS = (
    "ReportLimitOneMiBAndOriginalFrameLimitPreserved",
    "FourPositiveReadsPreparedSourcesBeforeNativeCheck",
    "IndependentNativeParameterCounts",
    "IndependentNativeParameterDefaults",
    "IndependentNativeFunctionSignature",
    "WrongExplicitClassRejected",
    "OutsideAllowedRootRejectedBeforeLoad",
    "PreloadedSavedSourceWithoutControlledOriginRejected",
    "MaterialActualUnsupportedExpressionGuard",
    "BlueprintActualUnsupportedShapeGuard",
    "resources.inspectStaleRevisionDoesNotDispatch",
    "resources.inspectBusyDoesNotDispatch",
    "graphs.exportStaleRevisionDoesNotDispatch",
    "graphs.exportBusyDoesNotDispatch",
    "MissingExportPayloadHashRemainsUnknown",
    "MissingConfigurationIdentityRemainsUnknown",
    "MissingFunctionTemplateRemainsUnknown",
    "SameRevisionUiExportCommitsVerifiedOrigin",
    "LateUiExportDoesNotReplaceNewDraft",
    "SameSourceEditKeepsAccurateBaseline",
    "UnrelatedReplaceClearsOriginAndBaseline",
    "RestoreRecoversMatchingOrigin",
    "BadReportHashRejectedWithoutRewrite",
    "MaterialOriginalBytesPreserved",
    "BlueprintOriginalBytesPreserved",
    "MaterialFunctionOriginalBytesPreserved",
    "GeneratedMaterialOriginRegisteredAndImmediateInspectSucceeded",
    "GeneratedBlueprintOriginRegisteredAndImmediateExportSucceeded",
    "GeneratedSourceChangedBytesRejectedAsSourceMemoryUnproven",
    "GeneratedSourceDirtyPackageRejected",
    "OwnedOverwriteRegistersReplacementAndOldObjectNoLongerMatches",
    "InvalidGeneratedOriginObjectPathRejectedAndBeginStillUnproven",
    "InvalidGeneratedOriginSavedHashRejectedAndBeginStillUnproven",
    "OutsideReadRootGeneratedOriginRejectedAndBeginStillUnproven",
    "GeneratedOriginTestAssetsCleaned",
    "OriginalSourcePackagesRemainClean",
)
ASSET_NATIVE_DIRTY_LABELS = (
    "MaterialParametersActualDirtyGuardAndResultMapping",
    "MaterialFunctionActualDirtyGuardAndResultMapping",
    "MaterialGraphExportActualDirtyGuardAndResultMapping",
    "BlueprintGraphExportActualDirtyGuardAndResultMapping",
)
ASSET_UI_REPORT_LABELS = (
    "NativeGatePassedBeforeUi",
    "FrozenSourcePlanReadable",
    "PreviouslyCapturedCleanSourceOnly",
    "ActualProductionTabAndService",
    "RealProductionControlsFound",
    "DriverNotOwnedElsewhere",
    "RealVisibleEnabledButton",
    "ActualInspectButtonClicked",
    "InspectButtonReadsRealSource",
    "InspectPreservesDraftOriginRevisionBaselineAndSuccess",
    "RealVisibleEnabledButton",
    "ActualExportButtonClicked",
    "ExportButtonOriginalPayloadAndVerifiedOrigin",
    "ExportUsesShortNewIdentityWithoutReservationOrGeneration",
    "DriverReleased",
)
FIRST_USE_LABELS = (
    "RealRegisteredTab",
    "FirstUseBeforeFunctionalPanel",
    "MissingBindingClearsPriorIdentity",
    "CurrentIdentityDetectedWithoutConfig",
    "OwnedNativeWindowVisible",
    "CaptureActualTab",
    "SaveFreshScreenshot",
    "DriverNotOwnedElsewhere",
    "ActualConfirmButtonClicked",
    "OriginalNativeReadAndCatalogPassed",
    "FunctionalPanelEntered",
    "CaptureActualTab",
    "SaveFreshScreenshot",
    "RepeatedConfirmationDoesNotOverwrite",
    "NormalTabClose",
    "ReopenSkipsSetupAndKeepsBinding",
    "DriverReleased",
)
CREDENTIAL_CASES = {
    "AssetReadNative",
    "AssetReadUi",
    "EditorControlIdentity",
    "EditorControlIdentity:QueryUi",
    "EditorControlIdentity:AuxUi",
    "EditorControlIdentity:BusinessUi",
    "UiIntegrationPresentation:Client",
}


class GateError(Exception):
    def __init__(self, code, detail=""):
        self.code = code
        self.detail = detail
        super().__init__(code + (": " + detail if detail else ""))


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path, limit=4 * 1024 * 1024):
    path = Path(path)
    if not path.is_file() or path.stat().st_size <= 0 or path.stat().st_size > limit:
        raise GateError("JSON_FILE", str(path))
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise GateError("JSON_READ", str(path) + " " + type(error).__name__) from error
    if not isinstance(value, dict):
        raise GateError("JSON_OBJECT", str(path))
    return value


def write_new_json(path, value):
    path = Path(path)
    text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(text)


def public_ref(path):
    path = Path(path)
    if not path.is_file():
        raise GateError("FILE_MISSING", str(path))
    return {
        "path": str(path.resolve()),
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
    }


def canonical(path):
    return Path(os.path.realpath(os.path.abspath(os.fspath(path))))


def engine_major_minor(engine_version):
    if not isinstance(engine_version, str):
        raise GateError("ENGINE_VERSION")
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", engine_version)
    if not match:
        raise GateError("ENGINE_VERSION", engine_version)
    return match.group(1) + "." + match.group(2)


def global_layout_path(local_app_data, engine_version):
    if not isinstance(local_app_data, str) or not local_app_data:
        raise GateError("GLOBAL_LAYOUT_LOCALAPPDATA")
    local_root = Path(local_app_data)
    if not local_root.is_absolute() or any(part == ".." for part in local_root.parts):
        raise GateError("GLOBAL_LAYOUT_LOCALAPPDATA", local_app_data)
    major_minor = engine_major_minor(engine_version)
    candidate = (
        local_root
        / "UnrealEngine"
        / major_minor
        / "Saved/Config/WindowsEditor/EditorLayout.ini"
    )
    if not candidate.is_relative_to(local_root):
        raise GateError("GLOBAL_LAYOUT_SCOPE", str(candidate))
    return candidate


def global_layout_restore_temp(layout_path):
    layout = Path(layout_path)
    return layout.with_name(layout.name + GLOBAL_LAYOUT_RESTORE_SUFFIX)


def _is_reparse_point(path):
    return bool(
        getattr(os.lstat(path), "st_file_attributes", 0)
        & WINDOWS_FILE_ATTRIBUTE_REPARSE_POINT
    )


def _reparse_type(path):
    if os.path.isjunction(path):
        return "junction"
    if os.path.islink(path):
        return "symbolicLink"
    return "windowsReparsePoint"


def path_reparse_points(path):
    path = Path(path)
    candidates = []
    if path.anchor:
        current = Path(path.anchor)
        candidates.append(current)
        for part in path.parts[1:]:
            current = current / part
            candidates.append(current)
    else:
        candidates.append(path)
    points = []
    for current in candidates:
        if not os.path.lexists(current):
            continue
        if _is_reparse_point(current):
            points.append(
                {
                    "path": str(current),
                    "type": _reparse_type(current),
                    "realPath": str(canonical(current)),
                }
            )
    return points


def _reject_reparse_or_non_file(path):
    path = Path(path)
    if not os.path.lexists(path):
        return
    if _is_reparse_point(path) or not path.is_file():
        raise GateError("GLOBAL_LAYOUT_NOT_FILE", str(path))


def _assert_layout_real_path(snapshot, phase):
    current = canonical(snapshot["path"])
    expected = Path(snapshot["realPath"])
    if current != expected:
        raise GateError(
            "GLOBAL_LAYOUT_REAL_PATH_CHANGED",
            "{} expected {} actual {}".format(phase, expected, current),
        )
    return current


def _ini_inventory(directory):
    directory = Path(directory)
    if not directory.exists():
        return []
    if not directory.is_dir():
        raise GateError("GLOBAL_LAYOUT_DIRECTORY", str(directory))
    inventory = []
    for path in sorted(directory.glob("*.ini"), key=lambda item: item.name.casefold()):
        if not path.is_file() or path.is_symlink():
            continue
        inventory.append(
            {
                "name": path.name,
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
            }
        )
    return inventory


def snapshot_global_layout(layout_path):
    layout = Path(layout_path)
    temporary = global_layout_restore_temp(layout)
    if os.path.lexists(temporary):
        raise GateError("GLOBAL_LAYOUT_RESTORE_TEMP", str(temporary))
    _reject_reparse_or_non_file(layout)
    real_path = canonical(layout)
    reparse_points = path_reparse_points(layout)
    original = layout.read_bytes() if layout.is_file() else None
    return {
        "path": str(layout),
        "realPath": str(real_path),
        "reparsePoints": reparse_points,
        "existed": original is not None,
        "bytes": original,
        "sha256": hashlib.sha256(original).hexdigest() if original is not None else None,
        "size": len(original) if original is not None else None,
        "temporaryPath": str(temporary),
        "temporaryRealPath": str(canonical(temporary)),
        "temporaryExistedBefore": False,
        "directoryIniFiles": _ini_inventory(layout.parent),
    }


def global_layout_before_public(snapshot):
    return {
        "format": "NodeForgeGlobalLayoutBefore1",
        "logicalPath": snapshot["path"],
        "path": snapshot["path"],
        "realPath": snapshot["realPath"],
        "reparsePoints": snapshot["reparsePoints"],
        "existed": snapshot["existed"],
        "sha256": snapshot["sha256"],
        "bytes": snapshot["size"],
        "temporaryRestorePath": snapshot["temporaryPath"],
        "temporaryRealPath": snapshot["temporaryRealPath"],
        "temporaryExistedBefore": snapshot["temporaryExistedBefore"],
        "directoryIniFiles": snapshot["directoryIniFiles"],
    }


def inspect_global_layout(snapshot):
    layout = Path(snapshot["path"])
    real_path = _assert_layout_real_path(snapshot, "inspect")
    _reject_reparse_or_non_file(layout)
    existed = layout.is_file()
    sha = sha256_file(layout) if existed else None
    size = layout.stat().st_size if existed else None
    if snapshot["existed"]:
        changed = not existed or sha != snapshot["sha256"]
    else:
        changed = existed
    return {
        "path": str(layout),
        "realPath": str(real_path),
        "reparsePoints": path_reparse_points(layout),
        "existed": existed,
        "sha256": sha,
        "bytes": size,
        "ueChanged": changed,
        "directoryIniFiles": _ini_inventory(layout.parent),
    }


def _ini_inventory_changes(before, after):
    before_by_name = {item["name"]: item for item in before}
    after_by_name = {item["name"]: item for item in after}
    return [
        {
            "name": name,
            "before": before_by_name.get(name),
            "after": after_by_name.get(name),
            "changed": before_by_name.get(name) != after_by_name.get(name),
        }
        for name in sorted(set(before_by_name) | set(after_by_name), key=str.casefold)
    ]


def _same_layout_identity(snapshot, path):
    _assert_layout_real_path(snapshot, "post-restore")
    _reject_reparse_or_non_file(path)
    if snapshot["existed"]:
        return (
            path.is_file()
            and sha256_file(path) == snapshot["sha256"]
            and path.stat().st_size == snapshot["size"]
        )
    return not os.path.lexists(path)


def preserve_global_layout_temp(snapshot):
    if not snapshot["existed"]:
        return {
            "needed": False,
            "written": False,
            "temporaryPath": snapshot["temporaryPath"],
        }
    temporary = Path(snapshot["temporaryPath"])
    if os.path.lexists(temporary):
        raise GateError("GLOBAL_LAYOUT_RESTORE_TEMP", str(temporary))
    with temporary.open("xb") as stream:
        stream.write(snapshot["bytes"])
        stream.flush()
        os.fsync(stream.fileno())
    return {
        "needed": True,
        "written": True,
        "temporaryPath": str(temporary),
        "sha256": snapshot["sha256"],
        "bytes": snapshot["size"],
    }


def restore_global_layout(snapshot, attempts=None, delay_seconds=None):
    attempts = attempts or GLOBAL_LAYOUT_RESTORE_ATTEMPTS
    delay_seconds = (
        GLOBAL_LAYOUT_RESTORE_DELAY_SECONDS
        if delay_seconds is None
        else delay_seconds
    )
    layout = Path(snapshot["path"])
    temporary = Path(snapshot["temporaryPath"])
    after_run = inspect_global_layout(snapshot)
    result = {
        "format": "NodeForgeGlobalLayoutRestore1",
        "status": "failed",
        "logicalPath": str(layout),
        "path": str(layout),
        "realPathBefore": snapshot["realPath"],
        "realPathBeforeReplace": None,
        "realPathAfterReplace": None,
        "reparsePointsBefore": snapshot["reparsePoints"],
        "before": {
            "existed": snapshot["existed"],
            "sha256": snapshot["sha256"],
            "bytes": snapshot["size"],
        },
        "afterRun": after_run,
        "ueChanged": after_run["ueChanged"],
        "directoryIniChanges": _ini_inventory_changes(
            snapshot["directoryIniFiles"], after_run["directoryIniFiles"]
        ),
        "temporaryRestorePath": str(temporary),
        "restoreAttempts": 0,
        "restoreMethod": None,
        "restored": False,
        "afterRestore": None,
        "error": None,
    }
    try:
        if os.path.lexists(temporary):
            raise GateError("GLOBAL_LAYOUT_RESTORE_TEMP", str(temporary))
        if snapshot["existed"]:
            if not layout.parent.is_dir():
                raise GateError("GLOBAL_LAYOUT_DIRECTORY", str(layout.parent))
            preserve_global_layout_temp(snapshot)
            result["restoreMethod"] = "temporaryFileAndAtomicReplace"
            last_error = None
            for attempt in range(1, attempts + 1):
                result["restoreAttempts"] = attempt
                try:
                    result["realPathBeforeReplace"] = str(
                        _assert_layout_real_path(snapshot, "before-replace")
                    )
                    _reject_reparse_or_non_file(layout)
                    os.replace(temporary, layout)
                    result["realPathAfterReplace"] = str(
                        _assert_layout_real_path(snapshot, "after-replace")
                    )
                    _reject_reparse_or_non_file(layout)
                    last_error = None
                    break
                except OSError as error:
                    last_error = error
                    if attempt < attempts:
                        time.sleep(delay_seconds)
            if last_error is not None:
                raise last_error
        else:
            result["restoreMethod"] = "deleteIfGenerated"
            last_error = None
            for attempt in range(1, attempts + 1):
                result["restoreAttempts"] = attempt
                if not os.path.lexists(layout):
                    last_error = None
                    break
                try:
                    result["realPathBeforeReplace"] = str(
                        _assert_layout_real_path(snapshot, "before-delete")
                    )
                    _reject_reparse_or_non_file(layout)
                    layout.unlink()
                    result["realPathAfterReplace"] = str(
                        _assert_layout_real_path(snapshot, "after-delete")
                    )
                    last_error = None
                    break
                except OSError as error:
                    last_error = error
                    if attempt < attempts:
                        time.sleep(delay_seconds)
            if last_error is not None:
                raise last_error
        result["restored"] = _same_layout_identity(snapshot, layout)
        result["afterRestore"] = {
            "existed": layout.is_file(),
            "sha256": sha256_file(layout) if layout.is_file() else None,
            "bytes": layout.stat().st_size if layout.is_file() else None,
            "realPath": str(canonical(layout)),
        }
        if not result["restored"]:
            raise GateError("GLOBAL_LAYOUT_RESTORE_RESULT", str(layout))
        result["status"] = "passed"
    except BaseException as error:
        result["error"] = {
            "type": type(error).__name__,
            "code": getattr(error, "code", "GLOBAL_LAYOUT_RESTORE_WRITE"),
            "detail": str(error),
        }
        try:
            result["afterRestore"] = {
                "existed": layout.is_file(),
                "sha256": sha256_file(layout) if layout.is_file() else None,
                "bytes": layout.stat().st_size if layout.is_file() else None,
                "realPath": str(canonical(layout)),
            }
            result["restored"] = _same_layout_identity(snapshot, layout)
        except OSError as read_error:
            result["postRestoreReadError"] = type(read_error).__name__
    return result


def close_owned_editor_window(pid):
    """Request one graceful WM_CLOSE for the largest visible process-owned window."""
    import ctypes
    from ctypes import wintypes

    user = ctypes.WinDLL("user32", use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(
        wintypes.BOOL, wintypes.HWND, wintypes.LPARAM
    )
    user.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
    user.EnumWindows.restype = wintypes.BOOL
    user.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    ]
    user.GetWindowThreadProcessId.restype = wintypes.DWORD
    user.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user.GetWindow.restype = wintypes.HWND
    user.IsWindowVisible.argtypes = [wintypes.HWND]
    user.IsWindowVisible.restype = wintypes.BOOL
    user.GetWindowRect.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.RECT),
    ]
    user.GetWindowRect.restype = wintypes.BOOL
    user.PostMessageW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    user.PostMessageW.restype = wintypes.BOOL

    candidates = []

    @callback_type
    def enum(window, unused):
        window_pid = wintypes.DWORD()
        if (
            not user.GetWindowThreadProcessId(
                window, ctypes.byref(window_pid)
            )
            or window_pid.value != pid
            or not user.IsWindowVisible(window)
            or user.GetWindow(window, 4)
        ):
            return True
        rect = wintypes.RECT()
        if user.GetWindowRect(window, ctypes.byref(rect)):
            area = max(0, rect.right - rect.left) * max(
                0, rect.bottom - rect.top
            )
            if area:
                candidates.append((area, int(window)))
        return True

    if not user.EnumWindows(enum, 0):
        return {
            "status": "failed",
            "reason": "enumerationFailed",
            "windowsError": ctypes.get_last_error(),
        }
    if not candidates:
        return {"status": "failed", "reason": "noVisibleUnownedWindow"}
    area, window = max(candidates)
    posted = bool(user.PostMessageW(window, 0x0010, 0, 0))
    return {
        "status": "posted" if posted else "failed",
        "reason": "singleWmClose" if posted else "postMessageFailed",
        "hwnd": str(window),
        "area": area,
        "windowsError": ctypes.get_last_error(),
    }


def request_owned_editor_close(
    process,
    ctx,
    process_identity,
    window_closer=close_owned_editor_window,
):
    """Close only the exact live editor process launched by this runner."""
    result = {
        "format": "NodeForgeOwnedEditorClose1",
        "status": "failed",
        "pid": getattr(process, "pid", None),
        "requestPosted": False,
    }
    started_path = ctx["evidence"] / "EditorStarted.json"
    if not started_path.is_file():
        result["reason"] = "startedEvidenceMissing"
        return result
    started = read_json(started_path)
    expected_start = started.get("processIdentity", {}).get("createdTicks")
    try:
        actual = process_identity(process.pid)
    except BaseException as error:
        result["reason"] = "identityReadFailed"
        result["error"] = type(error).__name__
        return result
    args = [str(value) for value in getattr(process, "args", [])]
    expected_args = [str(value) for value in ctx["command"]]
    checks = {
        "startedPid": started.get("pid") == process.pid,
        "liveState": actual.get("state") == "running",
        "processStart": actual.get("createdTicks") == expected_start,
        "exactCommand": args == expected_args,
        "projectArgument": str(ctx["project"]) in args,
        "runReportArgument": str(ctx["runDir"]) in " ".join(args),
        "editorBinary": bool(args)
        and args[0].casefold()
        == str(
            ctx["engine"] / "Engine/Binaries/Win64/UnrealEditor.exe"
        ).casefold(),
        "stillRunning": process.poll() is None,
    }
    result["checks"] = checks
    if not all(checks.values()):
        result["reason"] = "ownershipValidationFailed"
        return result
    result["windowClose"] = window_closer(process.pid)
    result["requestPosted"] = (
        result["windowClose"].get("status") == "posted"
    )
    result["status"] = (
        "requested" if result["requestPosted"] else "failed"
    )
    result["reason"] = result["windowClose"].get("reason")
    return result


def wait_for_owned_process_exit(
    pid, process_start, process_identity, attempts=None
):
    result = {
        "status": "notStarted",
        "pid": pid,
        "attempts": 0,
        "lastState": None,
    }
    if type(pid) is not int or pid <= 0:
        return result
    result["status"] = "pending"
    attempts = attempts or GLOBAL_LAYOUT_PROCESS_EXIT_ATTEMPTS
    for attempt in range(1, attempts + 1):
        result["attempts"] = attempt
        try:
            identity = process_identity(pid)
        except BaseException as error:
            result["status"] = "failed"
            result["error"] = type(error).__name__
            return result
        result["lastState"] = identity
        state = identity.get("state") if isinstance(identity, dict) else None
        if state in ("absent", "exited"):
            result["status"] = "passed"
            return result
        if (
            state == "running"
            and process_start
            and identity.get("createdTicks") not in (None, process_start)
        ):
            result["status"] = "passed"
            result["pidReused"] = True
            return result
        if attempt < attempts:
            time.sleep(GLOBAL_LAYOUT_RESTORE_DELAY_SECONDS)
    result["status"] = "failed"
    result["error"] = "processRemainsLive"
    return result


def global_layout_restore_error(result):
    if not isinstance(result, dict) or result.get("status") != "passed":
        return (result or {}).get("error") or {
            "type": "GateError",
            "code": "GLOBAL_LAYOUT_RESTORE",
            "detail": "",
        }
    return None


def same_path(left, right):
    return canonical(left) == canonical(right)


def relative_to(path, root):
    try:
        return canonical(path).relative_to(canonical(root))
    except ValueError:
        return None


def file_identity_errors(path, expected_sha, expected_bytes=None, label=None):
    path = Path(path)
    label = label or str(path)
    errors = []
    if not path.is_file():
        errors.append({"code": "FILE_MISSING", "detail": label})
        return errors
    if expected_bytes is not None and path.stat().st_size != expected_bytes:
        errors.append(
            {
                "code": "FILE_BYTES",
                "detail": "{} expected {} actual {}".format(
                    label, expected_bytes, path.stat().st_size
                ),
            }
        )
    actual = sha256_file(path)
    if actual != expected_sha:
        errors.append(
            {
                "code": "FILE_SHA",
                "detail": "{} expected {} actual {}".format(label, expected_sha, actual),
            }
        )
    return errors


def native_report_rows_valid(rows):
    if not isinstance(rows, list) or len(rows) != 40:
        return False
    labels = [row.get("case") for row in rows]
    if (
        len(set(labels)) != 40
        or any(row.get("passed") is not True for row in rows)
        or any(label not in labels for label in ASSET_NATIVE_REQUIRED_LABELS)
    ):
        return False
    required = ASSET_NATIVE_REQUIRED_LABELS + ASSET_NATIVE_DIRTY_LABELS
    return len(required) == 40 and all(labels.count(label) == 1 for label in required)


def fresh_path_errors(run_directory, evidence_output, control_directory=None):
    errors = []
    if Path(run_directory).exists():
        errors.append({"code": "RUN_ID_EXISTS", "detail": str(run_directory)})
    if Path(evidence_output).exists():
        errors.append({"code": "EVIDENCE_EXISTS", "detail": str(evidence_output)})
    if (
        control_directory is not None
        and canonical(control_directory) != canonical(run_directory)
        and Path(control_directory).exists()
    ):
        errors.append(
            {"code": "CONTROL_RUN_ID_EXISTS", "detail": str(control_directory)}
        )
    return errors


def bootstrap_installed(plugin_directory):
    plugin = canonical(plugin_directory)
    scripts = plugin / "Scripts"
    runtime_python = plugin / "Tools/NodeForgeMcp/Runtime/python.exe"
    if canonical(sys.executable) != canonical(runtime_python):
        raise GateError("RUNTIME_PYTHON", str(runtime_python))
    required = (
        scripts / "RunProcessGuard.py",
        scripts / "NodeForgeEditorTransport.py",
        scripts / "NodeForgeControl.py",
        scripts / "NodeForgeMcp.py",
        runtime_python,
    )
    for path in required:
        if not path.is_file():
            raise GateError("INSTALL_FILE", str(path))
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    from NodeForgeControl import engine_processes, process_uses_project
    from RunProcessGuard import (
        installation_user_directory,
        load_ai_installation,
        process_identity,
        run_guarded,
    )

    if canonical(Path(sys.modules["RunProcessGuard"].__file__)) != canonical(
        scripts / "RunProcessGuard.py"
    ):
        raise GateError("INSTALL_MODULE_SOURCE", "RunProcessGuard")
    return {
        "engine_processes": engine_processes,
        "installation_user_directory": installation_user_directory,
        "load_ai_installation": load_ai_installation,
        "process_uses_project": process_uses_project,
        "process_identity": process_identity,
        "run_guarded": run_guarded,
    }


def ui_mode(mode):
    if mode not in UI_MODES:
        raise GateError("UI_MODE", str(mode))
    return UI_MODES[mode]


def expected_project_errors(case, project, mode):
    project = canonical(project)
    errors = []
    if project.suffix.lower() != ".uproject":
        errors.append({"code": "PROJECT_SUFFIX", "detail": str(project)})
    name = project.stem
    if len(name) > 20:
        errors.append({"code": "PROJECT_NAME_LENGTH", "detail": name})
    if case == "AssetReadNative" or case == "AssetReadUi":
        expected = canonical(
            Path(__file__).resolve().parents[2]
            / "ValidationProject/InstalledOnly/NFCUiApiLab/NFCUiApiLab.uproject"
        )
        if project != expected:
            errors.append(
                {"code": "PROJECT_PATH", "detail": "expected " + str(expected)}
            )
    elif case == "EditorControlIdentity":
        parent = project.parent
        expected_runs = canonical(
            Path(__file__).resolve().parents[2] / "ValidationProject/RegressionRuns"
        )
        if (
            not name.startswith("NFCIdentity")
            or parent.name != name
            or parent.parent != expected_runs
        ):
            errors.append(
                {
                    "code": "PROJECT_PATH",
                    "detail": "NFCIdentity under ValidationProject/RegressionRuns",
                }
            )
    elif case in ("InstallationFirstUse", "InstallationReopen"):
        parent = project.parent
        expected_runs = canonical(
            Path(__file__).resolve().parents[2] / "ValidationProject/RegressionRuns"
        )
        if (
            not name.startswith("NFCFirstUse")
            or parent.name != name
            or parent.parent != expected_runs
        ):
            errors.append(
                {
                    "code": "PROJECT_PATH",
                    "detail": "NFCFirstUse* under ValidationProject/RegressionRuns",
                }
            )
    elif case == "UiIntegrationPresentation":
        selected = ui_mode(mode)["project"]
        expected = canonical(
            Path(__file__).resolve().parents[2]
            / "ValidationProject/InstalledOnly"
            / selected
            / (selected + ".uproject")
        )
        if project != expected:
            errors.append(
                {"code": "PROJECT_PATH", "detail": "expected " + str(expected)}
            )
    return errors


def check_project_template(project, case):
    project = Path(project)
    errors = file_identity_errors(
        project,
        EXPECTED_PROJECT_SHA256,
        171,
        "project template",
    )
    if errors:
        return errors
    try:
        value = read_json(project, 4096)
    except GateError as error:
        return [{"code": error.code, "detail": error.detail}]
    plugins = value.get("Plugins")
    if (
        value.get("FileVersion") != 3
        or value.get("EngineAssociation") != "5.3"
        or not isinstance(plugins, list)
        or plugins != [{"Name": "NodeForge", "Enabled": True}]
        or value.get("AdditionalPluginDirectories") != []
    ):
        errors.append({"code": "PROJECT_TEMPLATE", "detail": str(project)})
    if case in ("InstallationFirstUse", "InstallationReopen"):
        local_plugin = project.parent / "Plugins/NodeForge"
        if local_plugin.exists():
            errors.append({"code": "PROJECT_LOCAL_PLUGIN", "detail": str(local_plugin)})
    return errors


def validate_native_gate(project, native_run_id, plugin_sha):
    project = canonical(project)
    if not isinstance(native_run_id, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", native_run_id
    ):
        raise GateError("NATIVE_RUN_ID")
    run_dir = (
        project.parent
        / "Saved/NodeForge/Reports/InstalledOnly/AssetReadNative/Runs"
        / native_run_id
    )
    report_path = run_dir / "NativeChecks.json"
    record_path = run_dir / "RunnerRecord.json"
    report = read_json(report_path)
    record = read_json(record_path)
    if (
        record.get("case") != "AssetReadNative"
        or record.get("runId") != native_run_id
        or not same_path(record.get("project", ""), project)
        or record.get("status") != "passed"
        or record.get("binarySha256") != plugin_sha
        or type(record.get("editorPid")) is not int
        or record["editorPid"] <= 0
        or not same_path(record.get("report", {}).get("path", ""), report_path)
        or record.get("report", {}).get("sha256") != sha256_file(report_path)
    ):
        raise GateError("NATIVE_RUN_RECORD")
    cases = report.get("cases")
    if (
        report.get("status") != "passed"
        or report.get("savedFixtureAssetsCreated") is not False
        or not native_report_rows_valid(cases)
    ):
        raise GateError("NATIVE_RUN_REPORT")
    return {
        "report": public_ref(report_path),
        "runnerRecord": public_ref(record_path),
        "editorPid": record["editorPid"],
        "processStart": record.get("editorProcessStart"),
        "binarySha256": plugin_sha,
    }


def validate_first_use_gate(project, first_use_run_id, plugin_sha):
    project = canonical(project)
    if not isinstance(first_use_run_id, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", first_use_run_id
    ):
        raise GateError("FIRST_USE_RUN_ID")
    run_dir = (
        project.parent / "Saved/NodeForge/InstallationChecks" / first_use_run_id
    )
    report_path = run_dir / "FirstUse.json"
    record_path = run_dir / "RunnerRecord.json"
    config_path = project.parent / "Config/NodeForgeInstallation.json"
    report = read_json(report_path)
    record = read_json(record_path)
    if not config_path.is_file():
        raise GateError("FIRST_USE_CONFIG_MISSING", str(config_path))
    config_sha = sha256_file(config_path)
    checks = report.get("checks")
    if (
        report.get("status") != "passed"
        or not same_path(report.get("project", ""), project)
        or report.get("moduleSha256") != plugin_sha
        or type(report.get("pid")) is not int
        or report["pid"] <= 0
        or not re.fullmatch(r"[0-9a-f]{64}", report.get("bindingSha256", ""))
        or not isinstance(checks, list)
        or len(checks) != 17
        or any(item.get("passed") is not True for item in checks)
        or [item.get("case") for item in checks] != list(FIRST_USE_LABELS)
    ):
        raise GateError("FIRST_USE_REPORT")
    if (
        record.get("case") != "InstallationFirstUse"
        or record.get("runId") != first_use_run_id
        or record.get("status") != "passed"
        or not same_path(record.get("project", ""), project)
        or record.get("editorPid") != report["pid"]
        or record.get("binarySha256") != plugin_sha
        or record.get("bindingSha256") != report["bindingSha256"]
        or record.get("report", {}).get("sha256") != sha256_file(report_path)
    ):
        raise GateError("FIRST_USE_RUN_RECORD")
    if config_sha != report["bindingSha256"]:
        raise GateError("FIRST_USE_CONFIG_SHA")
    return {
        "report": public_ref(report_path),
        "runnerRecord": public_ref(record_path),
        "config": public_ref(config_path),
        "firstUsePid": report["pid"],
        "bindingSha256": config_sha,
    }


def _receipt_context(receipt_path, plugin, engine):
    repo = Path(__file__).resolve().parents[2]
    if not Path(receipt_path).is_absolute():
        raise GateError("INSTALL_RECEIPT_PATH")
    receipt_path = canonical(receipt_path)
    allowed_receipts = (
        canonical(repo / "Reports/20261130InstalledOnly"),
        canonical(repo / "Reports/20261206ReleasePlan"),
        canonical(
            repo / "Reports/20261206ReleasePlan/R2a2/SelfTest/Regressions"
        ),
    )
    relatives = [
        relative_to(receipt_path, root)
        for root in allowed_receipts
    ]
    relative_receipt = next((value for value in relatives if value is not None), None)
    if (
        relative_receipt is None
        or relative_receipt.name != "InstallationReceipt.json"
        or not relative_receipt.parent.name.startswith("Install")
    ):
        raise GateError("INSTALL_RECEIPT_PATH", str(receipt_path))
    plugin = canonical(plugin)
    engine = canonical(engine)
    receipt = read_json(receipt_path, 1024 * 1024)
    build_id = receipt.get("buildId")
    binary_sha256 = receipt.get("binarySha256")
    if (
        receipt.get("status") != "installedAndIdentityVerified"
        or not isinstance(build_id, str)
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", build_id)
        or not re.fullmatch(r"[0-9a-f]{64}", binary_sha256 or "")
    ):
        raise GateError("INSTALL_RECEIPT")
    dll_rows = [
        item
        for item in receipt.get("writes", [])
        if Path(item.get("path", "")).name == "UnrealEditor-NodeForgeEditor.dll"
        and item.get("sha256") == binary_sha256
    ]
    if len(dll_rows) != 1:
        raise GateError("INSTALL_RECEIPT_DLL")
    receipt_plugin = canonical(dll_rows[0]["path"]).parent.parent.parent
    if plugin != receipt_plugin:
        raise GateError("INSTALL_PLUGIN_PATH", str(receipt_plugin))
    binary = plugin / "Binaries/Win64/UnrealEditor-NodeForgeEditor.dll"
    if not binary.is_file() or sha256_file(binary) != binary_sha256:
        raise GateError("INSTALL_BINARY_SHA")
    manifest = read_json(plugin / "InstallationManifest.json", 65536)
    if (
        manifest.get("buildId") != build_id
        or manifest.get("binarySha256") != binary_sha256
        or manifest.get("engineVersion") != "5.3.2"
    ):
        raise GateError("INSTALL_MANIFEST")
    editor = engine / "Engine/Binaries/Win64/UnrealEditor.exe"
    if not editor.is_file():
        raise GateError("ENGINE_EDITOR", str(editor))
    return {
        "receiptPath": receipt_path,
        "receipt": receipt,
        "plugin": plugin,
        "engine": engine,
        "binary": binary,
        "editor": editor,
        "buildId": build_id,
        "binarySha256": binary_sha256,
        "engineVersion": manifest["engineVersion"],
    }


def control_ui_allocation(project, run_id):
    if not isinstance(run_id, str) or not run_id:
        raise GateError("CONTROL_ALLOCATION_RUN_ID")
    digest = hashlib.sha256(run_id.encode("utf-8")).hexdigest()
    number = int(digest[:8], 16) % 999999 + 1
    batch = "B{:06d}".format(number)
    identities = [
        {
            "case": kind,
            "requestId": "NFA{:06d}{}Req".format(number, short),
            "assetPath": "/Game/NodeForgeTests/{}/{}/Sample01".format(kind, batch),
        }
        for kind, short in (("Material", "Mat"), ("Blueprint", "Bp"))
    ]
    flat = {
        "case": "Flat",
        "requestId": "NFA{:06d}FlatReq".format(number),
        "assetPath": "/Game/NodeForgeTests/FlatSample01",
    }
    content = Path(project).parent / "Content"
    requests = Path(project).parent / "Saved/NodeForge/Requests"
    collisions = []
    for item in identities + [flat]:
        asset = content / (
            item["assetPath"].removeprefix("/Game/") + ".uasset"
        )
        receipt = requests / (item["requestId"] + ".json")
        if asset.exists() or receipt.exists():
            collisions.append(item)
    if collisions:
        raise GateError(
            "CONTROL_ALLOCATION_COLLISION",
            ",".join(item["requestId"] for item in collisions),
        )
    return {
        "format": "NodeForgeRunScopedControlAllocation1",
        "producer": "RunInstalledOnly.control_ui_allocation",
        "runId": run_id,
        "batch": batch,
        "identities": identities,
        "flat": flat,
    }


def build_context(args):
    project = canonical(args.project)
    plugin = canonical(args.plugin_directory)
    engine = canonical(args.engine_root)
    repo = Path(__file__).resolve().parents[2]
    mode = args.mode
    selection = ui_mode(mode) if args.case == "UiIntegrationPresentation" else None
    control_ui = (
        CONTROL_UI_MODES.get(mode)
        if args.case == "EditorControlIdentity"
        else None
    )
    state = project.parent / "Saved/NodeForge"
    fixture_root = state / EDITOR_CONTROL_FIXTURE_ROOT
    allocation = (
        control_ui_allocation(project, args.run_id)
        if args.case == "EditorControlIdentity" and mode == "QueryUi"
        else None
    )
    if args.case == "AssetReadNative":
        run_dir = state / "Reports/InstalledOnly/AssetReadNative/Runs" / args.run_id
        report_path = run_dir / "NativeChecks.json"
    elif args.case == "AssetReadUi":
        run_dir = state / "Reports/InstalledOnly/AssetReadUi/Runs" / args.run_id
        report_path = run_dir / "UiChecks.json"
    elif args.case == "EditorControlIdentity":
        run_dir = (
            state
            / "Reports/PluginControlStageTwo/InstalledOnly/EditorControlIdentity"
            / args.run_id
        )
        report_path = run_dir / "Identity.json"
    elif args.case in ("InstallationFirstUse", "InstallationReopen"):
        run_dir = project.parent / "Saved/NodeForge/InstallationChecks" / args.run_id
        report_path = run_dir / (
            "FirstUse.json" if args.case == "InstallationFirstUse" else "Reopen.json"
        )
    elif args.case == "UiIntegrationPresentation":
        run_dir = state / "UiIntegrationChecks" / args.run_id
        report_path = run_dir / "Report.json"
    else:
        raise GateError("CASE", str(args.case))
    if args.case in ("AssetReadNative", "AssetReadUi"):
        control_dir = (
            state
            / "Reports/PluginControlStageTwo/InstalledOnly"
            / args.case
            / args.run_id
        )
    elif args.case == "EditorControlIdentity":
        control_dir = run_dir
    elif args.case == "UiIntegrationPresentation" and selection["client"]:
        control_dir = (
            state
            / "Reports/PluginControlStageTwo/NodeForge/InstalledOnly"
            / args.case
            / args.run_id
        )
    else:
        control_dir = None
    return {
        "repo": repo,
        "case": args.case,
        "project": project,
        "plugin": plugin,
        "engine": engine,
        "mode": mode,
        "ui": selection,
        "controlUi": control_ui,
        "state": state,
        "fixtureRoot": fixture_root,
        "allocation": allocation,
        "runId": args.run_id,
        "runDir": run_dir,
        "controlDir": control_dir,
        "reportPath": report_path,
        "evidence": canonical(args.evidence_output),
        "receiptPath": Path(args.installation_receipt),
        "nativeRunId": args.native_run_id,
        "firstUseRunId": args.first_use_run_id,
        "allowUnbound": bool(args.allow_unbound),
        "dryRun": bool(getattr(args, "dry_run", False)),
        "timeout": args.timeout_seconds,
        "clientScript": Path(__file__).resolve().with_name("Batch5ExternalClient.py"),
        "binary": plugin / "Binaries/Win64/UnrealEditor-NodeForgeEditor.dll",
        "buildId": None,
        "binarySha256": None,
        "editor": engine / "Engine/Binaries/Win64/UnrealEditor.exe",
    }


def editor_command(ctx, case, registration_path):
    editor = ctx["editor"]
    project = ctx["project"]
    run_dir = ctx["runDir"]
    report = ctx["reportPath"]
    common = [
        str(editor),
        str(project),
        "-ini:Engine:[/Script/EngineSettings.GameMapsSettings]:EditorStartupMap=/Engine/Maps/Entry",
    ]
    flags = []
    test = "NodeForge." + case
    if case == "AssetReadNative":
        flags.extend(
            [
                "-NFAssetReadCheckInputs=" + str(run_dir / "NativeInputs.json"),
                "-NFAssetReadCheckReport=" + str(report),
                "-NFControlEnable",
                "-NFControlRegistration=" + str(registration_path),
            ]
        )
    elif case == "AssetReadUi":
        flags.extend(
            [
                "-NFAssetReadUiReady=" + str(run_dir / "Ready.json"),
                "-NFAssetReadUiReport=" + str(report),
                "-NFControlEnable",
                "-NFControlRegistration=" + str(registration_path),
            ]
        )
    elif case == "EditorControlIdentity":
        flags.extend(
            [
                "-NFEditorControlReport=" + str(report),
                "-NFControlEnable",
                "-NFControlRegistration=" + str(registration_path),
            ]
        )
        if ctx.get("controlUi"):
            flags.append(ctx["controlUi"]["flag"])
    elif case in ("InstallationFirstUse", "InstallationReopen"):
        flags.extend(
            [
                "-NFInstallationUiChecks",
                "-NFInstallationExpectedPlugin=" + str(ctx["plugin"]),
                "-NFReport=" + str(report),
            ]
        )
    elif case == "UiIntegrationPresentation":
        flags.append("-NFUiIntegrationChecks")
        flags.extend(ctx["ui"]["flags"])
        if ctx["ui"]["client"]:
            flags.extend(
                [
                    "-NFControlEnable",
                    "-NFControlRegistration=" + str(registration_path),
                ]
            )
        flags.append("-NFReport=" + str(report))
    return common + flags + [
        "-ExecCmds=Automation RunTests " + test + ";Quit",
        "-ReportExportPath=" + str(run_dir / "AutomationReport"),
        "-windowed",
        "-ResX=1280",
        "-ResY=900",
        "-d3d11",
        "-NoLiveCoding",
        "-unattended",
        "-nop4",
        "-nosplash",
        "-NoSound",
        "-stdout",
        "-FullStdOutLogOutput",
        "-abslog=" + str(run_dir / "UnrealEditor.log"),
    ]


def _ubt_processes():
    try:
        result = subprocess.run(
            [
                "tasklist",
                "/FO",
                "CSV",
                "/NH",
                "/FI",
                "IMAGENAME eq UnrealBuildTool.exe",
            ],
            capture_output=True,
            text=False,
            timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        output = (result.stdout or b"").decode("mbcs", errors="replace")
        rows = [
            line
            for line in output.splitlines()
            if "UnrealBuildTool.exe" in line
        ]
        return rows
    except (OSError, subprocess.SubprocessError):
        return ["queryFailed"]


def _config_errors(ctx, modules):
    errors = []
    config_path = ctx["project"].parent / "Config/NodeForgeInstallation.json"
    if ctx["case"] == "InstallationFirstUse":
        if not ctx["allowUnbound"]:
            errors.append({"code": "ALLOW_UNBOUND_REQUIRED", "detail": ""})
        if config_path.exists():
            errors.append({"code": "FIRST_USE_BOUND", "detail": str(config_path)})
        local_plugin = ctx["project"].parent / "Plugins/NodeForge"
        if local_plugin.exists():
            errors.append({"code": "FIRST_USE_LOCAL_PLUGIN", "detail": str(local_plugin)})
    else:
        if ctx["allowUnbound"]:
            errors.append({"code": "ALLOW_UNBOUND_FORBIDDEN", "detail": ctx["case"]})
        if not config_path.is_file():
            errors.append({"code": "BINDING_MISSING", "detail": str(config_path)})
        else:
            try:
                binding = read_json(config_path, 65536)
                expected_keys = {
                    "format",
                    "version",
                    "installationRoot",
                    "project",
                    "pluginDirectory",
                    "binarySha256",
                    "engineRoot",
                    "readRoots",
                }
                expected_roots = list(
                    FIRST_USE_READ_ROOTS
                    if ctx["case"] == "InstallationReopen"
                    else EXPECTED_READ_ROOTS
                )
                if (
                    set(binding) != expected_keys
                    or binding.get("format") != "NodeForgeInstallationBinding"
                    or binding.get("version") != 1
                    or not same_path(binding.get("installationRoot", ""), ctx["plugin"])
                    or not same_path(binding.get("project", ""), ctx["project"])
                    or not same_path(binding.get("pluginDirectory", ""), ctx["plugin"])
                    or binding.get("binarySha256") != ctx["binarySha256"]
                    or not same_path(binding.get("engineRoot", ""), ctx["engine"])
                    or binding.get("readRoots") != expected_roots
                ):
                    errors.append({"code": "BINDING_IDENTITY", "detail": str(config_path)})
            except GateError as error:
                errors.append({"code": error.code, "detail": error.detail})
    try:
        processes = modules["engine_processes"]()
        busy = [
            item
            for item in processes
            if modules["process_uses_project"](item, ctx["project"])
        ]
        if busy:
            errors.append(
                {
                    "code": "PROJECT_PROCESS",
                    "detail": ",".join(str(item.get("ProcessId")) for item in busy),
                }
            )
    except BaseException as error:
        if (
            ctx.get("dryRun")
            and getattr(error, "code", None) == "NFCLI_PROCESS_QUERY"
            and "WinError 5" in str(error)
        ):
            ctx["processQuery"] = {
                "status": "inconclusiveDueToInaccessibleExistingProcess",
                "dryRunOnly": True,
                "errorType": type(error).__name__,
            }
        else:
            errors.append(
                {"code": "PROCESS_QUERY", "detail": type(error).__name__}
            )
    ubt = _ubt_processes()
    if ubt:
        errors.append({"code": "UBT_PROCESS", "detail": ",".join(ubt)})
    return errors


def _fixture_errors(ctx):
    errors = []
    if ctx["case"] in ("AssetReadNative", "AssetReadUi"):
        for test in ("AssetReadNative", "AssetReadUi"):
            errors.extend(
                file_identity_errors(
                    ctx["state"]
                    / "Reports/InstalledOnly"
                    / test
                    / "Fixtures/Materials.json",
                    EXPECTED_ASSET_FIXTURE_SHA256,
                    EXPECTED_ASSET_FIXTURE_BYTES,
                    test + " Materials.json",
                )
            )
        for relative, expected_sha, expected_bytes in (
            (
                "Content/NodeForgeTests/Material/B000002/Sample01.uasset",
                "ad263300f3e84acbb43e0801dab64a9eca879dcf6f2808befd2ca6bf0e88fe42",
                5552,
            ),
            (
                "Content/NodeForgeTests/Blueprint/B000002/Sample01.uasset",
                "ba70db284101c27c3c15b6d3322ae7a3123bba92c1865216edaf27c99f2783eb",
                26710,
            ),
            (
                "Content/NodeForgeTests/Material/B000001/Sample01.uasset",
                "5bf46854191f0469dc92d5f1c36bf36b99d7dd11f8732d93ef2be1ed5510d69c",
                5552,
            ),
        ):
            errors.extend(
                file_identity_errors(
                    ctx["project"].parent / relative,
                    expected_sha,
                    expected_bytes,
                    relative,
                )
            )
    if ctx["case"] == "EditorControlIdentity":
        base = (
            ctx["state"]
            / "Reports/InstalledOnly/EditorControlIdentity/Fixtures/WrongStage/NodeForge"
        )
        for relative, expected_sha, expected_bytes in (
            (
                "NodeForge.uplugin",
                "7d4c4d980161b720a408942f28a37e6202c5626089226a480b34364f71b3a1ec",
                433,
            ),
            (
                "Binaries/Win64/UnrealEditor-NodeForgeEditor.dll",
                "99a14bc2bb387a55c4ae4b01bfa3c5246c9b57dfcceae8fd723784dbd07a9e55",
                2399232,
            ),
            (
                "Binaries/Win64/UnrealEditor.modules",
                "20910b43da25cf0d8b0500f686b1dd8488dfb36eaf28ce008b6a3c5bad8615ed",
                112,
            ),
        ):
            errors.extend(
                file_identity_errors(base / relative, expected_sha, expected_bytes, relative)
            )
    if (
        ctx["case"] == "UiIntegrationPresentation"
        and ctx["ui"]["settings"]
    ):
        errors.extend(
            file_identity_errors(
                ctx["state"] / "UiIntegrationChecks/IconFixtures/Png.png",
                EXPECTED_ICON_SHA256,
                EXPECTED_ICON_BYTES,
                "UiIntegration icon fixture",
            )
        )
    return errors


def _ui_client_installation(ctx, modules):
    config_path = (
        modules["installation_user_directory"](ctx["plugin"]) / "Installation.json"
    )
    try:
        return modules["load_ai_installation"](config_path, ctx["plugin"])
    except Exception as error:
        raise GateError("AI_INSTALLATION", type(error).__name__) from error


def _ui_mcp_configs(ctx):
    installation = ctx.get("aiInstallation")
    if not isinstance(installation, dict):
        raise GateError("AI_INSTALLATION")
    control_dir = ctx["controlDir"]
    common = {
        "format": "NodeForgeMcpConfig",
        "version": 1,
        "bundleId": installation.get("bundleId"),
        "project": ctx["project"].as_posix(),
        "pluginDirectory": str(ctx["plugin"]),
        "binarySha256": ctx["binarySha256"],
        "sessionPublic": str(control_dir / "SessionPublic.json"),
        "reportRoot": str(control_dir),
        "toolContractSha256": installation.get("toolContractSha256"),
        "docsManifestSha256": installation.get("docsManifestSha256"),
    }
    if any(
        not isinstance(common[key], str) or not common[key]
        for key in (
            "bundleId",
            "binarySha256",
            "toolContractSha256",
            "docsManifestSha256",
        )
    ):
        raise GateError("AI_INSTALLATION_FIELDS")
    return (
        (
            control_dir / "CodexMcpConfig.json",
            {**common, "bridgeRunRoot": str(control_dir / "Bridge/Codex")},
        ),
        (
            control_dir / "PeerMcpConfig.json",
            {**common, "bridgeRunRoot": str(control_dir / "Bridge/NodeForgeUiPeer")},
        ),
    )


def _argument_errors(args):
    errors = []
    if args.case not in CASES_SET:
        errors.append({"code": "CASE", "detail": str(args.case)})
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", args.run_id):
        errors.append({"code": "RUN_ID", "detail": args.run_id})
    if not (args.timeout_seconds > 0 and args.timeout_seconds < float("inf")):
        errors.append({"code": "TIMEOUT", "detail": str(args.timeout_seconds)})
    if args.case == "UiIntegrationPresentation":
        if args.mode not in UI_MODES:
            errors.append({"code": "UI_MODE", "detail": str(args.mode)})
    elif args.case == "EditorControlIdentity" and args.mode is not None:
        if args.mode not in CONTROL_UI_MODES:
            errors.append({"code": "CONTROL_UI_MODE", "detail": str(args.mode)})
    elif args.mode is not None:
        errors.append({"code": "MODE_FORBIDDEN", "detail": args.mode})
    if args.case == "AssetReadUi":
        if not args.native_run_id:
            errors.append({"code": "NATIVE_RUN_ID_REQUIRED", "detail": ""})
    elif args.native_run_id:
        errors.append({"code": "NATIVE_RUN_ID_FORBIDDEN", "detail": args.native_run_id})
    if args.case == "InstallationReopen":
        if not args.first_use_run_id:
            errors.append({"code": "FIRST_USE_RUN_ID_REQUIRED", "detail": ""})
    elif args.first_use_run_id:
        errors.append(
            {"code": "FIRST_USE_RUN_ID_FORBIDDEN", "detail": args.first_use_run_id}
        )
    return errors


def _clipboard_preflight(args):
    needs_backup = (
        args.case == "EditorControlIdentity" and args.mode == "AuxUi"
    ) or (
        args.case == "UiIntegrationPresentation"
        and args.mode in UI_MODES
        and UI_MODES[args.mode]["clipboard"]
    )
    if not needs_backup:
        return None, None
    plugin_control = Path(__file__).resolve().parents[1] / "PluginControl"
    if str(plugin_control) not in sys.path:
        sys.path.insert(0, str(plugin_control))
    from EditorClipboardMemory import ClipboardPreflightError, inspect_clipboard_safety

    try:
        return inspect_clipboard_safety(), None
    except ClipboardPreflightError as error:
        return None, {"code": error.code, "detail": str(error)}


def collect_preflight(args, modules):
    errors = _argument_errors(args)
    ctx = None
    try:
        ctx = build_context(args)
    except GateError as error:
        return None, errors + [{"code": error.code, "detail": error.detail}]
    errors.extend(expected_project_errors(args.case, ctx["project"], args.mode))
    clipboard_preflight, clipboard_error = _clipboard_preflight(args)
    if clipboard_preflight is not None:
        ctx["clipboardPreflight"] = clipboard_preflight
    if clipboard_error is not None:
        errors.append(clipboard_error)
    if ctx.get("controlUi"):
        for relative, expected_sha, expected_bytes in CONTROL_UI_FIXTURES[args.mode]:
            errors.extend(
                file_identity_errors(
                    ctx["fixtureRoot"] / relative,
                    expected_sha,
                    expected_bytes,
                    relative,
                )
            )
    allowed_evidence = (
        canonical(ctx["repo"] / "Reports/20261130InstalledOnly"),
        canonical(
            ctx["repo"]
            / "Reports/20261206ReleasePlan/R2a2/SelfTest/Regressions"
        ),
        canonical(
            ctx["repo"]
            / "Reports/20261206ReleasePlan/R2a7/SelfTest/Regressions"
        ),
        canonical(
            ctx["repo"]
            / "Reports/20261206ReleasePlan/R2a9/SelfTest/Regressions"
        ),
        canonical(ctx["repo"] / "Reports/20261206ReleasePlan/R2a11/SelfTest/Regressions"),
        canonical(ctx["repo"] / "Reports/20261206ReleasePlan/R2a13/SelfTest/Regressions"),
        canonical(ctx["repo"] / "Reports/20261206ReleasePlan/R2a15/SelfTest/Regressions"),
        canonical(ctx["repo"] / "Reports/20261206ReleasePlan/R2a16/SelfTest/Regressions"),
        canonical(ctx["repo"] / "Reports/20261206ReleasePlan/R2a18/SelfTest/Regressions"),
        canonical(ctx["repo"] / "Reports/20261206ReleasePlan/R2a20/SelfTest/Regressions"),
    )
    if not any(canonical(ctx["evidence"]).is_relative_to(root) for root in allowed_evidence):
        errors.append(
            {
                "code": "EVIDENCE_SCOPE",
                "detail": "expected below " + " or ".join(map(str, allowed_evidence)),
            }
        )
    if not ctx["project"].is_file():
        errors.append({"code": "PROJECT_MISSING", "detail": str(ctx["project"])})
    else:
        errors.extend(check_project_template(ctx["project"], args.case))
    try:
        installment = _receipt_context(
            ctx["receiptPath"], ctx["plugin"], ctx["engine"]
        )
        ctx.update(installment)
        try:
            local_app_data = os.environ["LOCALAPPDATA"]
        except KeyError as error:
            raise GateError("GLOBAL_LAYOUT_LOCALAPPDATA") from error
        ctx["globalLayoutPath"] = global_layout_path(
            local_app_data, ctx["engineVersion"]
        )
        ctx["globalLayoutTempPath"] = global_layout_restore_temp(
            ctx["globalLayoutPath"]
        )
        if os.path.lexists(ctx["globalLayoutTempPath"]):
            errors.append(
                {
                    "code": "GLOBAL_LAYOUT_RESTORE_TEMP",
                    "detail": str(ctx["globalLayoutTempPath"]),
                }
            )
    except GateError as error:
        errors.append({"code": error.code, "detail": error.detail})
    errors.extend(
        fresh_path_errors(ctx["runDir"], ctx["evidence"], ctx.get("controlDir"))
    )
    errors.extend(_fixture_errors(ctx))
    errors.extend(_config_errors(ctx, modules))
    if (
        args.case == "UiIntegrationPresentation"
        and ctx["ui"]
        and ctx["ui"]["client"]
    ):
        try:
            ctx["aiInstallation"] = _ui_client_installation(ctx, modules)
            _ui_mcp_configs(ctx)
        except GateError as error:
            errors.append({"code": error.code, "detail": error.detail})
    dependency = {}
    if args.case == "AssetReadUi" and args.native_run_id:
        try:
            dependency["native"] = validate_native_gate(
                ctx["project"], args.native_run_id, ctx["binarySha256"]
            )
        except GateError as error:
            errors.append(
                {
                    "code": "NATIVE_DEPENDENCY_" + error.code,
                    "detail": error.detail,
                }
            )
    if args.case == "InstallationReopen" and args.first_use_run_id:
        try:
            dependency["firstUse"] = validate_first_use_gate(
                ctx["project"], args.first_use_run_id, ctx["binarySha256"]
            )
        except GateError as error:
            errors.append(
                {"code": "FIRST_USE_" + error.code, "detail": error.detail}
            )
    ctx["dependency"] = dependency
    registration = (
        ctx["controlDir"] / "Registration.json"
        if ctx.get("controlDir")
        else ctx["runDir"] / "Registration.json"
    )
    ctx["command"] = editor_command(ctx, args.case, registration)
    unique = []
    seen = set()
    for error in errors:
        key = (error.get("code"), error.get("detail"))
        if key not in seen:
            seen.add(key)
            unique.append(error)
    errors = unique
    return ctx, errors


def paths_summary(ctx):
    state = ctx["state"]
    control_case = (
        ctx["case"] in ("AssetReadNative", "AssetReadUi", "EditorControlIdentity")
        or (ctx["case"] == "UiIntegrationPresentation" and ctx["ui"] and ctx["ui"]["client"])
    )
    return {
        "project": str(ctx["project"]),
        "runDirectory": str(ctx["runDir"]),
        "controlDirectory": (
            str(ctx["controlDir"]) if ctx.get("controlDir") else None
        ),
        "report": str(ctx["reportPath"]),
        "evidenceOutput": str(ctx["evidence"]),
        "stateDirectory": str(state),
        "registration": (
            str(ctx["controlDir"] / "Registration.json") if control_case else None
        ),
        "mcpConfigs": (
            [
                str(ctx["controlDir"] / "CodexMcpConfig.json"),
                str(ctx["controlDir"] / "PeerMcpConfig.json"),
            ]
            if control_case
            and ctx["case"] == "UiIntegrationPresentation"
            and ctx["ui"]["client"]
            else []
        ),
        "automationReport": str(ctx["runDir"] / "AutomationReport"),
        "log": str(ctx["runDir"] / "UnrealEditor.log"),
        "globalLayout": str(ctx.get("globalLayoutPath", "")),
        "globalLayoutTemporaryRestore": str(
            ctx.get("globalLayoutTempPath", "")
        ),
    }


def emit(value, code=0):
    json.dump(value, sys.stdout, ensure_ascii=False, indent=2, allow_nan=False)
    sys.stdout.write("\n")
    return code


def dry_run_value(ctx, errors):
    return {
        "format": "NodeForgeInstalledOnlyRunner1",
        "status": "dryRunRejected" if errors else "dryRunReady",
        "dryRun": True,
        "wouldLaunch": False,
        "wouldWrite": paths_summary(ctx) if ctx else {},
        "preflightErrors": errors,
        "command": ctx.get("command") if ctx else [],
        "processQuery": ctx.get("processQuery") if ctx else None,
    }


def _write_preflight_failure(ctx, errors):
    if not ctx or ctx["evidence"].exists():
        return
    ctx["evidence"].mkdir(parents=True, exist_ok=False)
    write_new_json(
        ctx["evidence"] / "Execution.json",
        {
            "format": "NodeForgeInstalledOnlyRunner1",
            "status": "rejectedBeforeLaunch",
            "dryRun": False,
            "case": ctx.get("case"),
            "runId": ctx.get("runId"),
            "project": str(ctx.get("project", "")),
            "pluginDirectory": str(ctx.get("plugin", "")),
            "binarySha256": ctx.get("binarySha256"),
            "preflightErrors": errors,
            "command": ctx.get("command", []),
            "paths": paths_summary(ctx),
            "ueLaunched": False,
        },
    )


def _settings_snapshot(ctx):
    settings = ctx["state"] / "Settings"
    panel = settings / "Panel.json"
    icons = settings / "ClientIcons"
    snapshot = {
        "panelExisted": panel.is_file(),
        "panelBytes": panel.read_bytes() if panel.is_file() else None,
        "panelSha256": sha256_file(panel) if panel.is_file() else None,
        "settingsExisted": settings.exists(),
        "iconsExisted": icons.exists(),
        "iconFiles": {},
        "temporaryState": None,
    }
    if icons.is_dir():
        for path in sorted(icons.rglob("*")):
            if path.is_file() and not path.is_symlink():
                relative = path.relative_to(icons).as_posix()
                snapshot["iconFiles"][relative] = {
                    "bytes": path.read_bytes(),
                    "sha256": sha256_file(path),
                }
    if (
        ctx["case"] == "UiIntegrationPresentation"
        and "-NFUiExampleChecks" in ctx["ui"]["flags"]
        and not panel.is_file()
    ):
        panel.parent.mkdir(parents=True, exist_ok=True)
        with panel.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(PANEL_TEMP_TEXT)
        actual = sha256_file(panel)
        if actual != PANEL_TEMP_SHA256:
            raise GateError("PANEL_TEMP_SHA", actual)
        snapshot["temporaryState"] = {
            "source": PANEL_TEMP_SOURCE,
            "sourceField": "parsed",
            "sha256": actual,
            "bytes": panel.stat().st_size,
        }
    public = {
        "panelExisted": snapshot["panelExisted"],
        "panelSha256": snapshot["panelSha256"],
        "settingsExisted": snapshot["settingsExisted"],
        "iconsExisted": snapshot["iconsExisted"],
        "iconManifest": [
            {"path": key, "sha256": value["sha256"], "bytes": len(value["bytes"])}
            for key, value in sorted(snapshot["iconFiles"].items())
        ],
        "temporaryState": snapshot["temporaryState"],
    }
    write_new_json(ctx["evidence"] / "SettingsBefore.json", public)
    return snapshot


def _remove_path(path):
    path = canonical(path)
    if not path.exists():
        return
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()


def _settings_restore(ctx, snapshot):
    settings = ctx["state"] / "Settings"
    panel = settings / "Panel.json"
    icons = settings / "ClientIcons"
    if not relative_to(panel, ctx["state"]) or not relative_to(icons, ctx["state"]):
        raise GateError("SETTINGS_RESTORE_SCOPE")
    if snapshot["panelExisted"]:
        panel.parent.mkdir(parents=True, exist_ok=True)
        temporary = panel.with_name("Panel.json.batch5-restore")
        if temporary.exists():
            raise GateError("SETTINGS_RESTORE_TEMP")
        with temporary.open("xb") as stream:
            stream.write(snapshot["panelBytes"])
        os.replace(temporary, panel)
    else:
        _remove_path(panel)
    if snapshot["iconsExisted"]:
        _remove_path(icons)
        icons.mkdir(parents=True, exist_ok=False)
        for relative, value in snapshot["iconFiles"].items():
            target = icons / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(value["bytes"])
    else:
        _remove_path(icons)
    if not snapshot["settingsExisted"]:
        try:
            settings.rmdir()
        except OSError:
            pass
    final_panel = sha256_file(panel) if panel.is_file() else None
    final_icons = {}
    if icons.is_dir():
        final_icons = {
            path.relative_to(icons).as_posix(): sha256_file(path)
            for path in icons.rglob("*")
            if path.is_file() and not path.is_symlink()
        }
    expected_icons = {
        key: value["sha256"] for key, value in snapshot["iconFiles"].items()
    }
    if final_panel != snapshot["panelSha256"] or final_icons != expected_icons:
        raise GateError("SETTINGS_RESTORE_RESULT")
    return {
        "status": "passed",
        "panelRestoredAbsent": not snapshot["panelExisted"] and not panel.exists(),
        "panelSha256": final_panel,
        "iconFileCount": len(final_icons),
        "settingsDirectoryWasAbsent": not snapshot["settingsExisted"],
    }


def _client_command(ctx, case, editor_pid):
    script = str(ctx["clientScript"])
    common = [sys.executable, "-I", "-B", script]
    evidence = ctx["evidence"] / "ExternalClient"
    control_dir = ctx.get("controlDir") or ctx["runDir"]
    if case == "AssetReadNative":
        return common + [
            "asset-read-native",
            "--plugin-directory",
            str(ctx["plugin"]),
            "--project",
            str(ctx["project"]),
            "--control-directory",
            str(control_dir),
            "--run-directory",
            str(ctx["runDir"]),
            "--evidence-directory",
            str(evidence),
            "--editor-pid",
            str(editor_pid),
            "--timeout-seconds",
            str(ctx["timeout"]),
        ], evidence
    if case == "AssetReadUi":
        native = (
            ctx["project"].parent
            / "Saved/NodeForge/Reports/InstalledOnly/AssetReadNative/Runs"
            / ctx["nativeRunId"]
            / "NativeChecks.json"
        )
        return common + [
            "asset-read-ui",
            "--plugin-directory",
            str(ctx["plugin"]),
            "--project",
            str(ctx["project"]),
            "--control-directory",
            str(control_dir),
            "--run-directory",
            str(ctx["runDir"]),
            "--evidence-directory",
            str(evidence),
            "--native-report",
            str(native),
            "--ready-path",
            str(ctx["runDir"] / "Ready.json"),
            "--ui-report",
            str(ctx["reportPath"]),
            "--editor-pid",
            str(editor_pid),
            "--timeout-seconds",
            str(ctx["timeout"]),
        ], evidence
    if case == "EditorControlIdentity":
        if ctx.get("controlUi"):
            return common + [
                ctx["controlUi"]["client"],
                "--plugin-directory",
                str(ctx["plugin"]),
                "--project",
                str(ctx["project"]),
                "--control-directory",
                str(control_dir),
                "--run-directory",
                str(ctx["runDir"]),
                "--evidence-directory",
                str(evidence),
                "--ready-path",
                str(ctx["runDir"] / "ClientReady.json"),
                "--test-root",
                str(ctx["repo"]),
                "--fixture-root",
                str(ctx["fixtureRoot"]),
            ] + (
                [
                    "--allocation-file",
                    str(ctx["runDir"] / "Allocation.json"),
                ]
                if ctx.get("allocation")
                else []
            ) + [
                "--editor-pid",
                str(editor_pid),
                "--timeout-seconds",
                str(ctx["timeout"]),
            ], evidence
        wrong_stage = (
            ctx["state"]
            / "Reports/InstalledOnly/EditorControlIdentity/Fixtures/WrongStage/NodeForge"
        )
        return common + [
            "identity",
            "--plugin-directory",
            str(ctx["plugin"]),
            "--project",
            str(ctx["project"]),
            "--control-directory",
            str(control_dir),
            "--run-directory",
            str(ctx["runDir"]),
            "--evidence-directory",
            str(evidence),
            "--ready-path",
            str(ctx["runDir"] / "ClientReady.json"),
            "--wrong-stage",
            str(wrong_stage),
            "--editor-pid",
            str(editor_pid),
            "--timeout-seconds",
            str(ctx["timeout"]),
        ], evidence
    if case == "UiIntegrationPresentation" and ctx["ui"]["client"]:
        return common + [
            "ui-client",
            "--plugin-directory",
            str(ctx["plugin"]),
            "--engine-root",
            str(ctx["engine"]),
            "--project",
            str(ctx["project"]),
            "--control-directory",
            str(control_dir),
            "--run-directory",
            str(ctx["runDir"]),
            "--evidence-directory",
            str(evidence),
            "--report-path",
            str(ctx["reportPath"]),
            "--codex-config",
            str(control_dir / "CodexMcpConfig.json"),
            "--peer-config",
            str(control_dir / "PeerMcpConfig.json"),
            "--editor-pid",
            str(editor_pid),
            "--timeout-seconds",
            str(ctx["timeout"]),
        ], evidence
    return None, evidence


def _run_external_observer(ctx, modules):
    state = {"started": False, "result": None, "error": None}

    def observe(process):
        if state["started"]:
            return
        case = ctx["case"]
        if case not in ("AssetReadNative", "AssetReadUi", "EditorControlIdentity") and not (
            case == "UiIntegrationPresentation" and ctx["ui"]["client"]
        ):
            state["started"] = True
            return
        marker = (
            ctx["runDir"] / "ClientReady.json"
            if case == "EditorControlIdentity"
            else (ctx.get("controlDir") or ctx["runDir"]) / "SessionPublic.json"
        )
        if not marker.is_file():
            return
        loaded_path = ctx["evidence"] / "EditorLoadedModule.json"
        if not loaded_path.is_file():
            return
        loaded = read_json(loaded_path)
        if loaded.get("pid") != process.pid or loaded.get("matchesExpected") is not True:
            raise GateError("LOADED_MODULE_GATE")
        command, client_evidence = _client_command(ctx, case, process.pid)
        if command is None:
            state["started"] = True
            return
        state["started"] = True
        try:
            result = modules["run_guarded"](
                command,
                cwd=ctx["repo"],
                console=ctx["evidence"] / "ExternalClientConsole.txt",
                timeout=max(ctx["timeout"], 60.0),
            )
            state["result"] = {
                "pid": result.pid,
                "exitCode": result.returncode,
                "evidence": str(client_evidence),
            }
            if result.returncode != 0:
                state["error"] = {
                    "code": "EXTERNAL_CLIENT_EXIT",
                    "detail": str(result.returncode),
                }
        except BaseException as error:
            state["result"] = {
                "status": "failed",
                "error": type(error).__name__,
                "code": getattr(error, "code", None),
            }
            raise

    return observe, state


def _observer_completion_error(observer_state):
    error = (observer_state or {}).get("error")
    if error:
        raise GateError(error.get("code", "EXTERNAL_CLIENT"), error.get("detail", ""))


def _start_clipboard_guard(ctx, modules):
    evidence = ctx["evidence"] / "ClipboardGuard"
    stop = ctx["evidence"] / "ClipboardStop.json"
    command = [
        sys.executable,
        "-I",
        "-B",
        str(ctx["clientScript"]),
        "clipboard-guard",
        "--evidence-directory",
        str(evidence),
        "--stop-file",
        str(stop),
        "--report-path",
        str(ctx["reportPath"]),
        "--timeout-seconds",
        str(ctx["timeout"] + 60.0),
    ]
    state = {"result": None, "error": None}

    def work():
        try:
            process = modules["run_guarded"](
                command,
                cwd=ctx["repo"],
                console=ctx["evidence"] / "ClipboardGuardConsole.txt",
                timeout=ctx["timeout"] + 75.0,
            )
            state["result"] = {"pid": process.pid, "exitCode": process.returncode}
        except BaseException as error:
            state["error"] = {"type": type(error).__name__, "code": getattr(error, "code", None)}

    thread = threading.Thread(target=work, daemon=False)
    thread.start()
    ready = evidence / "ClipboardSnapshotReady.json"
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if ready.is_file():
            value = read_json(ready)
            if value.get("status") != "passed":
                raise GateError("CLIPBOARD_SNAPSHOT")
            return thread, evidence, stop, state
        if state["error"]:
            raise GateError("CLIPBOARD_GUARD_START", state["error"]["type"])
        time.sleep(0.1)
    raise GateError("CLIPBOARD_SNAPSHOT_DEADLINE")


def _finish_clipboard_guard(ctx, guard):
    thread, evidence, stop, state = guard
    if not stop.exists():
        write_new_json(stop, {"status": "stop", "requestedAtUtc": time.time()})
    thread.join(timeout=ctx["timeout"] + 90.0)
    result_path = evidence / "ClipboardRestore.json"
    restore = read_json(result_path) if result_path.is_file() else {}
    if thread.is_alive():
        return {
            "status": "failed",
            "reason": "guard remains live",
            "guardProcess": state.get("result"),
        }
    if state["error"]:
        return {"status": "failed", "guardError": state["error"]}
    if restore.get("status") != "passed":
        return {"status": "failed", "restore": restore}
    return {"status": "passed", "restore": restore, "guardProcess": state.get("result")}


def _validate_control_ui_case(ctx, process_ref):
    selected = ctx["controlUi"]
    report = read_json(ctx["reportPath"])
    rows = report.get("checks")
    labels = [row.get("case") for row in rows] if isinstance(rows, list) else []
    required = {
        "ExternalClientBatchFinishedForThisSession",
        selected["completion"],
        "BoundedChannelStopBeforeOwnedEditorExit",
    }
    if (
        report.get("operationStatus") != "passed"
        or report.get("pid") != process_ref.get("pid")
        or report.get("moduleSha256") != ctx["binarySha256"]
        or not isinstance(rows, list)
        or len(rows) != selected["nativeChecks"]
        or any(row.get("passed") is not True for row in rows)
        or not required.issubset(labels)
    ):
        raise GateError("CONTROL_UI_NATIVE_REPORT", ctx["mode"])
    done = read_json(ctx["runDir"] / "ClientDone.json")
    client = read_json(ctx["evidence"] / "ExternalClient/ClientResult.json")
    scan = read_json(
        ctx["evidence"] / "ExternalClient/CredentialFinalScan.json"
    )
    identity = report.get("identity", {})
    stop = read_json(ctx["runDir"] / "StopReceipt.json")
    workers = stop.get("workers")
    if (
        done.get("operationStatus") != "passed"
        or done.get("controlSessionId") != report.get("identity", {}).get(
            "controlSessionId"
        )
        or client.get("status") != "passed"
        or client.get("mode") != ctx["mode"]
        or client.get("nativeChecks") != selected["nativeChecks"]
        or not isinstance(client.get("uiHandshakes"), list)
        or len(client["uiHandshakes"]) != selected["handshakes"]
        or scan.get("status") != "passed"
        or stop.get("state") != "stopped"
        or stop.get("descriptorDeleted") is not True
        or stop.get("controlSessionId")
        != identity.get("controlSessionId")
        or Path(identity.get("sessionFile", "")).exists()
        or not isinstance(workers, list)
        or not workers
        or any(
            worker.get("threadDone") is not True
            or worker.get("pendingIo") is not False
            or worker.get("cancelRequested") != worker.get("cancelCompleted")
            for worker in workers
        )
    ):
        raise GateError("CONTROL_UI_CLIENT_REPORT", ctx["mode"])
    result = {
        "mode": ctx["mode"],
        "nativeChecks": selected["nativeChecks"],
        "uiHandshakes": len(client["uiHandshakes"]),
        "credentialScan": scan,
        "stopReceipt": {
            "state": stop.get("state"),
            "descriptorDeleted": stop.get("descriptorDeleted"),
            "workers": len(workers),
        },
    }
    if selected["boundaryChecks"] is not None:
        boundary = read_json(ctx["runDir"] / "QueryBoundaryDone.json")
        checks = boundary.get("checks")
        if (
            boundary.get("operationStatus") != "passed"
            or not isinstance(checks, list)
            or len(checks) != selected["boundaryChecks"]
            or any(row.get("passed") is not True for row in checks)
            or client.get("boundaryChecks") != selected["boundaryChecks"]
        ):
            raise GateError("CONTROL_UI_QUERY_BOUNDARY")
        result["boundaryChecks"] = len(checks)
    if selected["moduleChecks"] is not None:
        module_path = ctx["runDir"] / (
            "AuxChecks.json"
            if ctx["mode"] == "AuxUi"
            else "BusinessUiChecks.json"
        )
        module = read_json(module_path)
        checks = module.get("checks")
        if (
            module.get("operationStatus") != "passed"
            or not isinstance(checks, list)
            or len(checks) != selected["moduleChecks"]
            or any(row.get("passed") is not True for row in checks)
            or client.get("moduleChecks") != selected["moduleChecks"]
        ):
            raise GateError("CONTROL_UI_MODULE_REPORT", ctx["mode"])
        result["moduleChecks"] = len(checks)
    return result


def _validate_case_report(ctx, process_ref):
    case = ctx["case"]
    report = read_json(ctx["reportPath"])
    result = {"status": "passed", "report": public_ref(ctx["reportPath"]), "checks": {}}
    if case == "AssetReadNative":
        rows = report.get("cases")
        if (
            report.get("status") != "passed"
            or report.get("savedFixtureAssetsCreated") is not False
            or not native_report_rows_valid(rows)
        ):
            raise GateError("ASSET_NATIVE_REPORT")
        result["checks"] = {"caseCount": 40, "testTrueCount": 41}
    elif case == "AssetReadUi":
        rows = report.get("cases")
        labels = [row.get("case") for row in rows] if isinstance(rows, list) else []
        if (
            report.get("status") != "passed"
            or report.get("pid") != process_ref.get("pid")
            or report.get("moduleSha256") != ctx["binarySha256"]
            or not isinstance(rows, list)
            or len(rows) != 15
            or any(row.get("passed") is not True for row in rows)
            or labels != list(ASSET_UI_REPORT_LABELS)
        ):
            raise GateError("ASSET_UI_REPORT")
        result["checks"] = {
            "caseCount": 15,
            "testTrueCount": 16,
            "inspectReport": public_ref(report["inspectReport"]),
            "exportReport": public_ref(report["exportReport"]),
        }
    elif case == "EditorControlIdentity" and ctx.get("controlUi"):
        result["checks"] = _validate_control_ui_case(ctx, process_ref)
    elif case == "EditorControlIdentity":
        rows = report.get("checks")
        identity = report.get("identity") if isinstance(report.get("identity"), dict) else {}
        labels = [row.get("case") for row in rows] if isinstance(rows, list) else []
        client = read_json(ctx["runDir"] / "ClientChecks.json")
        done = read_json(ctx["runDir"] / "ClientDone.json")
        client_rows = client.get("checks")
        client_labels = (
            [row.get("case") for row in client_rows]
            if isinstance(client_rows, list)
            else []
        )
        if (
            report.get("operationStatus") != "passed"
            or report.get("pid") != process_ref.get("pid")
            or report.get("moduleSha256") != ctx["binarySha256"]
            or not isinstance(rows, list)
            or len(rows) != 6
            or labels != list(IDENTITY_REPORT_LABELS)
            or any(row.get("passed") is not True for row in rows)
            or client.get("operationStatus") != "passed"
            or not isinstance(client_rows, list)
            or len(client_rows) != 17
            or client_labels != list(IDENTITY_CLIENT_LABELS)
            or any(row.get("passed") is not True for row in client_rows)
            or done.get("operationStatus") != "passed"
            or done.get("controlSessionId") != identity.get("controlSessionId")
        ):
            raise GateError("IDENTITY_REPORT")
        stop = read_json(ctx["runDir"] / "StopReceipt.json")
        if not identity.get("sessionFile"):
            raise GateError("IDENTITY_SESSION")
        session_file = Path(identity["sessionFile"])
        if (
            stop.get("state") != "stopped"
            or stop.get("descriptorDeleted") is not True
            or not stop.get("workers")
            or session_file.exists()
            or any(
                worker.get("pendingIo")
                or not worker.get("threadDone")
                or worker.get("cancelRequested") != worker.get("cancelCompleted")
                for worker in stop["workers"]
            )
        ):
            raise GateError("IDENTITY_STOP")
        scan = read_json(ctx["evidence"] / "ExternalClient/CredentialFinalScan.json")
        if scan.get("status") != "passed":
            raise GateError("IDENTITY_CREDENTIAL_SCAN")
        result["checks"] = {
            "nativeChecks": 6,
            "externalChecks": 17,
            "sessionStopped": True,
            "credentialScan": scan,
        }
    elif case == "InstallationFirstUse":
        rows = report.get("checks")
        labels = [row.get("case") for row in rows] if isinstance(rows, list) else []
        config = ctx["project"].parent / "Config/NodeForgeInstallation.json"
        if (
            report.get("status") != "passed"
            or not same_path(report.get("project", ""), ctx["project"])
            or report.get("pid") != process_ref.get("pid")
            or report.get("moduleSha256") != ctx["binarySha256"]
            or not isinstance(rows, list)
            or len(rows) != 17
            or labels != list(FIRST_USE_LABELS)
            or any(row.get("passed") is not True for row in rows)
            or not config.is_file()
            or sha256_file(config) != report.get("bindingSha256")
            or not (ctx["runDir"] / "FirstUse.png").is_file()
            or not (ctx["runDir"] / "FunctionalPanel.png").is_file()
        ):
            raise GateError("FIRST_USE_REPORT")
        result["checks"] = {
            "caseCount": 17,
            "testTrueCount": 18,
            "config": public_ref(config),
            "screenshots": [
                public_ref(ctx["runDir"] / "FirstUse.png"),
                public_ref(ctx["runDir"] / "FunctionalPanel.png"),
            ],
        }
    elif case == "InstallationReopen":
        config = ctx["project"].parent / "Config/NodeForgeInstallation.json"
        dependency = ctx["dependency"]["firstUse"]
        if (
            report.get("status") != "passed"
            or report.get("pid") != process_ref.get("pid")
            or report.get("binarySha256") != ctx["binarySha256"]
            or not same_path(report.get("pluginDirectory", ""), ctx["plugin"])
            or not config.is_file()
            or sha256_file(config) != report.get("bindingSha256")
            or report.get("bindingSha256") != dependency["bindingSha256"]
        ):
            raise GateError("REOPEN_REPORT")
        result["checks"] = {
            "bindingUnchanged": True,
            "firstUsePid": dependency["firstUsePid"],
            "reopenPid": report.get("pid"),
        }
    elif case == "UiIntegrationPresentation":
        rows = report.get("checks")
        if (
            report.get("status") != "passed"
            or report.get("pid") != process_ref.get("pid")
            or report.get("binarySha256") != ctx["binarySha256"]
            or not isinstance(rows, list)
            or len(rows) != ctx["ui"]["rows"]
            or any(row.get("passed") is not True for row in rows)
        ):
            raise GateError("UI_REPORT")
        result["checks"] = {
            "mode": ctx["mode"],
            "reportRows": len(rows),
        }
        if ctx["ui"]["client"]:
            connected = read_json(ctx["evidence"] / "ExternalClient/ClientsConnected.json")
            peer = read_json(ctx["evidence"] / "ExternalClient/PeerSurvived.json")
            scan = read_json(ctx["evidence"] / "ExternalClient/CredentialFinalScan.json")
            if (
                connected.get("status") != "passed"
                or connected.get("clients") != ["codex", "NodeForgeUiPeer"]
                or peer.get("status") != "passed"
                or scan.get("status") != "passed"
            ):
                raise GateError("UI_CLIENT_REPORT")
            result["checks"]["clients"] = connected
            result["checks"]["peer"] = peer
            result["checks"]["credentialScan"] = scan
    credential_key = (
        "UiIntegrationPresentation:Client"
        if case == "UiIntegrationPresentation" and ctx["ui"]["client"]
        else (
            "EditorControlIdentity:" + ctx["mode"]
            if case == "EditorControlIdentity" and ctx.get("controlUi")
            else case
        )
    )
    if credential_key in CREDENTIAL_CASES:
        scan = read_json(ctx["evidence"] / "ExternalClient/CredentialFinalScan.json")
        if scan.get("status") != "passed":
            raise GateError("CREDENTIAL_FINAL_SCAN")
        result["checks"]["credentialScan"] = scan
    return result


def _write_runner_record(ctx, status, process_ref, validation, error=None):
    path = ctx["runDir"] / "RunnerRecord.json"
    value = {
        "format": "NodeForgeInstalledOnlyRunnerRecord1",
        "case": ctx["case"],
        "mode": ctx["mode"],
        "runId": ctx["runId"],
        "status": status,
        "project": str(ctx["project"]),
        "pluginDirectory": str(ctx["plugin"]),
        "binarySha256": ctx["binarySha256"],
        "controlDirectory": (
            str(ctx["controlDir"]) if ctx.get("controlDir") else None
        ),
        "editorPid": process_ref.get("pid"),
        "editorProcessStart": process_ref.get("processStart"),
        "startedAtUtc": process_ref.get("startedAtUtc"),
        "finishedAtUtc": process_ref.get("finishedAtUtc"),
        "exitCode": process_ref.get("exitCode"),
        "report": validation.get("report"),
        "globalLayoutBefore": ctx.get("globalLayoutBefore"),
        "globalLayoutRestore": ctx.get("globalLayoutRestore"),
        "bindingSha256": (
            validation.get("checks", {}).get("config", {}).get("sha256")
            if ctx["case"] == "InstallationFirstUse"
            else None
        ),
    }
    if error:
        value["error"] = error
    write_new_json(path, value)
    return path


def _copy_product_run(ctx):
    target = ctx["evidence"] / "ProductRun"
    shutil.copytree(ctx["runDir"], target, copy_function=shutil.copy2)
    manifest = []
    for path in sorted(target.rglob("*")):
        if path.is_file():
            manifest.append(
                {
                    "path": path.relative_to(target).as_posix(),
                    "sha256": sha256_file(path),
                    "bytes": path.stat().st_size,
                }
            )
    write_new_json(ctx["evidence"] / "ProductRunFiles.json", {"files": manifest})
    return manifest


def _copy_product_control(ctx):
    control_dir = ctx.get("controlDir")
    if not control_dir or canonical(control_dir) == canonical(ctx["runDir"]):
        return []
    target = ctx["evidence"] / "ProductControl"
    shutil.copytree(control_dir, target, copy_function=shutil.copy2)
    manifest = []
    for path in sorted(target.rglob("*")):
        if path.is_file():
            manifest.append(
                {
                    "path": path.relative_to(target).as_posix(),
                    "sha256": sha256_file(path),
                    "bytes": path.stat().st_size,
                }
            )
    write_new_json(
        ctx["evidence"] / "ProductControlFiles.json", {"files": manifest}
    )
    return manifest


def _process_public(ctx):
    started_path = ctx["evidence"] / "EditorStarted.json"
    exit_path = ctx["evidence"] / "EditorExit.json"
    failed_terminal_path = ctx["evidence"] / "EditorFailedTerminal.json"
    loaded_path = ctx["evidence"] / "EditorLoadedModule.json"
    started = read_json(started_path) if started_path.is_file() else {}
    if exit_path.is_file():
        ended = read_json(exit_path)
    elif failed_terminal_path.is_file():
        ended = read_json(failed_terminal_path)
    else:
        ended = {}
    loaded = read_json(loaded_path) if loaded_path.is_file() else {}
    return {
        "pid": started.get("pid"),
        "startedAtUtc": started.get("startedAtUtc"),
        "processStart": started.get("processIdentity", {}).get("createdTicks"),
        "exitCode": ended.get("exitCode"),
        "finishedAtUtc": ended.get("finishedAtUtc"),
        "terminatedByRunner": ended.get("terminatedByRunner"),
        "actualLoadedModule": loaded,
    }


def execute(ctx):
    ctx["evidence"].mkdir(parents=True, exist_ok=False)
    ctx["runDir"].mkdir(parents=True, exist_ok=False)
    if ctx.get("allocation"):
        write_new_json(ctx["runDir"] / "Allocation.json", ctx["allocation"])
    control_dir = ctx.get("controlDir")
    if control_dir is not None and canonical(control_dir) != canonical(ctx["runDir"]):
        control_dir.mkdir(parents=True, exist_ok=False)
    registration = (
        control_dir / "Registration.json"
        if control_dir is not None
        else ctx["runDir"] / "Registration.json"
    )
    control_case = (
        ctx["case"] in ("AssetReadNative", "AssetReadUi", "EditorControlIdentity")
        or (ctx["case"] == "UiIntegrationPresentation" and ctx["ui"]["client"])
    )
    if control_case:
        write_new_json(
            registration,
            {
                "project": ctx["project"].as_posix(),
                "pluginDirectory": str(ctx["plugin"]),
                "binarySha256": ctx["binarySha256"],
                "reportDirectory": str(control_dir or ctx["runDir"]),
            },
        )
    settings_snapshot = None
    if ctx["case"] == "UiIntegrationPresentation" and ctx["ui"]["settings"]:
        settings_snapshot = _settings_snapshot(ctx)
    modules = bootstrap_installed(ctx["plugin"])
    if (
        ctx["case"] == "UiIntegrationPresentation"
        and ctx["ui"]["client"]
    ):
        if "aiInstallation" not in ctx:
            ctx["aiInstallation"] = _ui_client_installation(ctx, modules)
        for path, value in _ui_mcp_configs(ctx):
            write_new_json(path, value)
    guard = None
    clipboard = None
    process_error = None
    owned_close = None
    clipboard_error = None
    process_ref = {}
    observer_state = None
    layout_snapshot = None
    layout_before = None
    layout_restore = None
    layout_error = None
    editor_process_exit = None
    try:
        layout_snapshot = snapshot_global_layout(ctx["globalLayoutPath"])
        layout_before = global_layout_before_public(layout_snapshot)
        write_new_json(
            ctx["evidence"] / "GlobalLayoutBefore.json",
            layout_before,
        )
        if ctx["case"] == "UiIntegrationPresentation" and ctx["ui"]["clipboard"]:
            guard = _start_clipboard_guard(ctx, modules)
        observer, observer_state = _run_external_observer(ctx, modules)
        process = modules["run_guarded"](
            ctx["command"],
            cwd=ctx["project"].parent,
            console=ctx["evidence"] / "EditorConsole.txt",
            timeout=ctx["timeout"],
            expected_module=ctx["binary"],
            observer=observer if ctx["case"] in (
                "AssetReadNative",
                "AssetReadUi",
                "EditorControlIdentity",
            ) or (ctx["case"] == "UiIntegrationPresentation" and ctx["ui"]["client"])
            else None,
        )
        process_ref = _process_public(ctx)
        process_ref["exitCode"] = process.returncode
        ctx["observerState"] = observer_state
    except BaseException as error:
        process_error = {
            "type": type(error).__name__,
            "message": str(error),
            "code": getattr(error, "code", None),
        }
        pending_process = getattr(error, "process", None)
        if (
            pending_process is not None
            and ctx["case"] == "EditorControlIdentity"
            and ctx["mode"] in ("QueryUi", "AuxUi", "BusinessUi")
            and (observer_state or {}).get("started")
        ):
            try:
                owned_close = request_owned_editor_close(
                    pending_process, ctx, modules["process_identity"]
                )
            except BaseException as close_error:
                owned_close = {
                    "format": "NodeForgeOwnedEditorClose1",
                    "status": "failed",
                    "reason": "closeRequestRaised",
                    "error": type(close_error).__name__,
                }
            ctx["ownedEditorClose"] = owned_close
            write_new_json(
                ctx["evidence"] / "OwnedEditorClose.json", owned_close
            )
        process_ref = _process_public(ctx)
        process_ref["ownedEditorClose"] = owned_close
    finally:
        try:
            if guard is not None:
                clipboard = _finish_clipboard_guard(ctx, guard)
        except BaseException as error:
            clipboard_error = {
                "type": type(error).__name__,
                "message": str(error),
                "code": getattr(error, "code", None),
            }
        if layout_snapshot is not None:
            try:
                editor_process_exit = wait_for_owned_process_exit(
                    process_ref.get("pid"),
                    process_ref.get("processStart"),
                    modules["process_identity"],
                    attempts=(
                        OWNED_EDITOR_CLOSE_EXIT_ATTEMPTS
                        if (owned_close or {}).get("requestPosted")
                        else None
                    ),
                )
                if editor_process_exit.get("status") == "failed":
                    after_run = inspect_global_layout(layout_snapshot)
                    try:
                        temporary_preservation = preserve_global_layout_temp(
                            layout_snapshot
                        )
                    except BaseException as error:
                        temporary_preservation = {
                            "needed": layout_snapshot["existed"],
                            "written": False,
                            "temporaryPath": layout_snapshot["temporaryPath"],
                            "error": {
                                "type": type(error).__name__,
                                "code": getattr(
                                    error,
                                    "code",
                                    "GLOBAL_LAYOUT_RESTORE_TEMP_WRITE",
                                ),
                            },
                        }
                    layout_restore = {
                        "format": "NodeForgeGlobalLayoutRestore1",
                        "status": "failed",
                        "path": layout_snapshot["path"],
                        "before": {
                            "existed": layout_snapshot["existed"],
                            "sha256": layout_snapshot["sha256"],
                            "bytes": layout_snapshot["size"],
                        },
                        "afterRun": after_run,
                        "ueChanged": after_run["ueChanged"],
                        "directoryIniChanges": _ini_inventory_changes(
                            layout_snapshot["directoryIniFiles"],
                            after_run["directoryIniFiles"],
                        ),
                        "temporaryRestorePath": layout_snapshot["temporaryPath"],
                        "restoreAttempts": 0,
                        "restoreMethod": None,
                        "restored": False,
                        "afterRestore": None,
                        "temporaryPreservation": temporary_preservation,
                        "editorProcessExit": editor_process_exit,
                        "error": {
                            "type": "GateError",
                            "code": "GLOBAL_LAYOUT_PROCESS_ALIVE",
                            "detail": str(process_ref.get("pid")),
                        },
                    }
                else:
                    layout_restore = restore_global_layout(layout_snapshot)
                    layout_restore["editorProcessExit"] = editor_process_exit
                write_new_json(
                    ctx["evidence"] / "GlobalLayoutRestore.json",
                    layout_restore,
                )
                layout_error = global_layout_restore_error(layout_restore)
            except BaseException as error:
                layout_error = {
                    "type": type(error).__name__,
                    "code": getattr(error, "code", "GLOBAL_LAYOUT_RESTORE"),
                    "detail": str(error),
                }
                if layout_restore is None:
                    layout_restore = {
                        "format": "NodeForgeGlobalLayoutRestore1",
                        "status": "failed",
                        "path": layout_snapshot["path"],
                        "before": {
                            "existed": layout_snapshot["existed"],
                            "sha256": layout_snapshot["sha256"],
                            "bytes": layout_snapshot["size"],
                        },
                        "afterRun": None,
                        "ueChanged": None,
                        "directoryIniChanges": None,
                        "temporaryRestorePath": layout_snapshot["temporaryPath"],
                        "restoreAttempts": 0,
                        "restoreMethod": None,
                        "restored": False,
                        "afterRestore": None,
                        "error": layout_error,
                    }
                restore_path = ctx["evidence"] / "GlobalLayoutRestore.json"
                if not restore_path.exists():
                    try:
                        write_new_json(restore_path, layout_restore)
                    except BaseException as write_error:
                        layout_error["reportWriteError"] = type(write_error).__name__
    if clipboard_error is not None and process_error is None:
        process_error = {
            **clipboard_error,
            "code": clipboard_error.get("code") or "CLIPBOARD_RESTORE",
        }
    if layout_error is not None:
        if process_error is None:
            process_error = {
                "type": layout_error.get("type", "GateError"),
                "message": layout_error.get("detail", ""),
                "code": layout_error.get("code", "GLOBAL_LAYOUT_RESTORE"),
            }
        else:
            process_error["globalLayoutRestore"] = layout_error
    validation = {"status": "failed", "error": process_error}
    settings_restore = None
    overall = False
    try:
        if process_error:
            raise GateError(
                process_error.get("code") or "EDITOR_PROCESS",
                process_error["type"],
            )
        if clipboard is not None and clipboard.get("status") != "passed":
            raise GateError("CLIPBOARD_RESTORE")
        loaded = process_ref.get("actualLoadedModule", {})
        if (
            process_ref.get("exitCode") != 0
            or process_ref.get("terminatedByRunner") is not False
            or loaded.get("pid") != process_ref.get("pid")
            or loaded.get("matchesExpected") is not True
            or loaded.get("diskFileSha256") != ctx["binarySha256"]
        ):
            raise GateError("EDITOR_TERMINAL")
        _observer_completion_error(ctx.get("observerState"))
        validation = _validate_case_report(ctx, process_ref)
        if ctx["case"] == "InstallationReopen":
            if validation["checks"]["reopenPid"] == validation["checks"]["firstUsePid"]:
                raise GateError("REOPEN_PID_REUSED")
        if ctx["case"] == "UiIntegrationPresentation" and ctx["ui"]["settings"]:
            settings_restore = _settings_restore(ctx, settings_snapshot)
            write_new_json(ctx["evidence"] / "SettingsRestore.json", settings_restore)
        overall = True
    except GateError as error:
        validation = {
            "status": "failed",
            "error": {"code": error.code, "detail": error.detail},
            "report": validation.get("report"),
        }
        if ctx["case"] == "UiIntegrationPresentation" and ctx["ui"]["settings"]:
            try:
                current = {}
                for path in sorted((ctx["state"] / "Settings").rglob("*")):
                    if path.is_file() and not path.is_symlink():
                        current[path.relative_to(ctx["state"] / "Settings").as_posix()] = {
                            "sha256": sha256_file(path),
                            "bytes": path.stat().st_size,
                        }
                write_new_json(
                    ctx["evidence"] / "SettingsPreservedAfterFailure.json",
                    {"status": "preserved", "files": current},
                )
            except OSError:
                pass
    ctx["globalLayoutBefore"] = layout_before
    ctx["globalLayoutRestore"] = layout_restore
    record_path = None
    try:
        record_path = _write_runner_record(
            ctx,
            "passed" if overall else "failed",
            process_ref,
            validation,
            None if overall else validation.get("error"),
        )
    except FileExistsError:
        record_path = ctx["runDir"] / "RunnerRecord.json"
    product_files = []
    product_control_files = []
    try:
        product_files = _copy_product_run(ctx)
        product_control_files = _copy_product_control(ctx)
    except OSError as error:
        overall = False
        validation = {
            "status": "failed",
            "error": {"code": "EVIDENCE_COPY", "detail": type(error).__name__},
        }
    execution = {
        "format": "NodeForgeInstalledOnlyRunner1",
        "status": "passed" if overall else "failed",
        "dryRun": False,
        "case": ctx["case"],
        "mode": ctx["mode"],
        "runId": ctx["runId"],
        "project": str(ctx["project"]),
        "pluginDirectory": str(ctx["plugin"]),
        "binarySha256": ctx["binarySha256"],
        "command": ctx["command"],
        "timeoutSeconds": ctx["timeout"],
        "process": process_ref,
        "ownedEditorClose": owned_close,
        "observer": ctx.get("observerState"),
        "clipboard": clipboard,
        "settingsRestore": settings_restore,
        "globalLayoutBefore": layout_before,
        "globalLayoutRestore": layout_restore,
        "globalLayoutRestoreError": layout_error,
        "dependency": ctx.get("dependency"),
        "validation": validation,
        "runnerRecord": public_ref(record_path) if record_path and record_path.is_file() else None,
        "productFiles": product_files,
        "productControlFiles": product_control_files,
        "paths": paths_summary(ctx),
        "ueStarted": (ctx["evidence"] / "EditorStarted.json").is_file(),
        "terminatedByRunner": process_ref.get("terminatedByRunner"),
    }
    credential_key = (
        "UiIntegrationPresentation:Client"
        if ctx["case"] == "UiIntegrationPresentation" and ctx["ui"]["client"]
        else (
            "EditorControlIdentity:" + ctx["mode"]
            if ctx["case"] == "EditorControlIdentity" and ctx.get("controlUi")
            else ctx["case"]
        )
    )
    if credential_key not in CREDENTIAL_CASES:
        write_new_json(
            ctx["evidence"] / "CredentialScan.json",
            {
                "status": "notApplicable",
                "credentialLoaded": False,
                "reason": "No private session credential is loaded by this mode.",
            },
        )
    write_new_json(ctx["evidence"] / "Execution.json", execution)
    return execution


def parser():
    value = argparse.ArgumentParser(
        description=(
            "Run exactly one InstalledOnly Batch 5 case in one owned GUI UE process. "
            "Dry-run is read-only and never creates directories or launches UE."
        )
    )
    value.add_argument("--case", required=True)
    value.add_argument("--project", required=True, help="path to the .uproject file")
    value.add_argument("--plugin-directory", required=True)
    value.add_argument("--engine-root", required=True)
    value.add_argument("--run-id", required=True)
    value.add_argument("--timeout-seconds", type=float)
    value.add_argument("--mode")
    value.add_argument("--allow-unbound", action="store_true")
    value.add_argument("--native-run-id")
    value.add_argument("--first-use-run-id")
    value.add_argument("--evidence-output", required=True)
    value.add_argument("--installation-receipt", required=True)
    value.add_argument("--dry-run", action="store_true")
    return value


def main(argv=None):
    args = parser().parse_args(argv)
    if (
        args.timeout_seconds is None
        and args.case == "EditorControlIdentity"
        and args.mode in CONTROL_UI_MODES
    ):
        args.timeout_seconds = 900.0
    elif (
        args.timeout_seconds is None
        and args.case == "UiIntegrationPresentation"
        and args.mode == "Client"
    ):
        args.timeout_seconds = 420.0
    elif args.timeout_seconds is None and args.case in TIMEOUTS:
        args.timeout_seconds = TIMEOUTS[args.case]
    elif args.timeout_seconds is None:
        args.timeout_seconds = 300.0
    if not args.dry_run and not sys.flags.isolated:
        return emit(
            {
                "status": "rejected",
                "error": "RunInstalledOnly requires the installed runtime with Python -I",
            },
            2,
        )
    try:
        modules = bootstrap_installed(args.plugin_directory)
    except BaseException as error:
        value = {
            "status": "rejectedBeforeLaunch",
            "dryRun": args.dry_run,
            "error": {"type": type(error).__name__, "code": getattr(error, "code", None)},
        }
        return emit(value, 1)
    ctx, errors = collect_preflight(args, modules)
    if ctx:
        ctx["case"] = args.case
    if errors or args.dry_run:
        if ctx:
            ctx["case"] = args.case
        if args.dry_run:
            return emit(dry_run_value(ctx, errors), 0 if not errors else 1)
        _write_preflight_failure(ctx, errors)
        return emit(
            {
                "status": "rejectedBeforeLaunch",
                "dryRun": False,
                "preflightErrors": errors,
                "ueLaunched": False,
            },
            1,
        )
    ctx["case"] = args.case
    try:
        result = execute(ctx)
    except BaseException as error:
        if ctx["evidence"].is_dir() and not (ctx["evidence"] / "Execution.json").exists():
            write_new_json(
                ctx["evidence"] / "Execution.json",
                {
                    "format": "NodeForgeInstalledOnlyRunner1",
                    "status": "failed",
                    "case": args.case,
                    "runId": args.run_id,
                    "error": {
                        "type": type(error).__name__,
                        "message": str(error),
                        "code": getattr(error, "code", None),
                    },
                    "ueStarted": (ctx["evidence"] / "EditorStarted.json").is_file(),
                },
            )
        return emit(
            {
                "status": "failed",
                "case": args.case,
                "runId": args.run_id,
                "error": {
                    "type": type(error).__name__,
                    "message": str(error),
                    "code": getattr(error, "code", None),
                },
            },
            1,
        )
    return emit(result, 0 if result.get("status") == "passed" else 1)


if __name__ == "__main__":
    sys.exit(main())
