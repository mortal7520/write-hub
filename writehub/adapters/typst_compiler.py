"""Optional Typst PDF typesetter adapter with graceful .typ source fallback."""

from __future__ import annotations

import base64
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Any, Dict, Sequence

from ..kernel.contracts import DerivedArtifact
from ..kernel.module_bus import get_slot_provider
from ..kernel.transcreate_ir import clean_xml_text

MODULE_MANIFEST = {
    "id": "typst_compiler",
    "slot": "adapter",
    "version": "4.0.0",
    "capabilities": ["renderer:typst_pdf"],
    "uses_slots": ["pdf_typesetter"],
    "fallback": "emit_typ_source",
}

_TYP_ESC_RE = re.compile(r"([#$*_`<>@\\])")
_INLINE_MATH_RE = re.compile(
    r"\$(?!\s)(?:[^$\n]*[\\^_{}=<>+\-*/][^$\n]*|[A-Za-z][^$\n]{0,40}?|\d+(?:\.\d+)?)(?<!\s)\$(?!\d)"
)


def _esc_typst(raw: str) -> str:
    cleaned = clean_xml_text(raw)
    out: list[str] = []
    pos = 0
    for m in _INLINE_MATH_RE.finditer(cleaned):
        out.append(_TYP_ESC_RE.sub(r"\\\1", cleaned[pos : m.start()]))
        out.append(m.group(0))
        pos = m.end()
    out.append(_TYP_ESC_RE.sub(r"\\\1", cleaned[pos:]))
    return "".join(out)


def build_typst_source(title: str, sections: Sequence[Dict[str, Any]], paragraphs: Sequence[str]) -> str:
    lines = [
        '#set page(paper: "a4", margin: (top: 2.5cm, bottom: 2.5cm, x: 2.2cm))',
        '#set par(justify: true, leading: 0.78em)',
        f"= {_esc_typst(title)}",
        "",
    ]
    if sections:
        for sec in sections:
            hd = str(sec.get("heading") or "").strip()
            if hd and hd != "Overview":
                lines.append(f"== {_esc_typst(hd)}")
                lines.append("")
            for p in sec.get("paragraphs", ()):
                cp = re.sub(r"\*\*([^*]+)\*\*", r"\1", str(p)).strip()
                if cp:
                    lines.append(_esc_typst(cp))
                    lines.append("")
    else:
        for p in paragraphs:
            lines.append(_esc_typst(str(p)))
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_typst_artifact(
    title: str,
    sections: Sequence[Dict[str, Any]],
    paragraphs: Sequence[str],
    *,
    compile_pdf: bool = True,
) -> DerivedArtifact:
    typ_src = build_typst_source(title, sections, paragraphs)
    eff_compile = compile_pdf and get_slot_provider("pdf_typesetter") != "source-only"
    typst_bin = shutil.which("typst") if eff_compile else None
    if typst_bin:
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tp = Path(tmp) / "document.typ"
                pp = Path(tmp) / "document.pdf"
                tp.write_text(typ_src, encoding="utf-8")
                proc = subprocess.run([typst_bin, "compile", str(tp), str(pp)], capture_output=True, timeout=12.0, check=False)
                if proc.returncode == 0 and pp.is_file():
                    raw_pdf = pp.read_bytes()
                    return DerivedArtifact(
                        target="typst_pdf",
                        filename="document.pdf",
                        mime_type="application/pdf",
                        content=base64.b64encode(raw_pdf).decode("ascii"),
                        metadata={"encoding": "base64", "compiled_pdf": True, "byte_length": len(raw_pdf)},
                    )
        except Exception as exc:
            _ = exc
    return DerivedArtifact(
        target="typst_pdf",
        filename="document.typ",
        mime_type="text/vnd.typst",
        content=typ_src,
        metadata={"compiled_pdf": False, "degraded_reason": "typst_binary_not_installed"},
        warnings=["Typst CLI not found on PATH; emitted ready-to-compile .typ source."],
    )


__all__ = ["MODULE_MANIFEST", "build_typst_source", "render_typst_artifact"]
