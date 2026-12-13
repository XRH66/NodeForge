"""Offline negative and regression checks for the R2c release tools."""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
INSTALLED = Path(r"X:/UnrealEngine/UE_5.3/Engine/Plugins/Marketplace/NodeForge")
CATALOG_REPORT = ROOT / "Reports/20261206ReleasePlan/R2c/Trial/CommandletRun/NativeGraphCatalog.json"
CATALOG_RECEIPT = ROOT / "Reports/20261206ReleasePlan/R2c/Trial/CommandletRun/Receipt.json"
DESCRIBE_REPORT = ROOT / "Reports/20261206ReleasePlan/R2a21/Runs/QueryUi/Raw/DescribeClientResult.json"
DESCRIBE_IDENTITY = ROOT / "Reports/20261206ReleasePlan/R2a21/Runs/QueryUi/Raw/Identity.json"
SOURCE_MANIFEST = ROOT / "Reports/20261206ReleasePlan/Install37/AfterInstallFiles.json"
DESCRIBE_STAGE = (
    ROOT
    / "Reports/20261206ReleasePlan/Install37/Prepared/NodeForge"
)
DESCRIBE_STAGE_DLL_SHA = (
    "e19dccab67ac16d84761ccf16e4a5ec37761cea7d7e9a333835811207946ea84"
)
OPERATIONS = INSTALLED / "Metadata/Operations.json"
BASELINE_ZIP = ROOT / "Deliverables/Release112/NodeForge-1.1.2-UE5.3.2-Windows.zip"
RELEASE_INPUT = ROOT / "Reports/20261206ReleasePlan/R2c/Regression112/Input.json"
R3FIX2_INPUT = ROOT / "Reports/20261206ReleasePlan/R3Fix2/ReleaseInput.json"
RELEASE_GATE_INPUT = ROOT / "Reports/20261206ReleasePlan/R5f/ReleaseMetadataInput.json"
OLD_RELEASE = ROOT / "Releases/1.1.2"
RELEASE_GATE_TEST_ROOT = ROOT / "Reports/20261212ConnectionPlan/P0Docs/TestTmp"
ADDED_ENTRIES = [
    "NodeForge/Source/NodeForgeEditor/Private/NodeForgeNormalizeShaChecks.cpp",
    "NodeForge/Source/NodeForgeEditor/Private/NodeForgeOverwriteReferencerChecks.cpp",
    "NodeForge/Source/NodeForgeEditor/Private/NodeForgeTestPaths.h",
]
PACKAGE_MANAGED = {
    "Readme.md",
    "PackageManifest.json",
    "NodeForge/Readme.md",
}


def run(script: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", str(ROOT / "Scripts" / script), *args],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
        errors="replace",
    )


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def write_json(path: Path, value) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_release_metadata_module():
    path = ROOT / "Scripts/BuildReleaseMetadata.py"
    spec = importlib.util.spec_from_file_location("NodeForgeBuildReleaseMetadata", path)
    module = importlib.util.module_from_spec(spec)
    require(spec.loader is not None, "release metadata module loader unavailable")
    spec.loader.exec_module(module)
    return module


def expect_value_error(code: str, action, label: str) -> None:
    try:
        action()
    except ValueError as error:
        require(str(error).startswith(code + ":"), f"{label}: wrong error {error}")
    else:
        raise AssertionError(f"{label}: expected {code}")


def baseline_base_entries() -> set[str]:
    with zipfile.ZipFile(BASELINE_ZIP) as archive:
        names = {item.filename for item in archive.infolist() if not item.is_dir()}
    return {
        name
        for name in names
        if name not in PACKAGE_MANAGED
        and not name.startswith("NodeForge/Docs/")
    }


def copy_expected_plugin(root: Path) -> None:
    destination = root / "ExpectedPlugin"
    for name in sorted(baseline_base_entries()):
        relative = name[len("NodeForge/"):]
        source = INSTALLED / relative
        require(source.is_file(), f"installed source missing: {relative}")
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    for name in ADDED_ENTRIES:
        relative = name[len("NodeForge/"):]
        source = ROOT / "Plugins/NodeForge" / relative
        require(source.is_file(), f"current source addition missing: {relative}")
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def base_args(plugin_root: Path, output: Path, receipt: Path | None = None) -> list[str]:
    args = [
        "--plugin-root", str(plugin_root),
        "--baseline-zip", str(BASELINE_ZIP),
        "--output", str(output),
    ]
    if receipt is not None:
        args.extend(["--receipt", str(receipt)])
    for name in ADDED_ENTRIES:
        args.extend(["--allow-added-entry", name])
    return args


