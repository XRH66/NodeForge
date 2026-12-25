"""Shared, path-injected helpers for installed-only GUI case modules."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
import struct
from pathlib import Path


DEFAULT_PANEL_DIRECTORY = "/Game/NodeForge"

REQUIRED_IMPORT_CHECKS = (
    "validation",
    "build",
    "initialReadback",
    "compile",
    "finalReadback",
    "publish",
    "save",
)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def text_sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _normalize_directory(value):
    path = value.strip().replace("\\", "/")
    while "//" in path:
        path = path.replace("//", "/")
    path = path.rstrip("/")
    if not path or path == "/Game":
        return DEFAULT_PANEL_DIRECTORY
    if path.casefold().startswith("game/"):
        path = "/Game/" + path[5:]
    elif path.casefold() == "game":
        return DEFAULT_PANEL_DIRECTORY
    elif not path.startswith("/Game/"):
        path = DEFAULT_PANEL_DIRECTORY + "/" + path.lstrip("/")
    return path


def _sanitize_leaf_name(value, fallback):
    result = "".join(
        character
        if (
            "A" <= character <= "Z"
            or "a" <= character <= "z"
            or "0" <= character <= "9"
            or character == "_"
        )
        else "_"
        if character in ("-", " ")
        else ""
        for character in value
    )
    result = result.strip("_") or fallback
    return result[:56]


def classify_panel_target_path(
    raw_path,
    asset_type,
    default_directory=DEFAULT_PANEL_DIRECTORY,
    parent_material_path="",
):
    """Independent Python statement of the v1.2.0 panel target classification."""
    root = _normalize_directory(default_directory)
    raw = raw_path.strip().replace("\\", "/").rstrip("/")
    if "." in raw:
        raw = raw.split(".", 1)[0]
    fallback = {
        "Blueprint": "BP_Asset",
        "MaterialInstance": "MI_Asset",
    }.get(asset_type, "M_Asset")
    raw_leaf = raw.rsplit("/", 1)[-1] if raw else fallback
    leaf = _sanitize_leaf_name(raw_leaf, fallback)
    relative = not raw.startswith("/Game/")
    raw_folder = raw.rsplit("/", 1)[0] if raw else ""
    flat_folders = {
        root.casefold(),
        "/game/nodeforge",
        "/game/nodeforgetests",
        "/game",
        (root + "/Materials").casefold(),
        (root + "/Blueprints").casefold(),
        "/game/nodeforge/materials",
        "/game/nodeforge/blueprints",
    }
    flat = not relative and raw_folder.casefold() in flat_folders
    if relative or flat:
        if asset_type == "Blueprint":
            return root + "/Blueprints/" + leaf + "/" + leaf
        if asset_type == "MaterialInstance":
            parent = parent_material_path.strip()
            if "." in parent:
                parent = parent.split(".", 1)[0]
            if parent.startswith("/Game/"):
                parent_folder = parent.rsplit("/", 1)[0]
                if parent_folder.startswith("/Game/") and len(parent_folder) > 6:
                    return parent_folder + "/" + leaf
            return root + "/Materials/" + leaf + "/" + leaf
        return root + "/Materials/" + leaf + "/" + leaf
    return raw_folder + "/" + leaf


def with_asset_path(document, asset_path):
    expected = copy.deepcopy(document)
    expected["assetPath"] = asset_path
    return expected


def normalization_summary(changes):
    return "已自动补齐/规范化：" + "、".join(changes) + "。"


def expected_prepare_copy_identity(document, default_directory=DEFAULT_PANEL_DIRECTORY):
    source = document["assetPath"]
    parent, leaf = source.rsplit("/", 1)
    digits = len(leaf)
    while digits > 0 and leaf[digits - 1].isdigit():
        digits -= 1
    base = leaf
    if digits < len(leaf) and digits > 4 and leaf[digits - 4 : digits] == "Copy":
        base = leaf[: digits - 4]
    stem = base[:54] + "Copy"
    copy_leaf = stem + "1"
    prepared_asset_path = parent + "/" + copy_leaf
    request_id = copy_leaf + "_v01"
    normalized_asset_path = classify_panel_target_path(
        prepared_asset_path, document["assetType"], default_directory
    )
    return prepared_asset_path, request_id, normalized_asset_path


def is_relayout_request_id(value):
    return re.fullmatch(r"GraphLayout[0-9A-Fa-f]{32}", value or "") is not None


def write_new(path, value):
    path = Path(path)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def make_ref(path_root):
    root = Path(path_root).resolve()

    def ref(path):
        return Path(path).resolve().relative_to(root).as_posix()

    return ref


def subset_errors(expected, actual, location="value", number_policy="double"):
    """Compare typed native values; extra fields are allowed, magnitude-sized gaps are not."""
    errors = []
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return [location + ": expected object in actual readback"]
        for key, value in expected.items():
            if key not in actual:
                errors.append(location + "." + key + ": missing in actual readback")
            else:
                errors.extend(
                    subset_errors(
                        value, actual[key], location + "." + key, number_policy
                    )
                )
    elif isinstance(expected, list):
        if not isinstance(actual, list) or len(expected) != len(actual):
            return [location + ": actual array length differs"]
        for index, value in enumerate(expected):
            errors.extend(
                subset_errors(
                    value, actual[index], "{}[{}]".format(location, index), number_policy
                )
            )
    elif isinstance(expected, bool):
        if expected is not actual:
            errors.append(location + ": boolean differs")
    elif isinstance(expected, (int, float)):
        good = (
            not isinstance(actual, bool)
            and isinstance(actual, (int, float))
            and math.isfinite(actual)
            and math.isfinite(expected)
        )
        if good:
            if isinstance(expected, int) or number_policy == "exact":
                good = expected == actual
            elif number_policy == "float32":
                try:
                    wanted = struct.unpack("<f", struct.pack("<f", expected))[0]
                    good = math.isfinite(wanted) and actual == wanted
                except (OverflowError, struct.error):
                    good = False
            elif number_policy == "double":
                tolerance = min(1e-3, max(1e-6, abs(expected) * 1e-15))
                good = abs(expected - actual) <= tolerance
            else:
                raise ValueError("Unknown numeric comparison policy: " + number_policy)
        if not good:
            errors.append(location + ": numeric value differs")
    elif expected != actual:
        errors.append(location + ": value differs")
    return errors


def _normalize_graph_request(request):
    """Project NodeForgeGraph v3 to the v2 structural view expected by readback/layout checks."""
    if not isinstance(request, dict) or "nodes" in request:
        return request
    if request.get("version") != 3 and "graphs" not in request:
        return request
    asset = request.get("asset") if isinstance(request.get("asset"), dict) else {}
    target = request.get("target") if isinstance(request.get("target"), dict) else {}
    asset_type = asset.get("type") or target.get("assetKind") or request.get("assetType")
    graphs = request.get("graphs") if isinstance(request.get("graphs"), list) else []
    first_graph = graphs[0] if graphs and isinstance(graphs[0], dict) else {}
    nodes = first_graph.get("nodes", []) if isinstance(first_graph.get("nodes"), list) else []
    edges = first_graph.get("edges", []) if isinstance(first_graph.get("edges"), list) else []
    if asset_type == "Material":
        settings = asset.get("settings") if isinstance(asset.get("settings"), dict) else {}
    elif asset_type == "Blueprint":
        parent = asset.get("parent") if isinstance(asset.get("parent"), dict) else {}
        members = asset.get("members") if isinstance(asset.get("members"), dict) else {}
        raw_vars = members.get("variables", []) if isinstance(members.get("variables"), list) else []
        variables = []
        for var in raw_vars:
            if not isinstance(var, dict):
                continue
            item = dict(var)
            vtype = item.get("type")
            if isinstance(vtype, dict) and isinstance(vtype.get("name"), str):
                item["type"] = vtype["name"]
            variables.append(item)
        settings = {"parentClass": parent.get("class", ""), "variables": variables}
    elif asset_type == "MaterialInstance":
        parent = asset.get("parent") if isinstance(asset.get("parent"), dict) else {}
        params = asset.get("parameters") if isinstance(asset.get("parameters"), dict) else {}
        settings = {
            "parent": parent.get("path", ""),
            "parentAssetSha256": parent.get("assetSha256", ""),
            "scalarParameters": params.get("scalar", {}),
            "vectorParameters": params.get("vector", {}),
            "textureParameters": params.get("texture", {}),
        }
    else:
        settings = request.get("settings") if isinstance(request.get("settings"), dict) else {}
    return {
        **request,
        "assetType": asset_type,
        "nodes": nodes,
        "edges": edges,
        "settings": settings,
    }


def readback_errors(request, actual, function_signatures=None):
    """Independent structural checks; never accept a success flag alone."""
    if not isinstance(actual, dict):
        return ["Actual graph readback is missing"]
    request = _normalize_graph_request(request)
    errors = []
    number_policy = (
        "float32"
        if request.get("assetType") in ("Material", "MaterialInstance")
        else "double"
    )
    nodes = actual.get("nodes")
    if not isinstance(nodes, list):
        return ["Actual graph readback has no nodes array"]
    by_id = {node.get("id"): node for node in nodes if isinstance(node, dict)}
    expected_ids = {node["id"] for node in request["nodes"]}
    if len(nodes) != len(by_id) or set(by_id) != expected_ids:
        errors.append("Actual logical node IDs or count differ from input")
    for expected in request["nodes"]:
        found = by_id.get(expected["id"])
        if found is None:
            continue
        if (
            expected["class"]
            == "/Script/Engine.MaterialExpressionMaterialFunctionCall"
        ):
            signature = (function_signatures or {}).get(
                expected["properties"].get("MaterialFunction")
            )
            if signature is None:
                errors.append(
                    expected["id"]
                    + ": independent native function signature missing"
                )
            else:
                errors.extend(
                    subset_errors(
                        signature,
                        found.get("functionSignature"),
                        expected["id"] + ".functionSignature",
                        "float32",
                    )
                )
        for field in ["class", "properties", "defaults"]:
            if field in expected:
                errors.extend(
                    subset_errors(
                        expected[field],
                        found.get(field),
                        expected["id"] + "." + field,
                        number_policy,
                    )
                )
        if "position" in expected and found.get("position") != expected["position"]:
            errors.append(
                expected["id"] + ".position: explicit integer coordinates changed"
            )

    def edge_key(edge):
        if not isinstance(edge, dict):
            return ("INVALID", "", "", "")
        return tuple(
            str(edge.get(key)) for key in ("from", "output", "to", "input")
        )

    edges = actual.get("edges")
    if not isinstance(edges, list) or sorted(map(edge_key, edges)) != sorted(
        map(edge_key, request["edges"])
    ):
        errors.append("Actual edge endpoints, ports or count differ from input")
    errors.extend(
        subset_errors(
            request["settings"], actual.get("settings"), "settings", number_policy
        )
    )
    if (
        request["assetType"] == "Material"
        and actual.get("expressionCount") != len(request["nodes"])
    ):
        errors.append("Actual material expressionCount differs from input")
    if request["assetType"] == "MaterialInstance":
        if actual.get("nativeClass") != "/Script/Engine.MaterialInstanceConstant":
            errors.append("Actual native constant material instance class missing")
        for field in (
            "exactOverridesAndEffectiveValuesMatch",
            "parentBytesUnchanged",
            "matchesRequest",
        ):
            if actual.get(field) is not True:
                errors.append(
                    "Independent instance readback flag not passed: " + field
                )
        settings = actual.get("settings", {})
        for kind in ("scalarParameters", "vectorParameters", "textureParameters"):
            if set(settings.get(kind, {})) != set(request["settings"][kind]):
                errors.append("Extra or missing actual override keys: " + kind)
    if "layout" in actual:
        errors.extend(layout_errors(request, actual))
    return errors


def layout_positions(actual):
    """Persisted coordinates, independently keyed by logical ID (including root)."""
    layout = actual.get("layout", {}) if isinstance(actual, dict) else {}
    nodes = layout.get("nodes", []) if isinstance(layout, dict) else []
    return {
        node.get("id"): node.get("position")
        for node in nodes
        if isinstance(node, dict)
    }


def layout_errors(request, actual):
    """Check actual reported rectangles; do not reimplement the layout algorithm."""
    request = _normalize_graph_request(request)
    errors = []
    layout = actual.get("layout")
    if not isinstance(layout, dict) or not isinstance(layout.get("nodes"), list):
        return ["Layout report or layout nodes are missing"]
    for field in ("algorithm", "sizePolicy"):
        if not isinstance(layout.get(field), str) or not layout[field]:
            errors.append("layout." + field + ": missing provenance")
    requested = {node["id"]: node for node in request["nodes"]}
    real = {
        node.get("id"): node
        for node in actual.get("nodes", [])
        if isinstance(node, dict)
    }
    entries = layout["nodes"]
    by_id = {
        node.get("id"): node for node in entries if isinstance(node, dict)
    }
    expected_ids = set(requested) | (
        {"Material"} if request["assetType"] == "Material" else set()
    )
    if len(entries) != len(by_id) or set(by_id) != expected_ids:
        errors.append(
            "Layout IDs/count differ from real nodes and declared virtual root"
        )
    rectangles = []
    limit = 1000000 if request["assetType"] == "Material" else 100000
    for node_id, node in by_id.items():
        position, size = node.get("position"), node.get("boundsSize")
        if (
            not isinstance(position, list)
            or len(position) != 2
            or any(
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value != int(value)
                or abs(value) > limit
                for value in position
            )
        ):
            errors.append(
                str(node_id) + ": layout position is not two bounded integers"
            )
            continue
        if (
            not isinstance(size, list)
            or len(size) != 2
            or any(
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value <= 0
                for value in size
            )
        ):
            errors.append(
                str(node_id)
                + ": layout boundsSize must be two positive finite dimensions"
            )
            continue
        expected_explicit = (
            node_id == "Material" or "position" in requested.get(node_id, {})
        )
        if node.get("explicitPosition") is not expected_explicit:
            errors.append(
                str(node_id)
                + ": layout explicitPosition differs from input declaration"
            )
        if (
            node_id in requested
            and "position" in requested[node_id]
            and position != requested[node_id]["position"]
        ):
            errors.append(str(node_id) + ": layout moved an explicit anchor")
        if node_id in real and real[node_id].get("position") != position:
            errors.append(
                str(node_id) + ": actual node position differs from layout report"
            )
        if not isinstance(node.get("layer"), int) or isinstance(
            node.get("layer"), bool
        ):
            errors.append(str(node_id) + ": layout layer must be integer")
        if not isinstance(node.get("sizeSource"), str) or not node["sizeSource"]:
            errors.append(str(node_id) + ": layout sizeSource missing")
        rectangles.append((node_id, position, size, expected_explicit))
    anchor_overlaps = []
    for index, (left_id, left, left_size, left_explicit) in enumerate(rectangles):
        for right_id, right, right_size, right_explicit in rectangles[index + 1 :]:
            overlap = (
                left[0] < right[0] + right_size[0]
                and right[0] < left[0] + left_size[0]
                and left[1] < right[1] + right_size[1]
                and right[1] < left[1] + left_size[1]
            )
            if overlap:
                if left_explicit and right_explicit:
                    anchor_overlaps.append((left_id, right_id))
                else:
                    errors.append(
                        "Automatic rectangle overlaps: {} / {}".format(
                            left_id, right_id
                        )
                    )
    warnings = layout.get("explicitAnchorOverlapWarnings")
    if not isinstance(warnings, list) or any(
        not isinstance(item, str) for item in warnings
    ):
        errors.append("layout.explicitAnchorOverlapWarnings must be a string array")
    elif anchor_overlaps and not warnings:
        errors.append(
            "Overlapping preserved explicit anchors lack an overlap warning"
        )
    elif not anchor_overlaps and warnings:
        errors.append(
            "Layout claims explicit anchor overlap absent from actual rectangles"
        )
    return errors
