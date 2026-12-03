"""Interactive 24-bit TrueColor shell & standalone demo TUI."""

from __future__ import annotations

import json
import os
from typing import Any, Dict

from .. import __version__
from ..kernel.contracts import discover_plugins, load_local_overlay
from ..kernel.fast_core import run_benchmark
from ..kernel.module_bus import detached_receipt, invoke_capability, load_optional_module
from ..kernel.polisher_core import compose_everyday_blueprint, polish_text
from ..kernel.registry import list_domains, route_task
from ..kernel.store import WriteHubStore
from .auditor import run_unified_audit
from .deriver import derive_multi_views
from .hud import render_hud
from .recipes import list_recipes, search_recipes

MODULE_MANIFEST = {
    "id": "tui",
    "slot": "surface",
    "version": "4.0.0",
    "capabilities": ["surface:run_tui"],
    "uses_slots": [],
    "fallback": "cli_only",
}


def _ansi(rgb: str, text: str) -> str:
    return text if (os.environ.get("NO_COLOR") or os.environ.get("TERM", "").lower() == "dumb") else f"\x1b[38;2;{rgb}m{text}\x1b[0m"


def _probe_collab(url: str, timeout: float = 0.4) -> Dict[str, Any]:
    return invoke_capability("collab_bridge:probe", {"base_url": url, "timeout": timeout}, fallback_fn=lambda: {"available": False, "status": "module_detached"})["result"]


def _render_demo() -> str:
    ev = f"Release v{__version__} script bundle: 5 verified Python scripts, 104 tests passing in 0.8s, packaged at 19.9 元."
    copy = f"# Windows Batch Tool Kit\n\n整理了自用的 5 个 Python 自动化脚本（Release v{__version__}），本地跑完 104 项测试用时 0.8s，定价 19.9 元。\n\n适合本地批处理直接改参数使用，请对照清单核对文件数量。"
    rt = route_task("闲鱼上架数字工具包文案")
    rep = run_unified_audit(copy, rt["domain_id"], evidence_text=ev)
    pol = polish_text("值得注意的是，这份文案经过了  100%测试。", domain_id="everyday_writing", mode="balanced")
    drv = derive_multi_views(copy, ["wechat", "xhs", "ecommerce"])
    doms, plugs, ov = list_domains(), discover_plugins(), load_local_overlay()
    up = _probe_collab(ov.get("collabhub_url", "http://127.0.0.1:5290"), timeout=0.4).get("available")
    bar = _ansi("184;58;45", "=" * 74)
    lines = [
        bar, _ansi("184;58;45", f"  WriteHub Terminal v{__version__}  [DEMO | Standalone Peer to CollabHub]"), bar,
        f"  StatusLine    : {render_hud('plain')}",
        f"  Routed Domain : {rt['domain_id']} (register={rt['profile']['register']})",
        f"  Audit Result  : {'PASS' if rep.passed else 'BLOCKED'} | Facts={rep.evidence['locked_facts_count']} | Claims={rep.claim_graph.get('claims_count', 0)}",
        f"  Polisher Demo : fixes={pol['applied_fixes']} | invariants={pol['invariants_verified']}",
        f"  Derived Views : {', '.join(a.target + '->' + a.filename for a in drv)}",
        f"\n  {len(doms)} Orthogonal Domains across 7 Families ({len(list_recipes())} built-in recipes):",
        *[f"    - {d.domain_id:24s} [{d.language}/{d.register:18s}] {d.display_name}" for d in doms],
        f"\n  Peer Plugins  : {sum(1 for p in plugs if p.loaded)}/{len(plugs)} loaded",
        f"  Overlay Files : {len(ov.get('loaded_from', []))} local overlay(s) bound",
        f"  CollabHub 5290: {'Connected' if up else 'Offline (Standalone Ready)'}", bar,
    ]
    return "\n".join(lines)


def run_tui(*, demo: bool = False) -> int:
    if demo:
        print(_render_demo())
        return 0
    print(_ansi("184;58;45", f"WriteHub Terminal v{__version__} Interactive Shell"))
    help_str = "Commands: domains | doctor | recipes [q] | route <text> | polish <text> | everyday <prompt> | recon <topic> | research <topic> | manuscript [dir] | bench | memory [q] | hud | demo | quit"
    print(help_str)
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
            print(help_str)
        elif cmd == "domains":
            print("\n".join(f"  {d.domain_id:24s} [{d.language}/{d.register}] {d.display_name}" for d in list_domains()))
        elif cmd == "doctor":
            info: Dict[str, Any] = {
                "version": __version__, "domains": len(list_domains()),
                "plugins": [p.to_dict() for p in discover_plugins()], "recipes_count": len(list_recipes()),
                "overlay_loaded": bool(ov.get("loaded_from")),
                "collabhub": _probe_collab(ov.get("collabhub_url", "http://127.0.0.1:5290"), timeout=0.6),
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
        elif cmd == "recon":
            rmod = load_optional_module("research_engine")
            pay = detached_receipt("research_engine") if rmod is None else rmod.recon_similar_content(rest)
            print("Usage: recon <topic>" if not rest.strip() else json.dumps(pay, ensure_ascii=False, indent=2))
        elif cmd == "research":
            rmod = load_optional_module("research_engine")
            pay = detached_receipt("research_engine") if rmod is None else rmod.compile_deep_research_dossier(rest)
            print("Usage: research <topic>" if not rest.strip() else json.dumps(pay, ensure_ascii=False, indent=2))
        elif cmd == "manuscript":
            mmod = load_optional_module("manuscript_engine")
            pay = detached_receipt("manuscript_engine") if mmod is None else mmod.audit_manuscript_project(project_dir=rest.strip() or ".")
            print(json.dumps(pay, ensure_ascii=False, indent=2))
        elif cmd == "bench":
            print(json.dumps(run_benchmark(iterations=40), ensure_ascii=False, indent=2))
        elif cmd == "memory":
            st = WriteHubStore()
            print(json.dumps(st.search_memories(rest) if rest.strip() else st.list_memories(), ensure_ascii=False, indent=2))
        elif cmd == "hud":
            print(render_hud("statusline"))
        elif cmd == "demo":
            print(_render_demo())
        else:
            print(json.dumps(route_task(raw), ensure_ascii=False, indent=2))


__all__ = ["MODULE_MANIFEST", "run_tui"]