def test_base_zip() -> int:
    assertions = 0
    with tempfile.TemporaryDirectory(prefix="NodeForgeReleaseTools1") as raw:
        tmp = Path(raw)
        copy_expected_plugin(tmp)
        plugin_root = tmp / "ExpectedPlugin"
        output = tmp / "NodeForgeBase.zip"
        receipt = tmp / "Receipt.json"
        positive = run("BuildPluginBaseZip.py", *base_args(plugin_root, output, receipt))
        require(positive.returncode == 0, positive.stderr)
        require(output.is_file() and receipt.is_file(), "base ZIP/receipt missing")
        data = json.loads(receipt.read_text(encoding="utf-8"))
        require(data["zip"]["entries"] == 116, "unexpected expected-stage file count")
        require(data["expectedFiles"]["expectedEntries"] == 116,
                "expected file list count differs")
        require(data["dllSha256"] ==
                "45b1bae41f2ee92529ec59fc76316cdbe48e2ff55ba5dd71a940c4f303d56855",
                "DLL hash changed")
        require(data["zip"]["directoryEntries"] is False, "base ZIP contains directory entries")
        assertions += 4

        installed = run(
            "BuildPluginBaseZip.py",
            *base_args(INSTALLED, tmp / "InstalledRejected.zip"),
        )
        require(installed.returncode == 2, "installed extras were not rejected")
        require("expected_file_list_mismatch" in installed.stderr,
                "installed extras did not report list mismatch")
        require("NodeForge/Examples/LayeredMaterials/BrushedMetal.json" in installed.stderr,
                "installed extra items were not listed")
        assertions += 2

        (plugin_root / "Licenses/AutonomixMIT.txt").unlink()
        missing = run(
            "BuildPluginBaseZip.py",
            *base_args(plugin_root, tmp / "MissingRejected.zip"),
        )
        require(missing.returncode == 2 and "missingEntries" in missing.stderr,
                "missing expected entry was not rejected")
        require("NodeForge/Licenses/AutonomixMIT.txt" in missing.stderr,
                "missing entry was not listed")
        assertions += 2
    return assertions


def stage_metadata_args(
    output: Path,
    operations_report: Path,
    identity: Path,
    source_manifest: Path,
    source_root: Path | None = None,
    plugin_root: Path = INSTALLED,
    project: Path = ROOT / "ValidationProject/RegressionRuns/NFCRelTool1/NFCRelTool1.uproject",
    same_source_rebuild: bool = False,
    catalog_receipt: Path | None = None,
    expected_dll_sha: str = "45b1bae41f2ee92529ec59fc76316cdbe48e2ff55ba5dd71a940c4f303d56855",
) -> list[str]:
    args = [
        "--plugin-root", str(plugin_root),
        "--project", str(project),
        "--catalog-report", str(CATALOG_REPORT),
        "--operations-from-describe", str(operations_report),
        "--describe-identity", str(identity),
        "--operations-reference", str(OPERATIONS),
        "--expected-dll-sha256", expected_dll_sha,
        "--expected-catalog-digest",
        "5531e81860370f04bd0e79bd4363d766a483eee3e4e59944bee7c2c47b43bd00",
        "--output", str(output),
    ]
    if same_source_rebuild:
        args.append("--same-source-rebuild")
    if catalog_receipt is not None:
        args.extend(["--catalog-report-receipt", str(catalog_receipt)])
    if source_root is None:
        args.extend(["--describe-source-manifest", str(source_manifest)])
    else:
        args.extend(["--describe-source-root", str(source_root)])
    return args


def same_source_plugin(tmp: Path) -> Path:
    destination = tmp / "SameSourcePlugin"
    for relative in (
        "NodeForge.uplugin",
        "InstallationManifest.json",
        "Binaries/Win64/UnrealEditor-NodeForgeEditor.dll",
        "Binaries/Win64/UnrealEditor.modules",
    ):
        source = INSTALLED / relative
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    shutil.copytree(INSTALLED / "Source", destination / "Source")
    dll = destination / "Binaries/Win64/UnrealEditor-NodeForgeEditor.dll"
    dll.write_bytes(dll.read_bytes() + b"\nNodeForgeSameSourceRebuildTest\n")
    installation = json.loads(
        (destination / "InstallationManifest.json").read_text(encoding="utf-8")
    )
    installation["binarySha256"] = digest(dll)
    write_json(destination / "InstallationManifest.json", installation)
    return destination


