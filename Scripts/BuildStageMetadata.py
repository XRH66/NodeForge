"""Generate stage metadata only from existing native NodeForge entry points.

The commandlet path is the native GraphCatalog path.  An Operations snapshot is
accepted only when it is a native activeEditor operations.describe result; a
commandlet-host operations.describe result is deliberately rejected because it
is a smaller, schema-free projection and is not the Metadata/Operations.json
contract consumed by the release publisher.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


DLL_RELATIVE = Path("Binaries/Win64/UnrealEditor-NodeForgeEditor.dll")
MODULES_RELATIVE = Path("Binaries/Win64/UnrealEditor.modules")
OPERATIONS_REQUIRED = {"host", "editorApiVersion", "profile", "operations"}
OPERATIONS_EXPECTED_COUNT = 19
CATALOG_REQUIRED = {"engine", "adapter", "catalogDigest", "catalog"}
SOURCE_PREFIX = "Source/"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def json_bytes(value: Any, newline: bytes = b"\n") -> bytes:
    text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    return text.encode("utf-8").replace(b"\n", newline)


def fail(code: str, message: str) -> "None":
    raise ValueError(f"{code}: {message}")


def bounded_file(path: Path, label: str) -> Path:
    path = path.resolve()
    if not path.is_file():
        fail("missing_file", f"{label}: {path}")
    return path


def extract_active_editor_snapshot(value: Any) -> dict[str, Any]:
    """Return the exact native activeEditor describe projection."""
    candidates: list[Any] = [value]
    if isinstance(value, dict):
        if isinstance(value.get("editorOperations"), dict):
            candidates.append(value["editorOperations"])
        response = value.get("response")
        if isinstance(response, dict) and isinstance(response.get("result"), dict):
            candidates.append(response["result"])
        if isinstance(value.get("result"), dict):
            candidates.append(value["result"])
    for candidate in candidates:
        if not isinstance(candidate, dict) or not OPERATIONS_REQUIRED <= set(candidate):
            continue
        if candidate.get("host") != "activeEditor":
            continue
        operations = candidate.get("operations")
        if not isinstance(operations, list) or not operations:
            continue
        if any(
            not isinstance(row, dict)
            or not isinstance(row.get("argumentsSchema"), dict)
            for row in operations
        ):
            fail(
                "native_operations_incomplete",
                "activeEditor operations snapshot lacks argumentsSchema",
            )
        if len(operations) != OPERATIONS_EXPECTED_COUNT:
            fail(
                "operations_count_mismatch",
                f"{len(operations)} operations != {OPERATIONS_EXPECTED_COUNT}",
            )
        snapshot = {key: candidate[key] for key in ("host", "editorApiVersion", "profile", "operations")}
        return snapshot
    fail(
        "native_operations_entry_missing",
        "a native activeEditor operations.describe report is required; "
        "the commandlet-host projection is not Metadata/Operations.json",
    )


def describe_identity_documents(value: Any) -> list[dict[str, Any]]:
    documents: list[dict[str, Any]] = []
    if not isinstance(value, dict):
        return documents
    documents.append(value)
    identity = value.get("identity")
    if isinstance(identity, dict):
        documents.append(identity)
    response = value.get("response")
    if isinstance(response, dict) and isinstance(response.get("result"), dict):
        result = response["result"]
        documents.append(result)
        result_identity = result.get("identity")
        if isinstance(result_identity, dict):
            documents.append(result_identity)
    return documents


def resolve_identity_binary_sha(value: Any, label: str) -> tuple[str, dict[str, Any]]:
    hashes: set[str] = set()
    metadata: dict[str, Any] = {}
    for document in describe_identity_documents(value):
        for field in ("binarySha256", "moduleSha256"):
            candidate = document.get(field)
            if candidate is not None:
                hashes.add(str(candidate).lower())
        for field in ("editorApiVersion", "profile"):
            candidate = document.get(field)
            if candidate is not None:
                previous = metadata.get(field)
                if previous is not None and previous != candidate:
                    fail("describe_identity_conflict", f"{label}: {field}")
                metadata[field] = candidate
    if len(hashes) != 1:
        fail(
            "describe_identity_binary_sha_missing",
            f"{label}: expected one binarySha256/moduleSha256 value",
        )
    metadata["binarySha256"] = next(iter(hashes))
    return metadata["binarySha256"], metadata


def is_product_source(relative: str) -> bool:
    name = Path(relative).name
    return not (
        fnmatch.fnmatchcase(name, "*Checks*.cpp")
        or name == "NodeForgeTestPaths.h"
    )


def source_rows_from_tree(root: Path, label: str) -> tuple[dict[str, str], Path]:
    candidate = root.resolve()
    source_root = candidate if candidate.name == "Source" else candidate / "Source"
    if not source_root.is_dir():
        fail("missing_source_tree", f"{label}: {source_root}")
    rows: dict[str, str] = {}
    for path in sorted(source_root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(source_root).as_posix()
        if is_product_source(relative):
            rows[relative] = digest(path)
    if not rows:
        fail("empty_source_tree", f"{label}: {source_root}")
    return rows, source_root


def source_rows_from_manifest(path: Path) -> tuple[dict[str, str], str | None]:
    value = read_json(path)
    files = value.get("files") if isinstance(value, dict) else None
    if not isinstance(files, dict):
        fail("invalid_source_manifest", f"{path}: files object required")
    rows: dict[str, str] = {}
    for key, candidate in files.items():
        if not isinstance(key, str) or not key.startswith(SOURCE_PREFIX):
            continue
        relative = key[len(SOURCE_PREFIX):]
        if not is_product_source(relative):
            continue
        if not isinstance(candidate, str) or len(candidate) != 64:
            fail("invalid_source_manifest", f"{path}: {key}")
        rows[relative] = candidate.lower()
    if not rows:
        fail("empty_source_manifest", f"{path}: no product Source files")
    dll_key = DLL_RELATIVE.as_posix()
    dll_sha = files.get(dll_key)
    return rows, str(dll_sha).lower() if isinstance(dll_sha, str) else None


def compare_source_sets(
    describe_rows: dict[str, str],
    stage_rows: dict[str, str],
) -> dict[str, Any]:
    names = sorted(set(describe_rows) | set(stage_rows))
    missing = [name for name in names if name not in stage_rows]
    extra = [name for name in names if name not in describe_rows]
    changed = [
        name
        for name in names
        if name in describe_rows
        and name in stage_rows
        and describe_rows[name] != stage_rows[name]
    ]
    result = {
        "status": "passed" if not (missing or extra or changed) else "failed",
        "describeFileCount": len(describe_rows),
        "stageFileCount": len(stage_rows),
        "missing": missing,
        "extra": extra,
        "changed": changed,
    }
    if result["status"] != "passed":
        fail("source_snapshot_mismatch", json.dumps(result, ensure_ascii=False))
    return result


def compare_json_files(actual: Any, expected_path: Path) -> dict[str, Any]:
    expected_value = read_json(expected_path)
    expected_bytes = expected_path.read_bytes()
    newline = b"\r\n" if b"\r\n" in expected_bytes else b"\n"
    actual_bytes = json_bytes(actual, newline)
    first_difference = None
    if actual_bytes != expected_bytes:
        limit = min(len(actual_bytes), len(expected_bytes))
        offset = next(
            (index for index in range(limit) if actual_bytes[index] != expected_bytes[index]),
            limit,
        )
        first_difference = {
            "offset": offset,
            "line": expected_bytes[:offset].count(b"\n") + 1,
            "actualByte": actual_bytes[offset] if offset < len(actual_bytes) else None,
            "expectedByte": expected_bytes[offset] if offset < len(expected_bytes) else None,
        }
    return {
        "path": str(expected_path),
        "semanticEqual": actual == expected_value,
        "byteIdentical": actual_bytes == expected_bytes,
        "actualBytes": len(actual_bytes),
        "expectedBytes": len(expected_bytes),
        "actualSha256": hashlib.sha256(actual_bytes).hexdigest(),
        "expectedSha256": hashlib.sha256(expected_bytes).hexdigest(),
        "actualNewline": "CRLF" if b"\r\n" in actual_bytes else "LF",
        "expectedNewline": "CRLF" if b"\r\n" in expected_bytes else "LF",
        "firstDifference": first_difference,
    }


def extract_catalog_snapshot(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        fail("native_catalog_incomplete", "native GraphCatalog report is not an object")
    source = value
    if not CATALOG_REQUIRED <= set(source):
        fail("native_catalog_incomplete", "native GraphCatalog report lacks catalog identity")
    if source.get("operationStatus") not in (None, "passed"):
        fail("native_catalog_failed", f"native GraphCatalog operationStatus={source.get('operationStatus')}")
    catalog = source.get("catalog")
    if not isinstance(catalog, dict):
        fail("native_catalog_incomplete", "catalog payload is not an object")
    return {
        "engine": source["engine"],
        "adapter": source["adapter"],
        "catalogDigest": source["catalogDigest"],
        "catalog": catalog,
    }


def check_binding(
    project: Path,
    plugin_root: Path,
    dll_sha: str,
    allow_stage_mismatch: bool = False,
) -> dict[str, Any]:
    binding_path = project.parent / "Config/NodeForgeInstallation.json"
    if not binding_path.is_file():
        return {
            "path": str(binding_path),
            "status": "notPresent",
            "stageMismatchSkipped": False,
        }
    binding = read_json(binding_path)
    result: dict[str, Any] = {
        "path": str(binding_path),
        "status": "passed",
        "installationRoot": binding.get("installationRoot"),
        "binarySha256": binding.get("binarySha256"),
        "stageInstallationRoot": str(plugin_root),
        "stageBinarySha256": dll_sha,
        "stageMismatchSkipped": False,
    }
    if binding.get("project") and Path(binding["project"]).resolve() != project:
        fail("binding_project_mismatch", str(binding_path))
    plugin_mismatch = (
        binding.get("installationRoot")
        and Path(binding["installationRoot"]).resolve() != plugin_root
    )
    binary_mismatch = (
        binding.get("binarySha256")
        and binding["binarySha256"] != dll_sha
    )
    if plugin_mismatch and not allow_stage_mismatch:
        fail("binding_plugin_mismatch", str(binding_path))
    if binary_mismatch and not allow_stage_mismatch:
        fail("binding_binary_mismatch", str(binding_path))
    if plugin_mismatch or binary_mismatch:
        result.update(
            status="skippedStageMismatch",
            stageMismatchSkipped=True,
            installationRootMatches=not plugin_mismatch,
            binarySha256Matches=not binary_mismatch,
            reason="sameSourceRebuildStageIsNotInstalled",
        )
    return result


def validate_catalog_receipt(
    path: Path,
    catalog_report: Path,
    describe_dll_sha: str,
    catalog: dict[str, Any],
) -> dict[str, Any]:
    path = bounded_file(path, "catalog report receipt")
    receipt = read_json(path)
    if receipt.get("format") != "NodeForgeStageMetadataReceipt1":
        fail("catalog_receipt_format_mismatch", str(path))
    if receipt.get("status") != "passed" or receipt.get("exitCode") != 0:
        fail(
            "catalog_receipt_not_passed",
            f"{path}: status={receipt.get('status')} exitCode={receipt.get('exitCode')}",
        )
    receipt_dll_sha = str(receipt.get("dllSha256", "")).lower()
    if receipt_dll_sha != describe_dll_sha:
        fail(
            "catalog_receipt_dll_mismatch",
            f"{path}: receipt={receipt_dll_sha} describe={describe_dll_sha}",
        )
    if receipt.get("catalogDigest") != catalog["catalogDigest"]:
        fail(
            "catalog_receipt_digest_mismatch",
            f"{path}: receipt={receipt.get('catalogDigest')} "
            f"report={catalog['catalogDigest']}",
        )
    report_sha = digest(catalog_report)
    receipt_report_sha = str(
        (receipt.get("rawCatalogReport") or {}).get("sha256", "")
    ).lower()
    if receipt_report_sha != report_sha:
        fail(
            "catalog_receipt_raw_report_sha_mismatch",
            f"{path}: receipt={receipt_report_sha} report={report_sha}",
        )
    return {
        "path": str(path),
        "bytes": path.stat().st_size,
        "sha256": digest(path),
        "dllSha256": receipt_dll_sha,
        "catalogDigest": receipt["catalogDigest"],
        "catalogReportPath": str(catalog_report),
        "catalogReportSha256": report_sha,
    }


def run_graph_catalog(
    engine_root: Path,
    project: Path,
    report_path: Path,
    stdout_path: Path,
    stderr_path: Path,
    log_path: Path,
    extra_args: list[str],
) -> tuple[list[str], int]:
    executable = engine_root / "Engine/Binaries/Win64/UnrealEditor-Cmd.exe"
    if not executable.is_file():
        fail("missing_engine", str(executable))
    command = [
        str(executable),
        str(project),
        "-run=NodeForge",
        "-NFMode=GraphCatalog",
        f"-NFReport={report_path}",
        "-unattended",
        "-nop4",
        "-nosound",
        "-NoLiveCoding",
        "-stdout",
        "-FullStdOutLogOutput",
        f"-abslog={log_path}",
        *extra_args,
    ]
    result = subprocess.run(
        command,
        cwd=str(project.parent),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    stdout_path.write_text(result.stdout, encoding="utf-8")
    stderr_path.write_text(result.stderr, encoding="utf-8")
    return command, result.returncode


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plugin-root", required=True, type=Path)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--engine-root", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--operations-from-describe",
        "--operations-report",
        dest="operations_from_describe",
        required=True,
        type=Path,
        help="Native activeEditor operations.describe report",
    )
    parser.add_argument("--describe-identity", required=True, type=Path)
    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument("--describe-source-root", type=Path)
    source_group.add_argument("--describe-source-manifest", type=Path)
    parser.add_argument("--operations-reference", type=Path)
    parser.add_argument("--catalog-report", type=Path,
                        help="Use an existing native GraphCatalog report instead of running UE")
    parser.add_argument(
        "--catalog-report-receipt",
        type=Path,
        help="Receipt for the reused native GraphCatalog report in same-source rebuild mode",
    )
    parser.add_argument(
        "--same-source-rebuild",
        action="store_true",
        help=(
            "Allow the describe identity DLL to differ from the freshly rebuilt stage DLL "
            "only after the source sets and reused native reports are fully cross-checked"
        ),
    )
    parser.add_argument("--expected-dll-sha256")
    parser.add_argument("--expected-catalog-digest")
    parser.add_argument("--extra-ue-arg", action="append", default=[])
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    plugin_root = bounded_file(args.plugin_root / "NodeForge.uplugin", "plugin descriptor").parent
    project = bounded_file(args.project, "project")
    dll = bounded_file(plugin_root / DLL_RELATIVE, "plugin DLL")
    bounded_file(plugin_root / MODULES_RELATIVE, "module manifest")
    bounded_file(plugin_root / "InstallationManifest.json", "installation manifest")
    operations_source = bounded_file(args.operations_from_describe, "native operations report")
    identity_source = bounded_file(args.describe_identity, "describe identity")

    dll_sha = digest(dll)
    if args.expected_dll_sha256 and dll_sha != args.expected_dll_sha256:
        fail("dll_sha_mismatch", f"{dll_sha} != {args.expected_dll_sha256}")
    binding = check_binding(
        project,
        plugin_root,
        dll_sha,
        allow_stage_mismatch=args.same_source_rebuild,
    )

    # Validate the difficult input before starting UE. A rejected operations
    # report must not leave a commandlet run behind.
    operations_report = read_json(operations_source)
    operations = extract_active_editor_snapshot(operations_report)
    report_identity_sha, report_identity = resolve_identity_binary_sha(
        operations_report, "operations report"
    )
    identity_value = read_json(identity_source)
    identity_sha, identity = resolve_identity_binary_sha(identity_value, "identity file")
    if report_identity_sha != identity_sha:
        fail(
            "describe_binary_sha_mismatch",
            f"report={report_identity_sha} identity={identity_sha}",
        )
    if report_identity_sha != dll_sha and not args.same_source_rebuild:
        fail(
            "describe_stage_dll_mismatch",
            f"describe={report_identity_sha} stage={dll_sha}",
        )
    for label, metadata in (("report", report_identity), ("identity", identity)):
        for field in ("editorApiVersion", "profile"):
            if field in metadata and metadata[field] != operations[field]:
                fail(
                    "describe_identity_mismatch",
                    f"{label}.{field}={metadata[field]} snapshot={operations[field]}",
                )

    if args.describe_source_manifest:
        describe_rows, manifest_dll_sha = source_rows_from_manifest(
            bounded_file(args.describe_source_manifest, "describe source manifest")
        )
        if manifest_dll_sha is not None and manifest_dll_sha != identity_sha:
            fail(
                "describe_source_manifest_dll_mismatch",
                f"manifest={manifest_dll_sha} identity={identity_sha}",
            )
    else:
        describe_rows, _ = source_rows_from_tree(
            args.describe_source_root, "describe source tree"
        )
    stage_rows, stage_source_root = source_rows_from_tree(plugin_root, "stage source tree")
    source_comparison = compare_source_sets(describe_rows, stage_rows)

    catalog_receipt = None
    if args.same_source_rebuild and args.catalog_report:
        if args.catalog_report_receipt is None:
            fail(
                "missing_catalog_report_receipt",
                "--same-source-rebuild with --catalog-report requires --catalog-report-receipt",
            )
        catalog_report_path = bounded_file(args.catalog_report, "native catalog report")
        catalog_prevalidated = extract_catalog_snapshot(read_json(catalog_report_path))
        catalog_receipt = validate_catalog_receipt(
            args.catalog_report_receipt,
            catalog_report_path,
            report_identity_sha,
            catalog_prevalidated,
        )

    operations_reference = args.operations_reference
    if operations_reference is None:
        default_reference = plugin_root / "Metadata/Operations.json"
        if default_reference.is_file():
            operations_reference = default_reference
    operations_comparison = None
    if operations_reference is not None:
        operations_reference = bounded_file(operations_reference, "operations reference")
        reference_snapshot = extract_active_editor_snapshot(read_json(operations_reference))
        if reference_snapshot != operations:
            fail(
                "operations_reference_mismatch",
                "native activeEditor describe does not equal the installed Operations projection",
            )
        operations_comparison = compare_json_files(operations, operations_reference)

    output = args.output.resolve()
    if output.exists():
        fail("output_exists", str(output))
    output.mkdir(parents=True)
    raw_catalog = output / "NativeGraphCatalog.json"
    stdout_path = output / "UnrealEditor-Cmd.stdout.txt"
    stderr_path = output / "UnrealEditor-Cmd.stderr.txt"
    log_path = output / "UnrealEditor-Cmd.log"

    command: list[str] | None = None
    exit_code: int | None = None
    if args.catalog_report:
        native_catalog = bounded_file(args.catalog_report, "native catalog report")
        raw_catalog.write_bytes(native_catalog.read_bytes())
        exit_code = 0
        command = ["reuse-native-catalog-report", str(native_catalog)]
    else:
        if args.engine_root is None:
            fail("missing_engine", "--engine-root is required when --catalog-report is absent")
        command, exit_code = run_graph_catalog(
            args.engine_root.resolve(),
            project,
            raw_catalog,
            stdout_path,
            stderr_path,
            log_path,
            args.extra_ue_arg,
        )
        if exit_code != 0:
            fail("commandlet_failed", f"UnrealEditor-Cmd exited {exit_code}")

    catalog = extract_catalog_snapshot(read_json(raw_catalog))
    if args.expected_catalog_digest and catalog["catalogDigest"] != args.expected_catalog_digest:
        fail("catalog_digest_mismatch", f"{catalog['catalogDigest']} != {args.expected_catalog_digest}")

    catalog_path = output / "Metadata/Catalog.json"
    operations_path = output / "Metadata/Operations.json"
    catalog_output = {
        "engine": catalog["engine"],
        "adapter": catalog["adapter"],
        "catalogDigest": catalog["catalogDigest"],
        "catalog": catalog["catalog"],
        "binarySha256": dll_sha,
    }
    write_json(catalog_path, catalog_output)
    newline = b"\r\n" if (
        operations_comparison
        and operations_comparison["expectedNewline"] == "CRLF"
    ) else os.linesep.encode("ascii")
    operations_path.write_bytes(json_bytes(operations, newline))
    if operations_comparison is not None:
        operations_comparison["outputPath"] = str(operations_path)
        operations_comparison["outputSha256"] = digest(operations_path)
        operations_comparison["outputBytes"] = operations_path.stat().st_size
        operations_comparison["byteIdentical"] = (
            operations_path.read_bytes() == operations_reference.read_bytes()
        )

    receipt = {
        "format": "NodeForgeStageMetadataReceipt1",
        "status": "passed",
        "mode": "sameSourceRebuild" if args.same_source_rebuild else "nativeIdentityMatch",
        "pluginRoot": str(plugin_root),
        "project": str(project),
        "dllSha256": dll_sha,
        "catalogDigest": catalog["catalogDigest"],
        "binding": binding,
        "catalog": {
            "path": str(catalog_path),
            "bytes": catalog_path.stat().st_size,
            "sha256": digest(catalog_path),
            "reportBinarySha256": report_identity_sha,
            "stageBinarySha256": dll_sha,
            "nativeReportReceipt": catalog_receipt,
        },
        "operations": {
            "path": str(operations_path),
            "bytes": operations_path.stat().st_size,
            "sha256": digest(operations_path),
            "source": str(operations_source),
            "sourceKind": "native activeEditor operations.describe report",
            "identity": {
                "path": str(identity_source),
                "sha256": digest(identity_source),
                "binarySha256": identity_sha,
            },
            "operationCount": len(operations["operations"]),
            "reference": operations_comparison,
        },
        "productSource": {
            "excluded": ["*Checks*.cpp", "NodeForgeTestPaths.h"],
            "describe": {
                "kind": "manifest" if args.describe_source_manifest else "tree",
                "path": str(
                    (
                        args.describe_source_manifest
                        if args.describe_source_manifest
                        else args.describe_source_root
                    ).resolve()
                ),
            },
            "stage": str(stage_source_root),
            "comparison": source_comparison,
        },
        "command": command,
        "commandLine": subprocess.list2cmdline(command or []),
        "exitCode": exit_code,
        "rawCatalogReport": {
            "path": str(raw_catalog),
            "bytes": raw_catalog.stat().st_size,
            "sha256": digest(raw_catalog),
        },
        "stdout": {"path": str(stdout_path), "bytes": stdout_path.stat().st_size}
        if stdout_path.exists() else None,
        "stderr": {"path": str(stderr_path), "bytes": stderr_path.stat().st_size}
        if stderr_path.exists() else None,
    }
    if args.same_source_rebuild:
        receipt["sameSourceRebuild"] = {
            "mode": "sameSourceRebuild",
            "describeDllSha256": report_identity_sha,
            "catalogReportDllSha256": (
                catalog_receipt["dllSha256"]
                if catalog_receipt is not None
                else report_identity_sha
            ),
            "stageDllSha256": dll_sha,
            "sourceFileCount": source_comparison["stageFileCount"],
            "pendingLiveRecheck": True,
            "r4LiveRecheck": {
                "graphCatalog": {
                    "required": True,
                    "catalogDigest": catalog["catalogDigest"],
                    "compareEveryField": True,
                    "status": "pending",
                },
                "describe": {
                    "required": True,
                    "compareByteIdentical": True,
                    "status": "pending",
                },
            },
        }
    write_json(output / "Receipt.json", receipt)
    print(json.dumps({"status": "passed", "catalogDigest": catalog["catalogDigest"],
                      "dllSha256": dll_sha,
                      "operationsByteIdentical": (
                          operations_comparison["byteIdentical"]
                          if operations_comparison is not None
                          else None
                      ),
                      "output": str(output)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2)
