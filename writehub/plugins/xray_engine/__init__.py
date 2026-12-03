"""Detachable X-Ray readability, academic, patent, GB/T 9704, clinical & L10n subpackage."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional

from ...kernel.contracts import SCHEMA_VERSION
from ...kernel.fast_core import DocumentIR, get_clean_sentence_lengths, get_ir
from ...kernel.registry import get_domain
from ._academic import audit_academic_and_rebuttal
from ._patent_gov import audit_gov_gbt9704, audit_patent_claims, audit_vertical_safety

MODULE_MANIFEST = {
    "id": "xray_engine",
    "slot": "plugin",
    "version": "4.0.0",
    "capabilities": ["xray_engine:analyze", "xray_engine:suggest_rewrites", "xray_engine:audit"],
    "uses_slots": ["citation_index"],
    "fallback": "detach_and_return_receipt",
}

_RW_RULES = (
    ("xray-zh-nominal-pad", re.compile(r"进行了?深入(?:的)?探讨"), "深入探讨", "Replace light-verb nominalization"),
    ("xray-zh-signpost-cut", re.compile(r"(?:总而言之|综上所述|不可否认的是)[，,]?\s*"), "", "Remove signpost opener"),
    ("xray-en-wordy-inorder", re.compile(r"\bin order to\b", re.I), "to", "Tighten infinitive"),
    ("xray-en-utilize", re.compile(r"\butilize\b", re.I), "use", "Prefer plain verb"),
    ("xray-en-l10n-calque", re.compile(r"\bat the end of the day\b", re.I), "ultimately", "Replace calque"),
    ("xray-middle-dot-fix", re.compile(r"[\u00b7\u30fb]"), " - ", "Replace forbidden middle dot"),
)


def suggest_span_rewrites(
    text: str, domain_id: str = "general_prose_biz", *, max_suggestions: int = 8, doc_ir: Optional[DocumentIR] = None,
) -> List[Dict[str, Any]]:
    _ = domain_id
    ir, out = doc_ir if doc_ir is not None else get_ir(text), []
    msk = ir.masked
    low = ir.masked_low or msk.lower()
    if not ("深入" in msk or "总而言之" in msk or "综上所述" in msk or "不可否认" in msk or "\u00b7" in msk or "\u30fb" in msk or "in order to" in low or "utilize" in low or "at the end of the day" in low):
        return out
    for rid, pat, repl, rsn in _RW_RULES:
        for m in pat.finditer(msk):
            raw_span = ir.raw[m.start():m.end()]
            out.append({"rule_id": rid, "line": ir.line_at(m.start(), "raw"), "start": m.start(), "end": m.end(), "before": raw_span, "expected_old": raw_span, "after": repl, "reason": rsn})
            if len(out) >= max_suggestions:
                return out
    return out


def analyze_readability_xray(
    text: str, domain_id: str = "general_prose_biz", context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    prof, ctx = get_domain(domain_id), context or {}
    ir = get_ir(text, ctx)
    fnds: List[Dict[str, Any]] = []
    fa = bool(ctx.get("_fast_audit"))
    is_en = prof.language == "en" or (len(ir.hanzi) < 20 and len(ir.latin_words) > len(ir.hanzi) * 2)
    if fa:
        spark, r_idx, loads = "", 0.0, []
    else:
        sl = get_clean_sentence_lengths(ir, is_en=is_en)
        hi = max(1, max(sl)) if sl else 1
        spark = "".join("▁▂▃▄▅▆▇█"[min(7, int((v / hi) * 7))] for v in sl[:32])
        r_idx = round(min(20.0, (sum(sl) / len(sl)) * (0.42 if is_en else 0.28)), 2) if sl else 0.0
        loads = [
            {"paragraph": i, "chars": (pc := len(p) - p.count(" ") - p.count("\t")), "cognitive_load": min(100, int(pc / 2.6 + (20 if p.count("的") >= 6 else 0)))}
            for i, p in enumerate(ir.paragraphs[:20], start=1)
        ]
    acad: Dict[str, Any] = {}
    if prof.family == "academic_ip" or any(t in ir.raw for t in ("\\cite{", "\\bibitem", "\\label{", "参考文献", "## References", "Reviewer #")):
        af, acad = audit_academic_and_rebuttal(ir, prof.domain_id)
        fnds.extend(af)
    if prof.domain_id == "patent_ip_spec":
        fnds.extend(audit_patent_claims(ir))
    if prof.domain_id == "gov_official":
        fnds.extend(audit_gov_gbt9704(ir))
    fnds.extend(audit_vertical_safety(text, ir, prof.domain_id, str(ctx.get("source_text", "") or "")))
    rws = [] if fa else suggest_span_rewrites(text, prof.domain_id, max_suggestions=8, doc_ir=ir)
    return {
        "schema_version": SCHEMA_VERSION, "plugin": "xray_engine",
        "passed": not any(x["severity"] == "blocking" for x in fnds),
        "domain_id": prof.domain_id, "readability_index": r_idx, "rhythm_sparkline": spark,
        "paragraph_loads": loads, "academic_check": acad, "rewrite_suggestions": rws,
        "findings": fnds, "metrics": {"readability_index": r_idx, "xray_findings": len(fnds), "rewrite_hints": len(rws)},
    }


def run_plugin_audit(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    return analyze_readability_xray(text, domain_id=domain_id, context=context)


__all__ = ["MODULE_MANIFEST", "analyze_readability_xray", "run_plugin_audit", "suggest_span_rewrites"]
