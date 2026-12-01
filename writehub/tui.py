"""Interactive 24-bit TrueColor ANSI terminal UI and zero-setup --demo preview for WriteHub v2.0."""

from __future__ import annotations

import json
import os
from typing import Any, Dict

from . import __version__
from .auditor import run_unified_audit
from .collab_bridge import probe_collabhub
from .contracts import discover_plugins, load_local_overlay
from .deriver import derive_multi_views
from .hud import render_hud
from .polisher import compose_everyday_blueprint, polish_text
from .recipes import list_recipes, search_recipes
from .registry import list_domains, route_task
from .store import WriteHubStore


def _ansi(color_rgb: str, text: str) -> str:
    if os.environ.get("NO_COLOR") or os.environ.get("TERM", "").lower() == "dumb":
        return text
    return f"\x1b[38;2;{color_rgb}m{text}\x1b[0m"


def _render_demo() -> str:
    sample_evidence = (
        "Release v2.0.0 script bundle: 5 verified Python scripts, "
        "32 tests passing in 0.8s, packaged at 19.9 元."
    )
    sample_copy = (
        "# Windows Batch Tool Kit\n\n"
        "整理了平时自用的 5 个 Python 自动化脚本（Release v2.0.0），"
        "本地跑完 32 项测试用时 0.8s，定价 19.9 元。\n\n"
        "适合需要本地批处理的同学直接拿去改参数使用，拍下后自动发网盘压缩包链接，请对照清单核对文件数量。"
    )
    route = route_task("闲鱼上架数字工具包文案", explicit_domain=None)
    rep = run_unified_audit(sample_copy, route["domain_id"], evidence_text=sample_evidence)
    polished = polish_text("值得注意的是，这份文案经过了  100%测试。", domain_id="everyday_writing", mode="balanced")
    derived = derive_multi_views(sample_copy, ["wechat", "xhs", "ecommerce"])

    plugins = discover_plugins()
    ov = load_local_overlay()
    collab_up = probe_collabhub(ov.get("collabhub_url", "http://127.0.0.1:5290"), timeout=0.4).get("available")

    lines = [
        _ansi("184;58;45", "=" * 74),
        _ansi("184;58;45", f"  WriteHub Terminal v{__version__}  [DEMO | Standalone Peer to CollabHub]"),
        _ansi("184;58;45", "=" * 74),
        f"  StatusLine    : {render_hud('plain')}",
        f"  Routed Domain : {route['domain_id']} (register={route['profile']['register']})",
        f"  Audit Result  : {'PASS' if rep.passed else 'BLOCKED'} | Facts={rep.evidence['locked_facts_count']} | Claims={rep.claim_graph.get('claims_count', 0)}",
        f"  Polisher Demo : fixes={polished['applied_fixes']} | invariants={polished['invariants_verified']}",
        f"  Derived Views : {', '.join(a.target + '->' + a.filename for a in derived)}",
        "",
        f"  12 Orthogonal Writing Domains (plus {len(list_recipes())} built-in recipes):",
    ]
    for d in list_domains():
        lines.append(f"    - {d.domain_id:20s} [{d.language}/{d.register:17s}] {d.display_name}")
    lines.extend(
        [
            "",
            f"  Peer Plugins  : {sum(1 for p in plugins if p.loaded)}/{len(plugins)} loaded",
            f"  Overlay Files : {len(ov.get('loaded_from', []))} local overlay(s) bound",
            f"  CollabHub 5290: {'Connected' if collab_up else 'Offline (Standalone Ready)'}",
            _ansi("184;58;45", "=" * 74),
        ]
    )
    return "\n".join(lines)


def run_tui(*, demo: bool = False) -> int:
    if demo:
        print(_render_demo())
        return 0

    print(_ansi("184;58;45", f"WriteHub Terminal v{__version__} Interactive Shell"))
    print("Commands: domains | doctor | recipes [q] | route <text> | polish <text> | everyday <prompt> | memory [q] | hud | demo | quit")
    ov = load_local_overlay()
    while True:
        try:
            raw = input("writehub> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not raw:
            continue
        cmd, _, rest = raw.partition(" ")
        cmd = cmd.lower()
        if cmd in ("quit", "exit", "q"):
            return 0
        if cmd == "help":
            print("Commands: domains | doctor | recipes [q] | route <text> | polish <text> | everyday <prompt> | memory [q] | hud | demo | quit")
        elif cmd == "domains":
            for d in list_domains():
                print(f"  {d.domain_id:20s} [{d.language}/{d.register}] {d.display_name}")
        elif cmd == "doctor":
            info: Dict[str, Any] = {
                "version": __version__,
                "plugins": [p.to_dict() for p in discover_plugins()],
                "recipes_count": len(list_recipes()),
                "overlay_loaded": bool(ov.get("loaded_from")),
                "collabhub": probe_collabhub(ov.get("collabhub_url", "http://127.0.0.1:5290"), timeout=0.6),
            }
            print(json.dumps(info, ensure_ascii=False, indent=2))
        elif cmd == "recipes":
            print(json.dumps(search_recipes(rest), ensure_ascii=False, indent=2))
        elif cmd == "route":
            print("Usage: route <prompt>" if not rest.strip() else json.dumps(route_task(rest), ensure_ascii=False, indent=2))
        elif cmd == "polish":
            print("Usage: polish <text>" if not rest.strip() else polish_text(rest, domain_id="everyday_writing")["polished_text"])
        elif cmd == "everyday":
            print("Usage: everyday <prompt>" if not rest.strip() else json.dumps(compose_everyday_blueprint(rest), ensure_ascii=False, indent=2))
        elif cmd == "memory":
            st = WriteHubStore()
            print(json.dumps(st.search_memories(rest) if rest.strip() else st.list_memories(), ensure_ascii=False, indent=2))
        elif cmd == "hud":
            print(render_hud("statusline"))
        elif cmd == "demo":
            print(_render_demo())
        else:
            print(json.dumps(route_task(raw), ensure_ascii=False, indent=2))