def test_stage_metadata() -> int:
    assertions = 0
    with tempfile.TemporaryDirectory(prefix="NodeForgeReleaseTools2") as raw:
        tmp = Path(raw)
        no_binding_project = tmp / "NoBinding/NoBinding.uproject"
        no_binding_project.parent.mkdir(parents=True)
        write_json(no_binding_project, {"FileVersion": 3})
        positive_output = tmp / "positive"
        positive = run(
            "BuildStageMetadata.py",
            *stage_metadata_args(
                positive_output,
                DESCRIBE_REPORT,
                DESCRIBE_IDENTITY,
                SOURCE_MANIFEST,
                plugin_root=DESCRIBE_STAGE,
                expected_dll_sha=DESCRIBE_STAGE_DLL_SHA,
                project=no_binding_project,
            ),
        )
        require(positive.returncode == 0, positive.stderr)
        receipt = json.loads((positive_output / "Receipt.json").read_text(encoding="utf-8"))
        operations = json.loads(
            (positive_output / "Metadata/Operations.json").read_text(encoding="utf-8")
        )
        require(list(operations) == ["host", "editorApiVersion", "profile", "operations"],
                "Operations output contains keys outside the installed contract")
        require(len(operations["operations"]) == 19, "positive operation count is not 19")
        require(receipt["operations"]["reference"]["byteIdentical"] is True,
                "Operations output is not byte-identical")
        require(receipt["productSource"]["comparison"]["describeFileCount"] == 63,
                "product source comparison count differs")
        require(receipt["productSource"]["comparison"]["stageFileCount"] == 63,
                "stage source comparison count differs")
        assertions += 5

        tree_output = tmp / "positive-tree"
        tree_positive = run(
            "BuildStageMetadata.py",
            *stage_metadata_args(
                tree_output,
                DESCRIBE_REPORT,
                DESCRIBE_IDENTITY,
                SOURCE_MANIFEST,
                ROOT / "Plugins/NodeForge",
                plugin_root=DESCRIBE_STAGE,
                expected_dll_sha=DESCRIBE_STAGE_DLL_SHA,
                project=no_binding_project,
            ),
        )
        require(tree_positive.returncode == 0, tree_positive.stderr)
        tree_receipt = json.loads(
            (tree_output / "Receipt.json").read_text(encoding="utf-8")
        )
        require(tree_receipt["productSource"]["describe"]["kind"] == "tree",
                "Source-tree identity was not recorded")
        require(tree_receipt["productSource"]["comparison"]["changed"] == [],
                "Source-tree comparison reported changed files")
        assertions += 2

        rebuilt_plugin = same_source_plugin(tmp)
        rebuilt_dll_sha = digest(
            rebuilt_plugin / "Binaries/Win64/UnrealEditor-NodeForgeEditor.dll"
        )

        same_source_output = tmp / "same-source-positive"
        same_source = run(
            "BuildStageMetadata.py",
            *stage_metadata_args(
                same_source_output,
                DESCRIBE_REPORT,
                DESCRIBE_IDENTITY,
                SOURCE_MANIFEST,
                plugin_root=rebuilt_plugin,
                same_source_rebuild=True,
                catalog_receipt=CATALOG_RECEIPT,
                expected_dll_sha=rebuilt_dll_sha,
            ),
        )
        require(same_source.returncode == 0, same_source.stderr)
        same_receipt = json.loads(
            (same_source_output / "Receipt.json").read_text(encoding="utf-8")
        )
        require(same_receipt["mode"] == "sameSourceRebuild",
                "same-source receipt mode differs")
        require(same_receipt["binding"]["status"] == "skippedStageMismatch",
                "stage binding mismatch was not recorded and skipped")
        require(same_receipt["binding"]["stageMismatchSkipped"] is True,
                "stage binding mismatch skip flag is missing")
        require(same_receipt["sameSourceRebuild"]["describeDllSha256"] ==
                "e19dccab67ac16d84761ccf16e4a5ec37761cea7d7e9a333835811207946ea84",
                "describe DLL identity differs")
        require(same_receipt["sameSourceRebuild"]["catalogReportDllSha256"] ==
                same_receipt["sameSourceRebuild"]["describeDllSha256"],
                "catalog receipt DLL identity differs")
        require(same_receipt["sameSourceRebuild"]["stageDllSha256"] == rebuilt_dll_sha,
                "stage DLL identity differs")
        require(same_receipt["sameSourceRebuild"]["sourceFileCount"] == 63,
                "same-source source count differs")
        require(same_receipt["sameSourceRebuild"]["pendingLiveRecheck"] is True,
                "pending live recheck flag is missing")
        require(
            same_receipt["catalog"]["nativeReportReceipt"]["catalogReportSha256"]
            == digest(CATALOG_REPORT),
            "catalog receipt did not bind the raw report SHA",
        )
        require(
            same_receipt["sameSourceRebuild"]["r4LiveRecheck"]["graphCatalog"][
                "compareEveryField"
            ]
            is True
            and same_receipt["sameSourceRebuild"]["r4LiveRecheck"]["graphCatalog"][
                "catalogDigest"
            ]
            == "5531e81860370f04bd0e79bd4363d766a483eee3e4e59944bee7c2c47b43bd00",
            "GraphCatalog R4 recheck is incomplete",
        )
        require(
            same_receipt["sameSourceRebuild"]["r4LiveRecheck"]["describe"][
                "compareByteIdentical"
            ]
            is True,
            "describe byte-identical R4 recheck is missing",
        )
        assertions += 10

        no_switch_output = tmp / "same-source-without-switch"
        no_switch = run(
            "BuildStageMetadata.py",
            *stage_metadata_args(
                no_switch_output,
                DESCRIBE_REPORT,
                DESCRIBE_IDENTITY,
                SOURCE_MANIFEST,
                plugin_root=rebuilt_plugin,
                project=no_binding_project,
                expected_dll_sha=rebuilt_dll_sha,
            ),
        )
        require(no_switch.returncode == 2, "different DLL passed without same-source switch")
        require("describe_stage_dll_mismatch" in no_switch.stderr,
                "different DLL rejection did not report the identity mismatch")
        require(not no_switch_output.exists(), "no-switch rejection wrote output")
        assertions += 3

        base_report = json.loads(DESCRIBE_REPORT.read_text(encoding="utf-8"))
        base_identity = json.loads(DESCRIBE_IDENTITY.read_text(encoding="utf-8"))
        base_manifest = json.loads(SOURCE_MANIFEST.read_text(encoding="utf-8"))

        cases: list[tuple[str, Path, Path, Path, str]] = []

        bad_host = copy.deepcopy(base_report)
        bad_host["response"]["result"]["host"] = "commandlet"
        host_path = tmp / "bad-host.json"
        write_json(host_path, bad_host)
        cases.append(("host", host_path, DESCRIBE_IDENTITY, SOURCE_MANIFEST,
                      "native_operations_entry_missing"))

        bad_count = copy.deepcopy(base_report)
        bad_count["response"]["result"]["operations"].pop()
        count_path = tmp / "bad-count.json"
        write_json(count_path, bad_count)
        cases.append(("count", count_path, DESCRIBE_IDENTITY, SOURCE_MANIFEST,
                      "operations_count_mismatch"))

        bad_schema = copy.deepcopy(base_report)
        bad_schema["response"]["result"]["operations"][0].pop("argumentsSchema")
        schema_path = tmp / "bad-schema.json"
        write_json(schema_path, bad_schema)
        cases.append(("schema", schema_path, DESCRIBE_IDENTITY, SOURCE_MANIFEST,
                      "native_operations_incomplete"))

        bad_source = copy.deepcopy(base_manifest)
        source_key = "Source/NodeForgeEditor/Private/NodeForgeGraphCodec.cpp"
        bad_source["files"][source_key] = "0" * 64
        source_path = tmp / "bad-source.json"
        write_json(source_path, bad_source)
        cases.append(("source", DESCRIBE_REPORT, DESCRIBE_IDENTITY, source_path,
                      "source_snapshot_mismatch"))

        bad_identity = copy.deepcopy(base_identity)
        bad_identity["identity"]["binarySha256"] = "1" * 64
        bad_identity["moduleSha256"] = "1" * 64
        identity_path = tmp / "bad-identity.json"
        write_json(identity_path, bad_identity)
        cases.append(("identity", DESCRIBE_REPORT, identity_path, SOURCE_MANIFEST,
                      "describe_binary_sha_mismatch"))

        missing_receipt_output = tmp / "rejected-missing-receipt"
        missing_receipt = run(
            "BuildStageMetadata.py",
            *stage_metadata_args(
                missing_receipt_output,
                DESCRIBE_REPORT,
                DESCRIBE_IDENTITY,
                SOURCE_MANIFEST,
                plugin_root=rebuilt_plugin,
                project=no_binding_project,
                same_source_rebuild=True,
                expected_dll_sha=rebuilt_dll_sha,
            ),
        )
        require(missing_receipt.returncode == 2,
                "same-source mode accepted a catalog report without a receipt")
        require("missing_catalog_report_receipt" in missing_receipt.stderr,
                "missing receipt did not report the dedicated error")
        require(not missing_receipt_output.exists(), "missing receipt rejection wrote output")
        assertions += 3

        bad_source_output = tmp / "rejected-same-source-source"
        bad_source_result = run(
            "BuildStageMetadata.py",
            *stage_metadata_args(
                bad_source_output,
                DESCRIBE_REPORT,
                DESCRIBE_IDENTITY,
                source_path,
                plugin_root=rebuilt_plugin,
                project=no_binding_project,
                same_source_rebuild=True,
                catalog_receipt=CATALOG_RECEIPT,
                expected_dll_sha=rebuilt_dll_sha,
            ),
        )
        require(bad_source_result.returncode == 2,
                "same-source mode accepted different source")
        require("source_snapshot_mismatch" in bad_source_result.stderr,
                "same-source source mismatch did not report the dedicated error")
        require(not bad_source_output.exists(), "same-source source mismatch wrote output")
        assertions += 3

        base_receipt = json.loads(CATALOG_RECEIPT.read_text(encoding="utf-8"))
        bad_receipt_dll = copy.deepcopy(base_receipt)
        bad_receipt_dll["dllSha256"] = "2" * 64
        bad_receipt_dll_path = tmp / "bad-receipt-dll.json"
        write_json(bad_receipt_dll_path, bad_receipt_dll)
        bad_receipt_dll_output = tmp / "rejected-receipt-dll"
        bad_receipt_dll_result = run(
            "BuildStageMetadata.py",
            *stage_metadata_args(
                bad_receipt_dll_output,
                DESCRIBE_REPORT,
                DESCRIBE_IDENTITY,
                SOURCE_MANIFEST,
                plugin_root=rebuilt_plugin,
                project=no_binding_project,
                same_source_rebuild=True,
                catalog_receipt=bad_receipt_dll_path,
                expected_dll_sha=rebuilt_dll_sha,
            ),
        )
        require(bad_receipt_dll_result.returncode == 2,
                "same-source mode accepted a receipt with a different DLL")
        require("catalog_receipt_dll_mismatch" in bad_receipt_dll_result.stderr,
                "receipt DLL mismatch did not report the dedicated error")
        require(not bad_receipt_dll_output.exists(),
                "receipt DLL mismatch wrote output")
        assertions += 3

        bad_receipt_digest = copy.deepcopy(base_receipt)
        bad_receipt_digest["catalogDigest"] = "3" * 64
        bad_receipt_digest_path = tmp / "bad-receipt-digest.json"
        write_json(bad_receipt_digest_path, bad_receipt_digest)
        bad_receipt_digest_output = tmp / "rejected-receipt-digest"
        bad_receipt_digest_result = run(
            "BuildStageMetadata.py",
            *stage_metadata_args(
                bad_receipt_digest_output,
                DESCRIBE_REPORT,
                DESCRIBE_IDENTITY,
                SOURCE_MANIFEST,
                plugin_root=rebuilt_plugin,
                project=no_binding_project,
                same_source_rebuild=True,
                catalog_receipt=bad_receipt_digest_path,
                expected_dll_sha=rebuilt_dll_sha,
            ),
        )
        require(bad_receipt_digest_result.returncode == 2,
                "same-source mode accepted a receipt with a different digest")
        require("catalog_receipt_digest_mismatch" in bad_receipt_digest_result.stderr,
                "receipt digest mismatch did not report the dedicated error")
        require(not bad_receipt_digest_output.exists(),
                "receipt digest mismatch wrote output")
        assertions += 3

        bad_receipt_raw = copy.deepcopy(base_receipt)
        bad_receipt_raw["rawCatalogReport"]["sha256"] = "4" * 64
        bad_receipt_raw_path = tmp / "bad-receipt-raw-report.json"
        write_json(bad_receipt_raw_path, bad_receipt_raw)
        bad_receipt_raw_output = tmp / "rejected-receipt-raw-report"
        bad_receipt_raw_result = run(
            "BuildStageMetadata.py",
            *stage_metadata_args(
                bad_receipt_raw_output,
                DESCRIBE_REPORT,
                DESCRIBE_IDENTITY,
                SOURCE_MANIFEST,
                plugin_root=rebuilt_plugin,
                project=no_binding_project,
                same_source_rebuild=True,
                catalog_receipt=bad_receipt_raw_path,
                expected_dll_sha=rebuilt_dll_sha,
            ),
        )
        require(bad_receipt_raw_result.returncode == 2,
                "same-source mode accepted a receipt with a different raw report SHA")
        require("catalog_receipt_raw_report_sha_mismatch" in bad_receipt_raw_result.stderr,
                "raw report SHA mismatch did not report the dedicated error")
        require(not bad_receipt_raw_output.exists(),
                "raw report SHA mismatch wrote output")
        assertions += 3

        for label, report_path, identity_path, manifest_path, error in cases:
            output = tmp / ("rejected-" + label)
            result = run(
                "BuildStageMetadata.py",
                *stage_metadata_args(
                    output,
                    report_path,
                    identity_path,
                    manifest_path,
                    plugin_root=DESCRIBE_STAGE,
                    expected_dll_sha=DESCRIBE_STAGE_DLL_SHA,
                    project=no_binding_project,
                ),
            )
            require(result.returncode == 2, f"{label} negative did not fail")
            require(error in result.stderr, f"{label} negative did not report {error}")
            require(not output.exists(), f"{label} negative wrote output")
            assertions += 3
    return assertions


