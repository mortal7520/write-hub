"""Absorbed local craft gem: 1-source Multi-View Markdown derivation (X thread, Xiaohongshu, TL;DR, Release) & zero-dep SVG cards."""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from ..core.doc import strip_frontmatter
from ..core.manifest import is_module_enabled


def _split_points(markdown_text: str) -> List[str]:
    clean = strip_frontmatter(markdown_text or "").strip()
    pts: List[str] = []
    for blk in re.split(r"\n\s*\n+", clean):
        s = re.sub(r"[#*`>]+", "", blk).strip()
        s = re.sub(r"\s+", " ", s)
        if len(s) >= 8:
            pts.append(s)
    return pts


def derive_markdown_views(markdown_text: str, *, title: str = "Update", views: Sequence[str] = ("x_thread", "xiaohongshu", "exec_tldr", "release_notes")) -> Dict[str, Any]:
    """Derive multiple clean distribution views from one canonical Markdown source."""
    if not is_module_enabled("craft.derive_views"):
        return {"ok": True, "status": "detached", "views": {}}
    pts = _split_points(markdown_text)
    out: Dict[str, Any] = {}
    want = {v.strip().lower() for v in views}

    if "x_thread" in want:
        tweets: List[str] = [f"1/ {title[:220]}"]
        for i, p in enumerate(pts[:8], 2):
            tweets.append(f"{i}/ {p[:260]}")
        out["x_thread"] = {"posts": tweets, "markdown": "\n\n---\n\n".join(tweets)}

    if "xiaohongshu" in want:
        bullets = "\n".join(f"- {p[:72]}" for p in pts[:5])
        out["xiaohongshu"] = {
            "title": title[:20],
            "body": f"{title}\n\n{bullets}\n\n#写作效率 #工具推荐 #复盘",
        }

    if "exec_tldr" in want:
        lead = pts[0][:180] if pts else title
        rest = "\n".join(f"- {p[:120]}" for p in pts[1:4])
        out["exec_tldr"] = f"## TL;DR: {title}\n\n{lead}\n\n{rest}".strip()

    if "release_notes" in want:
        items = "\n".join(f"- {p[:140]}" for p in pts[:8])
        out["release_notes"] = f"## {title}\n\n### Highlights\n{items}"

    return {"ok": True, "title": title, "points_used": len(pts), "views": out}


def render_svg_card(
    title: str,
    body: str,
    *,
    footer: str = "WriteHub v7.0",
    ratio: str = "3:4",
    accent: str = "#B85A3A",
    out_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Render a crisp, zero-dependency editorial SVG card (3:4 portrait or 16:9 landscape, zero external fonts)."""
    w, h = (900, 1200) if ratio == "3:4" else (1280, 720)
    max_chars = 24 if ratio == "3:4" else 38
    wrapped: List[str] = []
    for para in (body or "").splitlines():
        st = para.strip()
        while len(st) > max_chars:
            wrapped.append(st[:max_chars])
            st = st[max_chars:]
        if st:
            wrapped.append(st)
    wrapped = wrapped[: (14 if ratio == "3:4" else 8)]

    y0 = 260 if ratio == "3:4" else 220
    line_h = 52 if ratio == "3:4" else 48
    body_svg = "\n".join(
        f'  <text x="72" y="{y0 + i * line_h}" font-size="30" fill="#2B2824">{html.escape(ln)}</text>'
        for i, ln in enumerate(wrapped)
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">\n'
        f'  <rect width="{w}" height="{h}" fill="#FAF8F4"/>\n'
        f'  <rect x="44" y="44" width="{w - 88}" height="{h - 88}" rx="18" fill="#FFFFFF" stroke="#DFD9CD" stroke-width="2"/>\n'
        f'  <rect x="72" y="88" width="64" height="6" rx="3" fill="{html.escape(accent, quote=True)}"/>\n'
        f'  <text x="72" y="168" font-size="44" font-weight="700" fill="#1C1A17">{html.escape((title or "")[:36])}</text>\n'
        f'{body_svg}\n'
        f'  <line x1="72" y1="{h - 118}" x2="{w - 72}" y2="{h - 118}" stroke="#E6E0D4" stroke-width="1"/>\n'
        f'  <text x="72" y="{h - 78}" font-size="22" fill="#6B655C">{html.escape(footer[:48])}</text>\n'
        f'</svg>\n'
    )
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(svg, encoding="utf-8", newline="\n")
    return {"ok": True, "ratio": ratio, "width": w, "height": h, "byte_length": len(svg.encode("utf-8")), "out_path": str(out_path) if out_path else "", "svg": svg}


__all__ = ["derive_markdown_views", "render_svg_card"]
