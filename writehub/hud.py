"""Sub-20ms ANSI TrueColor StatusLine HUD for terminal and Claude Code integrations."""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Any, Dict, Optional

from . import __version__
from .contracts import discover_plugins
from .recipes import list_recipes
from .registry import list_domains
from .store import WriteHubStore


def _health_up() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:5292/health", timeout=0.18) as r:
            return 200 <= r.status < 300
    except Exception:
        return False


def render_hud(
    fmt: str = "statusline",
    *,
    store: Optional[WriteHubStore] = None,
) -> str:
    """Render compact telemetry bar for Claude Code / CLI statuslines with NO_COLOR fallback."""
    try:
        st = store if store is not None else WriteHubStore()
        s = st.stats()
    except Exception:
        s = {"learned_diff_rules": 0, "active_voice_profiles": 0, "active_memories": 0}

    live = _health_up()
    dom_n = len(list_domains())
    plug_n = sum(1 for p in discover_plugins() if p.loaded)
    rec_n = len(list_recipes())

    payload: Dict[str, Any] = {
        "service": "writehub",
        "version": __version__,
        "port_5292_live": live,
        "domains": dom_n,
        "plugins": plug_n,
        "recipes": rec_n,
        "learned_rules": s.get("learned_diff_rules", 0),
        "memories": s.get("active_memories", 0),
        "voices": s.get("active_voice_profiles", 0),
    }

    mode = fmt.strip().lower()
    if mode == "json":
        return json.dumps(payload, ensure_ascii=False)

    use_color = mode == "statusline" and not os.environ.get("NO_COLOR") and os.environ.get("TERM", "").lower() != "dumb"
    status_lbl = "5292:UP" if live else "5292:LOCAL"
    core = (
        f"WriteHub v{__version__} [{status_lbl}] "
        f"{dom_n}d/{plug_n}p/{rec_n}r | "
        f"Rules:{payload['learned_rules']} Mem:{payload['memories']}"
    )
    if not use_color:
        return core

    # Warm editorial terracotta & moss ink TrueColor ANSI escape codes
    seal = "\x1b[38;2;184;58;45m"
    sage = "\x1b[38;2;45;106;79m"
    muted = "\x1b[38;2;130;123;112m"
    reset = "\x1b[0m"
    dot_color = sage if live else seal
    return f"{seal}WH{reset} {dot_color}{status_lbl}{reset} {muted}{dom_n}d/{plug_n}p/{rec_n}r | R:{payload['learned_rules']} M:{payload['memories']}{reset}"


__all__ = ["render_hud"]