def test_release_metadata() -> int:
    assertions = 0
    module = load_release_metadata_module()
    RELEASE_GATE_TEST_ROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="NodeForgeReleaseTools3", dir=RELEASE_GATE_TEST_ROOT
    ) as raw:
        tmp = Path(raw)
        generated = tmp / "generated"
        result = module.build(
            RELEASE_INPUT,
            generated,
            root_contract_path=OLD_RELEASE / "ToolContract.json",
        )
        require(result["status"] == "passed", "v1.1.2 metadata regression did not pass")
        for name in ("ReleaseManifest.json", "Checksums.sha256"):
            expected = (OLD_RELEASE / name).read_bytes()
            actual = (generated / name).read_bytes()
            require(expected == actual, f"v1.1.2 byte regression differs: {name}")
        assertions += 2

        expect_value_error(
            "output_exists",
            lambda: module.build(
                RELEASE_INPUT,
                generated,
                root_contract_path=OLD_RELEASE / "ToolContract.json",
            ),
            "existing output",
        )
        assertions += 1

        base_config = json.loads(RELEASE_INPUT.read_text(encoding="utf-8"))
        variants = []
        bad_sha = copy.deepcopy(base_config)
        bad_sha["assets"][0]["sha256"] = "0" * 64
        variants.append(("sha", bad_sha, "sha256_mismatch"))
        bad_version = copy.deepcopy(base_config)
        bad_version["assets"][1]["version"] = "1.1.1"
        variants.append(("version", bad_version, "version_mismatch"))
        missing_asset = copy.deepcopy(base_config)
        missing_asset["assets"][0]["file"] = "missing-release-asset.zip"
        variants.append(("missing", missing_asset, "missing_file"))
        for label, config, error in variants:
            input_path = tmp / f"{label}.json"
            write_json(input_path, config)
            expect_value_error(
                error,
                lambda input_path=input_path, label=label: module.build(
                    input_path,
                    tmp / label,
                    root_contract_path=OLD_RELEASE / "ToolContract.json",
                ),
                label,
            )
            assertions += 1

        current = tmp / "current-v120"
        current_result = module.build(
            RELEASE_GATE_INPUT,
            current,
            root_contract_path=ROOT / "Tools/NodeForgeMcp/ToolContract.json",
        )
        require(current_result["status"] == "passed", "current v1.2.0 metadata gate failed")
        require(
            (current / "ReleaseManifest.json").read_bytes()
            == (ROOT / "Releases/1.2.0/ReleaseManifest.json").read_bytes(),
            "current v1.2.0 ReleaseManifest bytes differ",
        )
        require(
            (current / "Checksums.sha256").read_bytes()
            == (ROOT / "Releases/1.2.0/Checksums.sha256").read_bytes(),
            "current v1.2.0 Checksums bytes differ",
        )
        outside = Path(tempfile.gettempdir()) / "NodeForgeReleaseOutside"
        expect_value_error(
            "path_outside_workspace",
            lambda: module.build(
                outside / "Input.json",
                current / "outside-input",
                root_contract_path=ROOT / "Tools/NodeForgeMcp/ToolContract.json",
            ),
            "outside input",
        )
        expect_value_error(
            "path_outside_workspace",
            lambda: module.build(
                RELEASE_GATE_INPUT,
                outside / "Output",
                root_contract_path=ROOT / "Tools/NodeForgeMcp/ToolContract.json",
            ),
            "outside output",
        )
        assertions += 5
    return assertions


