"""Audit a generated NodeForge documentation candidate without a browser."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[2]
BASELINE_MANIFEST = ROOT / "Docs/Versions/v1.1.2/Manifest.json"
PUBLIC_SUFFIXES = {".html", ".md", ".js", ".css", ".svg"}
PRIVATE_PATH_PATTERN = re.compile(
    r"(?i)(?<![A-Za-z])[A-Za-z]:[\\/]"
    r"|XUEXI"
    r"|\bNFC(?:Identity|Rel|Check|Ui|Inst)[A-Za-z0-9_-]*\b",
)


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class DocumentParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids: set[str] = set()
        self.links: list[str] = []
        self.stack: list[str] = []
        self.outside_navigation_links: list[str] = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag in {"html", "body", "main", "article", "header", "aside", "nav", "dialog", "div"}:
            self.stack.append(tag)
        identifier = attributes.get("id")
        if identifier:
            self.ids.add(identifier)
        name = attributes.get("name")
        if name:
            self.ids.add(name)
        if tag == "a" and "href" in attributes:
            href = attributes["href"]
            self.links.append(href)
            if not any(item in {"nav", "aside", "header"} for item in self.stack):
                self.outside_navigation_links.append(href)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()

    def handle_endtag(self, tag):
        if tag in self.stack:
            index = len(self.stack) - 1 - self.stack[::-1].index(tag)
            del self.stack[index:]


def parse_html(path: Path) -> DocumentParser:
    parser = DocumentParser()
    parser.feed(path.read_text(encoding="utf-8"))
    return parser


def audit_links(root: Path, html_files: list[Path]) -> dict:
    parsed = {path.resolve(): parse_html(path) for path in html_files}
    internal = 0
    anchors = 0
    errors = []
    for source, document in parsed.items():
        for href in document.links:
            split = urlsplit(href)
            if split.scheme in {"http", "https", "mailto", "data", "javascript"}:
                continue
            internal += 1
            if split.path:
                target = (
                    ROOT / unquote(split.path).lstrip("/")
                    if split.path.startswith("/")
                    else source.parent / unquote(split.path)
                ).resolve()
            else:
                target = source
            if not target.is_file():
                errors.append(
                    {
                        "source": source.relative_to(root).as_posix(),
                        "href": href,
                        "reason": "missingTarget",
                    }
                )
                continue
            if split.fragment and target.suffix.lower() == ".html":
                anchors += 1
                target_document = parsed.get(target)
                if target_document is None:
                    target_document = parse_html(target)
                if unquote(split.fragment) not in target_document.ids:
                    errors.append(
                        {
                            "source": source.relative_to(root).as_posix(),
                            "href": href,
                            "reason": "missingAnchor",
                        }
                    )
    return {
        "internalLinkCount": internal,
        "checkedAnchorCount": anchors,
        "errorCount": len(errors),
        "errors": errors,
    }


def private_path_audit(root: Path) -> dict:
    hits = []
    public_files = [
        path
        for path in root.rglob("*")
        if path.is_file() and path.suffix.lower() in PUBLIC_SUFFIXES
    ]
    for path in public_files:
        text = path.read_text(encoding="utf-8", errors="replace")
        matches = PRIVATE_PATH_PATTERN.findall(text)
        if matches:
            hits.append(
                {
                    "path": path.relative_to(root).as_posix(),
                    "count": len(matches),
                    "matches": sorted(set(matches)),
                }
            )
    return {
        "scope": "public Markdown, HTML, JavaScript, CSS and SVG",
        "scannedFiles": len(public_files),
        "residualCount": sum(row["count"] for row in hits),
        "files": hits,
    }


def page_set_audit(
    manifest: dict,
    baseline_manifest: dict,
    approved_deletions: set[str],
) -> dict:
    baseline_ids = {row["pageId"] for row in baseline_manifest["pages"]}
    candidate_ids = {row["pageId"] for row in manifest["pages"]}
    added = sorted(candidate_ids - baseline_ids)
    deleted = sorted(baseline_ids - candidate_ids)
    approved = sorted(set(deleted) & approved_deletions)
    unapproved = sorted(set(deleted) - approved_deletions)
    return {
        "baselineCount": len(baseline_ids),
        "candidateCount": len(candidate_ids),
        "added": added,
        "deleted": deleted,
        "approvedDeletions": approved,
        "unapprovedDeletions": unapproved,
        "passed": not unapproved,
    }


def page_set_policy_self_test() -> dict:
    baseline = {"pages": [{"pageId": "Keep"}, {"pageId": "Lost"}]}
    candidate = {"pages": [{"pageId": "Keep"}]}
    rejected = page_set_audit(candidate, baseline, set())
    approved = page_set_audit(candidate, baseline, {"Lost"})
    if rejected["passed"] or rejected["unapprovedDeletions"] != ["Lost"]:
        raise RuntimeError("page deletion policy self-test failed to reject an unapproved deletion")
    if not approved["passed"] or approved["approvedDeletions"] != ["Lost"]:
        raise RuntimeError("page deletion policy self-test rejected an approved deletion")
    return {
        "status": "passed",
        "unapprovedDeletionRejected": True,
        "approvedDeletionAccepted": True,
    }


def config_page_ids(config: dict) -> set[str]:
    found: set[str] = set()

    def visit(value):
        if isinstance(value, dict):
            page_id = value.get("pageId")
            if isinstance(page_id, str):
                found.add(page_id)
            for key, child in value.items():
                if key == "menu" and isinstance(child, list):
                    for item in child:
                        if isinstance(item, list) and item and isinstance(item[0], str):
                            found.add(item[0])
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(config)
    return found


def page_anchor_href(document: str, class_name: str) -> str | None:
    for tag in re.findall(r"<a\b[^>]*>", document, re.I):
        if f'class="{class_name}"' not in tag:
            continue
        match = re.search(r'href="([^"]+)"', tag, re.I)
        if match:
            return match.group(1)
    return None


def release_page_navigation_audit(root: Path, manifest: dict) -> dict:
    search_index = (root / "Assets/NodeForgeDocs/SearchIndex.js").read_text(
        encoding="utf-8"
    )
    config = load(ROOT / "Tools/NodeForgeDocs/HeroPreview/Config.json")
    config_ids = config_page_ids(config)
    manifest_ids = {row["pageId"] for row in manifest["pages"]}
    missing_config_ids = sorted(config_ids - manifest_ids)
    target_pages = ("UserDownload", "SessionLifetime")
    target_rows = {
        row["pageId"]: row
        for row in manifest["pages"]
        if row["pageId"] in target_pages
    }
    pages = {}
    for page_id in target_pages:
        row = target_rows.get(page_id)
        page = (
            (ROOT / row["path"]).resolve()
            if row
            else None
        )
        page_html = page.with_suffix(".html") if page else None
        if not row or not page_html or not page_html.is_file():
            pages[page_id] = {
                "manifestPresent": bool(row),
                "htmlPresent": bool(page_html and page_html.is_file()),
                "desktopDirectory": False,
                "mobileDirectory": False,
                "previousNext": False,
                "searchIndex": False,
                "configPresent": page_id in config_ids,
            }
            continue
        html = page_html.read_text(encoding="utf-8")
        page_document = parse_html(page_html)
        dialog_match = re.search(
            r'<dialog class="navigation-dialog"[^>]*>.*?</dialog>',
            html,
            re.S,
        )
        dialog = DocumentParser()
        if dialog_match:
            dialog.feed(dialog_match.group(0))
        relative_html = page_html.relative_to(root).as_posix()
        previous = page_anchor_href(html, "previous")
        following = page_anchor_href(html, "next")
        pagination = bool(previous and following)
        if pagination:
            for href in (previous, following):
                target = (page_html.parent / urlsplit(href).path).resolve()
                if not target.is_file():
                    pagination = False
                    break
        pages[page_id] = {
            "manifestPresent": True,
            "htmlPresent": True,
            "desktopDirectory": href_present(page_document.links, relative_html),
            "mobileDirectory": href_present(dialog.links, relative_html),
            "previousNext": pagination,
            "searchIndex": f'"href":"{relative_html}"' in search_index,
            "configPresent": page_id in config_ids,
        }
    return {
        "targetPages": list(target_pages),
        "pages": pages,
        "configPageIdCount": len(config_ids),
        "missingConfigPageIds": missing_config_ids,
        "passed": not missing_config_ids
        and all(
            row["manifestPresent"]
            and row["htmlPresent"]
            and row["desktopDirectory"]
            and row["mobileDirectory"]
            and row["previousNext"]
            and row["searchIndex"]
            and row["configPresent"]
            for row in pages.values()
        ),
    }


def href_present(hrefs: list[str], target: str) -> bool:
    target_name = Path(target).name
    return any(
        unquote(urlsplit(href).path).endswith(target)
        or Path(unquote(urlsplit(href).path)).name == target_name
        for href in hrefs
    )


def find_pattern(value, field: str) -> str | None:
    matches: set[str] = set()

    def visit(item):
        if isinstance(item, dict):
            candidate = item.get(field)
            if isinstance(candidate, dict) and isinstance(candidate.get("pattern"), str):
                matches.add(candidate["pattern"])
            for child in item.values():
                visit(child)
        elif isinstance(item, list):
            for child in item:
                visit(child)

    visit(value)
    return next(iter(matches)) if len(matches) == 1 else None


def navigation_audit(root: Path) -> dict:
    feature = parse_html(root / "Reference/FeatureMap.html")
    material = (root / "Reference/MaterialRules.html").read_text(encoding="utf-8")
    blueprint = (root / "Reference/BlueprintRules.html").read_text(encoding="utf-8")
    part4 = (root / "Reference/BlueprintRulesPart4.html").read_text(encoding="utf-8")
    search_index = (root / "Assets/NodeForgeDocs/SearchIndex.js").read_text(encoding="utf-8")
    overview_files = [root / "Readme.html", root / "User/Overview.html"]
    overview_links = []
    for path in overview_files:
        overview_links.extend(parse_html(path).outside_navigation_links)
    rules = ("Reference/MaterialRules.html", "Reference/BlueprintRules.html")
    sidebar = href_present(feature.links, rules[0]) and href_present(feature.links, rules[1])
    mobile_html = (root / "Reference/FeatureMap.html").read_text(encoding="utf-8")
    mobile = (
        'class="navigation-dialog"' in mobile_html
        and re.search(
            r'<dialog class="navigation-dialog".*?href="MaterialRules\.html".*?href="BlueprintRules\.html"',
            mobile_html,
            re.S,
        )
        is not None
    )
    prev_next = (
        'class="previous" href="SourcesAndLicenses.html"' in material
        and 'class="next" href="BlueprintRules.html"' in material
        and 'class="previous" href="MaterialRules.html"' in blueprint
        and 'class="next" href="BlueprintRulesPart2.html"' in blueprint
        and 'class="next" href="SessionLifetime.html"' in part4
    )
    search = (
        '"href":"Reference/MaterialRules.html"' in search_index
        and '"href":"Reference/BlueprintRules.html"' in search_index
        and '"href":"Reference/BlueprintRulesPart2.html"' in search_index
        and '"href":"Reference/BlueprintRulesPart4.html"' in search_index
    )
    overview = href_present(overview_links, rules[0]) and href_present(overview_links, rules[1])
    return {
        "overviewContentLinks": overview,
        "desktopDirectory": sidebar,
        "mobileDirectory": mobile,
        "previousNext": prev_next,
        "searchIndex": search,
        "pendingOwner": None if overview else "R3/R5 website rendering",
    }


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--approved-deletion",
        action="append",
        default=[],
        metavar="PAGE_ID",
        help="Explicitly approve a pageId removed relative to the v1.1.2 manifest.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    root = args.root.resolve()
    manifest = load(root / "Manifest.json")
    baseline = load(BASELINE_MANIFEST)
    contract = load(root / "ToolContract.json")
    schema = load(root / "GraphRequestSchema.json")
    examples = [
        ROOT / "Docs/PluginControl/DocumentationSources/Examples/ResourceMaterialV3.json",
        ROOT / "Docs/PluginControl/DocumentationSources/Examples/ResourceMaterialV2.json",
    ]
    resource_page = (root / "Ai/Resources.md").read_text(encoding="utf-8")
    embedded = []
    for path in examples:
        value = load(path)
        rendered = json.dumps(value, ensure_ascii=False, indent=2)
        embedded.append(
            {
                "path": path.relative_to(ROOT).as_posix(),
                "embedded": rendered in resource_page,
            }
        )

    page_rows = []
    page_errors = []
    for row in manifest["pages"]:
        path = (ROOT / row["path"]).resolve()
        actual_bytes = path.stat().st_size if path.is_file() else None
        actual_sha = digest(path) if path.is_file() else None
        matches = (
            actual_bytes == row["bytes"]
            and actual_sha == row["sha256"]
        )
        page_rows.append(
            {
                "pageId": row["pageId"],
                "path": row["path"],
                "bytes": row["bytes"],
                "sha256": row["sha256"],
                "matchesManifest": matches,
            }
        )
        if not matches:
            page_errors.append(row["pageId"])

    html_files = sorted(root.rglob("*.html"))
    link_audit = audit_links(root, html_files)
    private = private_path_audit(root)
    navigation = navigation_audit(root)
    release_navigation = release_page_navigation_audit(root, manifest)
    page_set = page_set_audit(
        manifest,
        baseline,
        set(args.approved_deletion),
    )
    page_set_self_test = page_set_policy_self_test()
    rule_pages = {
        page_id: any(row["pageId"] == page_id for row in manifest["pages"])
        for page_id in ("MaterialRules", "BlueprintRules")
    }
    result = {
        "format": "NodeForgeManualTrialValidation1",
        "status": (
            "passed"
            if private["residualCount"] == 0
            and link_audit["errorCount"] == 0
            and not page_errors
            and page_set["passed"]
            and page_set_self_test["status"] == "passed"
            and release_navigation["passed"]
            else "failed"
        ),
        "candidate": root.relative_to(ROOT).as_posix(),
        "manifest": {
            "path": (root / "Manifest.json").relative_to(ROOT).as_posix(),
            "bytes": (root / "Manifest.json").stat().st_size,
            "sha256": digest(root / "Manifest.json"),
            "pageCount": len(manifest["pages"]),
        },
        "pages": {
            "manifestMatches": not page_errors,
            "mismatches": page_errors,
            "rows": page_rows,
        },
        "pageSetChanges": page_set,
        "pageSetPolicySelfTest": page_set_self_test,
        "rulePages": rule_pages,
        "links": link_audit,
        "toolContract": {
            "toolCount": len(contract["tools"]),
            "bridgeVersion": contract["bridgeVersion"],
        },
        "graphRequestPatterns": {
            "requestId": find_pattern(schema, "requestId"),
            "nodeId": find_pattern(schema, "id"),
            "parameterName": find_pattern(schema, "ParameterName"),
        },
        "examples": {
            "resourcePage": "Ai/Resources.md",
            "embedded": embedded,
        },
        "privatePaths": private,
        "navigation": navigation,
        "releasePageNavigation": release_navigation,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "status": result["status"],
        "pages": result["manifest"]["pageCount"],
        "linkErrors": link_audit["errorCount"],
        "privatePaths": private["residualCount"],
        "pageSetPassed": page_set["passed"],
        "pageSetSelfTest": page_set_self_test["status"],
        "releasePageNavigation": release_navigation["passed"],
        "output": str(args.output),
    }, ensure_ascii=False))
    return 0 if result["status"] == "passed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
