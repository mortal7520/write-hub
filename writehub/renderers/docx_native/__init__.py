"""Detachable zero-dependency OOXML (.docx) renderer slot."""

from __future__ import annotations

import base64
from typing import Any, Dict, Sequence

from ...kernel.contracts import DerivedArtifact
from ._ooxml import build_docx_bytes

MODULE_MANIFEST = {
    "id": "docx_native",
    "slot": "renderer",
    "version": "4.0.0",
    "capabilities": ["renderer:docx"],
    "uses_slots": ["docx_renderer"],
    "fallback": "skip_target",
}

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def render_docx_document(
    title: str,
    sections: Sequence[Dict[str, Any]],
    *,
    style: str = "gbt9704",
) -> DerivedArtifact:
    norm_style = style.strip().lower() if style else "gbt9704"
    if norm_style not in ("gbt9704", "academic", "memo"):
        norm_style = "gbt9704"
    raw = build_docx_bytes(title, sections, style=norm_style)
    b64 = base64.b64encode(raw).decode("ascii")
    return DerivedArtifact(
        target="docx",
        filename="document.docx",
        mime_type=DOCX_MIME,
        content=b64,
        metadata={
            "encoding": "base64",
            "docx_style": norm_style,
            "byte_length": len(raw),
            "sections_count": len(sections),
        },
    )


__all__ = ["DOCX_MIME", "MODULE_MANIFEST", "render_docx_document"]