def test_release_identity_gate() -> int:
    assertions = 0
    module = load_release_metadata_module()
    RELEASE_GATE_TEST_ROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="NodeForgeReleaseIdentityGate", dir=RELEASE_GATE_TEST_ROOT
    ) as raw:
        fixture = Path(raw).resolve()
        root_contract = fixture / "Tools/NodeForgeMcp/ToolContract.json"
        release_contract = fixture / "Releases/1.2.0/ToolContract.json"
        docs_manifest = fixture / "Docs/Versions/v1.2.0/Manifest.json"
        for path in (root_contract, release_contract, docs_manifest):
            path.parent.mkdir(parents=True, exist_ok=True)
        contract_bytes = (ROOT / "Releases/1.2.0/ToolContract.json").read_bytes()
        root_contract.write_bytes(contract_bytes)
        release_contract.write_bytes(contract_bytes)
        docs_manifest.write_bytes((ROOT / "Docs/Versions/v1.2.0/Manifest.json").read_bytes())
        config = {
            "version": "1.2.0",
            "bridgeVersion": "0.4.4",
            "docsBundle": "NodeForge-1.2.0",
            "publicationStatus": "released",
        }
        docs = json.loads(docs_manifest.read_text(encoding="utf-8"))
        installation = {"binarySha256": docs["binarySha256"]}

        def validate() -> None:
            module.validate_release_identity(
                config=config,
                version="1.2.0",
                installation=installation,
                root_contract_path=root_contract,
                released_contract_path=release_contract,
                documentation_manifest_path=docs_manifest,
                repo_root=fixture,
            )

        validate()
        assertions += 1

        base_contract = json.loads(contract_bytes.decode("utf-8"))

        def mutate_root(mutator) -> None:
            value = copy.deepcopy(base_contract)
            mutator(value)
            write_json(root_contract, value)

        mutate_root(lambda value: value.__setitem__("bundleId", "NodeForge-1.2.1"))
        expect_value_error(
            "root_docs_identity_mismatch", validate, "bundleId mismatch"
        )
        assertions += 1

        mutate_root(
            lambda value: value.__setitem__(
                "docsManifest", "Docs/Versions/v1.2.1/Manifest.json"
            )
        )
        expect_value_error(
            "root_docs_identity_mismatch", validate, "docsManifest mismatch"
        )
        assertions += 1

        mutate_root(
            lambda value: value["tools"][0].__setitem__(
                "description", value["tools"][0]["description"] + " changed"
            )
        )
        expect_value_error(
            "root_schema_mismatch", validate, "single tool description mismatch"
        )
        assertions += 1

        mutate_root(
            lambda value: value["tools"][0]["inputSchema"].__setitem__(
                "additionalProperties", True
            )
        )
        expect_value_error(
            "root_schema_mismatch", validate, "inputSchema mismatch"
        )
        assertions += 1

        mutate_root(lambda value: value.__setitem__("bridgeVersion", "0.4.3"))
        expect_value_error(
            "root_schema_mismatch", validate, "bridgeVersion mismatch"
        )
        assertions += 1

        root_contract.write_bytes(contract_bytes + b"\n")
        expect_value_error(
            "root_tool_contract_mismatch", validate, "raw byte mismatch"
        )
        assertions += 1

        invalid_docs = copy.deepcopy(docs)
        invalid_docs["publicationStatus"] = "candidate"
        write_json(docs_manifest, invalid_docs)
        root_contract.write_bytes(contract_bytes)
        expect_value_error(
            "root_docs_identity_mismatch", validate, "publication status mismatch"
        )
        assertions += 1
        docs_manifest.write_bytes((ROOT / "Docs/Versions/v1.2.0/Manifest.json").read_bytes())

        missing = fixture / "Missing/ToolContract.json"
        expect_value_error(
            "missing_file",
            lambda: module.validate_release_identity(
                config=config,
                version="1.2.0",
                installation=installation,
                root_contract_path=missing,
                released_contract_path=release_contract,
                documentation_manifest_path=docs_manifest,
                repo_root=fixture,
            ),
            "missing root contract",
        )
        assertions += 1

        root_contract.write_text("{invalid", encoding="utf-8")
        expect_value_error(
            "invalid_json", validate, "invalid root contract JSON"
        )
        assertions += 1

        root_contract.write_bytes(contract_bytes)
        expect_value_error(
            "path_outside_workspace",
            lambda: module.validate_release_identity(
                config=config,
                version="1.2.0",
                installation=installation,
                root_contract_path=ROOT / "Scripts/BuildReleaseMetadata.py",
                released_contract_path=release_contract,
                documentation_manifest_path=docs_manifest,
                repo_root=fixture,
            ),
            "outside root contract",
        )
        assertions += 1
    return assertions


