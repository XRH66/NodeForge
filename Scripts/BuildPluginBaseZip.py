"""Build the ordinary-plugin base ZIP from a staged NodeForge plugin."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import zipfile
from pathlib import Path
from typing import Iterable


REQUIRED_METADATA = ("Catalog.json", "Operations.json", "GraphRequestSchema.json")
REQUIRED_ROOT = ("NodeForge.uplugin", "InstallationManifest.json", "ThirdPartyNotices.md")
PACKAGE_DIR = "NodeForge"
PACKAGE_MANAGED_ROOT_FILES = {
    "Readme.md",
    "PackageManifest.json",
    "NodeForge/Readme.md",
}
PACKAGE_MANAGED_PREFIXES = ("NodeForge/Docs/",)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def fail(code: str, message: str) -> None:
    raise ValueError(f"{code}: {message}")


def require_file(path: Path, label: str) -> Path:
    path = path.resolve()
    if not path.is_file():
        fail("missing_file", f"{label}: {path}")
    return path


def archive_entries(path: Path) -> set[str]:
    path = require_file(path, "baseline ZIP")
    with zipfile.ZipFile(path, "r") as archive:
        entries = {
            item.filename
            for item in archive.infolist()
            if not item.is_dir()
        }
    if not entries:
        fail("empty_baseline", str(path))
    return entries


def package_managed_entry(name: str) -> bool:
    return (
        name in PACKAGE_MANAGED_ROOT_FILES
        or any(name.startswith(prefix) for prefix in PACKAGE_MANAGED_PREFIXES)
    )


def expected_base_entries(
    baseline_zip: Path,
    additions: list[str],
) -> tuple[set[str], dict]:
    baseline = archive_entries(baseline_zip)
    package_managed = sorted(name for name in baseline if package_managed_entry(name))
    expected = {name for name in baseline if not package_managed_entry(name)}
    normalized_additions = sorted(set(additions))
    if len(normalized_additions) != len(additions):
        fail("duplicate_expected_addition", "allow-added-entry values must be unique")
    for name in normalized_additions:
        if (
            not name.startswith(PACKAGE_DIR + "/")
            or name.endswith("/")
            or "\\" in name
            or "\x00" in name
        ):
            fail("invalid_expected_addition", name)
        if name in baseline:
            fail("baseline_addition_overlap", name)
        expected.add(name)
    return expected, {
        "baselineZip": str(baseline_zip.resolve()),
        "baselineEntries": len(baseline),
        "packageManagedExcluded": package_managed,
        "allowedAdditions": normalized_additions,
        "expectedEntries": len(expected),
    }


def enforce_expected_entries(
    selected: list[tuple[Path, str]],
    baseline_zip: Path,
    additions: list[str],
) -> dict:
    actual = {name for _, name in selected}
    expected, evidence = expected_base_entries(baseline_zip, additions)
    extra = sorted(actual - expected)
    missing = sorted(expected - actual)
    if extra or missing:
        fail(
            "expected_file_list_mismatch",
            json.dumps(
                {
                    "baselineZip": evidence["baselineZip"],
                    "extraEntries": extra,
                    "missingEntries": missing,
                },
                ensure_ascii=False,
            ),
        )
    evidence["actualEntries"] = len(actual)
    evidence["status"] = "passed"
    return evidence


def files_under(root: Path, directory: Path) -> Iterable[Path]:
    base = root / directory
    if not base.is_dir():
        return ()
    return (
        path
        for path in sorted(base.rglob("*"))
        if path.is_file()
        and "__pycache__" not in path.parts
        and path.suffix.lower() not in (".pyc", ".pyo")
    )


def collect(plugin_root: Path, include_source: bool) -> list[tuple[Path, str]]:
    plugin_root = plugin_root.resolve()
    dll = require_file(
        plugin_root / "Binaries/Win64/UnrealEditor-NodeForgeEditor.dll",
        "plugin DLL",
    )
    require_file(plugin_root / "Binaries/Win64/UnrealEditor.modules", "module manifest")
    for name in REQUIRED_ROOT:
        require_file(plugin_root / name, name)
    for name in REQUIRED_METADATA:
        require_file(plugin_root / "Metadata" / name, "Metadata/" + name)

    installation = load(plugin_root / "InstallationManifest.json")
    catalog = load(plugin_root / "Metadata/Catalog.json")
    dll_sha = digest(dll)
    if installation.get("binarySha256") != dll_sha:
        fail("installation_dll_mismatch", str(plugin_root / "InstallationManifest.json"))
    if catalog.get("binarySha256") != dll_sha:
        fail("catalog_dll_mismatch", str(plugin_root / "Metadata/Catalog.json"))
    if not isinstance(catalog.get("catalogDigest"), str) or len(catalog["catalogDigest"]) != 64:
        fail("catalog_digest_missing", str(plugin_root / "Metadata/Catalog.json"))

    selected: list[tuple[Path, str]] = []
    for name in REQUIRED_ROOT:
        selected.append((plugin_root / name, PACKAGE_DIR + "/" + name))
    selected.append((dll, PACKAGE_DIR + "/Binaries/Win64/UnrealEditor-NodeForgeEditor.dll"))
    selected.append((plugin_root / "Binaries/Win64/UnrealEditor.modules",
                     PACKAGE_DIR + "/Binaries/Win64/UnrealEditor.modules"))
    for name in REQUIRED_METADATA:
        selected.append((plugin_root / "Metadata" / name, PACKAGE_DIR + "/Metadata/" + name))
    for directory in ("Resources", "Licenses", "Examples"):
        for path in files_under(plugin_root, Path(directory)):
            selected.append((path, PACKAGE_DIR + "/" + path.relative_to(plugin_root).as_posix()))
    if include_source:
        for path in files_under(plugin_root, Path("Source")):
            selected.append((path, PACKAGE_DIR + "/" + path.relative_to(plugin_root).as_posix()))

    # The v1.1.2 ordinary base was a flat file list (no directory entries),
    # sorted by path, and the package step consumed this layout directly.
    selected.sort(key=lambda item: item[1])
    names = [name for _, name in selected]
    if len(names) != len(set(names)):
        fail("duplicate_zip_path", "plugin tree produced duplicate paths")
    return selected


def build(
    plugin_root: Path,
    output: Path,
    include_source: bool,
    receipt: Path | None,
    baseline_zip: Path,
    additions: list[str],
) -> dict:
    output = output.resolve()
    if output.exists():
        fail("output_exists", str(output))
    if receipt:
        receipt = receipt.resolve()
        if receipt.exists():
            fail("output_exists", str(receipt))
    selected = collect(plugin_root, include_source)
    expected_files = enforce_expected_entries(selected, baseline_zip, additions)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".partial")
    if temporary.exists():
        temporary.unlink()
    rows = []
    try:
        with zipfile.ZipFile(
            temporary,
            "x",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=6,
        ) as archive:
            for source, name in selected:
                archive.write(source, name)
                rows.append({
                    "path": name,
                    "bytes": source.stat().st_size,
                    "sha256": digest(source),
                    "mtime_ns": source.stat().st_mtime_ns,
                })
        os.replace(temporary, output)
    except Exception:
        if temporary.exists():
            temporary.unlink()
        raise

    result = {
        "format": "NodeForgePluginBaseZip1",
        "status": "passed",
        "pluginRoot": str(plugin_root.resolve()),
        "zip": {
            "path": str(output),
            "bytes": output.stat().st_size,
            "sha256": digest(output),
            "entries": len(rows),
            "compression": "ZIP_DEFLATED",
            "compresslevel": 6,
            "directoryEntries": False,
        },
        "dllSha256": digest(plugin_root.resolve() /
                            "Binaries/Win64/UnrealEditor-NodeForgeEditor.dll"),
        "files": rows,
        "includeSource": include_source,
        "expectedFiles": expected_files,
        "layoutBasis": "v1.1.2 OrdinaryBase.zip: flat NodeForge/ file list, no directory entries",
    }
    if receipt:
        receipt.parent.mkdir(parents=True, exist_ok=True)
        receipt.write_text(
            json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
    return result


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plugin-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--baseline-zip", required=True, type=Path,
                        help="Frozen ordinary ZIP whose file list defines the required baseline")
    parser.add_argument("--allow-added-entry", action="append", default=[],
                        help="Explicit new final-package entry approved for this release")
    parser.add_argument("--exclude-source", action="store_true",
                        help="Omit Source/; not the default for R3 stage output")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    result = build(
        args.plugin_root,
        args.output,
        not args.exclude_source,
        args.receipt,
        args.baseline_zip,
        args.allow_added_entry,
    )
    print(json.dumps({
        "status": "passed",
        "zip": result["zip"],
        "dllSha256": result["dllSha256"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2)
