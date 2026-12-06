"""Multi-channel view deriver dispatching across detachable renderers via module_bus."""

from __future__ import annotations

import base64
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..kernel._cap_handlers import module_manifest
from ..kernel.contracts import DerivedArtifact, EvidenceLedger
from ..kernel.fast_core import strip_frontmatter
from ..kernel.module_bus import get_slot_provider, invoke_capability, load_optional_module

MODULE_MANIFEST = module_manifest(
    "deriver", "surface", fallback="partial_views",
    uses_slots=["docx_renderer", "visual_card_renderer", "pdf_typesetter"],
)

_TARGETS = (
    "wechat", "xhs", "short_video", "srt", "slides", "academic_abstract",
    "rebuttal_matrix", "ecommerce", "overseas_en", "tech_security", "general_prose",
    "docx", "xhs_svg", "typst_pdf", "epub3", "feishu_tsv", "cf_html", "llms_bundle", "segment_manifest",
)


_URL_STRIP_RE = re.compile(r"https?://\S+")


def _fallback_title(lines: Sequence[str]) -> str:
    for raw in lines:
        s = re.sub(r"^[#>*\-\s]+", "", raw.strip())
        if not s:
            continue
        no_url = re.sub(r"\s+", " ", _URL_STRIP_RE.sub("", s)).strip(" ：:;；，,。.")
        cand = no_url or "Draft Overview"
        if len(cand) <= 36:
            return cand
        cut = cand[:36]
        m = re.search(r"[，。！？.!?;:\s][^\s，。！？.!?;:]*$", cut)
        return (cut[: m.start()].strip() if m and m.start() >= 10 else cut.strip()) or "Draft Overview"
    return "Untitled Draft"


def _sections(txt: str, exp: str = "") -> Tuple[str, List[Dict[str, Any]]]:
    cl, title, secs, cur_h, cur_p = strip_frontmatter(txt).strip(), exp.strip(), [], "Overview", []
    prose_lines: List[str] = []
    in_fence, fence_ch, fence_buf = False, "", []
    for raw in cl.splitlines():
        st_l = raw.lstrip()
        if (fm := re.match(r"^(`{3,}|~{3,})", st_l)):
            ch = fm.group(1)[0]
            if not in_fence:
                in_fence, fence_ch, fence_buf = True, ch, [raw.rstrip()]
            elif ch == fence_ch:
                fence_buf.append(raw.rstrip())
                cur_p.append("\n".join(fence_buf))
                in_fence, fence_ch, fence_buf = False, "", []
            else:
                fence_buf.append(raw.rstrip())
            continue
        if in_fence:
            fence_buf.append(raw.rstrip())
            continue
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
            prose_lines.append(s)
            cur_p.append(s)
    if in_fence and fence_buf:
        cur_p.append("\n".join(fence_buf))
    if cur_p:
        secs.append({"heading": cur_h, "paragraphs": cur_p})
    return title or _fallback_title(prose_lines), secs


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
            if vprov == "markdown_views":
                rmod = load_optional_module("markdown_views")
                if rmod is None:
                    receipts.append({"target": t, "module_id": "markdown_views", "status": "DETACHED"})
                    continue
                receipts.append({"target": t, "module_id": "markdown_views", "status": "READY"})
                art = rmod.render_markdown_view("xhs", rt, secs, ps, ledger=ledger)
            else:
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
        elif t == "epub3":
            rmod = load_optional_module("epub_native")
            if rmod is None:
                receipts.append({"target": t, "module_id": "epub_native", "status": "DETACHED"})
                continue
            receipts.append({"target": t, "module_id": "epub_native", "status": "READY"})
            art = rmod.render_epub3_artifact(rt, master_text)
        elif t in ("feishu_tsv", "cf_html", "llms_bundle", "segment_manifest"):
            rmod = load_optional_module("pro_exports")
            if rmod is None:
                receipts.append({"target": t, "module_id": "pro_exports", "status": "DETACHED"})
                continue
            receipts.append({"target": t, "module_id": "pro_exports", "status": "READY"})
            if t == "feishu_tsv":
                ex = rmod.export_feishu_tsv(master_text)
                art = DerivedArtifact("feishu_tsv", "export.tsv", "text/tab-separated-values", ex["tsv"], {"row_count": ex["row_count"], "mode": ex["mode"]})
            elif t == "cf_html":
                wmod = load_optional_module("wechat_html")
                html_src = wmod.render_wechat_html(rt, secs, wechat_theme).content if wmod is not None else master_text
                raw_cf = rmod.build_cf_html_payload(html_src).decode("utf-8")
                art = DerivedArtifact("cf_html", "wechat_cf_html.txt", "text/plain", raw_cf, {"byte_length": len(raw_cf.encode("utf-8"))})
            elif t == "llms_bundle":
                lb = rmod.compile_llms_bundle(master_text, project_name=rt)
                art = DerivedArtifact("llms_bundle", "llms.txt", "text/markdown", lb["llms_txt"], {"pages_count": lb["pages_count"], "skill_md": lb["skill_md"]})
            else:
                import json as _json
                sm = rmod.build_unified_segment_manifest(master_text)
                art = DerivedArtifact("segment_manifest", "segments.json", "application/json", _json.dumps(sm, ensure_ascii=False, indent=2), {"segments_count": sm["segments_count"], "total_duration_sec": sm["total_duration_sec"]})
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