def load_audit_module():
    path = ROOT / "Tests/ReleaseTools/AuditManualTrial.py"
    spec = importlib.util.spec_from_file_location("NodeForgeAuditManualTrial", path)
    module = importlib.util.module_from_spec(spec)
    require(spec.loader is not None, "audit module loader unavailable")
    spec.loader.exec_module(module)
    return module


def test_documentation_audit_scan() -> int:
    assertions = 0
    module = load_audit_module()
    with tempfile.TemporaryDirectory(prefix="NodeForgeAuditTools") as raw:
        tmp = Path(raw)
        (tmp / "sample.txt").write_text(
            "\n".join(
                (
                    r"X:\NodeForge\Reports\R3\file.json",
                    r"Users/sample/report.json",
                    "NFCRelTool1 NFCIdentityR3",
                    "XUEXI localfix37",
                    r"Reports/20261206ReleasePlan/file.json",
                    r"ValidationProject/RegressionRuns/NFCIdentityR3",
                    r"ReplaceWithInstallationRoot/Reports/file.json",
                    r"Docs/PluginControl/DocumentationSources/Pages.json",
                    "R2a R2b R2c R3 R4 R5",
                )
            ),
            encoding="utf-8",
        )
        scan = module.scan_violations(tmp)
        expected = {
            "drivePath",
            "usersProfile",
            "nfcProject",
            "xuexi",
            "localfix",
            "reportsPath",
            "validationProject",
            "replaceInstallationReports",
            "documentationSources",
            "stageToken",
        }
        require(expected <= set(scan["categoryCounts"]),
                "all-text scanner missed one or more required categories")
        require(scan["scannedFiles"] == 1, "all-text scanner file scope differs")
        assertions += 2

        baseline = {
            "hitCount": 1,
            "hits": [
                {
                    "path": "Manifest.json",
                    "category": "reportsPath",
                    "match": "Reports/",
                }
            ],
        }
        allowed = module.violation_baseline_delta(
            {
                "hitCount": 1,
                "hits": [
                    {
                        "path": "Manifest.json",
                        "category": "reportsPath",
                        "match": "Reports/",
                    }
                ],
            },
            baseline,
        )
        rejected = module.violation_baseline_delta(
            {
                "hitCount": 2,
                "hits": [
                    {
                        "path": "Manifest.json",
                        "category": "reportsPath",
                        "match": "Reports/",
                    },
                    {
                        "path": "Manifest.json",
                        "category": "reportsPath",
                        "match": "Reports/",
                    },
                ],
            },
            baseline,
        )
        require(allowed["passed"], "baseline-equivalent hit was rejected")
        require(not rejected["passed"] and rejected["excessHitCount"] == 1,
                "excess hit beyond the baseline was not rejected")
        assertions += 2

        html_copy = module.violation_baseline_delta(
            {
                "hitCount": 1,
                "hits": [
                    {
                        "path": "Page.html",
                        "category": "nfcProject",
                        "match": "NFControl",
                    }
                ],
            },
            {
                "hitCount": 1,
                "hits": [
                    {
                        "path": "Page.md",
                        "category": "nfcProject",
                        "match": "NFCLI_PROCESS_QUERY",
                    }
                ],
            },
        )
        require(html_copy["passed"], "HTML counterpart did not reuse the Markdown baseline location")
        require(
            module.string_categories({"authoringSources": ["Reports/internal.json"]})
            == {"reportsPath"},
            "manifest field value scan did not identify an internal path",
        )
        assertions += 2

        archive_path = tmp / "sample.zip"
        with zipfile.ZipFile(archive_path, "w") as archive:
            archive.writestr("text.txt", "Reports/internal.json")
            archive.writestr("binary.bin", b"\x00\x01")
        archive_scan = module.scan_archive_violations(archive_path)
        require(archive_scan["hitCount"] == 1 and
                archive_scan["categoryCounts"] == {"reportsPath": 1},
                "archive scanner missed the text-path violation")
        require(archive_scan["skippedBinaryEntries"] == ["binary.bin"],
                "archive scanner did not exclude a binary entry")
        assertions += 2
    return assertions


