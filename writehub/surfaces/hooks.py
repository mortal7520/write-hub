"""Fail-open lifecycle hooks (session-start, post-tool-use, stop) & sub-10ms HUD for Antigravity/Claude/Codex."""

from __future__ import annotations

import json
import sys
from typing import Any, Dict

from .. import __version__
from ..connectors.registry import probe_engines
from ..kernel.manifest import is_module_enabled, load_manifest


def build_hud() -> str:
    """Compact one-line status indicator for terminal statuslines."""
    man = load_manifest()
    oss = probe_engines()
    return f"WriteHub v{man.get('version', __version__)} | OSS {oss['ready_count']}/{oss['total']} | :5292"


def run_hook(event: str, *, stdin_text: str = "") -> Dict[str, Any]:
    """Fail-open session hook returning lightweight metadata-only context."""
    ev = (event or "session-start").strip().lower()
    if not is_module_enabled("surfaces"):
        return {"ok": True, "event": ev, "status": "detached"}
    if ev == "session-start":
        oss = probe_engines()
        ready = [k for k, v in oss["engines"].items() if v.get("available")]
        return {
            "ok": True,
            "event": ev,
            "brief": f"[WriteHub v{__version__}] Active OSS engines ({len(ready)}/{oss['total']}): {', '.join(ready[:8])}. Use `wh --help` or MCP `wh_*` tools.",
        }
    if ev in ("post-tool-use", "stop"):
        return {"ok": True, "event": ev, "chars_observed": len(stdin_text)}
    return {"ok": True, "event": ev, "status": "ignored"}


def emit_hook_cli(event: str) -> int:
    raw = ""
    if not sys.stdin.isatty():
        try:
            raw = sys.stdin.read(8192)
        except OSError:
            raw = ""
    res = run_hook(event, stdin_text=raw)
    print(json.dumps(res, ensure_ascii=False))
    return 0


__all__ = ["build_hud", "emit_hook_cli", "run_hook"]
