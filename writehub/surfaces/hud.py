"""TrueColor StatusLine & JSON HUD renderer for WriteHub v4.0."""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Any, Dict, Optional

from .. import __version__
from ..kernel.contracts import discover_plugins
from ..kernel.registry import list_domains
from ..kernel.store import WriteHubStore
from .recipes import list_recipes

MODULE_MANIFEST = {
    "id": "hud",
    "slot": "surface",
    "version": "4.0.0",
    "capabilities": ["surface:render_hud"],
    "uses_slots": [],
    "fallback": "plain_text_fallback",
}


def _health_up() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:5292/health", timeout=0.18) as r:
            return 200 <= r.status < 300
    except Exception as exc:
        _ = exc
        return False


def render_hud(fmt: str = "statusline", *, store: Optional[WriteHubStore] = None) -> str:
    try:
        s = (store if store is not None else WriteHubStore()).stats()
    except Exception as exc:
        _ = exc
        s = {"learned_diff_rules": 0, "active_voice_profiles": 0, "active_memories": 0}
    live = _health_up()
    dn = len(list_domains())
    pn = sum(1 for p in discover_plugins() if p.loaded)
    rn = len(list_recipes())
    payload: Dict[str, Any] = {
        "service": "writehub", "version": __version__, "port_5292_live": live,
        "domains": dn, "plugins": pn, "recipes": rn,
        "learned_rules": s.get("learned_diff_rules", 0),
        "memories": s.get("active_memories", 0),
        "voices": s.get("active_voice_profiles", 0),
    }
    if (mode := fmt.strip().lower()) == "json":
        return json.dumps(payload, ensure_ascii=False)
    lbl = "5292:UP" if live else "5292:LOCAL"
    core = f"WriteHub v{__version__} [{lbl}] {dn}d/{pn}p/{rn}r | Rules:{payload['learned_rules']} Mem:{payload['memories']}"
    if mode != "statusline" or os.environ.get("NO_COLOR") or os.environ.get("TERM", "").lower() == "dumb":
        return core
    col = "\x1b[38;2;45;106;79m" if live else "\x1b[38;2;184;58;45m"
    return f"\x1b[38;2;184;58;45mWH\x1b[0m {col}{lbl}\x1b[0m \x1b[38;2;130;123;112m{dn}d/{pn}p/{rn}r | R:{payload['learned_rules']} M:{payload['memories']}\x1b[0m"


__all__ = ["MODULE_MANIFEST", "render_hud"]