def test_license_and_metadata_audits() -> int:
    assertions = 0
    module = load_audit_module()
    with tempfile.TemporaryDirectory(prefix="NodeForgeLicenseMetadataAudit") as raw:
        tmp = Path(raw)
        candidate = tmp / "candidate"
        source_licenses = module.BASELINE_ROOT / module.LICENSE_ROOT
        shutil.copytree(source_licenses, candidate / module.LICENSE_ROOT)
        license_rows = []
        for path in sorted((candidate / module.LICENSE_ROOT).rglob("*")):
            if path.is_file():
                license_rows.append(
                    {
                        "path": path.relative_to(candidate).as_posix(),
                        "bytes": path.stat().st_size,
                        "sha256": digest(path),
                    }
                )
        manifest = {"licenseAssets": license_rows}
        positive = module.license_tree_audit(candidate, manifest)
        require(
            positive["passed"]
            and positive["candidateCount"] == 53
            and positive["registeredCount"] == 53,
            "explicit license tree positive audit failed",
        )
        assertions += 2

        missing_root = tmp / "missing"
        missing = module.license_tree_audit(missing_root, {"licenseAssets": []})
        require(
            not missing["passed"] and len(missing["missing"]) == 53,
            "missing license tree was not rejected",
        )
        assertions += 1

        metadata_root = tmp / "metadata"
        metadata_root.mkdir()
        for name in ("Catalog.json", "Operations.json"):
            shutil.copyfile(module.STAGE_METADATA / name, metadata_root / name)
        metadata_positive = module.stage_metadata_audit(metadata_root)
        require(metadata_positive["passed"], "byte-identical stage Metadata was rejected")
        with (metadata_root / "Operations.json").open("ab") as stream:
            stream.write(b"\n")
        metadata_negative = module.stage_metadata_audit(metadata_root)
        require(
            not metadata_negative["passed"]
            and metadata_negative["mismatched"] == ["Operations.json"],
            "Metadata byte mismatch was not rejected",
        )
        assertions += 2

        superseded_license = module.license_tree_audit(
            module.R3FIX2_SUPERSEDED_ROOT,
            json.loads(
                (module.R3FIX2_SUPERSEDED_ROOT / "Manifest.json").read_text(
                    encoding="utf-8"
                )
            ),
        )
        superseded_metadata = module.stage_metadata_audit(
            module.R3FIX2_SUPERSEDED_ROOT
        )
        require(
            not superseded_license["passed"]
            and len(superseded_license["missing"]) == 53,
            "DocsRun5Superseded did not fail the license counterexample",
        )
        require(
            set(superseded_metadata["mismatched"])
            == {"Catalog.json", "Operations.json"},
            "DocsRun5Superseded did not fail both Metadata counterexamples",
        )
        assertions += 2

        catalog = json.loads(
            (module.STAGE_METADATA / "Catalog.json").read_text(encoding="utf-8")
        )
        examples = module.example_catalog_audit(
            module.R3FIX2_SUPERSEDED_ROOT,
            catalog,
        )
        require(
            examples["passed"]
            and examples["exampleCount"] == 18
            and examples["errors"] == [],
            "pre-generation NodeForgeGraph examples do not match the current Catalog",
        )
        assertions += 1

        config = json.loads(R3FIX2_INPUT.read_text(encoding="utf-8"))
        require(
            config["licenseAssets"]["files"]
            and len(config["licenseAssets"]["files"]) == 53,
            "R3Fix2 release input does not lock all 53 license files",
        )
        for row in config["licenseAssets"]["files"]:
            source = ROOT / config["licenseAssets"]["sourceRoot"] / row["source"]
            require(
                source.is_file()
                and source.stat().st_size == row["bytes"]
                and digest(source) == row["sha256"],
                "R3Fix2 license input SHA/bytes differ: " + row["source"],
            )
        assertions += 1
    return assertions


