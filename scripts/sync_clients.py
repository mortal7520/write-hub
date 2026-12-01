"""Safe dry-run-by-default 7-surface client integration helper for Antigravity, Codex, Claude Code, Workspace, and WSL."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

BEGIN_MARKER = "<!-- BEGIN write-hub-default -->"
END_MARKER = "<!-- END write-hub-default -->"


def build_rule_block(repo_dir: str = "<write-hub-repo>", home_dir: str = "~/.writehub") -> str:
    is_win_path = bool(re.match(r"^[A-Za-z]:[/\\]", home_dir) or "\\" in home_dir)
    if is_win_path:
        norm_home = home_dir.rstrip("\\/")
        cli_hint = f"{norm_home}\\bin\\wh.cmd"
        local_dir = f"{norm_home}\\local"
    else:
        norm_home = home_dir.rstrip("/")
        cli_hint = "wh"
        local_dir = f"{norm_home}/local"
    return f"""<!-- BEGIN write-hub-default -->
## WriteHub Global Writing & Copywriting Policy

Across any workspace or project on this machine, route substantive writing, editing, localization, and copywriting deliverables through the standalone **WriteHub** terminal (`{repo_dir}`, runtime `{home_dir}`, port `127.0.0.1:5292`, CLI `{cli_hint}`):

1. **Pre-Write Blueprint & 12-Domain Routing**:
   - Classify and blueprint the deliverable first (`wh route --prompt "..."` / `wh brief --prompt "..."` or MCP `writehub_route` / `writehub_brief`) across the 12 orthogonal domains (`novel_male`, `novel_female`, `drama_vertical`, `wechat_article`, `xhs_cards`, `short_video_script`, `ecommerce_listing`, `overseas_en_copy`, `tech_security_report`, `general_prose_biz`, `everyday_writing`, `open_source_launch`).
   - Never bleed conventions across domains (zero vertical-drama cues or e-commerce hype inside fiction; zero internal QA disclaimers inside public listings; never degrade clinical/formal registers into fake-casual chat).
2. **Evidence-First Fact-Locking & Compliance**:
   - Extract verifiable anchor facts (`wh fact-lock` / `wh audit --evidence ...`) before finalizing commercial, technical, or social copy. Emit `[NEED: ...]` gap unlocks instead of inventing numbers or superlatives.
3. **Single-Master Multi-View Derivation**:
   - Derive WeChat safe inline HTML, Xiaohongshu 3:4 cards, spoken short-video scripts, and listings from one canonical master document via `wh derive`.
4. **Sibling Independence & Hygiene**:
   - Cooperate loosely with `CollabHub` (`127.0.0.1:5290`) for typed SHA-256 handoffs and cross-family blind reviews while keeping `WriteHub` independently operable.
   - Keep machine-local paths, private business rules, and stop-loss blacklists exclusively inside `{local_dir}`; run `wh sanitize` before any open-source repository release; never emit `U+00B7` or `U+30FB` middle dots or plaintext secrets.
<!-- END write-hub-default -->"""

SKILL_MD = """---
name: write-hub
description: Route any writing, copywriting, everyday email/message, README, fiction, or script through the standalone WriteHub terminal (12 domains, pre-write blueprints, 7 specialist plugins, EvidenceLedger, multi-view derivation, and pre-release sanitization).
---

# WriteHub Operating Runbook

Standalone HTTP Editorial Studio: `http://127.0.0.1:5292` (sibling to `CollabHub` `127.0.0.1:5290`).

## Core Workflow

