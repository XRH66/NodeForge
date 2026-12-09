"""Validate the authored resource examples against catalog, schema and engine files."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Scripts"))

from BuildNodeForgeUsageDocs import graph_request_schema  # noqa: E402


DEFAULT_CATALOG = ROOT / "Reports/20261206ReleasePlan/R2c/Trial/CommandletRun/Metadata/Catalog.json"
DEFAULT_EXAMPLES = [
    ROOT / "Docs/PluginControl/DocumentationSources/Examples/ResourceMaterialV3.json",
    ROOT / "Docs/PluginControl/DocumentationSources/Examples/ResourceMaterialV2.json",
]
ENGINE_ASSET_ROOT = Path(r"X:/UnrealEngine/UE_5.3/Engine/Content")


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fail(message: str) -> None:
    raise ValueError(message)


def example_nodes(example: dict) -> list[dict]:
    if example.get("version") == 3:
        graphs = example.get("graphs")
        if not isinstance(graphs, list) or len(graphs) != 1:
            fail("v3 example must contain exactly one graph")
        nodes = graphs[0].get("nodes")
    else:
        nodes = example.get("nodes")
    if not isinstance(nodes, list):
        fail("example nodes are missing")
    return nodes


def find_pattern(schema: dict, field: str) -> str | None:
    matches: set[str] = set()

    def visit(value):
        if isinstance(value, dict):
            if field in value and isinstance(value[field], dict):
                pattern = value[field].get("pattern")
                if isinstance(pattern, str):
                    matches.add(pattern)
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(schema)
    return next(iter(matches)) if len(matches) == 1 else None


def engine_file(source: str) -> Path:
    if not source.startswith("/Engine/"):
        fail("engine resource path must start with /Engine/: " + source)
    relative = source[len("/Engine/"):]
    object_name = relative.rsplit("/", 1)[-1]
    package = relative[: -(len(object_name))] + object_name.split(".", 1)[0]
    return ENGINE_ASSET_ROOT / (package + ".uasset")


def check_example(path: Path, example: dict, catalog: dict, schema: dict) -> dict:
    from jsonschema import Draft202012Validator

    try:
        Draft202012Validator(schema).validate(example)
    except Exception as exc:
        raise ValueError(f"{path.name}: schema validation failed: {exc.message}") from exc
    request_pattern = find_pattern(schema, "requestId")
    if request_pattern is None:
        fail("requestId pattern is not singular")
    if re.fullmatch(request_pattern, example.get("requestId", "")) is None:
        fail("requestId does not match schema pattern")

    nodes = example_nodes(example)
    material_rows = catalog["catalog"]["material"]["nodes"]
    by_class: dict[str, list[dict]] = {}
    for row in material_rows:
        by_class.setdefault(row["class"], []).append(row)

    node_checks = []
    for node in nodes:
        candidates = by_class.get(node["class"], [])
        properties = node.get("properties", {})
        if not isinstance(properties, dict):
            fail("node properties are not an object: " + node["id"])
        property_keys = sorted(properties)
        matching = [
            row
            for row in candidates
            if set(property_keys) <= set(row.get("properties", {}))
        ]
        if not candidates:
            fail("node class is absent from catalog: " + node["class"])
        if not matching:
            fail(
                "node properties are absent from every catalog row: "
                + node["id"]
                + " "
                + ",".join(property_keys)
            )
        node_checks.append(
            {
                "id": node["id"],
                "class": node["class"],
                "catalogClassCount": len(candidates),
                "properties": property_keys,
                "status": "passed",
            }
        )

    resources = []
    for node in nodes:
        class_name = node["class"]
        properties = node.get("properties", {})
        binding = node.get("binding", {})
        if class_name.endswith("MaterialExpressionMaterialFunctionCall"):
            if example.get("version") == 3:
                source = binding.get("path")
                declared = binding.get("assetSha256")
            else:
                source = properties.get("MaterialFunction")
                declared = properties.get("FunctionAssetSha256")
            if not isinstance(source, str):
                fail("material function source is missing: " + node["id"])
            actual_path = engine_file(source)
            if not actual_path.is_file():
                fail("material function file is missing: " + str(actual_path))
            actual_sha = digest(actual_path)
            if declared != actual_sha:
                fail(
                    "material function SHA differs: "
                    + source
                    + " declared="
                    + str(declared)
                    + " actual="
                    + actual_sha
                )
            resources.append(
                {
                    "kind": "MaterialFunction",
                    "source": source,
                    "file": str(actual_path),
                    "declaredSha256": declared,
                    "actualSha256": actual_sha,
                    "shaMatches": True,
                }
            )
        texture = properties.get("Texture")
        if isinstance(texture, str):
            actual_path = engine_file(texture)
            if not actual_path.is_file():
                fail("texture file is missing: " + str(actual_path))
            actual_sha = digest(actual_path)
            declared = properties.get("TextureAssetSha256")
            if declared is not None and declared != actual_sha:
                fail(
                    "texture SHA differs: "
                    + texture
                    + " declared="
                    + str(declared)
                    + " actual="
                    + actual_sha
                )
            resources.append(
                {
                    "kind": "Texture2D",
                    "source": texture,
                    "file": str(actual_path),
                    "declaredSha256": declared,
                    "actualSha256": actual_sha,
                    "shaMatches": declared in (None, actual_sha),
                    "schemaHasTextureShaField": declared is not None,
                }
            )

    return {
        "path": path.relative_to(ROOT).as_posix(),
        "bytes": path.stat().st_size,
        "sha256": digest(path),
        "version": example["version"],
        "requestId": example["requestId"],
        "requestIdMatchesPattern": True,
        "assetPath": (
            example.get("target", {}).get("assetPath")
            if example["version"] == 3
            else example.get("assetPath")
        ),
        "catalogDigestMatches": example.get("catalogDigest")
        == catalog.get("catalogDigest"),
        "nodes": node_checks,
        "resources": resources,
        "status": "passed",
    }


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--example", action="append", type=Path, default=[])
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    catalog = load(args.catalog)
    schema = graph_request_schema(catalog)
    from jsonschema import Draft202012Validator

    Draft202012Validator.check_schema(schema)
    examples = args.example or DEFAULT_EXAMPLES
    results = []
    for path in examples:
        example = load(path)
        results.append(check_example(path.resolve(), example, catalog, schema))

    parameter_pattern = find_pattern(schema, "ParameterName")
    node_id_pattern = find_pattern(schema, "id")
    request_pattern = find_pattern(schema, "requestId")
    if parameter_pattern != "^[A-Za-z0-9]{1,64}$":
        fail("ParameterName pattern is not underscore-free")
    if node_id_pattern != "^[A-Za-z0-9_]{1,64}$":
        fail("node id pattern does not permit underscores")
    if request_pattern != "^[A-Za-z0-9_]{1,64}$":
        fail("requestId pattern does not permit underscores")

    result = {
        "format": "NodeForgeResourceExampleCheck1",
        "status": "passed",
        "catalog": {
            "path": args.catalog.resolve().relative_to(ROOT).as_posix(),
            "sha256": digest(args.catalog),
            "catalogDigest": catalog["catalogDigest"],
        },
        "schema": {
            "sha256": hashlib.sha256(
                (
                    json.dumps(schema, ensure_ascii=False, indent=2, allow_nan=False)
                    + "\n"
                ).encode("utf-8")
            ).hexdigest(),
            "requestIdPattern": request_pattern,
            "nodeIdPattern": node_id_pattern,
            "parameterNamePattern": parameter_pattern,
        },
        "examples": results,
        "changes": [
            {
                "field": "catalogDigest",
                "before": "be97bf57d226778102038c261c556b89b262197c78158fe16ca293de709d8847",
                "after": catalog["catalogDigest"],
                "appliesTo": ["ResourceMaterialV3.json", "ResourceMaterialV2.json"],
            },
            {
                "field": "assetPath",
                "before": "/Game/NodeForgeTests/ExampleRun/MResource",
                "after": "/Game/NodeForge/Materials/MResource/MResource",
                "appliesTo": ["ResourceMaterialV3.json", "ResourceMaterialV2.json"],
            },
            {
                "field": "MaterialFunction SHA",
                "before": "6738a8b58e1f9b0448ac3b2c50f8ee621fb1870a0c2693542d7ea06ec83d6aa5",
                "after": "6738a8b58e1f9b0448ac3b2c50f8ee621fb1870a0c2693542d7ea06ec83d6aa5",
                "result": "unchanged",
            },
            {
                "field": "Texture2D SHA",
                "before": None,
                "after": "121e117f516ca661ee46469e8d08d7450899e5ae2a1592b1df312e1e497d5749",
                "result": "actual engine file SHA recorded; schema/example has no texture SHA field",
            },
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"status": "passed", "examples": len(results), "output": str(args.output)}))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2)
