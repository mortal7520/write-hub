"""Exemplar-calibrated dynamic standard & rubric engine."""

from __future__ import annotations
import hashlib, math, re
from collections import Counter
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.fast_core import get_clean_sentence_lengths, mk_fnd, parse_doc
from ..kernel.registry import get_domain

MODULE_MANIFEST = {
    "id": "dynamic_rubric",
    "slot": "plugin",
    "version": "4.0.0",
    "capabilities": ['dynamic_rubric:induce_standard', 'dynamic_rubric:evaluate', 'dynamic_rubric:audit'],
    "uses_slots": [],
    "fallback": "skip_in_audit",
}

_HEAD_RE = re.compile(r"(?m)^(?:#{1,6}\s+\S|\\(?:sub)*section\*?\{|[一二三四五六七八九十]+[、.]|\d+(?:\.\d+)*\s+\S)")
_CITE_RE = re.compile(r"(?:\\cite[a-zA-Z*]*\{[^}]+\}|\[(?:\d+|S\d+|E\d+|REF\d+)(?:[,;\-]\s*(?:\d+|S\d+|E\d+|REF\d+))*\]|https?://[^\s)>]+)")
_NUM_RE = re.compile(r"(?<![A-Za-z0-9_])[-+]?\d+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:%|ms|s|MB|GB|TB|倍|元|万|亿))?")
_HEDGE_RE = re.compile(r"(?:\b(?:may|might|could|suggests?|appears?|likely|generally|often|approximately)\b|可能|或许|大致|通常|往往|在一定程度上|似乎)")
_STOP = frozenset("the and for that with this from are was were have has not but into using via can will more than also been being their they which when where what how all our out use used".split())
def _profile_sample(text: str, domain_id: str) -> Dict[str, Any]:
    ir, prof = parse_doc(text), get_domain(domain_id)
    is_en = prof.language == "en" or (len(ir.hanzi) < 20 and len(ir.latin_words) > len(ir.hanzi) * 2)
    m, sl = ir.metrics, get_clean_sentence_lengths(ir, is_en=is_en)
    cc, sc = max(1, int(m.get("char_count", 0) or len(ir.clean_body) or 1)), len(sl)
    mean_s = round(sum(sl) / sc, 2) if sc else float(m.get("sentence_mean", 0.0) or 0.0)
    stdev_s = round(math.sqrt(sum((x - mean_s) ** 2 for x in sl) / sc), 2) if sc > 1 else 0.0
    para_s = sorted(max(1, len(p.strip())) for p in ir.paragraphs) or [len(ir.clean_body.strip())]
    heads, cites, nums, hedges = _HEAD_RE.findall(ir.raw), _CITE_RE.findall(ir.raw), _NUM_RE.findall(ir.masked), _HEDGE_RE.findall(ir.masked)
    fp = ir.paragraphs[0].strip() if ir.paragraphs else ir.clean_body[:240].strip()
    om = "question_hook" if ("?" in fp or "？" in fp) else ("evidence_lead" if (_NUM_RE.search(fp) or _CITE_RE.search(fp)) else ("thesis_punch" if len(fp) <= 90 and any(c in fp for c in "!！:：") else "declarative_lead"))
    toks = [w.lower() for w in ir.latin_words if len(w) >= 4 and w.lower() not in _STOP] + re.findall(r"[\u4e00-\u9fff]{2,4}", ir.clean_body)
    k = 1000.0 / float(cc)
    return {"char_count": cc, "word_count": int(m.get("word_count", 0) or 0), "sentence_count": sc or int(m.get("sentence_count", 0) or 0), "paragraph_count": len(ir.paragraphs), "sentence_mean": mean_s, "sentence_cv": round(stdev_s / max(mean_s, 1.0), 3) if sc else 0.0, "paragraph_median_chars": int(para_s[len(para_s) // 2]), "dialogue_ratio": round(float(m.get("dialogue_ratio", 0.0) or 0.0), 3), "lexical_density": round(float(ir.lexical_density), 3), "char_entropy": round(float(ir.char_entropy), 3), "heading_count": len(heads), "citation_count": len(cites), "numeric_count": len(nums), "heading_per_1k": round(len(heads) * k, 2), "citation_per_1k": round(len(cites) * k, 2), "numeric_per_1k": round(len(nums) * k, 2), "hedge_per_1k": round(len(hedges) * k, 2), "opening_mode": om, "top_terms": [t for t, _ in Counter(toks).most_common(12)]}
def _band(vals: Sequence[float], floor: float, pad: float, mpad: float) -> Dict[str, float]:
    s = sorted(float(v) for v in vals)
    n, mean = len(s), sum(s) / len(s)
    med = s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0
    sp = max(math.sqrt(sum((x - mean) ** 2 for x in s) / max(1, n)) * 1.35, abs(med) * pad, mpad)
    return {"median": round(med, 3), "min": max(floor, round(min(s[0], med - sp), 3)), "max": round(max(s[-1], med + sp), 3)}
def _anti_pats(anti: Sequence[str], pos: set[str]) -> List[str]:
    hits: Counter[str] = Counter()
    for ax in anti:
        for ph in re.findall(r"[\u4e00-\u9fff]{3,8}|[A-Za-z][A-Za-z0-9_-]{3,20}(?:\s+[A-Za-z0-9_-]{3,20}){0,2}", str(ax or "").strip()):
            if (low := ph.lower().strip()) and low not in _STOP and low not in pos:
                hits[ph.strip()] += 1
    if not hits:
        return []
    out = [p for p, c in hits.most_common(12) if c >= (2 if len(anti) > 1 else 1)][:8]
    return out or [p for p, _ in hits.most_common(4)]
_CRIT_SPECS = (
    ("dyn-sentence-rhythm", "prosodic_cadence_variance", "sentence_cv", 18.0, 1, "Vary short punch & analytical clauses near CV {med}.", "Monotonous uniform sentence lengths."),
    ("dyn-sentence-scale", "cognitive_chunk_size", "sentence_mean", 16.0, 0, "Keep mean sentence length within {min}-{max}.", "Wall-of-text or choppy fragments."),
    ("dyn-paragraph-scannability", "visual_breathing_room", "paragraph_median_chars", 15.0, 1, "Target median paragraph ~{med} chars.", "Dense multi-screen paragraphs."),
    ("dyn-quantitative-grounding", "empirical_specificity_floor", "numeric_per_1k", 20.0, 2, "Match concrete measurement rate (~{med}/1k).", "Vague prose lacking exemplar numbers."),
    ("dyn-citation-anchor-floor", "attribution_verifiability", "citation_per_1k", 18.0, 2, "Include \\cite/[S#]/URL anchors (~{med}/1k).", "Unsourced claims."),
    ("dyn-structural-signposting", "hierarchical_navigation", "heading_per_1k", 13.0, 0, "Use headers/milestones consistent with exemplars ({med}/1k).", "Flat un-navigable layout."),
)
_FLOOR_METRICS = frozenset(("citation_per_1k", "numeric_per_1k", "heading_per_1k"))
def induce_dynamic_standard(
    exemplars: Sequence[str], *, domain_id: str = "general_prose_biz", goal: str = "", audience: str = "",
    anti_exemplars: Sequence[str] = (), task_context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    prof = get_domain(domain_id)
    exs, aex = [str(x).strip() for x in exemplars if str(x or "").strip()], [str(x).strip() for x in anti_exemplars if str(x or "").strip()]
    gl = f"{goal} {audience}".lower()
    if not exs:
        dmin, dmax = max(40, int(prof.recommended_length_min)), max(140, int(prof.recommended_length_max))
        bands = {"sentence_mean": {"median": 18.0, "min": 9.0, "max": 34.0}, "sentence_cv": {"median": 0.35, "min": 0.16, "max": 0.78}, "paragraph_median_chars": {"median": 120.0, "min": 35.0, "max": 360.0}, "dialogue_ratio": {"median": round((prof.dialogue_min + prof.dialogue_max) / 2, 3), "min": prof.dialogue_min, "max": prof.dialogue_max}, "citation_per_1k": {"median": 1.0 if prof.family == "academic_ip" else 0.0, "min": 0.2 if prof.family == "academic_ip" else 0.0, "max": 18.0}, "numeric_per_1k": {"median": 2.0, "min": 0.0, "max": 35.0}, "heading_per_1k": {"median": 1.0, "min": 0.0, "max": 12.0}, "char_count": {"median": round((dmin + dmax) / 2, 1), "min": float(dmin), "max": float(dmax)}}
        sigs, pos, open_m, smode = [], set(), [], "domain_baseline_fallback"
    else:
        sigs = [_profile_sample(ex, prof.domain_id) for ex in exs]
        bands = {k: _band([float(s[k]) for s in sigs], fl, p, mp) for k, fl, p, mp in (("sentence_mean", 4.0, 0.28, 3.0), ("sentence_cv", 0.05, 0.3, 0.1), ("paragraph_median_chars", 20.0, 0.35, 35.0), ("dialogue_ratio", 0.0, 0.25, 0.08), ("citation_per_1k", 0.0, 0.35, 0.5), ("numeric_per_1k", 0.0, 0.35, 0.8), ("heading_per_1k", 0.0, 0.4, 0.4), ("char_count", 40.0, 0.35, 80.0))}
        pos = {t.lower() for s in sigs for t in s["top_terms"]}
        open_m = [m for m, _ in Counter(s["opening_mode"] for s in sigs).most_common(2)]
        smode = "exemplar_induced"
    neg = _anti_pats(aex, pos)
    mult = (1.0, 1.2 if any(k in gl for k in ("story", "viral", "reader", "mobile", "小说", "推文", "阅读")) else 1.0, 1.25 if any(k in gl for k in ("proof", "review", "bench", "submit", "paper", "audit", "实证", "论文", "说服")) else 1.0)
    criteria = []
    for cid, mech, met, bw, mi, hts, fm in _CRIT_SPECS:
        b = bands[met]
        med, sp = max(1e-6, abs(float(b["median"]))), float(b["max"]) - float(b["min"])
        tight = max(0.75, min(1.45, 1.35 - (sp / med) * 0.25)) if exs else 0.85
        criteria.append({"criterion_id": cid, "mechanism": mech, "metric": met, "target_band": b, "weight": round(bw * mult[mi] * tight, 1), "how_to_satisfy": hts.format(med=b["median"], min=b["min"], max=b["max"]), "failure_mode": fm})
    ws = sum(float(c["weight"]) for c in criteria) or 1.0
    for c in criteria:
        c["normalized_weight"] = round(float(c["weight"]) / ws, 4)
    seed = f"{prof.domain_id}|{smode}|{len(exs)}|{bands}|{goal}|{audience}|{neg}"
    return {"schema_version": SCHEMA_VERSION, "spec_id": f"rub_{hashlib.sha256(seed.encode()).hexdigest()[:12]}", "domain_id": prof.domain_id, "source_mode": smode, "exemplar_count": len(exs), "anti_exemplar_count": len(aex), "goal": goal, "audience": audience, "preferred_openings": open_m, "shared_domain_terms": sorted(pos)[:20], "negative_constraints": neg, "bands": bands, "criteria": criteria, "exemplar_signatures": sigs, "task_context": dict(task_context or {})}
def evaluate_against_standard(text: str, calibration_spec: Mapping[str, Any], *, domain_id: Optional[str] = None, strict_calibration: bool = False) -> Dict[str, Any]:
    dom = str(domain_id or calibration_spec.get("domain_id") or "general_prose_biz")
    obs, ir = _profile_sample(text, dom), parse_doc(text)
    neg = [str(p) for p in (calibration_spec.get("negative_constraints") or ()) if str(p).strip()]
    crits = list(calibration_spec.get("criteria") or ())
    if not crits:
        return {"schema_version": SCHEMA_VERSION, "spec_id": str(calibration_spec.get("spec_id", "")), "domain_id": dom, "source_mode": str(calibration_spec.get("source_mode", "uncalibrated")), "calibration_score": 0.0, "band_alignment": "uncalibrated", "observed_profile": obs, "criterion_results": [], "anti_exemplar_hits": [], "findings": [mk_fnd("dyn-empty-calibration-spec", "blocking", 1, "Calibration spec contains zero criteria.", "", "Induce rubric from exemplars first.")], "passed": False}
    res, fnds, wsum, tw = [], [], 0.0, 0.0
    for c in crits:
        met, band = str(c.get("metric", "")), dict(c.get("target_band") or {})
        lo, hi = float(band.get("min", 0.0)), float(band.get("max", 1e9))
        med, val, nw = float(band.get("median", (lo + hi) / 2.0)), float(obs.get(met, 0.0)), float(c.get("normalized_weight") or c.get("weight") or 1.0)
        if lo <= val <= hi or (met in _FLOOR_METRICS and val > hi and val <= hi * 2.5 + 4.0):
            sc, st = 100.0, "aligned"
        elif met in _FLOOR_METRICS and val > hi:
            sc, st = 85.0, "above_exemplar_ceiling"
        else:
            dist, scale = (lo - val) if val < lo else (val - hi), max(abs(med), abs(hi - lo), 1.0)
            sc = round(max(0.0, 100.0 - min(100.0, (dist / scale) * 85.0)), 1)
            st = "below_exemplar_floor" if val < lo else "above_exemplar_ceiling"
            sev = "blocking" if (strict_calibration and met in ("citation_per_1k", "numeric_per_1k") and val == 0.0 and lo > 0.0) else ("review_required" if sc < 60.0 else "advisory")
            fnds.append(mk_fnd(str(c.get("criterion_id", f"dyn-{met}")), sev, 1, f"Exemplar mismatch on {met}: {val} vs [{lo}, {hi}] (median {med}).", f"{met}={val}", str(c.get("how_to_satisfy", "Align with exemplar band."))))
        wsum += sc * nw
        tw += nw
        res.append({"criterion_id": c.get("criterion_id"), "metric": met, "observed": val, "band": band, "score": round(sc, 1), "status": st})
    low_m = ir.masked.lower()
    ahits = [p for p in neg if p.lower() in low_m]
    for ph in ahits[:6]:
        fnds.append(mk_fnd("dyn-anti-exemplar-pattern", "review_required", ir.line_at(max(0, low_m.find(ph.lower())), "raw"), f"Matches anti-exemplar failure '{ph}'.", ph, "Replace with concrete mechanism/evidence."))
    score = round(max(0.0, (wsum / tw if tw > 0 else 100.0) - min(25.0, len(ahits) * 6.0)), 1)
    align = "aligned" if score >= 82.0 and not ahits else ("minor_drift" if score >= 60.0 else "divergent")
    return {"schema_version": SCHEMA_VERSION, "spec_id": str(calibration_spec.get("spec_id", "")), "domain_id": dom, "source_mode": str(calibration_spec.get("source_mode", "exemplar_induced")), "calibration_score": score, "band_alignment": align, "observed_profile": obs, "criterion_results": res, "anti_exemplar_hits": ahits, "findings": fnds, "passed": not any(f["severity"] == "blocking" for f in fnds)}
def audit_dynamic_rubric(text: str, domain_id: str = "general_prose_biz", context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    ctx = context or {}
    spec, exs = ctx.get("calibration_spec"), ctx.get("exemplars")
    if not spec and not exs:
        return {"schema_version": SCHEMA_VERSION, "plugin": "dynamic_rubric", "passed": True, "skipped": True, "skipped_reason": "no_calibration_spec_or_exemplars", "findings": [], "metrics": {"dynamic_calibration_active": 0}}
    if not spec:
        spec = induce_dynamic_standard(exs, domain_id=domain_id, goal=str(ctx.get("goal", "")), audience=str(ctx.get("audience", "")), anti_exemplars=ctx.get("anti_exemplars") or ())
    ev = evaluate_against_standard(text, spec, domain_id=domain_id, strict_calibration=bool(ctx.get("strict_calibration", False)))
    return {"schema_version": SCHEMA_VERSION, "plugin": "dynamic_rubric", "passed": bool(ev["passed"]), "skipped": False, "calibration_spec": spec, "evaluation": ev, "findings": ev["findings"], "metrics": {"dynamic_calibration_active": 1, "calibration_score": ev["calibration_score"], "exemplar_count": int(spec.get("exemplar_count", 0))}}
def run_plugin_audit(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    return audit_dynamic_rubric(text, domain_id=domain_id, context=context)
__all__ = ["audit_dynamic_rubric", "evaluate_against_standard", "induce_dynamic_standard", "run_plugin_audit"]
