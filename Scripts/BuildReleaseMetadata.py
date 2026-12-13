"""Generate ReleaseManifest.json and Checksums.sha256 from parameterized inputs."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        fail("invalid_json", f"{path}: {exc.msg} at line {exc.lineno}")


def write(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def fail(code: str, message: str) -> None:
    raise ValueError(f"{code}: {message}")


def resolve_input(value: str, repo_root: Path = ROOT) -> Path:
    path = Path(value)
    if not path.is_absolute():
        path = repo_root / path
    path = path.resolve()
    if not path.is_relative_to(repo_root.resolve()):
        fail("path_outside_workspace", str(path))
    if not path.is_file():
        fail("missing_file", str(path))
    return path


def asset_path(value: str, repo_root: Path = ROOT) -> Path:
    return resolve_input(value, repo_root)


def contract_difference(root_contract: dict[str, Any], released_contract: dict[str, Any]) -> str | None:
    top_level = (
        "bundleId",
        "docsManifest",
        "bridgeVersion",
        "editorApiVersion",
        "profile",
        "operationsSnapshot",
        "operationsSnapshotSha256",
    )
    changed = [
        key for key in top_level if root_contract.get(key) != released_contract.get(key)
    ]
    root_tools = root_contract.get("tools")
    released_tools = released_contract.get("tools")
    if not isinstance(root_tools, list) or not isinstance(released_tools, list):
        changed.append("tools")
    else:
        root_names = [tool.get("name") for tool in root_tools if isinstance(tool, dict)]
        released_names = [
            tool.get("name") for tool in released_tools if isinstance(tool, dict)
        ]
        if root_names != released_names:
            changed.append("tools.order")
        else:
            for root_tool, released_tool in zip(root_tools, released_tools):
                name = released_tool.get("name")
                for field in ("description", "inputSchema", "outputSchema"):
                    if root_tool.get(field) != released_tool.get(field):
                        changed.append(f"tools[{name}].{field}")
    if root_contract.get("graphRequestSchema") != released_contract.get("graphRequestSchema"):
        changed.append("graphRequestSchema")
    return ", ".join(changed) if changed else None


def validate_release_identity(
    *,
    config: dict[str, Any],
    version: str,
    installation: dict[str, Any],
    root_contract_path: Path,
    released_contract_path: Path,
    documentation_manifest_path: Path,
    repo_root: Path = ROOT,
) -> None:
    repo_root = repo_root.resolve()
    for label, path in (
        ("rootToolContract", root_contract_path),
        ("releasedToolContract", released_contract_path),
        ("documentationManifest", documentation_manifest_path),
    ):
        resolved = path.resolve()
        if not resolved.is_relative_to(repo_root):
            fail("path_outside_workspace", f"{label}: {resolved}")
        if not resolved.is_file():
            fail("missing_file", f"{label}: {resolved}")

    expected_bundle = "NodeForge-" + version
    expected_docs = repo_root / "Docs" / f"Versions/v{version}" / "Manifest.json"
    expected_docs_rel = expected_docs.relative_to(repo_root).as_posix()
    if documentation_manifest_path.resolve() != expected_docs.resolve():
        fail(
            "root_docs_identity_mismatch",
            f"documentationManifest={documentation_manifest_path}",
        )

    root_contract = load(root_contract_path)
    released_contract = load(released_contract_path)
    docs = load(documentation_manifest_path)
    for label, value in (
        ("rootToolContract", root_contract),
        ("releasedToolContract", released_contract),
        ("documentationManifest", docs),
    ):
        if not isinstance(value, dict):
            fail("root_schema_mismatch", f"{label} must be an object")

    for label, contract in (
        ("rootToolContract", root_contract),
        ("releasedToolContract", released_contract),
    ):
        if contract.get("bundleId") != expected_bundle:
            fail(
                "root_docs_identity_mismatch",
                f"{label}.bundleId={contract.get('bundleId')!r}, expected {expected_bundle!r}",
            )
        if contract.get("docsManifest") != expected_docs_rel:
            fail(
                "root_docs_identity_mismatch",
                f"{label}.docsManifest={contract.get('docsManifest')!r}, expected {expected_docs_rel!r}",
            )

    if root_contract.get("bridgeVersion") != config["bridgeVersion"]:
        fail(
            "root_schema_mismatch",
            f"rootToolContract.bridgeVersion={root_contract.get('bridgeVersion')!r}",
        )
    if released_contract.get("bridgeVersion") != config["bridgeVersion"]:
        fail(
            "root_schema_mismatch",
            f"releasedToolContract.bridgeVersion={released_contract.get('bridgeVersion')!r}",
        )
    difference = contract_difference(root_contract, released_contract)
    if difference:
        fail("root_schema_mismatch", difference)

    expected_publication = config.get("publicationStatus", "released")
    docs_checks = (
        ("bundleId", docs.get("bundleId"), expected_bundle),
        ("bridgeVersion", docs.get("bridgeVersion"), config["bridgeVersion"]),
        ("binarySha256", docs.get("binarySha256"), installation.get("binarySha256")),
        ("publicationStatus", docs.get("publicationStatus"), expected_publication),
        ("aiVersion", docs.get("aiVersion"), version),
    )
    for field, actual, expected in docs_checks:
        if actual != expected:
            fail(
                "root_docs_identity_mismatch",
                f"documentationManifest.{field}={actual!r}, expected {expected!r}",
            )

    if root_contract_path.resolve().read_bytes() != released_contract_path.resolve().read_bytes():
        fail(
            "root_tool_contract_mismatch",
            "root and released ToolContract are not byte-identical",
        )


def build(
    input_path: Path,
    output_dir: Path,
    *,
    root_contract_path: Path | None = None,
) -> dict[str, Any]:
    input_path = input_path.resolve()
    output_dir = output_dir.resolve()
    if not input_path.is_relative_to(ROOT):
        fail("path_outside_workspace", f"input: {input_path}")
    if not input_path.is_file():
        fail("missing_file", f"input: {input_path}")
    if not output_dir.is_relative_to(ROOT):
        fail("path_outside_workspace", f"output: {output_dir}")
    config = load(input_path)
    if not isinstance(config, dict):
        fail("invalid_input", "release metadata input must be an object")
    required = (
        "version", "tag", "sourceRef", "releaseId", "installationManifest",
        "catalog", "toolContract", "documentationManifest", "bridgeVersion",
        "assets", "docsBundle",
    )
    missing = [name for name in required if name not in config]
    if missing:
        fail("missing_field", ", ".join(missing))
    version = str(config["version"])
    if not version or version != str(config["tag"]).removeprefix("v"):
        fail("version_mismatch", f"version={version} tag={config['tag']}")
    if output_dir.exists():
        fail("output_exists", str(output_dir))

    installation_path = resolve_input(config["installationManifest"])
    catalog_path = resolve_input(config["catalog"])
    released_contract_path = resolve_input(config["toolContract"])
    documentation_manifest_path = resolve_input(config["documentationManifest"])
    root_contract_path = (
        resolve_input(root_contract_path)
        if root_contract_path is not None
        else resolve_input("Tools/NodeForgeMcp/ToolContract.json")
    )
    installation = load(installation_path)
    catalog = load(catalog_path)
    contract = load(released_contract_path)
    docs = load(documentation_manifest_path)
    validate_release_identity(
        config=config,
        version=version,
        installation=installation,
        root_contract_path=root_contract_path,
        released_contract_path=released_contract_path,
        documentation_manifest_path=documentation_manifest_path,
    )
    binary_sha = installation.get("binarySha256")
    catalog_digest = catalog.get("catalogDigest")
    tools = contract.get("tools")
    pages = docs.get("pages")
    if not isinstance(binary_sha, str) or len(binary_sha) != 64:
        fail("binary_sha_missing", config["installationManifest"])
    if not isinstance(catalog_digest, str) or len(catalog_digest) != 64:
        fail("catalog_digest_missing", config["catalog"])
    if not isinstance(tools, list):
        fail("tool_count_missing", config["toolContract"])
    if not isinstance(pages, list):
        fail("page_count_missing", config["documentationManifest"])
    if config.get("docsBundle") != "NodeForge-" + version:
        fail("version_mismatch", f"docsBundle={config.get('docsBundle')!r}")

    assets = config["assets"]
    if not isinstance(assets, list) or not assets:
        fail("missing_assets", "assets must be a non-empty array")
    normalized_assets = []
    for index, item in enumerate(assets):
        if not isinstance(item, dict):
            fail("invalid_asset", str(index))
        for field in ("name", "kind", "file", "assetId"):
            if field not in item:
                fail("missing_field", f"assets[{index}].{field}")
        if item.get("version") != version:
            fail("version_mismatch", f"assets[{index}].version")
        path = asset_path(item["file"])
        actual_sha = digest(path)
        if item.get("sha256") not in (None, actual_sha):
            fail("sha256_mismatch", f"assets[{index}]")
        actual_bytes = path.stat().st_size
        if item.get("bytes") not in (None, actual_bytes):
            fail("bytes_mismatch", f"assets[{index}]")
        name = item["name"]
        if not isinstance(name, str) or not name:
            fail("invalid_asset", str(index))
        normalized_assets.append({
            "id": item["assetId"],
            "name": name,
            "kind": item["kind"],
            "version": version,
            "bytes": actual_bytes,
            "sha256": actual_sha,
            "url": item.get("url") or (
                str(config.get("downloadBaseUrl", "")).rstrip("/") + "/" + name
            ),
            "apiUrl": item.get("apiUrl"),
        })

    manifest = {
        "format": "NodeForgeRelease1",
        "product": config.get("product", "NodeForge"),
        "version": version,
        "tag": config["tag"],
        "sourceRef": config["sourceRef"],
        "releaseId": config["releaseId"],
        "engineVersion": config["engineVersion"],
        "platform": config["platform"],
        "installationSchemaVersion": config.get("installationSchemaVersion", 1),
        "layouts": config.get("layouts", ["engineMarketplace", "enginePlugin", "projectPlugin"]),
        "binarySha256": binary_sha,
        "bridgeVersion": config["bridgeVersion"],
        "sdkVersion": config["sdkVersion"],
        "pythonVersion": config["pythonVersion"],
        "abi": config["abi"],
        "catalogDigest": catalog_digest,
        "tools": len(tools),
        "documentationPages": len(pages),
        "docsBundle": config["docsBundle"],
        "assets": normalized_assets,
        "matchingPluginAndAiRequired": config.get("matchingPluginAndAiRequired", True),
        "aiIncludesPluginCore": config.get("aiIncludesPluginCore", False),
    }
    output_dir.mkdir(parents=True)
    manifest_path = output_dir / "ReleaseManifest.json"
    write(manifest_path, manifest)
    names = [item["name"] for item in normalized_assets] + ["ReleaseManifest.json"]
    checksums = "".join(
        f"{digest(output_dir / name) if name == 'ReleaseManifest.json' else item['sha256']}  {name}\n"
        for name, item in zip(names[:-1], normalized_assets)
    )
    checksums += f"{digest(manifest_path)}  ReleaseManifest.json\n"
    checksum_path = output_dir / "Checksums.sha256"
    checksum_path.write_text(checksums, encoding="utf-8")
    return {
        "status": "passed",
        "output": str(output_dir),
        "manifest": str(manifest_path),
        "checksums": str(checksum_path),
        "tools": len(tools),
        "documentationPages": len(pages),
        "assets": len(normalized_assets),
    }


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    result = build(args.input.resolve(), args.output_dir.resolve())
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2)
