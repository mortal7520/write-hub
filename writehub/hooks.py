"""Fail-open lifecycle hooks (SessionStart, PostToolUse, Stop) for Antigravity, Claude Code, and CLI hosts."""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from . import __version__
from .contracts import discover_plugins, load_local_overlay
from .preference_learner import ingest_anchor_wheel_edits
from .recipes import list_recipes
from .registry import list_domains
from .store import WriteHubStore

_PROSE_EXTS = {".md", ".txt", ".html", ".htm"}
_MAX_HOOK_STDIN_BYTES = 65536


def _is_port_live(url: str = "http://127.0.0.1:5292/health", timeout: float = 0.25) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False


def _read_stdin_json(timeout: float = 0.25, max_bytes: int = _MAX_HOOK_STDIN_BYTES) -> Dict[str, Any]:
    stream = sys.stdin
    if stream is None or stream.isatty():
        return {}
    chunks: List[str] = []

    def _reader() -> None:
        try:
            fd = stream.fileno()
        except Exception:
            fd = -1
        try:
            if fd >= 0:
                buf = bytearray()
                while len(buf) < max_bytes:
                    piece = os.read(fd, min(4096, max_bytes - len(buf)))
                    if not piece:
                        break
                    buf.extend(piece)
                chunks.append(buf.decode("utf-8", errors="replace"))
            else:
                chunks.append(stream.read(max_bytes))
        except Exception:
            chunks.append("")

    t = threading.Thread(target=_reader, daemon=True)
    t.start()
    t.join(timeout=timeout)
    raw = "".join(chunks).strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def run_hook(
    event: str,
    payload: Optional[Mapping[str, Any]] = None,
    *,
    store: Optional[WriteHubStore] = None,
) -> Dict[str, Any]:
    """Execute a fail-open lifecycle hook returning compact stdout message."""
    ev = event.strip().lower()
    data = dict(payload) if payload is not None else (_read_stdin_json() if ev == "post-tool-use" else {})
    try:
        st = store if store is not None else WriteHubStore()
        stats = st.stats()
    except Exception:
        st = None
        stats = {"learned_diff_rules": 0, "active_voice_profiles": 0, "active_memories": 0}

    if ev == "session-start":
        dom_n = len(list_domains())
        plug_n = sum(1 for p in discover_plugins() if p.loaded)
        rec_n = len(list_recipes())
        ov = load_local_overlay()
        live = _is_port_live()
        msg = (
            f"[WriteHub v{__version__} Brief] {dom_n} domains | {plug_n} plugins | {rec_n} recipes | "
            f"Learned={stats.get('learned_diff_rules', 0)} Memories={stats.get('active_memories', 0)} | "
            f":5292={'UP' if live else 'standalone'} | Overlay={'on' if ov.get('loaded_from') else 'off'}"
        )
        return {"ok": True, "event": ev, "message": msg}

    if ev == "post-tool-use":
        tool_input = data.get("tool_input") if isinstance(data.get("tool_input"), Mapping) else data
        raw_path = ""
        if isinstance(tool_input, Mapping):
            raw_path = str(tool_input.get("file_path") or tool_input.get("Path") or tool_input.get("path") or "").strip()
        if not raw_path:
            return {"ok": True, "event": ev, "message": ""}
        p = Path(raw_path)
        if p.suffix.lower() not in _PROSE_EXTS or not p.is_file():
            return {"ok": True, "event": ev, "message": ""}
        if any(part in p.parts for part in (".git", "node_modules", "__pycache__")):
            return {"ok": True, "event": ev, "message": ""}
        try:
            with p.open("r", encoding="utf-8-sig", errors="replace") as fh:
                content = fh.read(30000)
        except Exception:
            return {"ok": True, "event": ev, "message": ""}
        hints = []
        if "\u00b7" in content or "\u30fb" in content:
            hints.append("contains U+00B7/U+30FB middle-dot")
        if re.search(r"<\s*(?:thinking|analysis)\b|oaicite", content, re.IGNORECASE):
            hints.append("contains trace/citation residue")
        if re.search(r"细纲|(?<!剧)情节点|章首钩子", content):
            hints.append("contains pipeline meta term")
        msg = f"[WriteHub Lint Hint] {p.name}: {'; '.join(hints)}. Run `wh polish \"{p}\" --in-place` or `wh audit`." if hints else ""
        return {"ok": True, "event": ev, "message": msg}

    if ev == "stop":
        res = {"found": False, "new_events": 0}
        if st is not None:
            res = ingest_anchor_wheel_edits(store=st)
        return {"ok": True, "event": ev, "message": "", "anchor_wheel": res}

    return {"ok": True, "event": ev, "message": ""}


__all__ = ["run_hook"]
