#!/usr/bin/env python3
"""Stage InstalledOnly fixture bytes into one explicitly bound UE project."""

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath


MANIFEST_FORMAT = "NodeForgeInstalledOnlyFixtures1"
MARKER_FORMAT = "NodeForgeIsolatedProject1"
STAGED_BY = "Tests/InstalledOnly/StageFixtures.py"
REPO_ROOT = Path(__file__).resolve().parents[2]


class StageError(Exception):
    pass


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_path(path):
    return os.path.normcase(os.path.realpath(os.path.abspath(os.fspath(path))))


def same_path(left, right):
    return canonical_path(left) == canonical_path(right)


def load_object(path, label):
    try:
        with path.open("r", encoding="utf-8") as stream:
            value = json.load(stream)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise StageError("{} could not be read as JSON: {}".format(label, exc))
    if not isinstance(value, dict):
        raise StageError("{} must contain one JSON object".format(label))
    return value


def safe_relative(value, label):
    if not isinstance(value, str) or not value:
        raise StageError("{} must be a non-empty relative path".format(label))
    normalized = value.replace("\\", "/")
    parsed = PurePosixPath(normalized)
    if (
        parsed.is_absolute()
        or os.path.splitdrive(value)[0]
        or ".." in parsed.parts
        or not parsed.parts
    ):
        raise StageError("{} must stay below its declared root: {}".format(label, value))
    return Path(*parsed.parts)


def require_string(value, key, label):
    result = value.get(key)
    if not isinstance(result, str) or not result:
        raise StageError("{}.{} must be a non-empty string".format(label, key))
    return result


def require_int(value, key, label, minimum):
    result = value.get(key)
    if isinstance(result, bool) or not isinstance(result, int) or result < minimum:
        raise StageError("{}.{} must be an integer >= {}".format(label, key, minimum))
    return result


def validate_bound_project(project_path):
    project = Path(os.path.realpath(os.path.abspath(project_path)))
    if not project.is_file():
        raise StageError("Project file does not exist: {}".format(project))
    if project.suffix.lower() != ".uproject":
        raise StageError("Project file must end with .uproject: {}".format(project))

    config_path = project.parent / "Config" / "NodeForgeInstallation.json"
    if not config_path.is_file():
        raise StageError("Project is not bound: {}".format(config_path))
    config = load_object(config_path, "installation binding")
    bound_project = require_string(config, "project", "installation binding")
    if not same_path(bound_project, project):
        raise StageError(
            "Installation binding project differs: {} != {}".format(
                bound_project, project
            )
        )
    return project


def marker_payload(project):
    return {
        "format": MARKER_FORMAT,
        "project": str(project),
        "projectName": project.stem,
        "createdAtUtc": datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "stagedBy": STAGED_BY,
    }


def marker_matches(existing, expected):
    required_keys = {"format", "project", "projectName", "createdAtUtc", "stagedBy"}
    if set(existing.keys()) != required_keys:
        return False
    if existing.get("stagedBy") != STAGED_BY:
        return False
    if not isinstance(existing.get("createdAtUtc"), str) or not existing["createdAtUtc"]:
        return False
    existing_project = existing.get("project")
    return (
        existing.get("format") == MARKER_FORMAT
        and isinstance(existing_project, str)
        and existing_project
        and same_path(existing_project, expected["project"])
        and existing.get("projectName") == expected["projectName"]
    )


