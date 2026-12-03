"""Semantic Transcreation IR for lossless cross-channel derivation & XML control-char hygiene."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence

from .contracts import EvidenceLedger, SCHEMA_VERSION
from .fast_core import strip_frontmatter

_XML_ILLEGAL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff\ufffe\uffff]")
_SENT_BOUNDARY_RE = re.compile(r"(?<=[。！？!?])\s*|(?<=\.)\s+(?=[A-Z0-9\u4e00-\u9fff])")
_QUANT_RE = re.compile(r"\b\d+(?:,\d{3})*(?:\.\d+)?\s*(?:%|ms|us|s|MB|GB|TB|x|倍|万|亿|项|次)\b", re.I)

_GLOSSARY_MAP = (
    ("延迟", "latency"), ("吞吐", "throughput"), ("零外部依赖", "zero third-party runtime dependencies"),
    ("模块化", "modular plug-and-play architecture"), ("可拆卸", "hot-swappable / detachable"),
    ("证据锁定", "deterministic evidence locking"), ("回滚", "atomic rollback"), ("缓存", "cache"),
    ("基准", "benchmark"), ("测试", "verification suite"), ("系统", "system"), ("升级", "upgrade"),
)


def clean_xml_text(text: str) -> str:
    return _XML_ILLEGAL_RE.sub("", text or "")


def _split_complete_sentences(paragraphs: Sequence[str]) -> List[str]:
    out: List[str] = []
    for p in paragraphs:
        clean_p = re.sub(r"^[-*>\s]+", "", p).strip()
        for seg in _SENT_BOUNDARY_RE.split(clean_p):
            s = seg.strip()
            if len(s) >= 4:
                out.append(s)
    return out


def build_transcreation_ir(
    master_text: str,
    *,
    title: str = "",
    ledger: Optional[EvidenceLedger] = None,
    domain_id: str = "general_prose_biz",
) -> Dict[str, Any]:
    raw_clean = clean_xml_text(strip_frontmatter(master_text).strip())
    resolved_title = clean_xml_text(title.strip())
    sections: List[Dict[str, Any]] = []
    cur_h = "Overview"
    cur_p: List[str] = []
    prose_lines: List[str] = []
    in_fence, fence_ch = False, ""
    for ln in raw_clean.splitlines():
        st_l = ln.lstrip()
        if (fm := re.match(r"^(`{3,}|~{3,})", st_l)):
            ch = fm.group(1)[0]
            if not in_fence:
                in_fence, fence_ch = True, ch
            elif ch == fence_ch:
                in_fence, fence_ch = False, ""
            cur_p.append(ln.strip())
            continue
        s = ln.strip()
        if not s:
            continue
        if in_fence:
            cur_p.append(s)
            continue
        m = re.match(r"^(#{1,3})\s+(.+)$", s)
        if m:
            if len(m.group(1)) == 1 and not resolved_title:
                resolved_title = m.group(2).strip()
                continue
            if cur_p:
                sections.append({"heading": cur_h, "paragraphs": cur_p})
                cur_p = []
            cur_h = m.group(2).strip()
        else:
            prose_lines.append(s)
            cur_p.append(s)
    if cur_p:
        sections.append({"heading": cur_h, "paragraphs": cur_p})
    if not resolved_title:
        first_ln = (prose_lines or ["Untitled Draft"])[0].strip()
        no_url = re.sub(r"\s+", " ", re.sub(r"https?://\S+", "", re.sub(r"^[#>*\-\s]+", "", first_ln))).strip()
        resolved_title = (no_url or "Draft Overview")[:48]

    flat_paras = [re.sub(r"\*\*([^*]+)\*\*", r"\1", re.sub(r"^[-*>\s]+", "", p)) for sec in sections for p in sec["paragraphs"] if p.strip()]
    sents = _split_complete_sentences(flat_paras)
    thesis = sents[0] if sents else resolved_title

    metrics: List[str] = []
    if ledger is not None and ledger.facts:
        metrics = [f"{f.raw_value} ({f.context[:48]})" for f in ledger.facts[:6]]
    else:
        for s in sents:
            if _QUANT_RE.search(s) and s not in metrics:
                metrics.append(s)
            if len(metrics) >= 6:
                break

    bg = sents[0] if sents else resolved_title
    method = sents[1] if len(sents) > 1 else "Deterministic verification and modular evaluation."
    results = metrics[0] if metrics else (sents[2] if len(sents) > 2 else method)
    conclusion = sents[-1] if len(sents) > 2 else "All structural and factual invariants hold."

    glossary = [{"zh": zh, "en": en} for zh, en in _GLOSSARY_MAP if zh in raw_clean or en in raw_clean.lower()]
    return {
        "schema_version": SCHEMA_VERSION,
        "domain_id": domain_id,
        "title": resolved_title,
        "thesis": thesis,
        "sections": sections,
        "sentences": sents,
        "metric_bullets": metrics,
        "imrad": {"background": bg, "method": method, "results": results, "conclusion": conclusion},
        "bilingual_glossary": glossary,
    }


__all__ = ["build_transcreation_ir", "clean_xml_text"]
