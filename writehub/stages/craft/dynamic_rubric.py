"""Dynamic non-hardcoded exemplar rubric + sepia/oh-story/ainovel facts-only model-family calibration."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence

from ...kernel.doc import parse_document
from ...kernel.manifest import is_module_enabled
from ...kernel.profiles import resolve_profile

# Model-family structural tendencies distilled from sepia / StoryScope empirical findings (facts-only advisory, never hard blocks).
_MODEL_FAMILY_PRIORS: Dict[str, List[Dict[str, str]]] = {
    "claude": [
        {"signal": "tidy_three_part_framing", "note": "Watch for balanced 3-part symmetry and diplomatic 'not just X, but Y' phrasing."},
        {"signal": "moral_wrap_ending", "note": "Check final paragraph for unprompted thematic summary/reflection."},
    ],
    "gpt": [
        {"signal": "signpost_over_scaffolding", "note": "Watch for heavy bold lead-ins and formulaic bullet lists."},
        {"signal": "hedging_throat_clearing", "note": "Check opening lines for 'In today's fast-paced world' framing."},
    ],
    "gemini": [
        {"signal": "enumerated_headers", "note": "Watch for over-structured numbered sections in narrative or casual prose."},
        {"signal": "abstract_summary_transitions", "note": "Check transitions for '综上所述/值得注意的是' crutches."},
    ],
    "deepseek": [
        {"signal": "physiological_emotion_cliches", "note": "Watch fiction prose for repetitive micro-action tells (瞳孔微缩/喉结滚动/指尖发白)."},
        {"signal": "dramatic_short_fragments", "note": "Verify short 1-line punch paragraphs carry real story beat rather than artificial rhythm padding."},
    ],
    "kimi": [
        {"signal": "lengthy_explanatory_clauses", "note": "Check long compound sentences where narration explains character emotion explicitly."},
    ],
}

_NOT_JUST_BUT_RE = re.compile(r"(?:不仅(?:仅)?是.{1,25}更是|不是.{1,20}而是|\bnot\s+just\b.{1,35}\bbut\b)", re.I)


def calibrate_dynamic_rubric(
    draft_text: str,
    *,
    exemplars: Sequence[str] = (),
    domain_id: str = "everyday_bilingual",
    model_family: str = "",
) -> Dict[str, Any]:
    """Evaluate a draft strictly against real exemplar bands (never hardcoded quotas) and return facts only (ainovel/sepia ethos)."""
    if not is_module_enabled("stages.craft"):
        return {"ok": True, "status": "detached", "facts": {}, "observations": []}

    prof = resolve_profile(domain_id)
    draft_ir = parse_document(draft_text or "")
    dm = draft_ir.metrics
    d_plens = [len(p[2]) for p in draft_ir.paragraphs if not p[2].startswith("#")]
    d_para_mean = round(sum(d_plens) / max(1, len(d_plens)), 1) if d_plens else 0.0

    ex_texts = [str(e or "").strip() for e in exemplars if str(e or "").strip()]
    bands: Dict[str, List[float]] = {}
    observations: List[Dict[str, Any]] = []

    if ex_texts:
        ex_irs = [parse_document(t) for t in ex_texts]
        s_means = [float(x.metrics["sentence_mean"]) for x in ex_irs]
        s_cvs = [float(x.metrics["sentence_cv"]) for x in ex_irs]
        d_ratios = [float(x.metrics.get("dialogue_ratio") or 0.0) for x in ex_irs]
        p_means = []
        for x in ex_irs:
            pl = [len(p[2]) for p in x.paragraphs if not p[2].startswith("#")]
            if pl:
                p_means.append(sum(pl) / len(pl))

        def _band(vals: Sequence[float], margin: float = 0.15) -> List[float]:
            lo, hi = min(vals), max(vals)
            pad = max(abs(hi - lo) * margin, hi * 0.1 if lo == hi else 0.0)
            return [round(max(0.0, lo - pad), 3), round(hi + pad, 3)]

        bands = {
            "sentence_mean": _band(s_means),
            "sentence_cv": _band(s_cvs),
            "dialogue_ratio": _band(d_ratios),
            "avg_para_chars": _band(p_means) if p_means else [],
        }

        def _check(metric_name: str, val: float, band: Sequence[float]) -> None:
            if len(band) != 2:
                return
            if val < band[0]:
                observations.append({"metric": metric_name, "fact": f"Draft {metric_name}={val} is below exemplar band [{band[0]}, {band[1]}].", "severity": "info"})
            elif val > band[1]:
                observations.append({"metric": metric_name, "fact": f"Draft {metric_name}={val} is above exemplar band [{band[0]}, {band[1]}].", "severity": "info"})

        _check("sentence_mean", float(dm["sentence_mean"]), bands["sentence_mean"])
        _check("sentence_cv", float(dm["sentence_cv"]), bands["sentence_cv"])
        _check("dialogue_ratio", float(dm.get("dialogue_ratio") or 0.0), bands["dialogue_ratio"])
        if bands.get("avg_para_chars"):
            _check("avg_para_chars", d_para_mean, bands["avg_para_chars"])

    # Factual rhetorical observation (non-blocking, skips dialogue).
    contrast_hits = [m.group(0) for m in _NOT_JUST_BUT_RE.finditer(draft_ir.masked_raw, draft_ir.body_start) if not draft_ir.is_in_dialogue(m.start(), m.end())]
    if len(contrast_hits) >= 3:
        observations.append({"metric": "antithesis_density", "fact": f"Found {len(contrast_hits)} 'not just X, but Y' contrast frames outside dialogue.", "severity": "info"})

    mf = (model_family or "").strip().lower()
    priors = list(_MODEL_FAMILY_PRIORS.get(mf, ()))

    return {
        "ok": True,
        "philosophy": "facts_only_calibrate_to_exemplars",
        "profile_id": prof["id"],
        "exemplar_count": len(ex_texts),
        "hard_thresholds_applied": False,
        "draft_facts": {
            "sentence_mean": float(dm["sentence_mean"]),
            "sentence_cv": float(dm["sentence_cv"]),
            "avg_para_chars": d_para_mean,
            "dialogue_ratio": float(dm.get("dialogue_ratio") or 0.0),
            "dialogue_spans": int(dm.get("dialogue_spans") or 0),
        },
        "exemplar_bands": bands,
        "model_family": mf or "unspecified",
        "model_family_watchpoints": priors,
        "observations": observations,
    }


__all__ = ["calibrate_dynamic_rubric"]
