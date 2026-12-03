"""Detachable SubRip (.srt) timed subtitle caption renderer."""

from __future__ import annotations

import re
from typing import List, Sequence

from ..kernel.contracts import DerivedArtifact

MODULE_MANIFEST = {
    "id": "srt_captions",
    "slot": "renderer",
    "version": "4.0.0",
    "capabilities": ["renderer:srt"],
    "uses_slots": [],
    "fallback": "skip_target",
}


def _format_timestamp(sec: float) -> str:
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    return f"{h:02d}:{m:02d}:{ms // 1000:02d},{ms % 1000:03d}"


def render_srt_captions(title: str, paragraphs: Sequence[str]) -> DerivedArtifact:
    cues: List[str] = []
    t = 0.0
    for p in paragraphs:
        for seg in (x.strip() for x in re.split(r"[。！？!?\n]+", p) if len(x.strip()) >= 2):
            ch = seg[:22] if re.search(r"[\u4e00-\u9fff]", seg) else seg[:48]
            d = max(1.4, round(len(ch) / (3.6 if re.search(r"[\u4e00-\u9fff]", ch) else 12.0), 2))
            cues.append(f"{len(cues) + 1}\n{_format_timestamp(t)} --> {_format_timestamp(t + d)}\n{ch}\n")
            t += d + 0.1
            if len(cues) >= 60:
                break
        if len(cues) >= 60:
            break
    content = "\n".join(cues) or f"1\n00:00:00,000 --> 00:00:02,000\n{title}\n"
    return DerivedArtifact("srt", "subtitles.srt", "application/x-subrip", content, {"cue_count": len(cues), "total_sec": round(t, 2)})


__all__ = ["MODULE_MANIFEST", "render_srt_captions"]
