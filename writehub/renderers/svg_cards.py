"""Detachable 1080x1440 (3:4) multi-card SVG visual deck renderer."""

from __future__ import annotations

import re
from xml.sax.saxutils import escape as xml_escape
from typing import Any, Dict, List, Sequence

from ..kernel._cap_handlers import module_manifest
from ..kernel.contracts import DerivedArtifact
from ..kernel.transcreate_ir import clean_xml_text

MODULE_MANIFEST = module_manifest(
    "svg_cards", "renderer", fallback="json_card_spec",
    uses_slots=["visual_card_renderer"],
)


def _esc(raw: str) -> str:
    return xml_escape(clean_xml_text(raw), {'"': "&quot;", "'": "&apos;"})


_SVG_TOK_RE = re.compile(r"\$[^$\n]+\$|https?://[^\s\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]+|[A-Za-z0-9_./:'-]+|\s+|.")


def _tok_weight(tok: str) -> float:
    return sum(0.56 if ord(c) < 128 else 1.0 for c in tok)


def _split_overlong_tok(tok: str, width: float) -> List[str]:
    chunks, buf, bw = [], "", 0.0
    for ch in tok:
        cw = 0.56 if ord(ch) < 128 else 1.0
        if buf and (bw + cw) > width:
            chunks.append(buf)
            buf, bw = ch, cw
        else:
            buf += ch
            bw += cw
    if buf:
        chunks.append(buf)
    return chunks


def _wrap_lines(text: str, width: int = 20, max_lines: int = 4) -> List[str]:
    s = re.sub(r"\s+", " ", clean_xml_text(text)).strip()
    if not s:
        return []
    lines: List[str] = []
    cur, cur_w = "", 0.0
    for m in _SVG_TOK_RE.finditer(s):
        raw_tok = m.group(0)
        pieces = _split_overlong_tok(raw_tok, float(width)) if _tok_weight(raw_tok) > float(width) else [raw_tok]
        for tok in pieces:
            if tok.isspace() and not cur:
                continue
            tw = _tok_weight(tok)
            if cur and (cur_w + tw) > float(width):
                lines.append(cur.rstrip())
                if len(lines) >= max_lines:
                    return lines
                cur = "" if tok.isspace() else tok
                cur_w = 0.0 if tok.isspace() else tw
            else:
                cur += tok
                cur_w += tw
    if cur.strip() and len(lines) < max_lines:
        lines.append(cur.rstrip())
    return lines[:max_lines]


def render_xhs_svg_deck(
    title: str,
    sections: Sequence[Dict[str, Any]],
    paragraphs: Sequence[str],
) -> DerivedArtifact:
    clean_title = clean_xml_text(title).strip() or "WriteHub Card"
    title_lines = _wrap_lines(clean_title, width=14, max_lines=2)
    bullets: List[str] = []
    code_bullets: List[str] = []
    for sec in sections:
        for p in sec.get("paragraphs", ()):
            raw_p = str(p).strip()
            if raw_p.startswith(("```", "~~~")):
                code_bullets.append(raw_p.splitlines()[0])
                continue
            cp = re.sub(r"\*\*([^*]+)\*\*", r"\1", re.sub(r"^[-*>\s]+", "", raw_p)).strip()
            if cp:
                bullets.append(cp)
    if not bullets:
        bullets = [clean_xml_text(p) for p in paragraphs[:4] if str(p).strip() and not str(p).strip().startswith(("```", "~~~"))] or code_bullets[:4]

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
        ly = card_y + 92
        for bl in _wrap_lines(btxt, width=26, max_lines=3):
            svg_parts.append(
                f'  <text x="132" y="{ly}" font-family="sans-serif" font-size="30" fill="#262421">{_esc(bl)}</text>'
            )
            ly += 38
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
