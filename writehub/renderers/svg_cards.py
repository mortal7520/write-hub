"""Detachable 1080x1440 (3:4) multi-card SVG visual deck renderer."""

from __future__ import annotations

import re
from xml.sax.saxutils import escape as xml_escape
from typing import Any, Dict, List, Sequence

from ..kernel.contracts import DerivedArtifact
from ..kernel.transcreate_ir import clean_xml_text

MODULE_MANIFEST = {
    "id": "svg_cards",
    "slot": "renderer",
    "version": "4.0.0",
    "capabilities": ["renderer:xhs_svg"],
    "uses_slots": ["visual_card_renderer"],
    "fallback": "json_card_spec",
}


def _esc(raw: str) -> str:
    return xml_escape(clean_xml_text(raw), {'"': "&quot;", "'": "&apos;"})


def _wrap_lines(text: str, width: int = 20, max_lines: int = 4) -> List[str]:
    s = re.sub(r"\s+", " ", clean_xml_text(text)).strip()
    if not s:
        return []
    chunks = [s[i : i + width] for i in range(0, len(s), width)]
    return chunks[:max_lines]


def render_xhs_svg_deck(
    title: str,
    sections: Sequence[Dict[str, Any]],
    paragraphs: Sequence[str],
) -> DerivedArtifact:
    clean_title = clean_xml_text(title).strip() or "WriteHub Card"
    title_lines = _wrap_lines(clean_title, width=14, max_lines=2)
    bullets: List[str] = []
    for sec in sections:
        for p in sec.get("paragraphs", ()):
            cp = re.sub(r"\*\*([^*]+)\*\*", r"\1", re.sub(r"^[-*>\s]+", "", str(p))).strip()
            if cp:
                bullets.append(cp)
    if not bullets:
        bullets = [clean_xml_text(p) for p in paragraphs[:4] if str(p).strip()]

    svg_parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1440" viewBox="0 0 1080 1440">',
        '  <rect width="1080" height="1440" fill="#FAF8F4"/>',
        '  <rect x="56" y="56" width="968" height="1328" rx="28" fill="#FFFFFF" stroke="#E4DEC9" stroke-width="3"/>',
        '  <rect x="96" y="108" width="180" height="44" rx="22" fill="#181715"/>',
        '  <text x="186" y="137" text-anchor="middle" font-family="sans-serif" font-size="22" font-weight="700" fill="#FAF8F4">WRITEHUB 4.0</text>',
    ]
    y_cursor = 248
    for tl in title_lines:
        svg_parts.append(
            f'  <text x="96" y="{y_cursor}" font-family="sans-serif" font-size="60" font-weight="800" fill="#181715">{_esc(tl)}</text>'
        )
        y_cursor += 78
    svg_parts.append(f'  <line x1="96" y1="{y_cursor + 12}" x2="984" y2="{y_cursor + 12}" stroke="#D8D0B8" stroke-width="2"/>')
    card_y = y_cursor + 72
    for idx, btxt in enumerate(bullets[:4], start=1):
        svg_parts.append(f'  <rect x="96" y="{card_y}" width="888" height="200" rx="18" fill="#F5F2EA"/>')
        svg_parts.append(
            f'  <text x="132" y="{card_y + 52}" font-family="sans-serif" font-size="28" font-weight="700" fill="#6E5A3A">0{idx}</text>'
        )
        ly = card_y + 96
        for bl in _wrap_lines(btxt, width=26, max_lines=2):
            svg_parts.append(
                f'  <text x="132" y="{ly}" font-family="sans-serif" font-size="32" fill="#262421">{_esc(bl)}</text>'
            )
            ly += 44
        card_y += 226
    svg_parts.append("</svg>\n")
    svg_str = "\n".join(svg_parts)
    return DerivedArtifact(
        target="xhs_svg",
        filename="xhs_cards.svg",
        mime_type="image/svg+xml",
        content=svg_str,
        metadata={"aspect_ratio": "3:4", "width": 1080, "height": 1440, "cards_rendered": min(4, len(bullets))},
    )


__all__ = ["MODULE_MANIFEST", "render_xhs_svg_deck"]
