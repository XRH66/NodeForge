"""Offline negative and regression checks for the R2c release tools."""
from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
INSTALLED = Path(r"X:/UnrealEngine/UE_5.3/Engine/Plugins/Marketplace/NodeForge")
CATALOG_REPORT = ROOT / "Reports/20261206ReleasePlan/R2a21/Runs/AssetReadNative/Raw/R2a16GraphCatalogNative.json"
DESCRIBE_REPORT = ROOT / "Reports/20261206ReleasePlan/R2a21/Runs/QueryUi/Raw/DescribeClientResult.json"
DESCRIBE_IDENTITY = ROOT / "Reports/20261206ReleasePlan/R2a21/Runs/QueryUi/Raw/Identity.json"
SOURCE_MANIFEST = ROOT / "Reports/20261206ReleasePlan/Install37/AfterInstallFiles.json"
OPERATIONS = INSTALLED / "Metadata/Operations.json"
BASELINE_ZIP = ROOT / "Deliverables/Release112/NodeForge-1.1.2-UE5.3.2-Windows.zip"
RELEASE_INPUT = ROOT / "Reports/20261206ReleasePlan/R2c/Regression112/Input.json"
OLD_RELEASE = ROOT / "Releases/1.1.2"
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
                "e19dccab67ac16d84761ccf16e4a5ec37761cea7d7e9a333835811207946ea84",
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
) -> list[str]:
    args = [
        "--plugin-root", str(INSTALLED),
        "--project", str(ROOT / "ValidationProject/RegressionRuns/NFCRelTool1/NFCRelTool1.uproject"),
        "--catalog-report", str(CATALOG_REPORT),
        "--operations-from-describe", str(operations_report),
        "--describe-identity", str(identity),
        "--operations-reference", str(OPERATIONS),
        "--expected-dll-sha256",
        "e19dccab67ac16d84761ccf16e4a5ec37761cea7d7e9a333835811207946ea84",
        "--expected-catalog-digest",
        "5531e81860370f04bd0e79bd4363d766a483eee3e4e59944bee7c2c47b43bd00",
        "--output", str(output),
    ]
    if source_root is None:
        args.extend(["--describe-source-manifest", str(source_manifest)])
    else:
        args.extend(["--describe-source-root", str(source_root)])
    return args


def test_stage_metadata() -> int:
    assertions = 0
    with tempfile.TemporaryDirectory(prefix="NodeForgeReleaseTools2") as raw:
        tmp = Path(raw)
        positive_output = tmp / "positive"
        positive = run(
            "BuildStageMetadata.py",
            *stage_metadata_args(
                positive_output,
                DESCRIBE_REPORT,
                DESCRIBE_IDENTITY,
                SOURCE_MANIFEST,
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

        for label, report_path, identity_path, manifest_path, error in cases:
            output = tmp / ("rejected-" + label)
            result = run(
                "BuildStageMetadata.py",
                *stage_metadata_args(output, report_path, identity_path, manifest_path),
            )
            require(result.returncode == 2, f"{label} negative did not fail")
            require(error in result.stderr, f"{label} negative did not report {error}")
            require(not output.exists(), f"{label} negative wrote output")
            assertions += 3
    return assertions


def test_release_metadata() -> int:
    assertions = 0
    with tempfile.TemporaryDirectory(prefix="NodeForgeReleaseTools3") as raw:
        tmp = Path(raw)
        generated = tmp / "generated"
        positive = run(
            "BuildReleaseMetadata.py",
            "--input", str(RELEASE_INPUT),
            "--output-dir", str(generated),
        )
        require(positive.returncode == 0, positive.stderr)
        for name in ("ReleaseManifest.json", "Checksums.sha256"):
            expected = (OLD_RELEASE / name).read_bytes()
            actual = (generated / name).read_bytes()
            require(expected == actual, f"v1.1.2 byte regression differs: {name}")
        assertions += 2

        exists = run(
            "BuildReleaseMetadata.py",
            "--input", str(RELEASE_INPUT),
            "--output-dir", str(generated),
        )
        require(exists.returncode == 2 and "output_exists" in exists.stderr,
                "existing release output was not rejected")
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
            result = run(
                "BuildReleaseMetadata.py",
                "--input", str(input_path),
                "--output-dir", str(tmp / label),
            )
            require(result.returncode == 2 and error in result.stderr,
                    f"{label} negative case did not report {error}")
            assertions += 1
    return assertions


def main() -> int:
    groups = {
        "baseZipAndExpectedFileList": test_base_zip(),
        "stageMetadataAndDescribeSource": test_stage_metadata(),
        "releaseMetadata": test_release_metadata(),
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
