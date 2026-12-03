"""Lightweight loopback-first SessionStart, PostToolUse & Stop lifecycle hook client."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
import threading
import urllib.request
from typing import Any, Dict, List, Mapping, Optional

from .. import __version__

MODULE_MANIFEST = {
    "id": "hooks",
    "slot": "surface",
    "version": "4.0.0",
    "capabilities": ["surface:run_hook"],
    "uses_slots": [],
    "fallback": "fail_open_noop",
}

_PROSE_EXTS = {".md", ".mdx", ".qmd", ".typ", ".tex", ".rst", ".txt", ".html", ".htm"}


def _post_daemon_hook(payload: Mapping[str, Any], timeout: float = 0.22) -> Optional[Dict[str, Any]]:
    port = os.environ.get("WRITEHUB_PORT", "5292").strip() or "5292"
    url = f"http://127.0.0.1:{port}/api/hook"
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(dict(payload), ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if 200 <= resp.status < 300:
                out = json.loads(resp.read().decode("utf-8", errors="replace"))
                return out if isinstance(out, dict) else None
    except Exception as exc:
        _ = exc
    return None


def _read_stdin_json(timeout: float = 0.25, max_bytes: int = 65536) -> Dict[str, Any]:
    stream = sys.stdin
    if stream is None or stream.isatty():
        return {}
    chunks: List[str] = []

    def _reader() -> None:
        try:
            fd = stream.fileno()
        except Exception as exc:
            _ = exc
            fd = -1
        try:
            if fd >= 0:
                buf = bytearray()
                while len(buf) < max_bytes and (piece := os.read(fd, min(4096, max_bytes - len(buf)))):
                    buf.extend(piece)
                chunks.append(buf.decode("utf-8", errors="replace"))
            else:
                chunks.append(stream.read(max_bytes))
        except Exception as exc:
            _ = exc
            chunks.append("")

    t = threading.Thread(target=_reader, daemon=True)
    t.start()
    t.join(timeout=timeout)
    if not (raw := "".join(chunks).strip()):
        return {}
    try:
        return d if isinstance((d := json.loads(raw)), dict) else {}
    except Exception as exc:
        _ = exc
        return {}


def run_hook(event: str, payload: Optional[Mapping[str, Any]] = None, *, store: Any = None) -> Dict[str, Any]:
    ev = event.strip().lower()
    data = dict(payload) if payload is not None else (_read_stdin_json() if ev == "post-tool-use" else {})
    if store is None and ev in ("session-start", "stop"):
        fast = _post_daemon_hook({"event": ev})
        if fast is not None:
            return fast
    if ev == "post-tool-use":
        ti = data.get("tool_input") if isinstance(data.get("tool_input"), Mapping) else data
        rp = str(ti.get("file_path") or ti.get("Path") or ti.get("path") or "").strip() if isinstance(ti, Mapping) else ""
        p = Path(rp) if rp else None
        if not p or p.suffix.lower() not in _PROSE_EXTS or not p.is_file() or any(pt in p.parts for pt in (".git", "node_modules", "__pycache__", ".superpowers")):
            return {"ok": True, "event": ev, "message": ""}
        try:
            with p.open("r", encoding="utf-8-sig", errors="replace") as fh:
                content = fh.read(30000)
        except Exception as exc:
            _ = exc
            return {"ok": True, "event": ev, "message": ""}
        if store is None:
            fast_pt = _post_daemon_hook({"event": ev, "file_name": p.name, "content": content})
            if fast_pt is not None:
                return fast_pt
        hints = [
            m for cond, m in (
                ("\u00b7" in content or "\u30fb" in content, "contains U+00B7/U+30FB middle-dot"),
                (re.search(r"<\s*(?:thinking|analysis)\b|oaicite", content, re.I), "contains trace/citation residue"),
                (re.search(r"细纲|(?<!剧)情节点|章首钩子", content), "contains pipeline meta term"),
            )
            if cond
        ]
        msg = f'[WriteHub Lint Hint] {p.name}: {"; ".join(hints)}. Run `wh polish "{p}" --in-place` or `wh audit`.' if hints else ""
        return {"ok": True, "event": ev, "message": msg}

    from ..kernel.contracts import discover_plugins, load_local_overlay
    from ..kernel.module_bus import invoke_capability
    from ..kernel.registry import list_domains
    from ..kernel.store import WriteHubStore
    from .recipes import list_recipes

    try:
        st = store if store is not None else WriteHubStore()
        stats = st.stats()
    except Exception as exc:
        _ = exc
        st, stats = None, {"learned_diff_rules": 0, "active_voice_profiles": 0, "active_memories": 0}
    if ev == "session-start":
        ov = load_local_overlay()
        msg = (
            f"[WriteHub v{__version__} Brief] {len(list_domains())} domains | "
            f"{sum(1 for p in discover_plugins() if p.loaded)} plugins | {len(list_recipes())} recipes | "
            f"Learned={stats.get('learned_diff_rules', 0)} Memories={stats.get('active_memories', 0)} | "
            f":5292=standalone | Overlay={'on' if ov.get('loaded_from') else 'off'}"
        )
        return {"ok": True, "event": ev, "message": msg}
    if ev == "stop":
        aw = (
            invoke_capability("preference_learner:ingest_anchor_wheel", {"store": st}, fallback_fn=lambda: {"found": False, "new_events": 0, "status": "module_detached"})["result"]
            if st is not None
            else {"found": False, "new_events": 0}
        )
        return {"ok": True, "event": ev, "message": "", "anchor_wheel": aw}
    return {"ok": True, "event": ev, "message": ""}


__all__ = ["MODULE_MANIFEST", "_read_stdin_json", "run_hook"]
