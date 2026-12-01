"""Interactive ANSI terminal UI and zero-setup --demo preview for WriteHub."""

from __future__ import annotations

import json
from typing import Any, Dict

from . import __version__
from .auditor import run_unified_audit
from .collab_bridge import probe_collabhub
from .contracts import discover_plugins, load_local_overlay
from .deriver import derive_multi_views
from .registry import list_domains, route_task


def _render_demo() -> str:
    sample_evidence = (
        "Release v1.0.0 script bundle: 5 verified Python scripts, "
        "32 tests passing in 0.8s, packaged at 19.9 元."
    )
    sample_copy = (
        "# Windows Batch Tool Kit\n\n"
        "整理了平时自用的 5 个 Python 自动化脚本（Release v1.0.0），"
        "本地跑完 32 项测试用时 0.8s，定价 19.9 元。\n\n"
        "适合需要本地批处理的同学直接拿去改参数使用，拍下后自动发网盘压缩包链接，请对照清单核对文件数量。"
    )
    route = route_task("闲鱼上架数字工具包文案", explicit_domain=None)
    rep = run_unified_audit(sample_copy, route["domain_id"], evidence_text=sample_evidence)
    derived = derive_multi_views(sample_copy, ["wechat", "xhs", "ecommerce"])

    lines = [
        "=" * 72,
        f"  WriteHub Terminal v{__version__}  [DEMO MODE | Standalone Sibling to CollabHub]",
        "=" * 72,
        f"  Routed Domain : {route['domain_id']} (register={route['profile']['register']})",
        f"  Audit Result  : {'PASS' if rep.passed else 'BLOCKED'} | Facts Locked={rep.evidence['locked_facts_count']} | Blocking={len(rep.blocking_reasons)}",
        f"  Derived Views : {', '.join(a.target + '->' + a.filename for a in derived)}",
        "",
        "  10 Supported Global Writing Domains:",
    ]
    for d in list_domains():
        lines.append(f"    - {d.domain_id:20s} [{d.language}/{d.register:17s}] {d.display_name}")
    ov = load_local_overlay()
    lines.extend(
        [
            "",
            f"  Peer Plugins  : {sum(1 for p in discover_plugins() if p.loaded)}/{len(discover_plugins())} loaded",
            f"  Overlay Files : {len(ov.get('loaded_from', []))} local overlay(s) bound",
            f"  CollabHub 5290: {'Connected' if probe_collabhub(ov.get('collabhub_url', 'http://127.0.0.1:5290'), timeout=0.4).get('available') else 'Offline (Standalone Ready)'}",
            "=" * 72,
        ]
    )
    return "\n".join(lines)


def run_tui(*, demo: bool = False) -> int:
    if demo:
        print(_render_demo())
        return 0

    print(f"WriteHub Terminal v{__version__} Interactive Shell (type 'help', 'domains', 'doctor', 'route <text>', or 'quit')")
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
            print("Commands: domains | doctor | route <prompt> | demo | quit")
        elif cmd == "domains":
            for d in list_domains():
                print(f"  {d.domain_id:20s} [{d.language}/{d.register}] {d.display_name}")
        elif cmd == "doctor":
            info: Dict[str, Any] = {
                "version": __version__,
                "plugins": [p.to_dict() for p in discover_plugins()],
                "overlay_loaded": bool(ov.get("loaded_from")),
                "collabhub": probe_collabhub(ov.get("collabhub_url", "http://127.0.0.1:5290"), timeout=0.6),
            }
            print(json.dumps(info, ensure_ascii=False, indent=2))
        elif cmd == "route":
            if not rest.strip():
                print("Usage: route <prompt>")
            else:
                print(json.dumps(route_task(rest), ensure_ascii=False, indent=2))
        elif cmd == "demo":
            print(_render_demo())
        else:
            print(json.dumps(route_task(raw), ensure_ascii=False, indent=2))
