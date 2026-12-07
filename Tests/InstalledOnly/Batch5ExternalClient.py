#!/usr/bin/env python3
"""External clients used by the InstalledOnly Batch 5 runner.

The module imports only the installed NodeForge scripts and the installed MCP
runtime. It never accepts, prints, or persists a credential.
"""

import argparse
import asyncio
import contextlib
import ctypes
import hashlib
import json
import os
import re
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


def wait_owned_process_exit(pid, process_start, timeout):
    from RunProcessGuard import process_identity

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        identity = process_identity(pid)
        if identity.get("state") in ("absent", "exited"):
            return identity
        if (identity.get("state") == "running"
                and identity.get("createdTicks") not in (None, process_start)):
            return {"state": "pidReused", **identity}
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
    if args.mode == "ui-client":
        return ui_client(args)
    if args.mode == "clipboard-guard":
        return clipboard_guard(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