def stage_marker(project, dry_run, write_marker):
    marker_path = (
        project.parent
        / "Saved"
        / "NodeForge"
        / "Reports"
        / "InstalledOnly"
        / "IsolatedProject.json"
    )
    result = {
        "path": str(marker_path),
        "requested": write_marker,
        "action": "notRequested",
    }
    if not write_marker:
        return result

    desired = marker_payload(project)
    if marker_path.exists():
        existing = load_object(marker_path, "isolated project marker")
        if not marker_matches(existing, desired):
            raise StageError(
                "Existing isolated project marker differs: {}".format(marker_path)
            )
        result["action"] = "wouldKeep" if dry_run else "kept"
        return result

    result["action"] = "wouldWrite" if dry_run else "written"
    if not dry_run:
        marker_path.parent.mkdir(parents=True, exist_ok=True)
        with marker_path.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(desired, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    return result


def manifest_items(manifest, selected_tests, project):
    if manifest.get("format") != MANIFEST_FORMAT:
        raise StageError("Manifest format must be {}".format(MANIFEST_FORMAT))
    tests = manifest.get("tests")
    if not isinstance(tests, dict) or not tests:
        raise StageError("Manifest tests must be a non-empty object")

    if selected_tests:
        unknown = [name for name in selected_tests if name not in tests]
        if unknown:
            raise StageError("Unknown manifest tests: {}".format(", ".join(unknown)))
        names = selected_tests
    else:
        names = list(tests.keys())

    result = []
    seen_targets = {}
    for test_name in names:
        test = tests[test_name]
        if not isinstance(test_name, str) or not test_name or "/" in test_name or "\\" in test_name:
            raise StageError("Manifest test names must be non-empty strings")
        if not isinstance(test, dict):
            raise StageError("Manifest test {} must be an object".format(test_name))
        for category in (
            "fixtures",
            "generatedFixtures",
            "outsideReports",
            "contentAssets",
            "stateFiles",
        ):
            raw_entries = test.get(category, [])
            if not isinstance(raw_entries, list):
                raise StageError("{}.{} must be an array".format(test_name, category))
            if category in ("fixtures", "generatedFixtures"):
                target_base = (
                    project.parent
                    / "Saved"
                    / "NodeForge"
                    / "Reports"
                    / "InstalledOnly"
                    / test_name
                    / "Fixtures"
                )
            elif category == "outsideReports":
                target_base = (
                    project.parent
                    / "Saved"
                    / "NodeForge"
                    / "InstalledOnly"
                    / test_name
                    / "OutsideReports"
                )
            elif category == "contentAssets":
                target_base = project.parent / "Content"
            else:
                target_base = project.parent / "Saved" / "NodeForge"
            for index, entry in enumerate(raw_entries):
                label = "{}.{}[{}]".format(test_name, category, index)
                if not isinstance(entry, dict):
                    raise StageError("{} must be an object".format(label))
                generated = category == "generatedFixtures"
                if generated and ("source" in entry or "rewrite" in entry):
                    raise StageError(
                        "{} cannot contain source or rewrite".format(label)
                    )
                source_rel = (
                    None
                    if generated
                    else safe_relative(entry.get("source"), label + ".source")
                )
                generated_text = (
                    require_string(entry, "text", label) if generated else None
                )
                target_rel = safe_relative(entry.get("target"), label + ".target")
                if category == "contentAssets" and (
                    len(target_rel.parts) < 2
                    or target_rel.parts[0] != "NodeForgeTests"
                ):
                    raise StageError(
                        "{}.target must be below Content/NodeForgeTests: {}".format(
                            label, entry.get("target")
                        )
                    )
                expected_sha = require_string(entry, "sha256", label).lower()
                if len(expected_sha) != 64 or any(
                    char not in "0123456789abcdef" for char in expected_sha
                ):
                    raise StageError("{}.sha256 must be lowercase hex".format(label))
                expected_bytes = require_int(entry, "bytes", label, 1)
                rewrite = None if generated else entry.get("rewrite")
                if rewrite is None:
                    target_sha = expected_sha
                    target_bytes = expected_bytes
                else:
                    validate_rewrite(rewrite, label + ".rewrite")
                    target_sha = require_string(
                        entry, "targetSha256", label
                    ).lower()
                    if len(target_sha) != 64 or any(
                        char not in "0123456789abcdef" for char in target_sha
                    ):
                        raise StageError(
                            "{}.targetSha256 must be lowercase hex".format(label)
                        )
                    target_bytes = require_int(
                        entry, "targetBytes", label, 1
                    )
                target_key = canonical_path(
                    Path(os.path.abspath(os.fspath(target_base / target_rel)))
                )
                if target_key in seen_targets:
                    existing = seen_targets[target_key]
                    if (
                        existing["sha256"] != expected_sha
                        or existing["bytes"] != expected_bytes
                        or existing["targetSha256"] != target_sha
                        or existing["targetBytes"] != target_bytes
                        or existing["rewrite"] != rewrite
                        or existing["generatedText"] != generated_text
                    ):
                        raise StageError(
                            "Conflicting fixture target: {}".format(target_rel)
                        )
                else:
                    seen_targets[target_key] = {
                        "sourceRel": (
                            None
                            if source_rel is None
                            else str(source_rel).replace("\\", "/")
                        ),
                        "sha256": expected_sha,
                        "bytes": expected_bytes,
                        "targetSha256": target_sha,
                        "targetBytes": target_bytes,
                        "rewrite": rewrite,
                        "generatedText": generated_text,
                    }
                result.append(
                    {
                        "test": test_name,
                        "category": category,
                        "sourceRel": (
                            None
                            if source_rel is None
                            else str(source_rel).replace("\\", "/")
                        ),
                        "sourcePath": (
                            None if source_rel is None else REPO_ROOT / source_rel
                        ),
                        "targetPath": target_base / target_rel,
                        "sha256": expected_sha,
                        "bytes": expected_bytes,
                        "targetSha256": target_sha,
                        "targetBytes": target_bytes,
                        "rewrite": rewrite,
                        "generatedText": generated_text,
                    }
                )
    return names, result


def validate_rewrite(rewrite, label):
    if not isinstance(rewrite, dict):
        raise StageError("{} must be an object".format(label))
    if set(rewrite.keys()) != {"format", "replacements"}:
        raise StageError(
            "{} must contain exactly format and replacements".format(label)
        )
    if rewrite.get("format") != "jsonPathReplace1":
        raise StageError("{} format must be jsonPathReplace1".format(label))
    replacements = rewrite.get("replacements")
    if not isinstance(replacements, list) or not replacements:
        raise StageError("{}.replacements must be a non-empty array".format(label))
    for index, replacement in enumerate(replacements):
        item_label = "{}.replacements[{}]".format(label, index)
        if not isinstance(replacement, dict):
            raise StageError("{} must be an object".format(item_label))
        if set(replacement.keys()) != {"path", "from", "to"}:
            raise StageError(
                "{} must contain exactly path, from and to".format(item_label)
            )
        path = replacement.get("path")
        if (
            not isinstance(path, list)
            or not path
            or any(not isinstance(part, str) or not part for part in path)
        ):
            raise StageError(
                "{}.path must be a non-empty array of strings".format(item_label)
            )
        for key in ("from", "to"):
            if not isinstance(replacement.get(key), str):
                raise StageError("{}.{} must be a string".format(item_label, key))


def rewritten_bytes(item):
    try:
        text = item["sourcePath"].read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise StageError(
            "Rewritten fixture source is not UTF-8 JSON: {}: {}".format(
                item["sourcePath"], exc
            )
        )
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
        raise StageError(
            "Rewritten fixture source is invalid JSON: {}: {}".format(
                item["sourcePath"], exc
            )
        )
    for index, replacement in enumerate(item["rewrite"]["replacements"]):
        current = value
        path = replacement["path"]
        for part in path[:-1]:
            if isinstance(current, dict):
                if part not in current:
                    raise StageError(
                        "Rewrite path is missing at replacement {}: {}".format(
                            index, "/".join(path)
                        )
                    )
                current = current[part]
            elif isinstance(current, list):
                if not part.isdigit() or int(part) >= len(current):
                    raise StageError(
                        "Rewrite path is missing at replacement {}: {}".format(
                            index, "/".join(path)
                        )
                    )
                current = current[int(part)]
            else:
                raise StageError(
                    "Rewrite path is missing at replacement {}: {}".format(
                        index, "/".join(path)
                    )
                )
        key = path[-1]
        if isinstance(current, dict):
            source_value = current.get(key)
        elif isinstance(current, list) and key.isdigit() and int(key) < len(current):
            source_value = current[int(key)]
        else:
            source_value = None
        if source_value != replacement["from"]:
            raise StageError(
                "Rewrite source value differs at replacement {}: {}".format(
                    index, "/".join(path)
                )
            )
        if isinstance(current, dict):
            current[key] = replacement["to"]
        else:
            current[int(key)] = replacement["to"]
    rendered = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    return rendered.encode("utf-8")


def fixture_payload(item):
    source = item["sourcePath"]
    if item["generatedText"] is not None:
        source_bytes = item["generatedText"].encode("utf-8")
        source_sha = hashlib.sha256(source_bytes).hexdigest()
        if len(source_bytes) != item["bytes"] or source_sha != item["sha256"]:
            raise StageError(
                "Generated fixture identity differs (bytes {}, sha256 {})".format(
                    len(source_bytes), source_sha
                )
            )
    else:
        if not source.is_file():
            raise StageError("Fixture source is missing: {}".format(source))
        source_bytes = source.read_bytes()
        source_sha = hashlib.sha256(source_bytes).hexdigest()
        if len(source_bytes) != item["bytes"] or source_sha != item["sha256"]:
            raise StageError(
                "Fixture source identity differs: {} (bytes {}, sha256 {})".format(
                    source, len(source_bytes), source_sha
                )
            )
    if item["rewrite"] is None:
        payload = source_bytes
    else:
        payload = rewritten_bytes(item)
    payload_sha = hashlib.sha256(payload).hexdigest()
    if (
        len(payload) != item["targetBytes"]
        or payload_sha != item["targetSha256"]
    ):
        raise StageError(
            "Fixture target identity differs: {} (bytes {}, sha256 {})".format(
                source, len(payload), payload_sha
            )
        )
    return payload


def inspect_fixture(item):
    source = item["sourcePath"]
    fixture_payload(item)

    target = item["targetPath"]
    action = "wouldCopy" if item["dryRun"] else "copied"
    if target.exists():
        if not target.is_file():
            raise StageError("Fixture target is not a file: {}".format(target))
        target_bytes = target.stat().st_size
        target_sha = sha256_file(target)
        if (
            target_bytes != item["targetBytes"]
            or target_sha != item["targetSha256"]
        ):
            raise StageError(
                "Fixture target differs and will not be overwritten: {}".format(target)
            )
        action = "wouldSkipExisting" if item["dryRun"] else "skippedExisting"
    item["action"] = action


def preflight_fixtures(items, project, dry_run):
    for item in items:
        item["dryRun"] = dry_run

    # Validate every source, target conflict, and destination below one project root
    # before writing the marker or the first fixture.
    project_root = canonical_path(project.parent)
    seen_targets = set()
    for item in items:
        inspect_fixture(item)
        target = canonical_path(item["targetPath"])
        if target in seen_targets and item["action"] in ("copied", "wouldCopy"):
            item["action"] = (
                "wouldSkipDuplicate" if dry_run else "skippedDuplicate"
            )
        seen_targets.add(target)
        try:
            common = os.path.commonpath([project_root, target])
        except ValueError:
            raise StageError("Fixture target is on another volume: {}".format(target))
        if common != project_root:
            raise StageError("Fixture target escaped project root: {}".format(target))


def copy_fixtures(items):
    copied_targets = set()
    for item in items:
        if item["action"] != "copied":
            continue
        target = item["targetPath"]
        target_key = canonical_path(target)
        if target_key in copied_targets:
            raise StageError(
                "Duplicate fixture copy was not resolved during preflight: {}".format(
                    target
                )
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = fixture_payload(item)
        try:
            with target.open("xb") as target_stream:
                target_stream.write(payload)
        except FileExistsError:
            raise StageError(
                "Fixture target appeared during staging: {}".format(target)
            )
        if (
            target.stat().st_size != item["targetBytes"]
            or sha256_file(target) != item["targetSha256"]
        ):
            raise StageError(
                "Copied fixture identity differs: {}".format(target)
            )
        copied_targets.add(target_key)


def public_results(items):
    results = []
    for item in items:
        result = {
            "test": item["test"],
            "category": item["category"],
            "source": (
                "inline"
                if item["generatedText"] is not None
                else str(item["sourcePath"])
            ),
            "target": str(item["targetPath"]),
            "sha256": item["sha256"],
            "bytes": item["bytes"],
            "targetSha256": item["targetSha256"],
            "targetBytes": item["targetBytes"],
            "action": item["action"],
        }
        if item["generatedText"] is not None:
            result["generated"] = True
        if item["rewrite"] is not None:
            result["rewritten"] = True
        results.append(result)
    return results


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Stage InstalledOnly fixtures into one bound UE project."
    )
    parser.add_argument("--project", required=True, help="Bound .uproject file")
    parser.add_argument("--manifest", required=True, help="Batch fixture manifest")
    parser.add_argument(
        "--test",
        action="append",
        default=[],
        help="Test short name; repeat to stage multiple tests",
    )
    parser.add_argument(
        "--write-marker",
        action="store_true",
        help="Write or validate Reports/InstalledOnly/IsolatedProject.json",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate identities and conflicts without copying or writing",
    )
    return parser.parse_args(argv)


def emit(value):
    json.dump(value, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


def main(argv=None):
    args = parse_args(argv)
    try:
        project = validate_bound_project(Path(args.project))
        manifest_path = Path(os.path.realpath(os.path.abspath(args.manifest)))
        manifest = load_object(manifest_path, "fixture manifest")
        selected_tests, items = manifest_items(manifest, args.test, project)
        preflight_fixtures(items, project, args.dry_run)
        marker = stage_marker(project, args.dry_run, args.write_marker)
        if not args.dry_run:
            copy_fixtures(items)
        emit(
            {
                "status": "dryRunPassed" if args.dry_run else "passed",
                "dryRun": args.dry_run,
                "project": str(project),
                "manifest": str(manifest_path),
                "tests": selected_tests,
                "marker": marker,
                "items": public_results(items),
            }
        )
        return 0
    except StageError as exc:
        emit(
            {
                "status": "failed",
                "dryRun": args.dry_run,
                "error": str(exc),
                "items": [],
            }
        )
        return 1
    except Exception as exc:
        emit(
            {
                "status": "failed",
                "dryRun": args.dry_run,
                "error": "{}: {}".format(type(exc).__name__, exc),
                "items": [],
            }
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
