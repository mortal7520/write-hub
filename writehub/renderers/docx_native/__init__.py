"""Detachable zero-dependency OOXML (.docx) renderer slot."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Sequence

from ...kernel._cap_handlers import module_manifest
from ...kernel.contracts import DerivedArtifact
from ._ooxml import build_docx_bytes
from ._redline import apply_structured_edits, build_redline_docx_bytes

MODULE_MANIFEST = module_manifest(
    "docx_native", "renderer", fallback="skip_target",
    uses_slots=["docx_renderer"],
)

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


def render_redline_docx(
    original_text: str,
    revised_text: Optional[str] = None,
    *,
    edits: Sequence[Mapping[str, Any]] = (),
    comments: Sequence[Mapping[str, Any]] = (),
    author: str = "WriteHub Editor",
    out_path: Optional[Path] = None,
) -> Dict[str, Any]:
    raw, meta = build_redline_docx_bytes(
        original_text, revised_text, edits=edits, comments=comments, author=author,
    )
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(raw)
    return {
        "ok": True,
        "mime_type": DOCX_MIME,
        "out_path": str(out_path) if out_path else "",
        "docx_base64": base64.b64encode(raw).decode("ascii"),
        **meta,
    }


__all__ = ["DOCX_MIME", "MODULE_MANIFEST", "apply_structured_edits", "render_docx_document", "render_redline_docx"]
