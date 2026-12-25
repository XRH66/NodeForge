"""Regression and verification suite for P5 multi-client installer catalog, detect, repair, remove, and conflict protection."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN_ROOT = Path(r"X:\UnrealEngine\UE_5.3\Engine\Plugins\Marketplace\NodeForge")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_installer(python_exe: Path, installer_script: Path, args: list[str]) -> tuple[int, dict]:
    proc = subprocess.run(
        [str(python_exe), str(installer_script), *args],
        cwd=str(installer_script.parents[1]),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    output = proc.stdout.strip()
    assert output, f"Empty stdout; rc={proc.returncode}; stderr={proc.stderr}"
    return proc.returncode, json.loads(output.splitlines()[-1])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--plugin-directory", default=str(PLUGIN_ROOT))
    args = parser.parse_args()

    out = Path(args.out).resolve()
    assert out.is_relative_to(ROOT / "Reports") and not out.exists()
    out.mkdir(parents=True)

    plugin = Path(args.plugin_directory).resolve()
    python_exe = plugin / "Tools/NodeForgeMcp/Runtime/python.exe"
    installer = plugin / "Scripts/NodeForgeAiInstall.py"
    assert python_exe.is_file() and installer.is_file()

    rows: list[dict] = []

    def check(name: str, ok: bool, details: dict | None = None):
        rows.append({"case": name, "passed": bool(ok), "details": details or {}})
        (out / "Checks.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        assert ok, f"{name}: {details}"

    # Snapshot real user client configs BEFORE read-only catalog/detect to prove zero mutation
    real_configs = [
        Path.home() / ".codex/config.toml",
        Path.home() / ".claude.json",
    ]
    real_before = {p: sha256_file(p) for p in real_configs if p.is_file()}

    # 1. Catalog lists all 5 clients with honest verified vs candidate status
    rc, cat = run_installer(python_exe, installer, ["--action", "catalog"])
    by_id = {c["id"]: c for c in cat.get("clients", [])}
    check(
        "CatalogVerifiedAndCandidateStatus",
        rc == 0
        and cat.get("writePerformed") is False
        and set(by_id) == {"codex", "claude-code", "claude-desktop", "cursor", "deepseek"}
        and by_id["codex"]["verificationStatus"] == "verified"
        and by_id["claude-code"]["verificationStatus"] == "verified"
        and by_id["claude-desktop"]["verificationStatus"] == "candidate"
        and by_id["cursor"]["verificationStatus"] == "candidate"
        and by_id["deepseek"]["verificationStatus"] == "candidate",
        {"statuses": {k: v["verificationStatus"] for k, v in by_id.items()}},
    )

    # 2. Read-only detect across all clients does not touch real user files
    rc, det = run_installer(python_exe, installer, ["--action", "detect", "--plugin-directory", str(plugin)])
    real_after = {p: sha256_file(p) for p in real_configs if p.is_file()}
    check(
        "DetectAllClientsReadOnlyPreservesUserConfigs",
        rc == 0
        and det.get("writePerformed") is False
        and det.get("aiInstallationStatus") == "enabled"
        and len(det.get("clients", [])) == 5
        and real_before == real_after,
        {"aiStatus": det.get("aiInstallationStatus"), "clientStatuses": {c["clientId"]: c["status"] for c in det.get("clients", [])}},
    )

    # 3. Codex TOML isolated lifecycle: missing -> dry-run confirm -> repair -> matched -> outdated -> repair -> remove dry-run -> remove -> missing
    sandbox = out / "Sandbox"
    sandbox.mkdir()
    toml_cfg = sandbox / "codex_config.toml"
    toml_cfg.write_text('# user comment\n[mcp_servers.other_tool]\ncommand = "echo"\nargs = ["hello"]\n', encoding="utf-8")

    rc, d1 = run_installer(python_exe, installer, ["--action", "detect", "--client-config", str(toml_cfg), "--client-format", "codex-toml", "--plugin-directory", str(plugin)])
    check("TomlDetectMissing", rc == 0 and d1["clients"][0]["status"] == "missing")

    before_sha = sha256_file(toml_cfg)
    rc, dry = run_installer(python_exe, installer, ["--action", "repair", "--client-config", str(toml_cfg), "--client-format", "codex-toml", "--plugin-directory", str(plugin)])
    check("TomlRepairRequiresConfirmation", rc == 0 and dry["status"] == "confirmationRequired" and dry["writePerformed"] is False and sha256_file(toml_cfg) == before_sha)

    rc, rep = run_installer(python_exe, installer, ["--action", "repair", "--client-config", str(toml_cfg), "--client-format", "codex-toml", "--plugin-directory", str(plugin), "--confirm-client-write"])
    parsed = tomllib.loads(toml_cfg.read_text(encoding="utf-8"))
    check(
        "TomlRepairWritesAndPreservesSibling",
        rc == 0
        and rep["status"] == "repaired"
        and parsed["mcp_servers"]["other_tool"] == {"command": "echo", "args": ["hello"]}
        and "nodeforge" in parsed["mcp_servers"]
        and "# user comment" in toml_cfg.read_text(encoding="utf-8"),
        {"rep": rep},
    )

    rc, d2 = run_installer(python_exe, installer, ["--action", "detect", "--client-config", str(toml_cfg), "--client-format", "codex-toml", "--plugin-directory", str(plugin)])
    check("TomlDetectMatched", rc == 0 and d2["clients"][0]["status"] == "matched")

    # Simulate outdated owned NodeForge entry (old path)
    old_toml = toml_cfg.read_text(encoding="utf-8").replace(str(plugin).replace("\\", "\\\\"), "D:\\\\OldUE\\\\NodeForge")
    toml_cfg.write_text(old_toml, encoding="utf-8")
    rc, d3 = run_installer(python_exe, installer, ["--action", "detect", "--client-config", str(toml_cfg), "--client-format", "codex-toml", "--plugin-directory", str(plugin)])
    check("TomlDetectOutdatedOwned", rc == 0 and d3["clients"][0]["status"] == "outdated")

    rc, rep2 = run_installer(python_exe, installer, ["--action", "repair", "--client-config", str(toml_cfg), "--client-format", "codex-toml", "--plugin-directory", str(plugin), "--confirm-client-write"])
    check("TomlRepairUpdatesOutdatedOwned", rc == 0 and rep2["status"] == "repaired")

    # Remove dry-run + confirmed remove
    sha_before_rm = sha256_file(toml_cfg)
    rc, rm_dry = run_installer(python_exe, installer, ["--action", "remove", "--client-config", str(toml_cfg), "--client-format", "codex-toml", "--plugin-directory", str(plugin)])
    check("TomlRemoveRequiresConfirmation", rc == 0 and rm_dry["status"] == "confirmationRequired" and sha256_file(toml_cfg) == sha_before_rm)

    rc, rm = run_installer(python_exe, installer, ["--action", "remove", "--client-config", str(toml_cfg), "--client-format", "codex-toml", "--plugin-directory", str(plugin), "--confirm-client-write"])
    parsed_after_rm = tomllib.loads(toml_cfg.read_text(encoding="utf-8"))
    check(
        "TomlRemoveDeletesOnlyNodeForge",
        rc == 0
        and rm["status"] == "removed"
        and "nodeforge" not in parsed_after_rm.get("mcp_servers", {})
        and parsed_after_rm["mcp_servers"]["other_tool"] == {"command": "echo", "args": ["hello"]},
    )

    # 4. JSON (Claude Code / Cursor / Claude Desktop) isolated lifecycle
    json_cfg = sandbox / "claude_config.json"
    json_cfg.write_text(json.dumps({"theme": "dark", "mcpServers": {"other": {"command": "npx", "args": ["-y", "foo"]}}}, indent=2) + "\n", encoding="utf-8")

    rc, jrep = run_installer(python_exe, installer, ["--action", "repair", "--client-config", str(json_cfg), "--client-format", "mcp-json", "--plugin-directory", str(plugin), "--confirm-client-write"])
    jdata = json.loads(json_cfg.read_text(encoding="utf-8"))
    check(
        "JsonRepairPreservesSiblingAndSettings",
        rc == 0
        and jrep["status"] == "repaired"
        and jdata["theme"] == "dark"
        and jdata["mcpServers"]["other"] == {"command": "npx", "args": ["-y", "foo"]}
        and "nodeforge" in jdata["mcpServers"],
    )

    rc, jrm = run_installer(python_exe, installer, ["--action", "remove", "--client-config", str(json_cfg), "--client-format", "mcp-json", "--plugin-directory", str(plugin), "--confirm-client-write"])
    jdata_after = json.loads(json_cfg.read_text(encoding="utf-8"))
    check(
        "JsonRemoveDeletesOnlyNodeForge",
        rc == 0
        and jrm["status"] == "removed"
        and "nodeforge" not in jdata_after["mcpServers"]
        and jdata_after["mcpServers"]["other"] == {"command": "npx", "args": ["-y", "foo"]}
        and jdata_after["theme"] == "dark",
    )

    # 5. Conflict protection (CRITICAL): unknown third-party entry under "nodeforge" MUST be rejected in both repair & remove!
    conflict_cfg = sandbox / "conflict.json"
    conflict_cfg.write_text(json.dumps({"mcpServers": {"nodeforge": {"command": "npx", "args": ["-y", "unrelated-tool"]}}}, indent=2) + "\n", encoding="utf-8")
    conflict_sha = sha256_file(conflict_cfg)

    rc, cdet = run_installer(python_exe, installer, ["--action", "detect", "--client-config", str(conflict_cfg), "--client-format", "mcp-json", "--plugin-directory", str(plugin)])
    check("ConflictDetected", rc == 0 and cdet["clients"][0]["status"] == "conflict")

    rc, crep = run_installer(python_exe, installer, ["--action", "repair", "--client-config", str(conflict_cfg), "--client-format", "mcp-json", "--plugin-directory", str(plugin), "--confirm-client-write"])
    check("ConflictRefusesRepair", rc == 2 and "clientEntryConflict" in crep.get("message", "") and sha256_file(conflict_cfg) == conflict_sha)

    rc, crm = run_installer(python_exe, installer, ["--action", "remove", "--client-config", str(conflict_cfg), "--client-format", "mcp-json", "--plugin-directory", str(plugin), "--confirm-client-write"])
    check("ConflictRefusesRemove", rc == 2 and "clientEntryConflict" in crm.get("message", "") and sha256_file(conflict_cfg) == conflict_sha)

    # Final check: real user configs still byte-identical
    check("RealUserConfigsCompletelyUntouched", real_before == {p: sha256_file(p) for p in real_configs if p.is_file()})

    print(json.dumps({"passed": all(r["passed"] for r in rows), "checks": len(rows)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
