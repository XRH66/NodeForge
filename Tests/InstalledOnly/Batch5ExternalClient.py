#!/usr/bin/env python3
"""External clients used by the InstalledOnly Batch 5 runner.

The module imports only the installed NodeForge scripts and the installed MCP
runtime. It never accepts, prints, or persists a credential.
"""

import argparse
import asyncio
import copy
import contextlib
import ctypes
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path
from types import SimpleNamespace


API = "1.0"
PROFILE = "nodeforge.editor.v1"
IDENTITY_LABELS = (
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
CONTROL_UI_CASES = {
    "AuxUi": (
        "PasteValid",
        "PasteReject",
        "FileCancel",
        "RulesMaterial",
        "CopyReadOnly",
        "CopyReport",
        "BusyButtons",
        "Locate",
        "OpenAsset",
        "StaleAssets",
    ),
    "BusinessUi": (
        "EmptyExport",
        "Catalog",
        "InspectNegative",
        "Prepare",
        "CopyGenerate",
        "Relayout",
        "Export",
        "Preview",
        "InvalidPreview",
        "InvalidPrepare",
    ),
}
CONTROL_UI_NATIVE_CHECKS = {"QueryUi": 77, "AuxUi": 112, "BusinessUi": 108}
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
ACTIVE_EDITOR_OPERATIONS = {
    "operations.describe",
    "session.hello",
    "editor.getState",
    "draft.get",
    "draft.loadFile",
    "draft.replace",
    "draft.restore",
    "draft.prepareCopy",
    "graphs.preview",
    "graphs.preflight",
    "graphs.generate",
    "rules.query",
    "catalog.get",
    "resources.inspect",
    "resources.query",
    "graphs.export",
    "calls.releaseCompleted",
    "calls.get",
    "control.disable",
}
QUERY_SERVER_REJECTIONS = (
    ("MissingQuery", "rules.query", {"assetKind": "Material"}),
    (
        "WrongQueryType",
        "rules.query",
        {"assetKind": "Material", "query": 1},
    ),
    ("CatalogExtra", "catalog.get", {"unexpected": "value"}),
)
QUERY_PRE_BOUNDARY_QUERIES = (
    ("Catalog", "catalog.get", None),
    (
        "MaterialRules",
        "rules.query",
        {"assetKind": "Material", "query": "VectorParameter ScalarParameter"},
    ),
    (
        "BlueprintRules",
        "rules.query",
        {
            "assetKind": "Blueprint",
            "query": "ReceiveBeginPlay Concat_StrStr PrintString",
        },
    ),
    ("EmptyRules", "rules.query", {"assetKind": "Material", "query": ""}),
)
QUERY_REJECTION_QUERIES = (
    ("InvalidKind", "rules.query", {"assetKind": "material", "query": ""}),
    ("LongQuery", "rules.query", {"assetKind": "Material", "query": "x" * 257}),
    (
        "NineTerms",
        "rules.query",
        {"assetKind": "Material", "query": "a b c d e f g h i"},
    ),
    (
        "NoMatch",
        "rules.query",
        {"assetKind": "Material", "query": "NFDefinitelyMissingIdentity"},
    ),
)
QUERY_BOUNDARY_FIELDS = (
    "controlSessionId",
    "GraphRules",
    "GraphCatalog",
    "CopyFlat",
    "CopySubdirectory",
)
QUERY_PARITY_ROWS = {
    "OwnedLiveIdentity",
    "ExactMethodDiscovery",
    "NewMethodSchemas",
    "MissingQueryServerRejected",
    "WrongQueryTypeServerRejected",
    "CatalogExtraServerRejected",
    "FullDigestAndFamily",
    "MaterialFixedIdentities",
    "BlueprintFixedIdentities",
    "NativeQueryPathCopyBoundaries",
    "FlatPreflightAccepted",
    "MaterialRealPreflight",
    "BlueprintRealPreflight",
    "MaterialAllocatedTargetFree",
    "BlueprintAllocatedTargetFree",
    "MaterialExactGeneratedAsset",
    "BlueprintExactGeneratedAsset",
    "MaterialSavedRequestReceipt",
    "BlueprintSavedRequestReceipt",
    "MaterialGenerateCallStable",
    "BlueprintGenerateCallStable",
    "MaterialSavedSuccessPreserved",
    "BlueprintSavedSuccessPreserved",
    "OccupiedTargetRefusesWithoutAssetChange",
    "CaseFoldOccupiedTargetRefusesWithoutAssetChange",
    "CrossDirectoryRequestRefusesWithoutAssetChange",
    "QueryRulesRealUiSharedQuery",
    "QueryCatalogRealUiSharedQuery",
    "QueryRulesCheckAccepted",
    "QueryCatalogCheckAccepted",
    "OriginalFourCommandletMethods",
    "MaterialIndependentVerify",
    "BlueprintIndependentVerify",
}


class ClientError(Exception):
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


def project_directory(project):
    return Path(project).resolve().parent


def read_json(path, limit=4 * 1024 * 1024):
    path = Path(path)
    if not path.is_file() or path.stat().st_size <= 0 or path.stat().st_size > limit:
        raise ClientError("CLIENT_JSON_FILE", str(path))
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ClientError("CLIENT_JSON_READ", type(error).__name__) from error
    if not isinstance(value, dict):
        raise ClientError("CLIENT_JSON_OBJECT", str(path))
    return value


def _contains_secret(value, secret):
    if isinstance(value, str):
        return secret in value
    if isinstance(value, dict):
        return any(_contains_secret(key, secret) or _contains_secret(item, secret)
                   for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return any(_contains_secret(item, secret) for item in value)
    return False


def write_new_json(path, value, secret=None):
    path = Path(path)
    if secret and _contains_secret(value, secret):
        raise ClientError("CLIENT_SECRET_LEAK_REJECTED", path.name)
    text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(text)


def public_ref(path):
    path = Path(path)
    return {
        "path": str(path),
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
    }


def scan_for_secret(roots, secret):
    if not isinstance(secret, str) or not secret:
        raise ClientError("CLIENT_SCAN_SECRET")
    marker = secret.encode("utf-8")
    leaked = []
    scanned = 0
    for root in roots:
        root = Path(root)
        if not root.exists():
            continue
        candidates = [root] if root.is_file() else sorted(root.rglob("*"))
        for path in candidates:
            if not path.is_file() or path.is_symlink():
                continue
            if path.resolve().is_relative_to(root.resolve()) is False:
                continue
            scanned += 1
            try:
                if marker in path.read_bytes():
                    leaked.append(str(path))
            except OSError as error:
                raise ClientError("CLIENT_SCAN_READ", type(error).__name__) from error
    return {
        "status": "passed" if not leaked else "failed",
        "credentialLoaded": True,
        "scannedFileCount": scanned,
        "leakedFiles": leaked,
    }


def wait_for_json(path, timeout, validator=None):
    path = Path(path)
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        if path.is_file():
            try:
                value = read_json(path)
                if validator is None or validator(value):
                    return value
            except ClientError as error:
                last = error.code
        time.sleep(0.1)
    raise ClientError("CLIENT_JSON_DEADLINE", (str(path) + " " + (last or "")).strip())


def wait_for_file(path, timeout):
    path = Path(path)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.is_file():
            return path
        time.sleep(0.1)
    raise ClientError("CLIENT_FILE_DEADLINE", str(path))


def wait_owned_process_exit(pid, process_start, timeout, process_identity_fn=None):
    if process_identity_fn is None:
        from RunProcessGuard import process_identity as process_identity_fn
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        identity = process_identity_fn(pid)
        if identity.get("state") in ("absent", "exited"):
            return identity
        if (identity.get("state") == "running"
                and identity.get("createdTicks") not in (None, process_start)):
            return {**identity, "state": "pidReused"}
        time.sleep(0.2)
    raise ClientError("CLIENT_EDITOR_EXIT_DEADLINE", str(pid))


def bootstrap_installed(plugin_directory):
    plugin = Path(plugin_directory).resolve()
    scripts = plugin / "Scripts"
    runtime = plugin / "Tools/NodeForgeMcp/Runtime"
    site_packages = runtime / "Lib/site-packages"
    if Path(sys.executable).resolve() != (runtime / "python.exe").resolve():
        raise ClientError("CLIENT_RUNTIME_PYTHON", str(runtime / "python.exe"))
    for required in (
        scripts / "RunProcessGuard.py",
        scripts / "NodeForgeEditorTransport.py",
        scripts / "NodeForgeControl.py",
        scripts / "NodeForgeMcp.py",
        runtime / "python.exe",
        site_packages / "mcp",
    ):
        if not required.exists():
            raise ClientError("CLIENT_INSTALL_FILE", str(required))
    for value in (runtime, site_packages, scripts):
        text = str(value)
        if text not in sys.path:
            sys.path.insert(0, text)
    return plugin


def formal_modules(plugin):
    from NodeForgeEditorTransport import Session, TransportError, Windows
    from RunProcessGuard import process_identity

    control_path = plugin / "Scripts/NodeForgeControl.py"
    transport_path = plugin / "Scripts/NodeForgeEditorTransport.py"
    if Path(sys.modules["NodeForgeEditorTransport"].__file__).resolve() != transport_path.resolve():
        raise ClientError("CLIENT_TRANSPORT_PATH")
    return {
        "Session": Session,
        "TransportError": TransportError,
        "Windows": Windows,
        "process_identity": process_identity,
        "control_path": control_path,
    }


def mcp_server_parameters(plugin, config):
    from mcp import StdioServerParameters

    plugin = Path(plugin).resolve()
    config = Path(config).resolve()
    return StdioServerParameters(
        command=str(plugin / "Tools/NodeForgeMcp/Runtime/python.exe"),
        args=[str(plugin / "Scripts/NodeForgeMcp.py"), "--config", str(config)],
        cwd=str(plugin),
        env={**os.environ, "PYTHONHOME": "", "PYTHONPATH": ""},
    )


def session_args(public, project, plugin, timeout):
    return SimpleNamespace(
        session_file=public["sessionFile"],
        project=str(Path(project).resolve()),
        plugin_directory=str(Path(plugin).resolve()),
        timeout_seconds=max(1.0, timeout),
    )


def wait_public_identity(run_directory, plugin, project, editor_pid, timeout):
    path = Path(run_directory) / "SessionPublic.json"
    public = wait_for_json(
        path,
        timeout,
        lambda value: (
            value.get("pid") == editor_pid
            and Path(value.get("project", "")).resolve() == Path(project).resolve()
            and Path(value.get("module", "")).resolve()
            == (Path(plugin) / "Binaries/Win64/UnrealEditor-NodeForgeEditor.dll").resolve()
            and re.fullmatch(r"[0-9a-f]{32}", value.get("controlSessionId", "")) is not None
        ),
    )
    return public


def call_query(session, definitions, operation, arguments, call_id, revision):
    matches = [item for item in definitions if item.get("name") == operation]
    if len(matches) != 1 or matches[0].get("dispatch") == "handshake":
        raise ClientError("CLIENT_OPERATION", operation)
    definition = matches[0]
    expected_revision = revision if definition.get("expectedDraftRevisionRequired") else None
    response = session.request(operation, arguments, call_id, expected_revision)
    if "error" in response:
        raise ClientError("CLIENT_RPC_REJECTED", operation)
    value = response.get("result")
    if not isinstance(value, dict):
        raise ClientError("CLIENT_RPC_RESULT", operation)
    query = 0
    polled = False
    while value.get("state") in ("accepted", "queued", "running"):
        polled = True
        query += 1
        response = session.request(
            "calls.get",
            {"callId": call_id},
            "Query" + str(query),
        )
        if "error" in response or not isinstance(response.get("result"), dict):
            raise ClientError("CLIENT_CALL_QUERY", operation)
        value = response["result"]
        time.sleep(min(0.25, 0.05 * query))
    if polled:
        if value.get("callId") not in (None, call_id):
            raise ClientError("CLIENT_CALL_ID", operation)
        if value.get("controlSessionId") not in (None, session.data["controlSessionId"]):
            raise ClientError("CLIENT_SESSION_ID", operation)
        if value.get("state") != "completed" or value.get("cliExitCode", 0) != 0:
            raise ClientError("CLIENT_CALL_FAILED", operation)
    return value


def operation_definitions(session):
    response = session.request("operations.describe", {}, "Describe-1")
    if "error" in response:
        raise ClientError("CLIENT_DESCRIBE_REJECTED")
    description = response.get("result")
    if not isinstance(description, dict) or description.get("host") != "activeEditor":
        raise ClientError("CLIENT_DESCRIBE")
    if description.get("identity") != session.data:
        raise ClientError("CLIENT_DESCRIBE_IDENTITY")
    operations = description.get("operations")
    if not isinstance(operations, list) or not operations:
        raise ClientError("CLIENT_OPERATIONS")
    return description, operations


def current_revision(session, definitions):
    value = call_query(session, definitions, "draft.get", {}, "Draft-Base", None)
    payload = value.get("result", value)
    revision = payload.get("draftRevision") if isinstance(payload, dict) else None
    if isinstance(revision, bool) or not isinstance(revision, (int, str)):
        raise ClientError("CLIENT_DRAFT_REVISION")
    return str(revision)


def native_payload(record, operation, plugin_sha, expected_pid):
    if not isinstance(record, dict):
        raise ClientError("CLIENT_CALL_RECORD", operation)
    payload = record.get("result")
    if not isinstance(payload, dict):
        raise ClientError("CLIENT_CALL_PAYLOAD", operation)
    reference = payload.get("nativeReport")
    if not isinstance(reference, dict):
        raise ClientError("CLIENT_NATIVE_REPORT", operation)
    path = Path(reference.get("path", ""))
    if not path.is_file() or reference.get("sha256") != sha256_file(path):
        raise ClientError("CLIENT_NATIVE_REPORT_SHA", operation)
    if type(reference.get("bytes")) is not int or reference["bytes"] != path.stat().st_size:
        raise ClientError("CLIENT_NATIVE_REPORT_BYTES", operation)
    report = read_json(path)
    if report.get("operationStatus") != "passed":
        raise ClientError("CLIENT_NATIVE_REPORT_STATUS", operation)
    if report.get("pid") != expected_pid:
        raise ClientError("CLIENT_NATIVE_REPORT_PID", operation)
    fingerprint = report.get("readOnlyExecutionFingerprint", {})
    binary_sha = fingerprint.get("binarySha256", payload.get("moduleSha256"))
    if binary_sha and binary_sha != plugin_sha:
        raise ClientError("CLIENT_NATIVE_REPORT_MODULE", operation)
    return payload, reference, report


def validate_query_report(report, expected_mode, expected_source=None, expected_sha=None):
    if report.get("mode") != expected_mode:
        raise ClientError("CLIENT_QUERY_MODE", expected_mode)
    resource = report.get("resourceRead")
    if not isinstance(resource, dict):
        raise ClientError("CLIENT_QUERY_RESOURCE", expected_mode)
    if expected_source is not None and resource.get("source") != expected_source:
        raise ClientError("CLIENT_QUERY_SOURCE", expected_mode)
    if expected_sha is not None and resource.get("savedSourceSha256") != expected_sha:
        raise ClientError("CLIENT_QUERY_SOURCE_SHA", expected_mode)
    if resource.get("originProof") != "controlledSavedLoad":
        raise ClientError("CLIENT_QUERY_ORIGIN", expected_mode)
    if resource.get("sourceFileHeldReadOnly") is not True:
        raise ClientError("CLIENT_QUERY_READ_ONLY", expected_mode)


def validate_export_report(report):
    evidence = report.get("exportEvidence")
    if (
        not isinstance(report.get("exportedRequest"), dict)
        or not isinstance(report.get("exportedRequestText"), str)
        or not report.get("exportedRequestText")
        or not re.fullmatch(r"[0-9a-f]{64}", report.get("exportedRequestSha256", ""))
        or not isinstance(evidence, dict)
        or evidence.get("sourceBytesUnchanged") is not True
        or evidence.get("sourceRemainsClean") is not True
    ):
        raise ClientError(
            "CLIENT_EXPORT_PAYLOAD",
            str(report.get("resourceRead", {}).get("kind", "")),
        )


def safe_exception(error):
    result = {"type": type(error).__name__}
    for key in ("code", "detail"):
        value = getattr(error, key, None)
        if value:
            result[key] = str(value)
    return result


def write_failure(path, error, rows=None):
    value = {
        "operationStatus": "failed",
        "error": safe_exception(error),
        "failureLine": str(error),
    }
    if rows is not None:
        value["checks"] = rows
    try:
        write_new_json(path, value)
    except FileExistsError:
        pass


def write_final_scan(paths, evidence_directory, credential):
    result = scan_for_secret(paths, credential)
    write_new_json(Path(evidence_directory) / "CredentialFinalScan.json", result)
    if result["status"] != "passed":
        raise ClientError("CLIENT_CREDENTIAL_LEAK", str(len(result["leakedFiles"])))


def asset_read_native(args):
    plugin = bootstrap_installed(args.plugin_directory)
    modules = formal_modules(plugin)
    session = None
    credential = None
    evidence = Path(args.evidence_directory)
    control = Path(args.control_directory).resolve()
    try:
        evidence.mkdir(parents=True, exist_ok=False)
        public = wait_public_identity(
            control,
            plugin,
            args.project,
            args.editor_pid,
            args.timeout_seconds,
        )
        private, _ = modules["Windows"]().descriptor(Path(public["sessionFile"]))
        credential = private.get("credential")
        if not isinstance(credential, str) or not re.fullmatch(r"[0-9a-f]{64}", credential):
            raise ClientError("CLIENT_CREDENTIAL_FORMAT")
        del private
        session = modules["Session"](
            session_args(public, args.project, plugin, args.timeout_seconds),
            plugin,
            sha256_file,
            __import__("NodeForgeControl").engine_processes,
            __import__("NodeForgeControl").process_uses_project,
        )
        if session.data != public:
            raise ClientError("CLIENT_HELLO_IDENTITY")
        _, definitions = operation_definitions(session)
        revision = current_revision(session, definitions)
        fixture = read_json(
            project_directory(args.project)
            / "Saved/NodeForge/Reports/InstalledOnly/AssetReadNative/Fixtures/Materials.json"
        )
        sources = fixture.get("sources")
        if not isinstance(sources, list) or len(sources) != 3:
            raise ClientError("CLIENT_FIXTURE_SOURCES")
        material = sources[0]
        blueprint = sources[1]
        function = sources[2]
        run_token = hashlib.sha256(str(args.run_directory).encode("utf-8")).hexdigest()[:8]
        material_export = call_query(
            session,
            definitions,
            "graphs.export",
            {
                "assetKind": "Material",
                "source": material["source"],
                "requestId": "B5M" + run_token,
                "assetPath": "/Game/NodeForgeTests/Batch5Exports/M/" + run_token,
            },
            "B5-MaterialExport",
            revision,
        )
        blueprint_export = call_query(
            session,
            definitions,
            "graphs.export",
            {
                "assetKind": "Blueprint",
                "source": blueprint["source"],
                "requestId": "B5B" + run_token,
                "assetPath": "/Game/NodeForgeTests/Batch5Exports/B/" + run_token,
            },
            "B5-BlueprintExport",
            revision,
        )
        material_inspect = call_query(
            session,
            definitions,
            "resources.inspect",
            {"source": material["source"], "kind": "MaterialParameters"},
            "B5-MaterialInspect",
            revision,
        )
        function_inspect = call_query(
            session,
            definitions,
            "resources.inspect",
            {"source": function["source"], "kind": "MaterialFunction"},
            "B5-FunctionInspect",
            revision,
        )
        if current_revision(session, definitions) != revision:
            raise ClientError("CLIENT_DRAFT_CHANGED")
        _, material_ref, material_report = native_payload(
            material_export, "graphs.export", public["binarySha256"], public["pid"]
        )
        _, blueprint_ref, blueprint_report = native_payload(
            blueprint_export, "graphs.export", public["binarySha256"], public["pid"]
        )
        _, material_inspect_ref, material_inspect_report = native_payload(
            material_inspect, "resources.inspect", public["binarySha256"], public["pid"]
        )
        _, function_ref, function_report = native_payload(
            function_inspect, "resources.inspect", public["binarySha256"], public["pid"]
        )
        validate_query_report(
            material_report, "MaterialGraphExport", material["source"], material["sha256"]
        )
        validate_query_report(
            blueprint_report, "BlueprintGraphExport", blueprint["source"], blueprint["sha256"]
        )
        validate_query_report(
            material_inspect_report,
            "MaterialParameters",
            material["source"],
            material["sha256"],
        )
        validate_query_report(
            function_report, "MaterialFunction", function["source"], function["sha256"]
        )
        validate_export_report(material_report)
        validate_export_report(blueprint_report)
        if not isinstance(function_report.get("functionSignature"), dict):
            raise ClientError("CLIENT_FUNCTION_SIGNATURE")
        checks = {
            "operationStatus": "passed",
            "pid": public["pid"],
            "controlSessionId": public["controlSessionId"],
            "binarySha256": public["binarySha256"],
            "draftRevision": revision,
            "materialExport": public_ref(material_ref["path"]),
            "blueprintExport": public_ref(blueprint_ref["path"]),
            "materialInspect": public_ref(material_inspect_ref["path"]),
            "functionInspect": public_ref(function_ref["path"]),
        }
        write_new_json(evidence / "NativePreparationChecks.json", checks, credential)
        write_new_json(
            Path(args.run_directory) / "NativeInputs.json",
            {
                "materialExport": str(Path(material_ref["path"]).resolve()),
                "functionReport": str(Path(function_ref["path"]).resolve()),
                "memoryUnprovenSource": "/Game/NodeForgeTests/Material/B000001/Sample01.Sample01",
                "memoryUnprovenSha256": "5bf46854191f0469dc92d5f1c36bf36b99d7dd11f8732d93ef2be1ed5510d69c",
            },
            credential,
        )
        report_path = Path(args.run_directory) / "NativeChecks.json"
        wait_for_file(report_path, args.timeout_seconds)
        report = read_json(report_path)
        if report.get("status") != "passed":
            raise ClientError("CLIENT_NATIVE_STATUS", str(report.get("status")))
        wait_owned_process_exit(
            public["pid"], public["processStart"], args.timeout_seconds
        )
        write_final_scan(
            [control, Path(args.run_directory), evidence],
            evidence,
            credential,
        )
        write_new_json(
            evidence / "ClientResult.json",
            {
                "status": "passed",
                "mode": "asset-read-native",
                "pid": public["pid"],
                "controlSessionId": public["controlSessionId"],
                "nativeReport": public_ref(report_path),
                "preparation": checks,
            },
            credential,
        )
        credential = None
        session.close()
        return 0
    except BaseException as error:
        if session is not None:
            session.close()
        write_failure(evidence / "ClientFailure.json", error)
        if credential:
            credential = None
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            raise
        return 1


def asset_read_ui(args):
    plugin = bootstrap_installed(args.plugin_directory)
    modules = formal_modules(plugin)
    session = None
    credential = None
    evidence = Path(args.evidence_directory)
    control = Path(args.control_directory).resolve()
    try:
        evidence.mkdir(parents=True, exist_ok=False)
        public = wait_public_identity(
            control,
            plugin,
            args.project,
            args.editor_pid,
            args.timeout_seconds,
        )
        private, _ = modules["Windows"]().descriptor(Path(public["sessionFile"]))
        credential = private.get("credential")
        if not isinstance(credential, str) or not re.fullmatch(r"[0-9a-f]{64}", credential):
            raise ClientError("CLIENT_CREDENTIAL_FORMAT")
        del private
        session = modules["Session"](
            session_args(public, args.project, plugin, args.timeout_seconds),
            plugin,
            sha256_file,
            __import__("NodeForgeControl").engine_processes,
            __import__("NodeForgeControl").process_uses_project,
        )
        _, definitions = operation_definitions(session)
        revision = current_revision(session, definitions)
        fixture = read_json(
            project_directory(args.project)
            / "Saved/NodeForge/Reports/InstalledOnly/AssetReadUi/Fixtures/Materials.json"
        )
        material = fixture["sources"][0]
        record = call_query(
            session,
            definitions,
            "resources.inspect",
            {"source": material["source"], "kind": "MaterialParameters"},
            "B5-UiMaterialInspect",
            revision,
        )
        _, report_ref, report = native_payload(
            record, "resources.inspect", public["binarySha256"], public["pid"]
        )
        validate_query_report(
            report, "MaterialParameters", material["source"], material["sha256"]
        )
        if current_revision(session, definitions) != revision:
            raise ClientError("CLIENT_DRAFT_CHANGED")
        native_report = Path(args.native_report).resolve()
        if not native_report.is_file() or read_json(native_report).get("status") != "passed":
            raise ClientError("CLIENT_NATIVE_GATE")
        ready_path = Path(args.ready_path)
        write_new_json(
            ready_path,
            {
                "nativeReport": str(native_report),
                "preparedPid": public["pid"],
                "controlSessionId": public["controlSessionId"],
                "moduleSha256": public["binarySha256"],
                "preparationReport": public_ref(report_ref["path"]),
            },
            credential,
        )
        report_path = Path(args.ui_report)
        wait_for_file(report_path, args.timeout_seconds)
        ui_report = read_json(report_path)
        if ui_report.get("status") != "passed":
            raise ClientError("CLIENT_UI_STATUS", str(ui_report.get("status")))
        wait_owned_process_exit(
            public["pid"], public["processStart"], args.timeout_seconds
        )
        write_final_scan(
            [control, ready_path, report_path, evidence], evidence, credential
        )
        write_new_json(
            evidence / "ClientResult.json",
            {
                "status": "passed",
                "mode": "asset-read-ui",
                "pid": public["pid"],
                "controlSessionId": public["controlSessionId"],
                "ready": public_ref(ready_path),
                "uiReport": public_ref(report_path),
                "preparationReport": public_ref(report_ref["path"]),
            },
            credential,
        )
        credential = None
        session.close()
        return 0
    except BaseException as error:
        if session is not None:
            session.close()
        write_failure(evidence / "ClientFailure.json", error)
        if credential:
            credential = None
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            raise
        return 1


def _raw_connection(win, pipe, timeout):
    deadline = time.monotonic() + timeout
    while True:
        handle = win.k.CreateFileW(pipe, 0x120003, 0, None, 3, 0x40110000, None)
        if handle != ctypes.c_void_p(-1).value:
            return handle, deadline
        code = ctypes.get_last_error()
        left = deadline - time.monotonic()
        if code != 231 or left <= 0 or not win.k.WaitNamedPipeW(
            pipe, max(1, int(left * 1000))
        ):
            raise ClientError("CLIENT_PIPE_CONNECT", str(code))


def _raw_exchange(win, handle, request, deadline):
    from NodeForgeEditorTransport import Session

    class RawPipeSession(Session):
        def __init__(self):
            self.win = win
            self.handle = handle
            self.deadline = deadline
            self.data = {}
            self.evidence = {}

    return RawPipeSession().exchange(request, deadline)


def identity_client(args):
    plugin = bootstrap_installed(args.plugin_directory)
    modules = formal_modules(plugin)
    evidence = Path(args.evidence_directory)
    control = Path(args.control_directory).resolve()
    session = None
    credential = None
    rows = []

    def row(name, passed, observed=None):
        rows.append(
            {
                "case": name,
                "passed": bool(passed),
                "observed": observed if observed is not None else {},
            }
        )
        return bool(passed)

    try:
        evidence.mkdir(parents=True, exist_ok=False)
        ready = wait_for_json(
            args.ready_path,
            args.timeout_seconds,
            lambda value: value.get("operationStatus") == "ready"
            and isinstance(value.get("identity"), dict),
        )
        public = ready["identity"]
        if public.get("pid") != args.editor_pid:
            raise ClientError("CLIENT_READY_PID")
        private, _ = modules["Windows"]().descriptor(Path(public["sessionFile"]))
        credential = private.get("credential")
        if not isinstance(credential, str) or not re.fullmatch(r"[0-9a-f]{64}", credential):
            raise ClientError("CLIENT_CREDENTIAL_FORMAT")
        del private
        session = modules["Session"](
            session_args(public, args.project, plugin, args.timeout_seconds),
            plugin,
            sha256_file,
            __import__("NodeForgeControl").engine_processes,
            __import__("NodeForgeControl").process_uses_project,
        )
        if session.data != public:
            raise ClientError("CLIENT_HELLO_IDENTITY")
        description, definitions = operation_definitions(session)
        row(
            "Describe",
            description.get("identity") == public
            and description.get("host") == "activeEditor",
        )
        names = [item.get("name") for item in definitions]
        queries = {name for name in names if name in ("rules.query", "catalog.get")}
        commandlet_only = {
            "graphs.generateFromFile",
            "graphs.preflightFromFile",
            "graphs.verifySaved",
        }
        active_allowed = {
            "operations.describe",
            "session.hello",
            "editor.getState",
            "draft.get",
            "draft.loadFile",
            "draft.replace",
            "draft.restore",
            "draft.prepareCopy",
            "graphs.preview",
            "graphs.preflight",
            "graphs.generate",
            "rules.query",
            "catalog.get",
            "resources.inspect",
            "resources.query",
            "graphs.export",
            "calls.releaseCompleted",
            "calls.get",
            "control.disable",
        }
        row(
            "OnlyImplementedMethodsAdvertised",
            bool(names)
            and len(names) == len(set(names))
            and set(names).issubset(active_allowed)
            and not (set(names) & commandlet_only)
            and len(queries) in (0, 2)
            and {
                "operations.describe",
                "session.hello",
                "editor.getState",
                "draft.get",
                "calls.get",
            }.issubset(names)
            and all(
                item.get("implementationStatus") == "implemented"
                and item.get("dispatch")
                in ("readOnlyCache", "handshake", "gameThread", "management")
                for item in definitions
            ),
            {"operationCount": len(definitions), "queryOperations": sorted(queries)},
        )

        def direct_operation(operation, arguments, call_id):
            matches = [item for item in definitions if item.get("name") == operation]
            if len(matches) != 1:
                raise ClientError("CLIENT_OPERATION", operation)
            revision = (
                current_revision(session, definitions)
                if matches[0].get("expectedDraftRevisionRequired")
                else None
            )
            return call_query(session, definitions, operation, arguments, call_id, revision)

        state = direct_operation("editor.getState", {}, "State-1")
        row("State", isinstance(state, dict))
        draft = direct_operation("draft.get", {}, "Draft-1")
        draft_payload = draft.get("result", draft)
        row("Draft", isinstance(draft_payload, dict))
        state_payload = state.get("result", state)
        row(
            "FormalClientSameNativePidAndState",
            public.get("pid") == args.editor_pid
            and state.get("controlSessionId", public.get("controlSessionId"))
            == public.get("controlSessionId")
            and draft.get("controlSessionId", public.get("controlSessionId"))
            == public.get("controlSessionId")
            and isinstance(state_payload, dict)
            and state_payload.get("identity") == public
            and str(draft_payload.get("draftRevision")) == "0",
        )
        arbitrary = session.request("console.execute", {}, "Arbitrary-1")
        row("ArbitraryOperation", "error" in arbitrary and "result" not in arbitrary)

        wrong_stage = Path(args.wrong_stage).resolve()
        wrong_passed = False
        wrong_code = None
        wrong_session = None
        try:
            wrong_session = modules["Session"](
                session_args(public, args.project, wrong_stage, 10),
                wrong_stage,
                sha256_file,
                __import__("NodeForgeControl").engine_processes,
                __import__("NodeForgeControl").process_uses_project,
            )
        except (modules["TransportError"], ValueError) as error:
            wrong_code = getattr(error, "code", type(error).__name__)
            wrong_passed = True
        finally:
            if wrong_session is not None:
                wrong_session.close()
        row("WrongStage", wrong_passed, {"safeCode": wrong_code})

        win = modules["Windows"]()
        expected = {
            "editorApiVersion": public["editorApiVersion"],
            "profile": public["profile"],
            "controlSessionId": public["controlSessionId"],
            "expectedProject": Path(args.project).resolve().as_posix(),
            "expectedPid": public["pid"],
            "expectedProcessStart": public["processStart"],
            "expectedBinarySha256": public["binarySha256"],
            "credential": credential,
        }
        replacements = {
            "editorApiVersion": "public-wrong-fixture",
            "profile": "public-wrong-fixture",
            "controlSessionId": "0" * 32,
            "expectedProject": "public-wrong-fixture",
            "expectedPid": public["pid"] + 1,
            "expectedProcessStart": "1",
            "expectedBinarySha256": "0" * 64,
            "credential": "0" * 64,
        }
        for key in expected:
            bad = dict(expected)
            bad[key] = replacements[key]
            handle, deadline = _raw_connection(win, public["pipe"], 5)
            try:
                reply = _raw_exchange(
                    win,
                    handle,
                    {
                        "jsonrpc": "2.0",
                        "id": "Wrong-1",
                        "method": "session.hello",
                        "params": bad,
                    },
                    deadline,
                )
            finally:
                win.k.CloseHandle(handle)
            passed = (
                reply.get("error", {}).get("code") == -32010
                and "result" not in reply
                and not _contains_secret(reply, credential)
            )
            row("WrongHello" + key, passed)
            write_new_json(evidence / ("WrongHello" + key + ".json"), reply, credential)

        handle, deadline = _raw_connection(win, public["pipe"], 5)
        try:
            reply = _raw_exchange(
                win,
                handle,
                {
                    "jsonrpc": "2.0",
                    "id": "Unauthed-1",
                    "method": "editor.getState",
                    "params": {
                        "context": {
                            "controlSessionId": public["controlSessionId"],
                            "editorApiVersion": API,
                            "profile": PROFILE,
                        },
                        "arguments": {},
                    },
                },
                deadline,
            )
        finally:
            win.k.CloseHandle(handle)
        row(
            "UnauthenticatedStateNotDisclosed",
            reply.get("error", {}).get("code") == -32010 and "result" not in reply,
        )
        write_new_json(evidence / "Unauthenticated.json", reply, credential)
        initial_scan = scan_for_secret(
            [control, Path(args.run_directory), evidence], credential
        )
        row(
            "CredentialAbsentFromEvidenceAndLogs",
            initial_scan["status"] == "passed",
            {"scannedFileCount": initial_scan["scannedFileCount"]},
        )
        ordered = [item for label in IDENTITY_LABELS for item in rows if item["case"] == label]
        if [item["case"] for item in ordered] != list(IDENTITY_LABELS):
            raise ClientError("CLIENT_IDENTITY_LABELS")
        passed = all(item["passed"] for item in ordered)
        write_new_json(
            control / "ClientChecks.json",
            {
                "operationStatus": "passed" if passed else "failed",
                "checks": ordered,
                "pid": public["pid"],
                "controlSessionId": public["controlSessionId"],
            },
            credential,
        )
        write_new_json(
            control / "ClientDone.json",
            {
                "operationStatus": "passed" if passed else "failed",
                "controlSessionId": public["controlSessionId"],
            },
            credential,
        )
        wait_for_file(control / "Identity.json", args.timeout_seconds)
        wait_owned_process_exit(
            public["pid"], public["processStart"], args.timeout_seconds
        )
        write_final_scan(
            [control, Path(args.run_directory), evidence],
            evidence,
            credential,
        )
        if not passed:
            raise ClientError("CLIENT_IDENTITY_FAILED")
        write_new_json(
            evidence / "ClientResult.json",
            {
                "status": "passed",
                "mode": "identity",
                "pid": public["pid"],
                "controlSessionId": public["controlSessionId"],
                "checks": ordered,
            },
            credential,
        )
        credential = None
        session.close()
        return 0
    except BaseException as error:
        if session is not None:
            session.close()
        rows.append({"case": "ExternalClientBatchException", "passed": False,
                     "observed": safe_exception(error)})
        write_failure(evidence / "ClientFailure.json", error, rows)
        public = locals().get("public", {})
        try:
            write_new_json(
                control / "ClientChecks.json",
                {
                    "operationStatus": "failed",
                    "checks": rows,
                    "pid": args.editor_pid,
                    "controlSessionId": public.get("controlSessionId"),
                },
                credential,
            )
        except (FileExistsError, ClientError):
            pass
        try:
            write_new_json(
                control / "ClientDone.json",
                {
                    "operationStatus": "failed",
                    "controlSessionId": public.get("controlSessionId"),
                },
                credential,
            )
        except (FileExistsError, ClientError):
            pass
        if credential:
            credential = None
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            raise
        return 1


def control_handshake_plan(mode):
    if mode == "QueryUi":
        cases = ("QueryRules", "QueryCatalog")
        prefix = ("ClientReady", "QueryBoundaryReady", "QueryBoundaryDone")
    elif mode in CONTROL_UI_CASES:
        cases = CONTROL_UI_CASES[mode]
        prefix = ("ClientReady",)
    else:
        raise ClientError("CLIENT_CONTROL_MODE", str(mode))
    handshakes = list(prefix)
    for case in cases:
        handshakes.extend(
            (
                case + "UiReady",
                case + "UiDone",
                case + "UiChecked",
                case + "UiCheckedAccepted",
            )
        )
    handshakes.append("ClientDone")
    return tuple(handshakes)


def _control_test_root(value):
    root = Path(value).resolve()
    required = (
        root / "Tests/PluginControl/EditorAuxUiCases.py",
        root / "Tests/PluginControl/EditorBusinessUiCases.py",
        root / "Tests/PluginControl/EditorClipboardMemory.py",
        root / "Tests/PluginControl/InstalledCaseSupport.py",
    )
    if not all(path.is_file() for path in required):
        raise ClientError("CLIENT_TEST_ROOT", str(root))
    return root


def _control_paths(args):
    project = Path(args.project).resolve()
    run = Path(args.run_directory).resolve()
    control = Path(args.control_directory).resolve()
    evidence = Path(args.evidence_directory).resolve()
    state = (project.parent / "Saved/NodeForge").resolve()
    root = (
        state
        / "Reports/PluginControlStageTwo/InstalledOnly/EditorControlIdentity"
    ).resolve()
    if (
        not project.is_file()
        or control != run
        or run.parent != root
        or not run.is_relative_to(root)
        or (evidence / "ClientResult.json").exists()
    ):
        raise ClientError("CLIENT_CONTROL_PATH")
    return project, run, control, evidence, state


def _control_fixture_root(args, state, mode):
    expected = (
        state / "Reports/InstalledOnly/EditorControlIdentity/Fixtures"
    ).resolve()
    root = Path(args.fixture_root).resolve()
    if root != expected:
        raise ClientError("CLIENT_FIXTURE_ROOT", str(root))
    for relative, expected_sha, expected_bytes in CONTROL_UI_FIXTURES[mode]:
        path = root / relative
        if (
            not path.is_file()
            or path.stat().st_size != expected_bytes
            or sha256_file(path) != expected_sha
        ):
            raise ClientError("CLIENT_FIXTURE_IDENTITY", relative)
    return root


def _open_control_session(args, modules):
    ready = wait_for_json(
        args.ready_path,
        args.timeout_seconds,
        lambda value: value.get("operationStatus") == "ready"
        and isinstance(value.get("identity"), dict),
    )
    public = ready["identity"]
    if public.get("pid") != args.editor_pid:
        raise ClientError("CLIENT_READY_PID")
    private, _ = modules["Windows"]().descriptor(Path(public["sessionFile"]))
    credential = private.get("credential")
    if not isinstance(credential, str) or not re.fullmatch(
        r"[0-9a-f]{64}", credential
    ):
        raise ClientError("CLIENT_CREDENTIAL_FORMAT")
    del private
    session = modules["Session"](
        session_args(public, args.project, args.plugin_directory, args.timeout_seconds),
        Path(args.plugin_directory).resolve(),
        sha256_file,
        __import__("NodeForgeControl").engine_processes,
        __import__("NodeForgeControl").process_uses_project,
    )
    if session.data != public:
        session.close()
        raise ClientError("CLIENT_HELLO_IDENTITY")
    return session, public, credential


def _finish_control_client(
    args,
    session,
    public,
    credential,
    mode,
    native_checks,
    handshakes,
    *,
    boundary_checks=None,
    module_checks=None,
):
    write_final_scan(
        [Path(args.control_directory), Path(args.evidence_directory)],
        Path(args.evidence_directory),
        credential,
    )
    value = {
        "status": "passed",
        "mode": mode,
        "pid": public["pid"],
        "controlSessionId": public["controlSessionId"],
        "nativeChecks": native_checks,
        "uiHandshakes": list(handshakes),
    }
    if boundary_checks is not None:
        value["boundaryChecks"] = boundary_checks
    if module_checks is not None:
        value["moduleChecks"] = module_checks
    write_new_json(
        Path(args.evidence_directory) / "ClientResult.json", value, credential
    )
    write_new_json(
        Path(args.run_directory) / "ClientDone.json",
        {
            "operationStatus": "passed",
            "controlSessionId": public["controlSessionId"],
            "mode": mode,
            "uiHandshakes": list(handshakes),
        },
        credential,
    )
    credential = None
    session.close()
    return credential


class _InstalledProcess:
    def __init__(self, identity, process_identity):
        self.pid = identity["pid"]
        self._identity = identity
        self._process_identity = process_identity

    def poll(self):
        actual = self._process_identity(self.pid)
        if actual.get("state") in ("absent", "exited"):
            return 0
        if actual.get("createdTicks") != self._identity["processStart"]:
            return 1
        return None


class _DirectClient:
    def __init__(self, session, definitions):
        self.session = session
        self.definitions = definitions

    def __call__(self, case, action="editor-call", extra=(), call_timeout=30):
        if action != "editor-call":
            raise ClientError("CLIENT_ACTION", action)
        values = list(extra)

        def option(name):
            try:
                return values[values.index(name) + 1]
            except (ValueError, IndexError) as error:
                raise ClientError("CLIENT_ARGUMENT", name) from error

        operation = option("--operation")
        call_id = option("--call-id")
        revision = option("--expected-revision") if "--expected-revision" in values else None
        if "--arguments-file" in values:
            arguments = read_json(option("--arguments-file"))
        else:
            arguments = {}
        if operation == "control.disable":
            response = self.session.request(operation, arguments, call_id, revision)
            if "error" in response:
                raise ClientError("CLIENT_RPC_REJECTED", operation)
            return {"executionState": "stopped", "response": response}
        value = call_query(
            self.session,
            self.definitions,
            operation,
            arguments,
            call_id,
            revision,
        )
        return {"response": {"result": value}}


def _load_case_modules(test_root):
    value = str(test_root / "Tests/PluginControl")
    if value in sys.path:
        sys.path.remove(value)
    sys.path.insert(0, value)
    from EditorAuxUiCases import run_cases as run_aux
    from EditorBusinessUiCases import run_cases as run_business
    from InstalledCaseSupport import make_ref, readback_errors, sha, write_new
    support = SimpleNamespace(
        make_ref=make_ref,
        readback_errors=readback_errors,
        required_import_checks=(
            "validation",
            "build",
            "initialReadback",
            "compile",
            "finalReadback",
            "publish",
            "save",
        ),
        sha=sha,
        write_new=write_new,
    )
    return run_aux, run_business, support


def _asset_files(folder, root):
    folder = Path(folder)
    root = Path(root).resolve()
    return {
        path.resolve().relative_to(root).as_posix(): sha256_file(path)
        for path in sorted(folder.rglob("*"))
        if path.is_file() and not path.is_symlink()
    }


def _native_report_copy(record, destination, expected_mode):
    result = record.get("result")
    reference = result.get("nativeReport") if isinstance(result, dict) else None
    path = Path(reference.get("path", "")) if isinstance(reference, dict) else None
    if (
        not path
        or not path.is_file()
        or sha256_file(path) != reference.get("sha256")
    ):
        raise ClientError("CLIENT_NATIVE_REPORT")
    report = read_json(path)
    if (
        report.get("mode") != expected_mode
        or report.get("operationStatus") != "passed"
    ):
        raise ClientError("CLIENT_NATIVE_MODE", expected_mode)
    write_new_json(destination, report)
    return report


def _installed_cli(plugin, arguments, console, timeout):
    command = [
        sys.executable,
        str(Path(plugin) / "Scripts/NodeForgeControl.py"),
        *arguments,
    ]
    completed = subprocess.run(
        command,
        cwd=str(Path(plugin)),
        env={**os.environ, "PYTHONHOME": "", "PYTHONPATH": ""},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    Path(console).parent.mkdir(parents=True, exist_ok=True)
    with Path(console).open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(completed.stdout or "")
    lines = [line for line in (completed.stdout or "").splitlines() if line.strip()]
    try:
        value = json.loads(lines[-1])
    except (IndexError, json.JSONDecodeError) as error:
        raise ClientError(
            "CLIENT_COMMANDLET_OUTPUT", "{} {}".format(completed.returncode, console)
        ) from error
    if not isinstance(value, dict):
        raise ClientError("CLIENT_COMMANDLET_VALUE")
    return completed.returncode, value


def _installed_cli_expected(case, code, value, expected):
    if (
        code != expected
        or value.get("cliExitCode") != expected
        or not isinstance(value.get("executionState"), str)
    ):
        raise ClientError(
            "CLIENT_CLI_EXIT",
            "{}: expected {}, process {}, cliExitCode {}".format(
                case,
                expected,
                code,
                value.get("cliExitCode"),
            ),
        )
    return value


class _InstalledCliClient:
    def __init__(self, plugin, project, identity, run_root, guard):
        self.plugin = Path(plugin).resolve()
        self.project = Path(project).resolve()
        self.identity = identity
        self.run_root = Path(run_root).resolve()
        self.guard = guard

    def __call__(
        self,
        case,
        action="editor-call",
        extra=(),
        expected=0,
        call_timeout=180,
    ):
        if action not in ("editor-call", "editor-status"):
            raise ClientError("CLIENT_ACTION", action)
        self.guard()
        run_directory = self.run_root / ("Client" + case)
        arguments = [
            action,
            "--session-file",
            self.identity["sessionFile"],
            "--project",
            str(self.project),
            "--plugin-directory",
            str(self.plugin),
            "--run-directory",
            str(run_directory),
            "--timeout-seconds",
            str(call_timeout),
            *extra,
        ]
        code, value = _installed_cli(
            self.plugin,
            arguments,
            self.run_root / (case + "ClientConsole.txt"),
            call_timeout + 30,
        )
        write_new_json(self.run_root / (case + "ClientResult.json"), value)
        if code == 5:
            if action == "editor-call":
                status_case = case + "UnknownStatus"
                status_code, status = _installed_cli(
                    self.plugin,
                    [
                        "editor-status",
                        "--session-file",
                        self.identity["sessionFile"],
                        "--project",
                        str(self.project),
                        "--plugin-directory",
                        str(self.plugin),
                        "--run-directory",
                        str(self.run_root / ("Client" + status_case)),
                        "--call-id",
                        case,
                        "--timeout-seconds",
                        "15",
                    ],
                    self.run_root / (status_case + "ClientConsole.txt"),
                    45,
                )
                write_new_json(
                    self.run_root / (status_case + "ClientResult.json"),
                    status,
                )
            raise ClientError("CLIENT_UNKNOWN_CALL", case)
        value = _installed_cli_expected(case, code, value, expected)
        self.guard()
        return value


def _check_ui_proof(path, public, timeout, expected_mode):
    proof = wait_for_json(
        path,
        timeout,
        lambda value: value.get("operationStatus") == "passed"
        and value.get("source") == "actualGui"
        and value.get("actualVisibleProductionTab") is True
        and value.get("actualDriverClickCompleted") is True
        and value.get("pid") == public["pid"]
        and value.get("controlSessionId") == public["controlSessionId"],
    )
    before = proof.get("before")
    after = proof.get("after")
    reference = after.get("nativeReport") if isinstance(after, dict) else None
    native_path = Path(reference or "")
    if (
        not native_path.is_file()
        or Path(proof.get("screenshot", "")).stat().st_size <= 0
        or not isinstance(before, dict)
        or before.get("draftRevision") != after.get("draftRevision")
        or before.get("inputText") != after.get("inputText")
        or before.get("inputDigest") != after.get("inputDigest")
        or read_json(native_path).get("mode") != expected_mode
    ):
        raise ClientError("CLIENT_UI_PROOF")
    return proof, native_path


def control_query_ui_client(args):
    plugin = bootstrap_installed(args.plugin_directory)
    modules = formal_modules(plugin)
    test_root = _control_test_root(args.test_root)
    project, run, control, evidence, state = _control_paths(args)
    fixture_root = _control_fixture_root(args, state, "QueryUi")
    allocation_path = (
        Path(args.allocation_file).resolve()
        if args.allocation_file
        else None
    )
    if allocation_path != (run / "Allocation.json").resolve():
        raise ClientError("CLIENT_ALLOCATION_PATH")
    allocation = read_json(allocation_path)
    if (
        allocation.get("format") != "NodeForgeRunScopedControlAllocation1"
        or allocation.get("runId") != run.name
        or re.fullmatch(r"B[0-9]{6}", allocation.get("batch", "")) is None
        or not isinstance(allocation.get("identities"), list)
        or len(allocation["identities"]) != 2
        or not isinstance(allocation.get("flat"), dict)
    ):
        raise ClientError("CLIENT_ALLOCATION")
    _, _, support = _load_case_modules(test_root)
    sha = support.sha
    write_new = support.write_new
    ref = support.make_ref(project.parent)
    required_import_checks = support.required_import_checks
    readback_errors = support.readback_errors

    evidence.mkdir(parents=True, exist_ok=False)
    session = None
    credential = None
    rows = []
    sequence = []
    generated = []
    handshakes = ["ClientReady"]
    content = project.parent / "Content"
    requests_root = project.parent / "Saved/NodeForge/Requests"
    baseline_content = _asset_files(content, project.parent)
    baseline_requests = _asset_files(requests_root, project.parent)
    allowed_content = set()
    allowed_requests = set()
    frozen = {}
    assets = {}

    def require(case, passed, details=None):
        row = {
            "case": case,
            "passed": bool(passed),
            "evidence": details or {},
        }
        rows.append(row)
        write_new(run / (case + "Proof.json"), row)
        if not passed:
            raise ClientError("CLIENT_QUERY_GATE", case)

    def event(phase, case, operation):
        sequence.append(
            {"phase": phase, "case": case, "operation": operation}
        )

    def guard():
        actual_content = _asset_files(content, project.parent)
        for relative, expected in baseline_content.items():
            if actual_content.get(relative) != expected:
                raise ClientError("CLIENT_QUERY_ASSET_BASELINE", relative)
        unauthorized_content = (
            set(actual_content) - set(baseline_content) - allowed_content
        )
        if unauthorized_content:
            raise ClientError(
                "CLIENT_QUERY_ASSET_UNOWNED",
                sorted(unauthorized_content)[0],
            )
        actual_requests = _asset_files(requests_root, project.parent)
        for relative, expected in baseline_requests.items():
            if actual_requests.get(relative) != expected:
                raise ClientError("CLIENT_QUERY_REQUEST_BASELINE", relative)
        unauthorized_requests = (
            set(actual_requests) - set(baseline_requests) - allowed_requests
        )
        if unauthorized_requests:
            raise ClientError(
                "CLIENT_QUERY_REQUEST_UNOWNED",
                sorted(unauthorized_requests)[0],
            )
        for relative, expected in frozen.items():
            if actual_content.get(relative) != expected:
                raise ClientError("CLIENT_QUERY_ASSET_FROZEN", relative)

    def call_summary(
        case,
        operation,
        arguments=None,
        expected=0,
        selected_revision=None,
        phase="batch",
    ):
        event(phase, case, operation)
        extra = ["--operation", operation, "--call-id", case]
        if operation not in ("editor.getState", "draft.get"):
            selected = revision if selected_revision is None else selected_revision
            extra += ["--expected-revision", selected]
        if arguments is not None:
            path = run / (case + "Arguments.json")
            write_new(path, arguments)
            extra += ["--arguments-file", str(path)]
        return cli(
            case,
            "editor-call",
            extra,
            expected=expected,
            call_timeout=min(180, args.timeout_seconds),
        )

    def call(
        case,
        operation,
        arguments=None,
        expected=0,
        selected_revision=None,
        phase="batch",
    ):
        value = call_summary(
            case,
            operation,
            arguments,
            expected,
            selected_revision,
            phase,
        )
        response = value.get("response")
        result = response.get("result") if isinstance(response, dict) else None
        if not isinstance(result, dict):
            raise ClientError("CLIENT_CLI_RESULT", operation)
        return result

    def query(case, operation, arguments=None, expected=0, phase="batch"):
        event(phase, case + "DraftBefore", "draft.get")
        initial = call(
            case + "DraftBefore",
            "draft.get",
            phase=phase,
        )
        value = call_summary(
            case,
            operation,
            arguments,
            expected,
            phase=phase,
        )
        event(phase, case + "DraftAfter", "draft.get")
        final = call(
            case + "DraftAfter",
            "draft.get",
            phase=phase,
        )
        # Product schema: rules.query query has maxLength=256
        # (NodeForgeControlOperations.cpp:202); SchemaMatches rejects longer
        # values with invalidParams (NodeForgeEditorControlProtocol.cpp:185,
        # 264-265).
        schema_sync_rejection = (
            operation == "rules.query"
            and isinstance(arguments, dict)
            and isinstance(arguments.get("query"), str)
            and len(arguments["query"]) > 256
        )
        response = value.get("response")
        if isinstance(response, dict) and "error" in response:
            if not schema_sync_rejection:
                raise ClientError("CLIENT_RPC_REJECTED", case)
            error = response.get("error")
            data = error.get("data") if isinstance(error, dict) else None
            require(
                case + "SyncRejectedBeforeCall",
                expected == 2
                and value.get("executionState") == "rejected"
                and isinstance(error, dict)
                and error.get("code") == -32602
                and isinstance(data, dict)
                and data.get("code") == "invalidParams",
            )
            require(case + "DraftUnchanged", initial == final)
            return None, None
        if schema_sync_rejection:
            raise ClientError("CLIENT_RPC_REJECTED", case)
        record = response.get("result") if isinstance(response, dict) else None
        if not isinstance(record, dict):
            raise ClientError("CLIENT_CLI_RESULT", operation)
        require(
            case + "DraftUnchanged",
            initial == final
            and record.get("state")
            == ("completed" if expected == 0 else "rejected"),
        )
        result = record.get("result")
        reference = (
            result.get("nativeReport")
            if isinstance(result, dict)
            else None
        )
        native_path = (
            Path(reference.get("path", ""))
            if isinstance(reference, dict)
            else None
        )
        if (
            native_path is None
            or not native_path.is_file()
            or sha(native_path) != reference.get("sha256")
            or reference.get("bytes") != native_path.stat().st_size
        ):
            raise ClientError("CLIENT_QUERY_NATIVE_REPORT", case)
        native = read_json(native_path)
        side_path = Path(result.get("controlEvidencePath", ""))
        side = read_json(side_path)
        expected_mode = "GraphRules" if operation == "rules.query" else "GraphCatalog"
        require(
            case + "NativeBinding",
            native_path.resolve().is_relative_to(run)
            and native.get("pid") == public["pid"]
            and Path(native.get("project", "")).resolve() == project
            and native.get("sessionId") == reference.get("nativeSessionId")
            and native.get("mode") == expected_mode
            and "inputMethod" not in native
            and "uiInput" not in native
            and side_path.resolve().is_relative_to(run)
            and sha(side_path) == result.get("controlEvidenceSha256")
            and side.get("controlSessionId") == public["controlSessionId"]
            and side.get("callId") == case
            and side.get("operation") == operation
            and str(side.get("pid")) == str(public["pid"])
            and side.get("processStart") == public["processStart"]
            and Path(side.get("project", "")).resolve() == project
            and Path(side.get("module", "")).resolve()
            == Path(public["module"]).resolve()
            and side.get("binarySha256") == public["binarySha256"]
            and side.get("nativeReport") == reference
            and side.get("inputMethod") == "editorProgram"
            and read_json(side["querySnapshot"]) == (arguments or {})
            and sha(Path(side["querySnapshot"])) == result.get("queryDigest"),
        )
        event(phase, case + "Status", "calls.get")
        status_value = cli(
            case + "Status",
            "editor-status",
            ["--call-id", case],
            expected=expected,
            call_timeout=min(180, args.timeout_seconds),
        )
        status_response = status_value.get("response")
        status = (
            status_response.get("result")
            if isinstance(status_response, dict)
            else None
        )
        if not isinstance(status, dict):
            raise ClientError("CLIENT_CLI_STATUS_RESULT", case)
        require(case + "OriginalCallStable", status == record)
        if expected == 0:
            require(
                case + "SuccessProjection",
                native.get("operationStatus") == "passed"
                and result.get("catalogDigest")
                == side.get("catalogDigest")
                == native.get("catalogDigest")
                and (
                    (
                        native.get("overallStatus") == "succeeded"
                        and native.get("reportVersion") == "NodeForgeTaskRules1"
                    )
                    if operation == "rules.query"
                    else (
                        "overallStatus" not in native
                        and native.get("reportVersion")
                        == "NodeForgeActualCatalog2"
                    )
                ),
            )
        else:
            require(
                case + "ClosedRejection",
                native.get("overallStatus") == "rejected"
                and bool(native.get("nextAction")),
            )
        return native, native_path

    try:
        session, public, credential = _open_control_session(args, modules)
        cli = _InstalledCliClient(plugin, project, public, run, guard)
        description, definitions = operation_definitions(session)
        if description.get("identity") != public:
            raise ClientError("CLIENT_DESCRIBE_IDENTITY")
        write_new(
            run / "DescribeClientResult.json",
            {"operationStatus": "passed", "response": {"result": description}},
        )
        process_identity = modules["process_identity"](public["pid"])
        observed_module = __import__("NodeForgeControl").observed_module(
            public["pid"], "UnrealEditor-NodeForgeEditor.dll"
        )
        require(
            "OwnedLiveIdentity",
            session.data == public
            and process_identity.get("state") == "running"
            and process_identity.get("createdTicks") == public["processStart"]
            and observed_module is not None
            and Path(observed_module).resolve()
            == Path(public["module"]).resolve()
            and sha(Path(observed_module)) == public["binarySha256"],
        )
        operation_names = {item.get("name") for item in definitions}
        require(
            "ExactMethodDiscovery",
            operation_names == ACTIVE_EDITOR_OPERATIONS
            and len(definitions) == len(ACTIVE_EDITOR_OPERATIONS),
        )
        definitions_by_name = {
            item.get("name"): item for item in definitions
        }
        require(
            "NewMethodSchemas",
            all(
                definitions_by_name[name].get("dispatch") == "gameThread"
                and definitions_by_name[name].get(
                    "expectedDraftRevisionRequired"
                )
                for name in ("rules.query", "catalog.get")
            )
            and set(
                definitions_by_name["rules.query"]["argumentsSchema"]["required"]
            )
            == {"assetKind", "query"}
            and definitions_by_name["catalog.get"]["argumentsSchema"][
                "properties"
            ]
            == {},
        )
        write_new(
            run / "AllocationChecks.json",
            {
                "operationStatus": "passed",
                "allocation": allocation,
                "scope": "Run-scoped identities; preflight checked fresh targets and receipts",
            },
        )
        fixtures = {
            relative: {
                "path": str(fixture_root / relative),
                "sha256": expected_sha,
                "bytes": expected_bytes,
            }
            for relative, expected_sha, expected_bytes in CONTROL_UI_FIXTURES[
                "QueryUi"
            ]
        }
        write_new(
            run / "Preparation.json",
            {
                "operationStatus": "passed",
                "project": public_ref(project),
                "allocation": allocation,
                "fixtures": fixtures,
                "contentBefore": baseline_content,
                "requestsBefore": baseline_requests,
                "stage": "QueryUi",
            },
        )
        revision = str(
            call("QueryDraftInitial", "draft.get", phase="preBoundary")[
                "draftRevision"
            ]
        )
        for case, operation, arguments in QUERY_SERVER_REJECTIONS:
            event("serverRejection", case, operation)
            response = session.request(
                operation, arguments, case, revision
            )
            write_new(run / (case + "ServerResponse.json"), response)
            require(
                case + "ServerRejected",
                response.get("error", {}).get("code") == -32602,
            )
        session.close()
        session = None

        pre_boundary_results = {
            case: query(
                case,
                operation,
                arguments,
                phase="preBoundary",
            )
            for case, operation, arguments in QUERY_PRE_BOUNDARY_QUERIES
        }
        catalog, catalog_path = pre_boundary_results["Catalog"]
        material, material_path = pre_boundary_results["MaterialRules"]
        blueprint, blueprint_path = pre_boundary_results["BlueprintRules"]
        empty, _ = pre_boundary_results["EmptyRules"]
        write_new(run / "GraphCatalog.json", catalog)
        write_new(run / "GraphRules.json", material)
        catalog_report_path = run / "GraphCatalog.json"
        rules_report_path = run / "GraphRules.json"
        require(
            "FullDigestAndFamily",
            all(
                item.get("catalogDigest") == catalog.get("catalogDigest")
                for item in (material, blueprint, empty)
            )
            and empty.get("taskRules", {}).get("capabilities")
            == catalog.get("catalog", {}).get("material"),
        )
        identity_by_case = {
            item.get("case"): item for item in allocation["identities"]
        }
        for kind, native in (("Material", material), ("Blueprint", blueprint)):
            section = catalog["catalog"][kind.lower()]
            chosen = native["taskRules"]["capabilities"]["nodes"]
            fixture_relative = (
                "Examples/GraphV2Samples/StaticColor.json"
                if kind == "Material"
                else "Examples/GraphV2Samples/BlueprintConcat.json"
            )
            fixture_path = fixture_root / fixture_relative
            fixture = read_json(fixture_path)
            require(
                kind + "FixedIdentities",
                all(
                    any(
                        item.get("class") == node.get("class")
                        and all(
                            item.get("properties", {}).get(key) == value
                            for key, value in node.get(
                                "properties", {}
                            ).items()
                            if key in ("owner", "member")
                        )
                        for item in chosen
                    )
                    for node in fixture["nodes"]
                )
                and all(item in section["nodes"] for item in chosen),
            )
            identity = identity_by_case[kind]
            request = copy.deepcopy(fixture)
            request.update(
                requestId=identity["requestId"],
                assetPath=identity["assetPath"],
                catalogDigest=catalog["catalogDigest"],
            )
            input_path = run / (kind + "Input.json")
            write_new(input_path, request)
            write_new(
                run / (kind + "Expected.json"),
                {
                    "sourceFixture": ref(fixture_path),
                    "sourceSha256": sha(fixture_path),
                    "identityMapping": identity,
                    "queryReport": ref(
                        rules_report_path
                        if kind == "Material"
                        else blueprint_path
                    ),
                    "catalogReport": ref(catalog_report_path),
                    "expectedGraph": request,
                },
            )
        flat = copy.deepcopy(read_json(run / "MaterialInput.json"))
        flat.update(
            requestId=allocation["flat"]["requestId"],
            assetPath=allocation["flat"]["assetPath"],
        )
        write_new(run / "FlatInput.json", flat)

        loaded = call(
            "InvalidDraft",
            "draft.replace",
            {"text": "{invalid"},
            phase="preBoundary",
        )
        revision = loaded["result"]["draft"]["draftRevision"]
        query(
            "InvalidDraftCatalog",
            "catalog.get",
            phase="preBoundary",
        )
        call(
            "StaleQuery",
            "catalog.get",
            expected=2,
            selected_revision="0",
            phase="preBoundary",
        )
        for case, operation, config in QUERY_REJECTION_QUERIES:
            query(
                case,
                operation,
                config,
                expected=2,
                phase="preBoundary",
            )
        boundary_ready = {
            "controlSessionId": public["controlSessionId"],
            "GraphRules": str(rules_report_path),
            "GraphCatalog": str(catalog_report_path),
            "CopyFlat": str(run / "FlatInput.json"),
            "CopySubdirectory": str(run / "MaterialInput.json"),
        }
        if tuple(boundary_ready) != QUERY_BOUNDARY_FIELDS:
            raise ClientError("CLIENT_QUERY_BOUNDARY_FIELDS")
        write_new(run / "QueryBoundaryReady.json", boundary_ready)
        handshakes.append("QueryBoundaryReady")
        boundary = wait_for_json(
            run / "QueryBoundaryDone.json",
            args.timeout_seconds,
            lambda value: value.get("operationStatus") == "passed"
            and isinstance(value.get("checks"), list),
        )
        handshakes.append("QueryBoundaryDone")
        require(
            "NativeQueryPathCopyBoundaries",
            boundary.get("operationStatus") == "passed"
            and len(boundary.get("checks", [])) == 55
            and all(
                row.get("passed") is True for row in boundary["checks"]
            ),
        )
        plan_path = fixture_root / "Docs/PluginControl/ThirdStagePlan.md"
        p1 = {
            "stepId": "P1",
            "result": "passed",
            "canAdvance": True,
            "planSha256": sha(plan_path),
            "NF": ["NF056"],
            "AC": ["AC040"],
            "AT": ["AT01", "AT02", "AT03-initial", "AT04"],
            "pid": public["pid"],
            "processStart": public["processStart"],
            "moduleSha256": public["binarySha256"],
            "project": ref(project),
            "evidence": [
                ref(run / "DescribeClientResult.json"),
                ref(run / "QueryBoundaryDone.json"),
            ],
            "deferredToP2": "Actual generated lastSuccess preservation and two UI clicks; no extra assets",
        }
        write_new(run / "P1Review.json", p1)
        write_new(run / "P1Checkpoint.json", p1)

        loaded = call(
            "FlatLoad",
            "draft.loadFile",
            {"path": str(run / "FlatInput.json")},
            phase="postBoundary",
        )
        revision = loaded["result"]["draft"]["draftRevision"]
        flat_preflight = call(
            "FlatPreflight",
            "graphs.preflight",
            phase="postBoundary",
        )
        require(
            "FlatPreflightAccepted",
            flat_preflight.get("state") == "completed"
            and read_json(
                flat_preflight["result"]["nativeReport"]["path"]
            ).get("overallStatus")
            == "succeeded",
        )
        for identity in allocation["identities"]:
            kind = identity["case"]
            source = run / (kind + "Input.json")
            request = read_json(source)
            loaded = call(
                kind + "Load",
                "draft.loadFile",
                {"path": str(source)},
                phase="postBoundary",
            )
            revision = loaded["result"]["draft"]["draftRevision"]
            preflight = call(
                kind + "Preflight",
                "graphs.preflight",
                phase="postBoundary",
            )
            require(
                kind + "RealPreflight",
                preflight.get("state") == "completed"
                and read_json(
                    preflight["result"]["nativeReport"]["path"]
                ).get("overallStatus")
                == "succeeded",
            )
            target = (
                content
                / (
                    request["assetPath"].removeprefix("/Game/")
                    + ".uasset"
                )
            )
            receipt = requests_root / (
                request["requestId"] + ".json"
            )
            require(kind + "AllocatedTargetFree", not target.exists())
            target_relative = ref(target)
            receipt_relative = ref(receipt)
            allowed_content.add(target_relative)
            allowed_requests.add(receipt_relative)
            generated_record = call(
                kind + "Generate",
                "graphs.generate",
                phase="postBoundary",
            )
            result = generated_record["result"]
            native_path = Path(result["nativeReport"]["path"])
            native = read_json(native_path)
            errors = [
                key
                for key in required_import_checks
                if native["checks"][key]["status"] != "passed"
            ]
            for key in (
                "initialReadback",
                "finalReadback",
                "publishedReadback",
            ):
                errors.extend(
                    key + ": " + error
                    for error in readback_errors(request, native.get(key))
                )
            require(
                kind + "ExactGeneratedAsset",
                generated_record.get("state") == "completed"
                and native.get("overallStatus") == "waitingPersistence"
                and native.get("pid") == public["pid"]
                and native.get("requestId") == request["requestId"]
                and native.get("assetPath") == request["assetPath"]
                and sha(source) == result.get("inputDigest")
                and sha(native_path)
                == result["nativeReport"].get("sha256")
                and not errors
                and target.is_file()
                and sha(target) == native.get("fileSha256"),
                {"readbackErrors": errors},
            )
            baseline_content[target_relative] = sha(target)
            assets[target_relative] = sha(target)
            allowed_content.clear()
            require(kind + "SavedRequestReceipt", receipt.is_file())
            baseline_requests[receipt_relative] = sha(receipt)
            allowed_requests.clear()
            frozen[target_relative] = sha(target)
            guard()
            event("postBoundary", kind + "GenerateStatus", "calls.get")
            status_value = cli(
                kind + "GenerateStatus",
                "editor-status",
                ["--call-id", kind + "Generate"],
                expected=0,
                call_timeout=min(180, args.timeout_seconds),
            )
            status_response = status_value.get("response")
            status = (
                status_response.get("result")
                if isinstance(status_response, dict)
                else None
            )
            if not isinstance(status, dict):
                raise ClientError("CLIENT_CLI_STATUS_RESULT", kind)
            require(
                kind + "GenerateCallStable",
                status == generated_record,
            )
            before_state = call(
                kind + "SuccessBefore",
                "editor.getState",
                phase="postBoundary",
            )
            query(
                kind + "AfterSaveQuery",
                "catalog.get",
                phase="postBoundary",
            )
            after_state = call(
                kind + "SuccessAfter",
                "editor.getState",
                phase="postBoundary",
            )
            require(
                kind + "SavedSuccessPreserved",
                before_state.get("lastSuccess")
                == after_state.get("lastSuccess"),
            )
            generated.append(
                {
                    "case": kind,
                    "input": ref(source),
                    "generationReport": ref(native_path),
                    "asset": ref(target),
                    "sha256": sha(target),
                    "generationPid": public["pid"],
                    "requestId": request["requestId"],
                    "assetPath": request["assetPath"],
                }
            )
            write_new(
                run / (kind + "SavedProtection.json"), dict(assets)
            )
            write_new(
                run / (kind + "Checkpoint.json"),
                {"state": "saved", "generated": generated},
            )
            if kind == "Material":
                # Staged pre-existing assets have no GeneratedTargets receipt.
                non_owned_material = (
                    "/Game/NodeForgeTests/Material/B000002/Sample01"
                )
                non_owned_blueprint = (
                    "/Game/NodeForgeTests/Blueprint/B000002/Sample01"
                )
                for case, changed in (
                    (
                        "OccupiedTarget",
                        {
                            "requestId": request["requestId"] + "Other",
                            "assetPath": non_owned_material,
                        },
                    ),
                    (
                        "CaseFoldOccupiedTarget",
                        {
                            "requestId": request["requestId"] + "Case",
                            "assetPath": non_owned_material.rsplit("/", 1)[0]
                            + "/sample01",
                        },
                    ),
                    (
                        "CrossDirectoryRequest",
                        {
                            "assetPath": non_owned_blueprint
                        },
                    ),
                ):
                    collision = copy.deepcopy(request)
                    collision.update(changed)
                    collision_target = collision["assetPath"]
                    collision_file = content / (
                        collision_target.removeprefix("/Game/") + ".uasset"
                    )
                    collision_receipt = (
                        project.parent
                        / "Saved/NodeForge/GeneratedTargets"
                        / (
                            hashlib.sha256(
                                collision_target.lower().encode("utf-8")
                            ).hexdigest()
                            + ".json"
                        )
                    )
                    collision_path = run / (case + "Input.json")
                    write_new(collision_path, collision)
                    loaded = call(
                        case + "Load",
                        "draft.loadFile",
                        {"path": str(collision_path)},
                        phase="postBoundary",
                    )
                    revision = loaded["result"]["draft"][
                        "draftRevision"
                    ]
                    rejected = call(
                        case + "Preflight",
                        "graphs.preflight",
                        expected=2,
                        phase="postBoundary",
                    )
                    require(
                        case + "RefusesWithoutAssetChange",
                        collision_file.is_file()
                        and not collision_receipt.exists()
                        and rejected.get("state") == "rejected"
                        and read_json(
                            rejected["result"]["nativeReport"]["path"]
                        ).get("overallStatus")
                        == "rejected",
                    )
                    guard()
        for case, native_mode in (
            ("QueryRules", "GraphRules"),
            ("QueryCatalog", "GraphCatalog"),
        ):
            draft = call(case + "Draft", "draft.get", phase="ui")
            write_new(
                run / (case + "UiReady.json"),
                {
                    "controlSessionId": public["controlSessionId"],
                    "draftRevision": draft["draftRevision"],
                    "inputDigest": draft["digest"],
                },
            )
            handshakes.append(case + "UiReady")
            proof = wait_for_json(
                run / (case + "UiDone.json"),
                args.timeout_seconds,
                lambda value: value.get("operationStatus") == "passed"
                and value.get("source") == "actualGui"
                and value.get("actualDriverClickCompleted") is True
                and value.get("actualVisibleProductionTab") is True
                and value.get("pid") == public["pid"]
                and value.get("controlSessionId")
                == public["controlSessionId"],
            )
            handshakes.append(case + "UiDone")
            native_path = Path(proof["after"]["nativeReport"])
            native = read_json(native_path)
            preserve = (
                "draftRevision",
                "inputText",
                "inputDigest",
                "lastSuccessReport",
                "lastSuccessAsset",
                "lastImportInput",
                "lastImportDigest",
                "lastExportReport",
            )
            require(
                case + "RealUiSharedQuery",
                native.get("mode") == native_mode
                and native.get("operationStatus") == "passed"
                and native.get("catalogDigest")
                == catalog.get("catalogDigest")
                and "inputMethod" not in native
                and "uiInput" not in native
                and all(
                    proof["before"][key] == proof["after"][key]
                    for key in preserve
                ),
            )
            checked = {
                "operationStatus": "passed",
                "controlSessionId": public["controlSessionId"],
                "nativeReportSha256": sha(native_path),
            }
            write_new(run / (case + "UiChecked.json"), checked)
            handshakes.append(case + "UiChecked")
            accepted = wait_for_json(
                run / (case + "UiCheckedAccepted.json"),
                args.timeout_seconds,
                lambda value: value == checked,
            )
            handshakes.append(case + "UiCheckedAccepted")
            require(
                case + "CheckAccepted",
                accepted.get("operationStatus") == "passed",
            )
        write_new(
            run / "GenerationChecks.json",
            {
                "operationStatus": "passed",
                "checks": rows,
                "generated": generated,
            },
        )
        write_new(
            run / "QuerySequence.json",
            {"operationStatus": "passed", "events": sequence},
        )
        guard()

        write_final_scan([run, evidence], evidence, credential)
        handshakes.append("ClientDone")
        if tuple(handshakes) != control_handshake_plan("QueryUi"):
            raise ClientError("CLIENT_QUERY_HANDSHAKE_PLAN")
        write_new(
            run / "ClientDone.json",
            {
                "operationStatus": "passed",
                "controlSessionId": public["controlSessionId"],
                "assetPaths": [
                    item["assetPath"] for item in generated
                ],
            },
        )
        credential = None
        if session is not None:
            session.close()
        session = None

        editor_exit = wait_owned_process_exit(
            args.editor_pid,
            public["processStart"],
            args.timeout_seconds,
            modules["process_identity"],
        )
        if editor_exit.get("state") not in ("absent", "exited"):
            raise ClientError("CLIENT_EDITOR_EXIT_IDENTITY", str(editor_exit))
        write_new(
            run / "EditorExitedBeforeCommandlet.json",
            {
                "status": "passed",
                "pid": args.editor_pid,
                "expectedProcessStart": public["processStart"],
                "observedProcess": editor_exit,
            },
        )

        description_run = run / "CommandletDescribe"
        description_code, _ = _installed_cli(
            plugin,
            [
                "describe",
                "--project",
                str(project),
                "--plugin-directory",
                str(plugin),
                "--run-directory",
                str(description_run),
                "--timeout-seconds",
                "180",
            ],
            run / "CommandletDescribeConsole.txt",
            210,
        )
        described = read_json(description_run / "Native.json")
        require(
            "OriginalFourCommandletMethods",
            description_code == 0
            and {
                item.get("name") for item in described.get("operations", [])
            }
            == {
                "operations.describe",
                "graphs.generateFromFile",
                "graphs.preflightFromFile",
                "graphs.verifySaved",
                "resources.query",
            },
        )
        verification = []
        for item in generated:
            verify_run = run / (item["case"] + "Verify")
            code, value = _installed_cli(
                plugin,
                [
                    "execute",
                    "--operation",
                    "graphs.verifySaved",
                    "--project",
                    str(project),
                    "--plugin-directory",
                    str(plugin),
                    "--run-directory",
                    str(verify_run),
                    "--input",
                    str(project.parent / item["input"]),
                    "--generation-report",
                    str(project.parent / item["generationReport"]),
                    "--description-file",
                    str(description_run / "Native.json"),
                    "--timeout-seconds",
                    "240",
                ],
                run / (item["case"] + "VerifyConsole.txt"),
                270,
            )
            native = read_json(verify_run / "Native.json")
            expected = read_json(project.parent / item["input"])
            errors = []
            for key in ("reopenedReadback", "reopenedFinalReadback"):
                errors.extend(
                    key + ": " + error
                    for error in readback_errors(
                        expected, native.get(key)
                    )
                )
            require(
                item["case"] + "IndependentVerify",
                code == 0
                and native.get("overallStatus") == "succeeded"
                and native.get("pid") != item["generationPid"]
                and Path(native.get("project", "")).resolve() == project
                and native.get("checks", {})
                .get("persistence", {})
                .get("status")
                == "passed"
                and not errors
                and native.get("inputDigest")
                == value.get("inputDigest")
                == sha(project.parent / item["input"])
                and sha(project.parent / item["asset"])
                == item["sha256"],
                {"errors": errors},
            )
            verification.append(
                {
                    "case": item["case"],
                    "pid": native.get("pid"),
                    "report": ref(verify_run / "Native.json"),
                }
            )
        observed_rows = {item["case"] for item in rows}
        require(
            "QueryParityCoverage",
            QUERY_PARITY_ROWS.issubset(observed_rows),
            {"missing": sorted(QUERY_PARITY_ROWS - observed_rows)},
        )
        guard()
        write_new(run / "SavedAssetProtection.json", assets)
        p2 = {
            "stepId": "P2",
            "result": "passed",
            "canAdvance": True,
            "planSha256": sha(plan_path),
            "NF": ["NF056"],
            "AC": ["AC040"],
            "AT": ["AT03-final", "AT05", "AT06", "AT07"],
            "project": ref(project),
            "stage": str(plugin),
            "generationPid": public["pid"],
            "generated": generated,
            "independentVerify": verification,
            "validation": {
                "generationAndSave": "passed",
                "newPidVerify": "passed",
                "runtime": "notRun",
                "materialVisual": "notRun",
                "packaging": "notRun",
            },
        }
        write_new(run / "P2Review.json", p2)
        write_new(
            run / "Summary.json",
            {
                "operationStatus": "passed",
                "phase": "RulesCatalog",
                "project": ref(project),
                "stage": str(plugin),
                "checks": rows,
                "generated": generated,
                "verify": verification,
            },
        )
        write_new(
            evidence / "ClientResult.json",
            {
                "status": "passed",
                "mode": "QueryUi",
                "pid": public["pid"],
                "controlSessionId": public["controlSessionId"],
                "nativeChecks": CONTROL_UI_NATIVE_CHECKS["QueryUi"],
                "uiHandshakes": handshakes,
                "boundaryChecks": 55,
                "generatedAssets": len(generated),
                "verifiedAssets": len(verification),
            },
        )
        return 0
    except BaseException as error:
        write_failure(evidence / "ClientFailure.json", error)
        if credential:
            credential = None
        if session is not None:
            session.close()
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            raise
        return 1


def _module_handshakes(args, mode, public):
    handshakes = ["ClientReady"]
    for case in CONTROL_UI_CASES[mode]:
        for suffix in ("UiReady", "UiDone", "UiChecked", "UiCheckedAccepted"):
            path = Path(args.run_directory) / (case + suffix + ".json")
            value = read_json(path)
            if suffix == "UiReady" and value.get("controlSessionId") != public["controlSessionId"]:
                raise ClientError("CLIENT_UI_READY_SESSION", case)
            if suffix == "UiDone" and value.get("operationStatus") != "passed":
                raise ClientError("CLIENT_UI_DONE", case)
            if suffix == "UiChecked" and value.get("operationStatus") != "passed":
                raise ClientError("CLIENT_UI_CHECKED", case)
            if suffix == "UiCheckedAccepted" and value.get("operationStatus") != "passed":
                raise ClientError("CLIENT_UI_ACCEPTED", case)
            handshakes.append(case + suffix)
    handshakes.append("ClientDone")
    if tuple(handshakes) != control_handshake_plan(mode):
        raise ClientError("CLIENT_MODULE_HANDSHAKE_PLAN", mode)
    write_new_json(
        Path(args.evidence_directory) / "UiHandshakeFiles.json",
        {"mode": mode, "handshakes": handshakes},
    )
    return handshakes


def control_module_ui_client(args, mode):
    plugin = bootstrap_installed(args.plugin_directory)
    modules = formal_modules(plugin)
    test_root = _control_test_root(args.test_root)
    project, run, control, evidence, state = _control_paths(args)
    fixture_root = _control_fixture_root(args, state, mode)
    evidence.mkdir(parents=True, exist_ok=False)
    run_aux, run_business, _ = _load_case_modules(test_root)
    session = None
    credential = None
    try:
        session, public, credential = _open_control_session(args, modules)
        _, definitions = operation_definitions(session)
        process = _InstalledProcess(public, modules["process_identity"])
        direct = _DirectClient(session, definitions)
        content = project.parent / "Content"
        path_root = project.parent
        baseline = _asset_files(content, path_root)
        allowed = set()
        frozen = {}
        relayout_allowed = {"value": False}

        def guard():
            actual = _asset_files(content, path_root)
            for relative, digest in baseline.items():
                if actual.get(relative) != digest:
                    raise ClientError("CLIENT_ASSET_BASELINE", relative)
            extra = {path for path in actual if path not in baseline}
            unauthorized = extra - allowed
            if unauthorized and not relayout_allowed["value"]:
                raise ClientError("CLIENT_ASSET_UNOWNED", sorted(unauthorized)[0])
            for relative, digest in frozen.items():
                if actual.get(relative) != digest:
                    raise ClientError("CLIENT_ASSET_FROZEN", relative)

        def asset_snapshot():
            return _asset_files(content, path_root)

        def allow_asset(path):
            path = Path(path).resolve()
            if not path.is_relative_to(content.resolve()):
                raise ClientError("CLIENT_ASSET_SCOPE", str(path))
            allowed.add(path.relative_to(path_root.resolve()).as_posix())

        def freeze_asset(path, label):
            path = Path(path).resolve()
            if not path.is_file() or not path.is_relative_to(content.resolve()):
                raise ClientError("CLIENT_ASSET_FREEZE", label)
            frozen[path.relative_to(path_root).as_posix()] = sha256_file(path)

        def allow_relayout():
            relayout_allowed["value"] = True

        def live_guard():
            guard()
            identity = modules["process_identity"](args.editor_pid)
            module = __import__("NodeForgeControl").observed_module(
                args.editor_pid, "UnrealEditor-NodeForgeEditor.dll"
            )
            expected = Path(public["module"]).resolve()
            if (
                identity.get("state") != "running"
                or identity.get("createdTicks") != public["processStart"]
                or module is None
                or module.resolve() != expected
                or sha256_file(module) != public["binarySha256"]
            ):
                raise ClientError("CLIENT_LIVE_IDENTITY")

        common = dict(
            root=test_root,
            out=run,
            folder=project.parent,
            identity=public,
            process=process,
            client=direct,
            guard=live_guard,
            asset_snapshot=asset_snapshot,
            allow_asset=allow_asset,
            freeze_asset=freeze_asset,
        )
        if mode == "AuxUi":
            result = run_aux(
                **common,
                native_root=state / "Reports",
                fixture_root=fixture_root,
                path_root=path_root,
            )
            report_path = run / "AuxChecks.json"
        else:
            result = run_business(
                **common,
                allow_relayout=allow_relayout,
                native_root=state / "Reports",
                prepared_root=state / "Reports/PreparedCopies",
                fixture_root=fixture_root,
                path_root=path_root,
            )
            report_path = run / "BusinessUiChecks.json"
        module_report = read_json(report_path)
        module_checks = module_report.get("checks")
        expected = 63 if mode == "AuxUi" else 79
        if (
            module_report.get("operationStatus") != "passed"
            or not isinstance(module_checks, list)
            or len(module_checks) != expected
            or any(row.get("passed") is not True for row in module_checks)
        ):
            raise ClientError("CLIENT_MODULE_REPORT", mode)
        write_new_json(evidence / "ModuleResult.json", {"mode": mode, "result": result})
        handshakes = _module_handshakes(args, mode, public)
        credential = _finish_control_client(
            args,
            session,
            public,
            credential,
            mode,
            CONTROL_UI_NATIVE_CHECKS[mode],
            handshakes,
            module_checks=len(module_checks),
        )
        session = None
        return 0
    except BaseException as error:
        write_failure(evidence / "ClientFailure.json", error)
        if credential:
            credential = None
        if session is not None:
            session.close()
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            raise
        return 1


def _tool_value(answer):
    value = getattr(answer, "structured_content", None)
    if value is None:
        value = getattr(answer, "structuredContent", None)
    if value is None:
        try:
            value = json.loads(answer.content[0].text)
        except (AttributeError, IndexError, json.JSONDecodeError) as error:
            raise ClientError("CLIENT_MCP_RESULT", type(error).__name__) from error
    if not isinstance(value, dict):
        raise ClientError("CLIENT_MCP_RESULT_TYPE")
    return value


async def _ui_mcp_clients(args):
    from mcp import types
    from mcp.client import Client
    from RunProcessGuard import process_identity

    plugin = Path(args.plugin_directory).resolve()
    project = Path(args.project).resolve()
    evidence = Path(args.evidence_directory)
    control = Path(args.control_directory).resolve()
    run_directory = Path(args.run_directory).resolve()
    configs = {
        "codex": Path(args.codex_config).resolve(),
        "NodeForgeUiPeer": Path(args.peer_config).resolve(),
    }
    for name, config in configs.items():
        if not config.is_file() or config.parent != control:
            raise ClientError("CLIENT_MCP_CONFIG", name)

    deadline = time.monotonic() + args.timeout_seconds
    identity = wait_public_identity(
        control,
        plugin,
        project,
        args.editor_pid,
        max(0.1, deadline - time.monotonic()),
    )
    private, _ = __import__("NodeForgeEditorTransport").Windows().descriptor(
        Path(identity["sessionFile"])
    )
    credential = private.get("credential")
    if not isinstance(credential, str) or not re.fullmatch(r"[0-9a-f]{64}", credential):
        raise ClientError("CLIENT_CREDENTIAL_FORMAT")
    del private
    stack = contextlib.AsyncExitStack()
    codex = None
    peer = None
    stack_closed = False
    try:
        codex = await stack.enter_async_context(
            Client(
                mcp_server_parameters(plugin, configs["codex"]),
                client_info=types.Implementation(name="codex", version="Batch5B5d1"),
                read_timeout_seconds=30,
            )
        )
        peer = await stack.enter_async_context(
            Client(
                mcp_server_parameters(plugin, configs["NodeForgeUiPeer"]),
                client_info=types.Implementation(
                    name="NodeForgeUiPeer", version="Batch5B5d1"
                ),
                read_timeout_seconds=30,
            )
        )
        codex_connected = _tool_value(
            await codex.call_tool(
                "nodeforge_connect", {"project": project.as_posix()}
            )
        )
        peer_connected = _tool_value(
            await peer.call_tool(
                "nodeforge_connect", {"project": project.as_posix()}
            )
        )
        if (
            codex_connected.get("status") != "connected"
            or peer_connected.get("status") != "connected"
        ):
            raise ClientError("CLIENT_MCP_CONNECT")
        write_new_json(
            evidence / "ClientsConnected.json",
            {
                "status": "passed",
                "clients": ["codex", "NodeForgeUiPeer"],
                "editorPid": args.editor_pid,
                "controlSessionId": identity["controlSessionId"],
            },
            credential,
        )
        report_path = Path(args.report_path)
        while time.monotonic() < deadline:
            if report_path.is_file():
                try:
                    report = read_json(report_path)
                    if report.get("status") in ("passed", "failed"):
                        break
                except ClientError:
                    pass
            if process_identity(args.editor_pid).get("state") in ("absent", "exited"):
                break
            await asyncio.sleep(0.25)
        else:
            raise ClientError("CLIENT_UI_REPORT_DEADLINE")
        peer_probe = _tool_value(await peer.call_tool("nodeforge_docs_index", {}))
        peer_survived = peer_probe.get("status") == "passed"
        write_new_json(
            evidence / "PeerSurvived.json",
            {
                "status": "passed" if peer_survived else "failed",
                "clientName": "NodeForgeUiPeer",
                "editorPid": args.editor_pid,
            },
            credential,
        )
        if not peer_survived:
            raise ClientError("CLIENT_PEER_NOT_PRESERVED")
        wait_owned_process_exit(
            args.editor_pid,
            identity["processStart"],
            args.timeout_seconds,
        )
        close_error = None
        try:
            await stack.aclose()
        except BaseException as error:
            close_error = type(error).__name__
        stack_closed = True
        write_final_scan(
            [control, run_directory, evidence],
            evidence,
            credential,
        )
        if close_error is not None:
            raise ClientError("CLIENT_MCP_CLOSE", close_error)
        write_new_json(
            evidence / "ClientResult.json",
            {
                "status": "passed",
                "mode": "ui-client",
                "clients": ["codex", "NodeForgeUiPeer"],
                "peerSurvived": True,
                "editorPid": args.editor_pid,
            },
            credential,
        )
        credential = None
        return 0
    finally:
        if not stack_closed:
            try:
                await stack.aclose()
            except BaseException:
                pass


def ui_client(args):
    evidence = Path(args.evidence_directory)
    try:
        bootstrap_installed(args.plugin_directory)
        evidence.mkdir(parents=True, exist_ok=False)
        return asyncio.run(_ui_mcp_clients(args))
    except BaseException as error:
        write_failure(evidence / "ClientFailure.json", error)
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            raise
        return 1


class ClipboardSnapshot:
    CF_TEXT = 1
    CF_BITMAP = 2
    CF_METAFILEPICT = 3
    CF_SYLK = 4
    CF_DIF = 5
    CF_TIFF = 6
    CF_OEMTEXT = 7
    CF_DIB = 8
    CF_PALETTE = 9
    CF_PENDATA = 10
    CF_RIFF = 11
    CF_WAVE = 12
    CF_UNICODETEXT = 13
    CF_ENHMETAFILE = 14
    CF_HDROP = 15
    CF_LOCALE = 16
    CF_DIBV5 = 17
    CF_OWNERDISPLAY = 0x0080
    CF_DSPTEXT = 0x0081
    CF_DSPBITMAP = 0x0082
    CF_DSPMETAFILEPICT = 0x0083
    CF_DSPENHMETAFILE = 0x008E
    CF_PRIVATEFIRST = 0x0200
    CF_PRIVATELAST = 0x02FF
    CF_GDIOBJFIRST = 0x0300
    CF_GDIOBJLAST = 0x03FF

    def __init__(self):
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.user32.OpenClipboard.argtypes = [ctypes.c_void_p]
        self.user32.OpenClipboard.restype = ctypes.c_bool
        self.user32.CloseClipboard.restype = ctypes.c_bool
        self.user32.EmptyClipboard.restype = ctypes.c_bool
        self.user32.EnumClipboardFormats.argtypes = [ctypes.c_uint]
        self.user32.EnumClipboardFormats.restype = ctypes.c_uint
        self.user32.GetClipboardData.argtypes = [ctypes.c_uint]
        self.user32.GetClipboardData.restype = ctypes.c_void_p
        self.user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
        self.user32.SetClipboardData.restype = ctypes.c_void_p
        self.kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
        self.kernel32.GlobalLock.restype = ctypes.c_void_p
        self.kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        self.kernel32.GlobalUnlock.restype = ctypes.c_bool
        self.kernel32.GlobalSize.argtypes = [ctypes.c_void_p]
        self.kernel32.GlobalSize.restype = ctypes.c_size_t
        self.kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
        self.kernel32.GlobalAlloc.restype = ctypes.c_void_p
        self.kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
        self.kernel32.GlobalFree.restype = ctypes.c_void_p

    def _open(self):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if self.user32.OpenClipboard(None):
                return
            time.sleep(0.05)
        raise ClientError("CLIENT_CLIPBOARD_OPEN")

    def capture(self):
        self._open()
        formats = []
        try:
            fmt = 0
            while True:
                fmt = self.user32.EnumClipboardFormats(fmt)
                if not fmt:
                    break
                handle = self.user32.GetClipboardData(fmt)
                if not handle:
                    raise ClientError("CLIENT_CLIPBOARD_HANDLE", str(fmt))
                size = self.kernel32.GlobalSize(handle)
                pointer = self.kernel32.GlobalLock(handle)
                if not size or not pointer:
                    raise ClientError("CLIENT_CLIPBOARD_UNSUPPORTED", str(fmt))
                try:
                    formats.append((fmt, ctypes.string_at(pointer, size)))
                finally:
                    self.kernel32.GlobalUnlock(handle)
            return formats
        finally:
            self.user32.CloseClipboard()

    def restore(self, formats):
        self._open()
        try:
            if not self.user32.EmptyClipboard():
                raise ClientError("CLIENT_CLIPBOARD_EMPTY")
            for fmt, data in formats:
                handle = self.kernel32.GlobalAlloc(0x0042, len(data))
                if not handle:
                    raise ClientError("CLIENT_CLIPBOARD_ALLOC", str(fmt))
                pointer = self.kernel32.GlobalLock(handle)
                if not pointer:
                    self.kernel32.GlobalFree(handle)
                    raise ClientError("CLIENT_CLIPBOARD_LOCK", str(fmt))
                try:
                    ctypes.memmove(pointer, data, len(data))
                finally:
                    self.kernel32.GlobalUnlock(handle)
                if not self.user32.SetClipboardData(fmt, handle):
                    self.kernel32.GlobalFree(handle)
                    raise ClientError("CLIENT_CLIPBOARD_SET", str(fmt))
        finally:
            self.user32.CloseClipboard()


def clipboard_guard(args):
    evidence = Path(args.evidence_directory)
    try:
        evidence.mkdir(parents=True, exist_ok=False)
        snapshot = ClipboardSnapshot()
        formats = snapshot.capture()
        write_new_json(
            evidence / "ClipboardSnapshotReady.json",
            {
                "status": "passed",
                "formatCount": len(formats),
                "contentPersisted": False,
            },
        )
        deadline = time.monotonic() + args.timeout_seconds
        while time.monotonic() < deadline:
            if Path(args.stop_file).is_file() or Path(args.report_path).is_file():
                break
            time.sleep(0.1)
        else:
            raise ClientError("CLIENT_CLIPBOARD_STOP_DEADLINE")
        snapshot.restore(formats)
        write_new_json(
            evidence / "ClipboardRestore.json",
            {
                "status": "passed",
                "formatCount": len(formats),
                "restored": True,
                "contentPersisted": False,
            },
        )
        return 0
    except BaseException as error:
        write_new_json(
            evidence / "ClipboardRestore.json",
            {
                "status": "failed",
                "restored": False,
                "contentPersisted": False,
                "error": safe_exception(error),
            },
        )
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            raise
        return 1


def parser():
    value = argparse.ArgumentParser(
        description="InstalledOnly Batch 5 external formal client"
    )
    subs = value.add_subparsers(dest="mode", required=True)

    native = subs.add_parser("asset-read-native")
    native.add_argument("--plugin-directory", required=True)
    native.add_argument("--project", required=True, help="path to the .uproject file")
    native.add_argument("--control-directory", required=True)
    native.add_argument("--run-directory", required=True)
    native.add_argument("--evidence-directory", required=True)
    native.add_argument("--editor-pid", type=int, required=True)
    native.add_argument("--timeout-seconds", type=float, required=True)

    ui = subs.add_parser("asset-read-ui")
    ui.add_argument("--plugin-directory", required=True)
    ui.add_argument("--project", required=True, help="path to the .uproject file")
    ui.add_argument("--control-directory", required=True)
    ui.add_argument("--run-directory", required=True)
    ui.add_argument("--evidence-directory", required=True)
    ui.add_argument("--native-report", required=True)
    ui.add_argument("--ready-path", required=True)
    ui.add_argument("--ui-report", required=True)
    ui.add_argument("--editor-pid", type=int, required=True)
    ui.add_argument("--timeout-seconds", type=float, required=True)

    identity = subs.add_parser("identity")
    identity.add_argument("--plugin-directory", required=True)
    identity.add_argument("--project", required=True, help="path to the .uproject file")
    identity.add_argument("--control-directory", required=True)
    identity.add_argument("--run-directory", required=True)
    identity.add_argument("--evidence-directory", required=True)
    identity.add_argument("--ready-path", required=True)
    identity.add_argument("--wrong-stage", required=True)
    identity.add_argument("--editor-pid", type=int, required=True)
    identity.add_argument("--timeout-seconds", type=float, required=True)

    for name in ("control-query-ui", "control-aux-ui", "control-business-ui"):
        control = subs.add_parser(name)
        control.add_argument("--plugin-directory", required=True)
        control.add_argument("--project", required=True, help="path to the .uproject file")
        control.add_argument("--control-directory", required=True)
        control.add_argument("--run-directory", required=True)
        control.add_argument("--evidence-directory", required=True)
        control.add_argument("--ready-path", required=True)
        control.add_argument("--test-root", required=True)
        control.add_argument("--fixture-root", required=True)
        control.add_argument("--allocation-file")
        control.add_argument("--editor-pid", type=int, required=True)
        control.add_argument("--timeout-seconds", type=float, required=True)

    client = subs.add_parser("ui-client")
    client.add_argument("--plugin-directory", required=True)
    client.add_argument("--engine-root", required=True)
    client.add_argument("--project", required=True, help="path to the .uproject file")
    client.add_argument("--control-directory", required=True)
    client.add_argument("--run-directory", required=True)
    client.add_argument("--evidence-directory", required=True)
    client.add_argument("--report-path", required=True)
    client.add_argument("--codex-config", required=True)
    client.add_argument("--peer-config", required=True)
    client.add_argument("--editor-pid", type=int, required=True)
    client.add_argument("--timeout-seconds", type=float, required=True)

    clipboard = subs.add_parser("clipboard-guard")
    clipboard.add_argument("--evidence-directory", required=True)
    clipboard.add_argument("--stop-file", required=True)
    clipboard.add_argument("--report-path", required=True)
    clipboard.add_argument("--timeout-seconds", type=float, required=True)
    return value


def main(argv=None):
    args = parser().parse_args(argv)
    if not sys.flags.isolated:
        sys.stderr.write("Batch5ExternalClient requires Python -I\n")
        return 2
    if args.mode == "asset-read-native":
        return asset_read_native(args)
    if args.mode == "asset-read-ui":
        return asset_read_ui(args)
    if args.mode == "identity":
        return identity_client(args)
    if args.mode == "control-query-ui":
        return control_query_ui_client(args)
    if args.mode == "control-aux-ui":
        return control_module_ui_client(args, "AuxUi")
    if args.mode == "control-business-ui":
        return control_module_ui_client(args, "BusinessUi")
    if args.mode == "ui-client":
        return ui_client(args)
    if args.mode == "clipboard-guard":
        return clipboard_guard(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