def test_release_state_and_version_boundaries() -> int:
    assertions = 0
    module = load_audit_module()

    negative_release = module.release_state_audit(
        module.SUPERSEDED_ROOT,
        require_released=True,
    )
    require(
        not negative_release["passed"]
        and negative_release["candidateMarkerCount"] > 0
        and negative_release["forbiddenFieldCount"] > 0,
        "DocsRun6Superseded did not fail the released-state counterexample",
    )
    assertions += 1

    negative_links = module.audit_links(module.SUPERSEDED_ROOT)
    require(
        not negative_links["passed"]
        and negative_links["outsideVersionCount"] >= 6
        and negative_links["oldVersionLinkCount"] >= 6,
        "DocsRun6Superseded did not fail the version-boundary link counterexample",
    )
    assertions += 1

    with tempfile.TemporaryDirectory(prefix="NodeForgeReleaseLinkAudit") as raw:
        root = Path(raw)
        (root / "Manifest.json").write_text(
            json.dumps({"publicationStatus": "released"}, ensure_ascii=False),
            encoding="utf-8",
        )
        (root / "PublicRelease.json").write_text("{}\n", encoding="utf-8")
        (root / "Page.md").write_text(
            "# Page\n\n[section](#section)\n",
            encoding="utf-8",
        )
        (root / "Page.html").write_text(
            '<html><body><h2 id="section">Section</h2>'
            '<a href="Page.html#section">Section</a></body></html>\n',
            encoding="utf-8",
        )
        positive_release = module.release_state_audit(root, require_released=True)
        positive_links = module.audit_links(root)
        require(positive_release["passed"], "clean released output was rejected")
        require(
            positive_links["passed"] and positive_links["checkedAnchorCount"] == 2,
            "clean Markdown and HTML links/anchors were rejected",
        )
        assertions += 2

        (root / "Outside.md").write_text(
            "[old](../v1.1.2/Ai/AssetSettings.md)\n",
            encoding="utf-8",
        )
        (root / "candidate.json").write_text(
            '{"publicationStatus": "candidate"}\n',
            encoding="utf-8",
        )
        rejected_release = module.release_state_audit(root, require_released=True)
        rejected_links = module.audit_links(root)
        require(
            not rejected_release["passed"]
            and rejected_release["candidateMarkerCount"] >= 1,
            "candidate release marker was not rejected",
        )
        require(
            not rejected_links["passed"]
            and rejected_links["outsideVersionCount"] == 1,
            "outside-version link was not rejected",
        )
        assertions += 2
    return assertions


def main() -> int:
    groups = {
        "baseZipAndExpectedFileList": test_base_zip(),
        "stageMetadataAndDescribeSource": test_stage_metadata(),
        "releaseMetadata": test_release_metadata(),
        "releaseIdentityGate": test_release_identity_gate(),
        "documentationAuditAllTextAndBaseline": test_documentation_audit_scan(),
        "licenseAndExactMetadataAudits": test_license_and_metadata_audits(),
        "releaseStateAndVersionBoundaries": test_release_state_and_version_boundaries(),
    }
    print(json.dumps({
        "status": "passed",
        "groups": len(groups),
        "assertions": sum(groups.values()),
        "details": groups,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
