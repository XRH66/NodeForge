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
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def fail(code: str, message: str) -> None:
    raise ValueError(f"{code}: {message}")


def resolve_input(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute():
        path = ROOT / path
    path = path.resolve()
    if not path.is_file():
        fail("missing_file", str(path))
    return path


def asset_path(value: str) -> Path:
    return resolve_input(value)


def build(input_path: Path, output_dir: Path) -> dict[str, Any]:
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

    installation = load(resolve_input(config["installationManifest"]))
    catalog = load(resolve_input(config["catalog"]))
    contract = load(resolve_input(config["toolContract"]))
    docs = load(resolve_input(config["documentationManifest"]))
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
