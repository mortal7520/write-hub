"""Multi-channel view deriver dispatching across detachable renderers via module_bus."""

from __future__ import annotations

import base64
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..kernel.contracts import DerivedArtifact, EvidenceLedger
from ..kernel.fast_core import strip_frontmatter
from ..kernel.module_bus import get_slot_provider, invoke_capability, load_optional_module

MODULE_MANIFEST = {
    "id": "deriver",
    "slot": "surface",
    "version": "4.0.0",
    "capabilities": ["surface:derive_multi_views"],
    "uses_slots": ["docx_renderer", "visual_card_renderer", "pdf_typesetter"],
    "fallback": "partial_views",
}

_TARGETS = (
    "wechat", "xhs", "short_video", "srt", "slides", "academic_abstract",
    "rebuttal_matrix", "ecommerce", "overseas_en", "tech_security", "general_prose",
    "docx", "xhs_svg", "typst_pdf",
)


def _sections(txt: str, exp: str = "") -> Tuple[str, List[Dict[str, Any]]]:
    cl, title, secs, cur_h, cur_p = strip_frontmatter(txt).strip(), exp.strip(), [], "Overview", []
    for raw in cl.splitlines():
        if not (s := raw.strip()):
            continue
        if (m := re.match(r"^(#{1,3})\s+(.+)$", s)):
            if len(m.group(1)) == 1 and not title:
                title = m.group(2).strip()
                continue
            if cur_p:
                secs.append({"heading": cur_h, "paragraphs": cur_p})
                cur_p = []
            cur_h = m.group(2).strip()
        else:
            cur_p.append(s)
    if cur_p:
        secs.append({"heading": cur_h, "paragraphs": cur_p})
    fallback_t = re.sub(r"^[#>*\-\s]+", "", (cl.splitlines() or ["Untitled Draft"])[0].strip())[:36] or "Untitled Draft"
    return title or fallback_t, secs


def _paras(secs: Sequence[Dict[str, Any]]) -> List[str]:
    return [re.sub(r"\*\*([^*]+)\*\*", r"\1", re.sub(r"^[-*>\s]+", "", p)) for s in secs for p in s["paragraphs"] if p.strip()]


def audit_wechat_html_compat(html_text: str) -> Dict[str, Any]:
    def _fb() -> Dict[str, Any]:
        iss = [
            m for cond, m in (
                (re.search(r"<\s*(?:script|iframe|link|object)\b", html_text, re.I), "Forbidden script/iframe/link tag."),
                (re.search(r"position\s*:\s*fixed", html_text, re.I), "position:fixed stripped by WeChat."),
                ("<ul" in html_text.lower() or "<ol" in html_text.lower(), "Nested <ul>/<ol> risks bullet collapse."),
            )
            if cond
        ]
        return {"passed": not iss, "issues": iss}

    return invoke_capability("wechat_html:compat_audit", {"html_text": html_text}, fallback_fn=_fb)["result"]


def derive_multi_views(
    master_text: str,
    targets: Sequence[str],
    *,
    title: str = "",
    ledger: Optional[EvidenceLedger] = None,
    out_dir: Optional[Path] = None,
    wechat_theme: str = "classic",
    docx_style: str = "gbt9704",
    module_receipts: Optional[List[Dict[str, Any]]] = None,
) -> List[DerivedArtifact]:
    rt, secs = _sections(master_text, title)
    ps = _paras(secs)
    res: List[DerivedArtifact] = []
    receipts = module_receipts if module_receipts is not None else []
    for raw_t in targets:
        if (t := raw_t.strip().lower()) not in _TARGETS:
            raise KeyError(f"Unsupported derive target '{t}'. Valid: {', '.join(_TARGETS)}")
        if t == "wechat":
            rmod = load_optional_module("wechat_html")
            if rmod is None:
                receipts.append({"target": t, "module_id": "wechat_html", "status": "DETACHED"})
                continue
            receipts.append({"target": t, "module_id": "wechat_html", "status": "READY"})
            art = rmod.render_wechat_html(rt, secs, wechat_theme)
        elif t == "srt":
            rmod = load_optional_module("srt_captions")
            if rmod is None:
                receipts.append({"target": t, "module_id": "srt_captions", "status": "DETACHED"})
                continue
            receipts.append({"target": t, "module_id": "srt_captions", "status": "READY"})
            art = rmod.render_srt_captions(rt, ps)
        elif t == "docx":
            dprov = get_slot_provider("docx_renderer")
            if dprov == "noop":
                receipts.append({"target": t, "module_id": "docx_native", "status": "DETACHED"})
                continue
            if dprov == "markdown_views":
                rmod = load_optional_module("markdown_views")
                if rmod is None:
                    receipts.append({"target": t, "module_id": "markdown_views", "status": "DETACHED"})
                    continue
                receipts.append({"target": t, "module_id": "markdown_views", "status": "READY"})
                art = rmod.render_markdown_view("general_prose", rt, secs, ps, ledger=ledger)
            else:
                rmod = load_optional_module("docx_native")
                if rmod is None:
                    receipts.append({"target": t, "module_id": "docx_native", "status": "DETACHED"})
                    continue
                receipts.append({"target": t, "module_id": "docx_native", "status": "READY"})
                art = rmod.render_docx_document(rt, secs, style=docx_style)
        elif t == "xhs_svg":
            vprov = get_slot_provider("visual_card_renderer")
            if vprov == "noop":
                receipts.append({"target": t, "module_id": "svg_cards", "status": "DETACHED"})
                continue
            rmod = load_optional_module("svg_cards")
            if rmod is None:
                receipts.append({"target": t, "module_id": "svg_cards", "status": "DETACHED"})
                continue
            receipts.append({"target": t, "module_id": "svg_cards", "status": "READY"})
            art = rmod.render_xhs_svg_deck(rt, secs, ps)
        elif t == "typst_pdf":
            pprov = get_slot_provider("pdf_typesetter")
            if pprov == "noop":
                receipts.append({"target": t, "module_id": "typst_compiler", "status": "DETACHED"})
                continue
            rmod = load_optional_module("typst_compiler")
            if rmod is None:
                receipts.append({"target": t, "module_id": "typst_compiler", "status": "DETACHED"})
                continue
            receipts.append({"target": t, "module_id": "typst_compiler", "status": "READY"})
            art = rmod.render_typst_artifact(rt, secs, ps, compile_pdf=(pprov != "source-only"))
        else:
            rmod = load_optional_module("markdown_views")
            if rmod is None:
                receipts.append({"target": t, "module_id": "markdown_views", "status": "DETACHED"})
                continue
            receipts.append({"target": t, "module_id": "markdown_views", "status": "READY"})
            art = rmod.render_markdown_view(t, rt, secs, ps, ledger=ledger)
        res.append(art)
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        for art in res:
            out_fp = out_dir / art.filename
            if art.metadata.get("encoding") == "base64":
                out_fp.write_bytes(base64.b64decode(art.content))
            else:
                out_fp.write_text(art.content, encoding="utf-8")
    return res


__all__ = ["MODULE_MANIFEST", "audit_wechat_html_compat", "derive_multi_views"]