1. **Health & Plugins**: `writehub_doctor` (or `wh doctor --json`) confirms 12 domains and 7 specialist plugins.
2. **Route & Pre-Write Brief**: Call `writehub_brief` (or `wh brief --prompt "..." --evidence <facts.txt> --json`) before drafting multi-section copy or prose.
3. **Six-Gate Unified Audit**: Call `writehub_audit` (or `wh audit <draft.md> --domain <id> --evidence <facts.txt> --json`) covering rule packs, style firewalls, EvidenceLedger fact-lock, stylometry v2, Voice-DNA, Ad-Law compliance, conversion CRO, and script cues.
4. **Single-Master Derive**: Call `writehub_derive` (or `wh derive <master.md> --targets wechat,xhs,short_video,ecommerce --out <dir>`) to emit channel-ready artifacts.
5. **Pre-Release Sanitize**: Call `writehub_sanitize` (or `wh sanitize <repo_dir> --json`) before any Git commit or public GitHub release.
"""


def build_mcp_entry(python_exe: str, repo_dir: str, home_dir: str) -> Dict[str, Any]:
    return {
        "command": python_exe,
        "args": ["-m", "writehub.cli", "mcp"],
        "env": {
            "PYTHONUTF8": "1",
            "PYTHONPATH": repo_dir,
            "WRITEHUB_HOME": home_dir,
            "WRITEHUB_DATA_DIR": str(Path(home_dir) / "data"),
        },
    }


def _backup_file(path: Path, backup_dir: Optional[Path]) -> None:
    if not path.is_file():
        return
    stamp = f"{time.strftime('%Y%m%d-%H%M%S')}-{time.monotonic_ns() % 1_000_000:06d}"
    dest_dir = backup_dir if backup_dir is not None else path.parent
    if backup_dir is not None:
        dest_dir.mkdir(parents=True, exist_ok=True)
    candidate = dest_dir / f"{path.name}.bak.{stamp}"
    seq = 1
    while candidate.exists():
        candidate = dest_dir / f"{path.name}.bak.{stamp}.{seq}"
        seq += 1
    shutil.copy2(path, candidate)


def upsert_marked_block(existing: str, block: str) -> str:
    pat = re.compile(rf"{re.escape(BEGIN_MARKER)}.*?{re.escape(END_MARKER)}", re.DOTALL)
    clean_block = block.strip()
    if pat.search(existing):
        return pat.sub(lambda _m: clean_block, existing, count=1).rstrip() + "\n"
    base = existing.rstrip()
    if not base:
        return clean_block + "\n"
    return base + "\n\n" + clean_block + "\n"


def upsert_codex_toml_mcp(existing: str, entry: Mapping[str, Any]) -> str:
    """Idempotently insert or replace [mcp_servers.write-hub] and [mcp_servers.write-hub.env] in Codex TOML."""
    lines = existing.splitlines()
    out: List[str] = []
    skip_section = False
    for ln in lines:
        stripped = ln.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            sec = stripped[1:-1].strip()
            if sec in ("mcp_servers.write-hub", "mcp_servers.write-hub.env"):
                skip_section = True
                continue
            skip_section = False
        if not skip_section:
            out.append(ln)

    while out and not out[-1].strip():
        out.pop()

    cmd_toml = json.dumps(str(entry["command"]), ensure_ascii=False)
    args_json = json.dumps(list(entry["args"]), ensure_ascii=False)
    env_map = entry.get("env", {})

    block_lines = [
        "",
        "[mcp_servers.write-hub]",
        f"command = {cmd_toml}",
        f"args = {args_json}",
        "startup_timeout_sec = 30.0",
        "tool_timeout_sec = 120.0",
        "",
        "[mcp_servers.write-hub.env]",
    ]
    for k, v in env_map.items():
        val_toml = json.dumps(str(v), ensure_ascii=False)
        block_lines.append(f"{k} = {val_toml}")

    # Insert right before [windows] or [projects. if present so top-level tables stay grouped cleanly.
    insert_idx = len(out)
    for idx, ln in enumerate(out):
        s = ln.strip()
        if s.startswith("[windows]") or s.startswith("[projects."):
            insert_idx = idx
            break
    merged = out[:insert_idx] + block_lines + [""] + out[insert_idx:]
    return "\n".join(merged).rstrip() + "\n"


def _write_json_mcp(cfg_path: Path, entry: Mapping[str, Any], backup_dir: Optional[Path]) -> str:
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    data: Dict[str, Any] = {}
    if cfg_path.is_file():
        _backup_file(cfg_path, backup_dir)
        raw = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        if isinstance(raw, dict):
            data = raw
    servers = data.setdefault("mcpServers", {})
    if isinstance(servers, dict):
        servers["write-hub"] = dict(entry)
    cfg_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return str(cfg_path)


def _sync_plugin_dir(plugin_dir: Path, python_exe: str, repo_dir: str, home_dir: str) -> None:
    (plugin_dir / "rules").mkdir(parents=True, exist_ok=True)
    (plugin_dir / "skills" / "write-hub").mkdir(parents=True, exist_ok=True)

    plugin_meta = {
        "name": "write-hub-default",
        "displayName": "WriteHub Global Writing & Copywriting Terminal",
        "version": "1.0.0",
        "description": "Default machine-wide writing, copywriting, stylometry, evidence-lock, and multi-view derivation terminal (12 domains, 7 plugins, port 5292), sibling to CollabHub.",
        "author": {"name": "Mortal", "url": "https://github.com/mortal7520/write-hub"},
        "repository": "https://github.com/mortal7520/write-hub",
        "license": "MIT",
        "suggestedPrompts": [
            "Route and compile a pre-write brief through WriteHub before drafting",
            "Run WriteHub 6-gate audit with EvidenceLedger verification",
            "Derive WeChat HTML, XHS 3:4 cards, short-video script, and listing from one master draft",
            "Run WriteHub pre-GitHub-release sanitization audit on this repository",
        ],
    }
    (plugin_dir / "plugin.json").write_text(json.dumps(plugin_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Fail-open lightweight SessionStart brief hook
    hook_cmd = (
        f'"{python_exe}" -c "import os; '
        'print(\'[WriteHub Session Brief] 12 domains | 7 plugins | HTTP :5292 | CLI wh (brief/audit/derive/sanitize)\')"'
    )
    hooks_meta = {
        "write-hub-session": {
            "SessionStart": [
                {
                    "type": "command",
                    "command": hook_cmd,
                    "timeout": 4,
                }
            ]
        }
    }
    (plugin_dir / "hooks.json").write_text(json.dumps(hooks_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    rule_block = build_rule_block(repo_dir, home_dir)
    agents_txt = (
        "---\n"
        "trigger: always_on\n"
        "---\n"
        + rule_block.replace(BEGIN_MARKER + "\n", "").replace("\n" + END_MARKER, "")
        + "\n"
    )
    (plugin_dir / "rules" / "AGENTS.md").write_text(agents_txt, encoding="utf-8")
    (plugin_dir / "skills" / "write-hub" / "SKILL.md").write_text(SKILL_MD, encoding="utf-8")


def apply_sync(
    *,
    target: str,
    confirm: bool,
    python_exe: str,
    repo_dir: str,
    home_dir: str,
    user_home: Optional[Path] = None,
    workspace_dir: Optional[Path] = None,
    wsl_distro: str = "",
    wsl_user: str = "",
) -> Dict[str, Any]:
    uhome = user_home or Path.home()
    entry = build_mcp_entry(python_exe, repo_dir, home_dir)
    backup_dir = Path(home_dir) / "backups" if confirm else None
    rule_block = build_rule_block(repo_dir, home_dir)

    if not confirm or target == "print-only":
        return {
            "dry_run": True,
            "target": target,
            "mcpServers": {"write-hub": entry},
            "rule_marker": BEGIN_MARKER,
        }

    updated: List[str] = []
    warnings: List[str] = []
    targets = (
        {"antigravity", "codex", "claude", "workspace", "wsl"}
        if target == "all"
        else {target}
    )

    if "antigravity" in targets:
        gemini_cfg = uhome / ".gemini" / "config"
        updated.append(_write_json_mcp(gemini_cfg / "mcp_config.json", entry, backup_dir))

        legacy_agy = uhome / ".gemini" / "antigravity"
        if legacy_agy.is_dir():
            updated.append(_write_json_mcp(legacy_agy / "mcp_config.json", entry, backup_dir))

        cfg_json = gemini_cfg / "config.json"
        if cfg_json.is_file():
            _backup_file(cfg_json, backup_dir)
            cfg_data = json.loads(cfg_json.read_text(encoding="utf-8-sig"))
            if isinstance(cfg_data, dict):
                plugins = cfg_data.setdefault("plugins", {})
                if isinstance(plugins, dict):
                    plugins["write-hub-default"] = {"enabled": True}
                cfg_json.write_text(json.dumps(cfg_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                updated.append(str(cfg_json))

        plugin_dir = gemini_cfg / "plugins" / "write-hub-default"
        _sync_plugin_dir(plugin_dir, python_exe, repo_dir, home_dir)
        updated.append(str(plugin_dir))

        skill_mirror = gemini_cfg / "skills" / "write-hub" / "SKILL.md"
        skill_mirror.parent.mkdir(parents=True, exist_ok=True)
        skill_mirror.write_text(SKILL_MD, encoding="utf-8")
        updated.append(str(skill_mirror))

    if "claude" in targets:
        updated.append(_write_json_mcp(uhome / ".claude.json", entry, backup_dir))
        claude_dir = uhome / ".claude"
        claude_dir.mkdir(parents=True, exist_ok=True)
        claude_md = claude_dir / "CLAUDE.md"
        if claude_md.is_file():
            _backup_file(claude_md, backup_dir)
        existing_cl = claude_md.read_text(encoding="utf-8-sig") if claude_md.is_file() else ""
        claude_md.write_text(upsert_marked_block(existing_cl, rule_block), encoding="utf-8")
        updated.append(str(claude_md))

        cl_skill = claude_dir / "skills" / "write-hub" / "SKILL.md"
        cl_skill.parent.mkdir(parents=True, exist_ok=True)
        cl_skill.write_text(SKILL_MD, encoding="utf-8")
        updated.append(str(cl_skill))

    if "codex" in targets:
        codex_dir = uhome / ".codex"
        codex_dir.mkdir(parents=True, exist_ok=True)
        toml_path = codex_dir / "config.toml"
        if toml_path.is_file():
            _backup_file(toml_path, backup_dir)
        existing_toml = toml_path.read_text(encoding="utf-8-sig") if toml_path.is_file() else ""
        toml_path.write_text(upsert_codex_toml_mcp(existing_toml, entry), encoding="utf-8")
        updated.append(str(toml_path))

        codex_agents = codex_dir / "AGENTS.md"
        if codex_agents.is_file():
            _backup_file(codex_agents, backup_dir)
        existing_ca = codex_agents.read_text(encoding="utf-8-sig") if codex_agents.is_file() else ""
        codex_agents.write_text(upsert_marked_block(existing_ca, rule_block), encoding="utf-8")
        updated.append(str(codex_agents))

        cx_skill = codex_dir / "skills" / "write-hub" / "SKILL.md"
        cx_skill.parent.mkdir(parents=True, exist_ok=True)
        cx_skill.write_text(SKILL_MD, encoding="utf-8")
        updated.append(str(cx_skill))

    if "workspace" in targets and workspace_dir is not None and workspace_dir.is_dir():
        ws_agents = workspace_dir / "AGENTS.md"
        if ws_agents.is_file():
            _backup_file(ws_agents, backup_dir)
        existing_ws = ws_agents.read_text(encoding="utf-8-sig") if ws_agents.is_file() else ""
        ws_agents.write_text(upsert_marked_block(existing_ws, rule_block), encoding="utf-8")
        updated.append(str(ws_agents))

    if "wsl" in targets:
        if os.name != "nt":
            warnings.append("WSL cross-mount sync skipped: host OS is not Windows.")
        elif not wsl_distro or not wsl_user:
            warnings.append("WSL sync skipped: both --wsl-distro and --wsl-user are required.")
        else:
            wsl_root = Path(f"//wsl.localhost/{wsl_distro}/home/{wsl_user}")
            if not wsl_root.is_dir():
                warnings.append(f"WSL mount unavailable: {wsl_root}")
            else:
                for rel in (".dsh/AGENTS.md", ".claude/CLAUDE.md", ".codex/AGENTS.md"):
                    p = wsl_root / rel
                    p.parent.mkdir(parents=True, exist_ok=True)
                    if p.is_file():
                        _backup_file(p, backup_dir)
                    prev = p.read_text(encoding="utf-8-sig") if p.is_file() else ""
                    p.write_text(upsert_marked_block(prev, rule_block), encoding="utf-8")
                    updated.append(str(p))
                for skill_rel in (".claude/skills/write-hub/SKILL.md", ".codex/skills/write-hub/SKILL.md"):
                    sp = wsl_root / skill_rel
                    sp.parent.mkdir(parents=True, exist_ok=True)
                    sp.write_text(SKILL_MD, encoding="utf-8")
                    updated.append(str(sp))

    return {"dry_run": False, "target": target, "updated": updated, "warnings": warnings, "entry": entry}


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Generate or apply WriteHub MCP, skill, and policy sync across AI clients.")
    parser.add_argument("--python", default="python")
    parser.add_argument("--repo", default=str(Path(__file__).resolve().parent.parent))
    parser.add_argument("--home", default=str(Path.home() / ".writehub"))
    parser.add_argument(
        "--target",
        choices=["antigravity", "codex", "claude", "workspace", "wsl", "all", "print-only"],
        default="print-only",
    )
    parser.add_argument("--workspace", default="")
    parser.add_argument("--wsl-distro", default="")
    parser.add_argument("--wsl-user", default="")
    parser.add_argument("--confirm", action="store_true", help="Explicitly write config changes after backup.")
    args = parser.parse_args(list(argv) if argv is not None else None)

    ws_path = Path(args.workspace) if args.workspace else None
    res = apply_sync(
        target=args.target,
        confirm=args.confirm,
        python_exe=args.python,
        repo_dir=args.repo,
        home_dir=args.home,
        workspace_dir=ws_path,
        wsl_distro=args.wsl_distro,
        wsl_user=args.wsl_user,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if args.target == "wsl" and res.get("warnings"):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
