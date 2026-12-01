"""Brand and persona voice DNA extractor, drift auditor, and Voice-Dissolver protected-span guard."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .contracts import SCHEMA_VERSION
from .registry import get_domain
from .rule_engine import compute_text_metrics, strip_frontmatter

_HANZI_RE = re.compile(r"[\u4e00-\u9fff]")
_FRONTMATTER_RE = re.compile(r"\A---\s*\n.*?\n---\s*", re.DOTALL)
_FENCED_CODE_RE = re.compile(r"```[^\n]*\n.*?```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_URL_RE = re.compile(r"https?://[^\s)>\]\"']+")
_HEADING_RE = re.compile(r"(?m)^#{1,6}\s+.+$")
_QUOTE_RE = re.compile(r"“([^”\n]{2,300})”|「([^」\n]{2,300})」|\"([^\"\n]{3,300})\"")
_NUM_ANCHOR_RE = re.compile(
    r"\d+(?:\.\d+)?%|"
    r"[¥$€£]\s*\d+(?:\.\d+)?|"
    r"\bv\d+\.\d+(?:\.\d+)?\b|"
    r"\b(?:19|20)\d{2}[-/.]\d{1,2}(?:[-/.]\d{1,2})?\b|"
    r"\d+(?:\.\d+)?\s*(?:ms|sec|GB|MB|KB|TB|px|fps|Hz|赫兹|元|美元|天|个月|年|毫米|厘米|公里)",
    re.IGNORECASE,
)

_ZH_PARTICLE_RE = re.compile(r"(?:呢|吧|啊|嘛|呀|罢|呗|咯|哦|哇|嘞)(?=[，。！？…\n\r”\"」]|$)")
_ZH_1ST_RE = re.compile(r"(?:我|我们|咱|咱们)")
_ZH_2ND_RE = re.compile(r"(?:你|你们|您)")
_ZH_3RD_RE = re.compile(r"(?:他|她|它|他们|她们)")
_EN_1ST_RE = re.compile(r"\b(?:i|we|my|our|me|us)\b", re.IGNORECASE)
_EN_2ND_RE = re.compile(r"\b(?:you|your|yours)\b", re.IGNORECASE)
_EN_3RD_RE = re.compile(r"\b(?:he|she|they|their|him|her|them)\b", re.IGNORECASE)
_ZH_WORD_2_3_RE = re.compile(r"[\u4e00-\u9fff]{2,3}")
_EN_KW_RE = re.compile(r"\b[a-z]{4,}\b", re.IGNORECASE)

_STOP_TERMS_ZH = frozenset({
    "没有", "不是", "已经", "一个", "我们", "你们", "他们", "她们", "自己", "什么",
    "那个", "这个", "知道", "觉得", "时候", "因为", "所以", "如果", "但是", "还是",
    "就是", "这么", "那么", "起来", "出来", "进去", "回来", "一样", "一直",
})
_STOP_TERMS_EN = frozenset({
    "that", "this", "with", "from", "they", "their", "them", "have", "were", "been",
    "will", "would", "could", "should", "what", "when", "where", "which", "there",
    "about", "into", "more", "some", "other", "than", "then", "also", "only", "very",
})

_HARD_ANCHOR_KINDS = frozenset({"fenced_code", "inline_code", "url", "number_anchor", "extra_anchor"})


def _line_at(text: str, pos: int) -> int:
    return text[: max(0, pos)].count("\n") + 1


def _norm_ws(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip())


def build_protected_spans(
    text: str,
    *,
    extra_anchors: Sequence[str] = (),
) -> List[Dict[str, Any]]:
    """Locate protected character spans that editorial rewriting must never mutate silently."""
    spans: List[Dict[str, Any]] = []
    seen_keys: set[Tuple[str, int, int]] = set()

    def _add(kind: str, start: int, end: int, value: str) -> None:
        key = (kind, start, end)
        if key in seen_keys or not value.strip():
            return
        seen_keys.add(key)
        spans.append(
            {
                "kind": kind,
                "start": start,
                "end": end,
                "line": _line_at(text, start),
                "value": value,
            }
        )

    for kind, pattern in (
        ("frontmatter", _FRONTMATTER_RE),
        ("fenced_code", _FENCED_CODE_RE),
        ("heading", _HEADING_RE),
        ("inline_code", _INLINE_CODE_RE),
        ("url", _URL_RE),
        ("quote", _QUOTE_RE),
        ("number_anchor", _NUM_ANCHOR_RE),
    ):
        for m in pattern.finditer(text):
            val = m.group(0)
            if kind == "quote":
                inner = m.group(1) or m.group(2) or m.group(3) or ""
                _add(kind, m.start(), m.end(), inner)
            else:
                _add(kind, m.start(), m.end(), val)

    for anchor in extra_anchors:
        needle = str(anchor).strip()
        if not needle:
            continue
        start = 0
        while True:
            idx = text.find(needle, start)
            if idx == -1:
                break
            _add("extra_anchor", idx, idx + len(needle), needle)
            start = idx + len(needle)

    spans.sort(key=lambda s: (int(s["start"]), int(s["end"])))
    return spans


def _extract_single_fingerprint(text: str, language: str = "auto") -> Dict[str, Any]:
    body = strip_frontmatter(text).strip()
    m = compute_text_metrics(body)
    char_scale = max(1.0, float(m.get("char_count", 0)) / 1000.0)
    lines = [ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    avg_para_chars = round(
        sum(len(re.sub(r"\s+", "", ln)) for ln in lines) / max(1, len(lines)),
        2,
    )

    is_en = language == "en" or (
        int(m.get("hanzi_count", 0)) < 20 and int(m.get("word_count", 0)) > int(m.get("hanzi_count", 0)) * 2
    )

    if is_en:
        p1 = len(_EN_1ST_RE.findall(body))
        p2 = len(_EN_2ND_RE.findall(body))
        p3 = len(_EN_3RD_RE.findall(body))
        particle_per_1k = 0.0
        tokens = [w.lower() for w in _EN_KW_RE.findall(body) if w.lower() not in _STOP_TERMS_EN]
    else:
        p1 = len(_ZH_1ST_RE.findall(body))
        p2 = len(_ZH_2ND_RE.findall(body))
        p3 = len(_ZH_3RD_RE.findall(body))
        particle_per_1k = round(len(_ZH_PARTICLE_RE.findall(body)) / char_scale, 2)
        tokens = [w for w in _ZH_WORD_2_3_RE.findall(body) if w not in _STOP_TERMS_ZH]

    ptotal = max(1, p1 + p2 + p3)
    pronoun_mix = {
        "first": round(p1 / ptotal, 3),
        "second": round(p2 / ptotal, 3),
        "third": round(p3 / ptotal, 3),
    }

    punct_profile = {
        "em_dash_per_1k": round((body.count("——") + body.count("--")) / char_scale, 2),
        "ellipsis_per_1k": round((body.count("……") + body.count("...")) / char_scale, 2),
        "exclamation_per_1k": round((body.count("！") + body.count("!")) / char_scale, 2),
        "question_per_1k": round((body.count("？") + body.count("?")) / char_scale, 2),
        "semicolon_per_1k": round((body.count("；") + body.count(";")) / char_scale, 2),
    }

    top_terms = [term for term, _ in Counter(tokens).most_common(8)]
    return {
        "language": "en" if is_en else "zh",
        "char_count": int(m.get("char_count", 0)),
        "sentence_mean": float(m.get("sentence_mean", 0.0)),
        "sentence_cv": float(m.get("sentence_cv", 0.0)),
        "adj_delta": float(m.get("adj_delta", 0.0)),
        "dialogue_ratio": float(m.get("dialogue_ratio", 0.0)),
        "avg_para_chars": avg_para_chars,
        "particle_per_1k": particle_per_1k,
        "pronoun_mix": pronoun_mix,
        "punctuation_profile": punct_profile,
        "signature_terms": top_terms,
    }


def extract_voice_dna(
    samples: Sequence[str] | str,
    *,
    profile_name: str = "custom",
    domain_id: str = "general_prose_biz",
) -> Dict[str, Any]:
    """Build a deterministic multi-sample Voice DNA fingerprint for persona or brand consistency."""
    prof = get_domain(domain_id)
    sample_list = [samples] if isinstance(samples, str) else [str(s) for s in samples if str(s).strip()]
    if not sample_list:
        raise ValueError("extract_voice_dna requires at least one non-empty sample string.")

    fps = [_extract_single_fingerprint(s, language=prof.language) for s in sample_list]
    n = float(len(fps))
    punct_keys = tuple(fps[0]["punctuation_profile"].keys())
    term_counts: Counter[str] = Counter()
    for fp in fps:
        term_counts.update(fp["signature_terms"])

    return {
        "schema_version": SCHEMA_VERSION,
        "profile_name": profile_name,
        "domain_id": prof.domain_id,
        "register": prof.register,
        "language": fps[0]["language"],
        "sample_count": len(fps),
        "sentence_mean": round(sum(f["sentence_mean"] for f in fps) / n, 2),
        "sentence_cv": round(sum(f["sentence_cv"] for f in fps) / n, 3),
        "adj_delta": round(sum(f["adj_delta"] for f in fps) / n, 2),
        "dialogue_ratio": round(sum(f["dialogue_ratio"] for f in fps) / n, 3),
        "avg_para_chars": round(sum(f["avg_para_chars"] for f in fps) / n, 2),
        "particle_per_1k": round(sum(f["particle_per_1k"] for f in fps) / n, 2),
        "pronoun_mix": {
            key: round(sum(f["pronoun_mix"][key] for f in fps) / n, 3)
            for key in ("first", "second", "third")
        },
        "punctuation_profile": {
            pk: round(sum(f["punctuation_profile"][pk] for f in fps) / n, 2)
            for pk in punct_keys
        },
        "signature_terms": [term for term, _ in term_counts.most_common(10)],
    }


def _check_protected_spans_preservation(
    original_text: str,
    revised_text: str,
    extra_anchors: Sequence[str],
) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    orig_spans = build_protected_spans(original_text, extra_anchors=extra_anchors)
    rev_norm = _norm_ws(revised_text)
    rev_compact = re.sub(r"\s+", "", revised_text)

    seen_missing: set[Tuple[str, str]] = set()
    for sp in orig_spans:
        kind = str(sp["kind"])
        val = str(sp["value"])
        if kind not in _HARD_ANCHOR_KINDS and kind != "quote":
            continue
        key = (kind, _norm_ws(val))
        if key in seen_missing:
            continue

        present = (
            val in revised_text
            or _norm_ws(val) in rev_norm
            or re.sub(r"\s+", "", val) in rev_compact
        )
        if not present:
            seen_missing.add(key)
            if kind in _HARD_ANCHOR_KINDS:
                findings.append(
                    {
                        "rule_id": "voice-dissolver-anchor-mutated",
                        "severity": "blocking",
                        "line": int(sp["line"]),
                        "message": f"Protected {kind} anchor vanished or changed during edit: {val[:64]}",
                        "excerpt": val[:80],
                        "suggestion": f"Restore exact protected span ({kind}): {val[:64]}",
                    }
                )
            elif len(re.sub(r"\s+", "", val)) >= 6:
                findings.append(
                    {
                        "rule_id": "voice-dissolver-quote-mutated",
                        "severity": "review_required",
                        "line": int(sp["line"]),
                        "message": f"Verbatim quoted line was altered or dropped during edit: {val[:64]}",
                        "excerpt": val[:80],
                        "suggestion": "Verify whether dialogue/citation wording change was intentional.",
                    }
                )
    return findings


def _compute_voice_drift(
    live_fp: Mapping[str, Any],
    target_profile: Mapping[str, Any],
) -> Dict[str, Any]:
    mean_a = float(live_fp.get("sentence_mean", 0.0))
    mean_b = max(1.0, float(target_profile.get("sentence_mean", mean_a or 1.0)))
    cv_a = float(live_fp.get("sentence_cv", 0.0))
    cv_b = float(target_profile.get("sentence_cv", cv_a))
    cadence_drift = min(100.0, (abs(mean_a - mean_b) / max(8.0, mean_b)) * 75.0 + abs(cv_a - cv_b) * 110.0)

    dial_a = float(live_fp.get("dialogue_ratio", 0.0))
    dial_b = float(target_profile.get("dialogue_ratio", dial_a))
    dialogue_drift = min(100.0, abs(dial_a - dial_b) * 180.0)

    pm_a = live_fp.get("pronoun_mix", {})
    pm_b = target_profile.get("pronoun_mix", {})
    pov_l1 = sum(abs(float(pm_a.get(k, 0.0)) - float(pm_b.get(k, 0.0))) for k in ("first", "second", "third"))
    pov_drift = min(100.0, pov_l1 * 55.0)

    pp_a = live_fp.get("punctuation_profile", {})
    pp_b = target_profile.get("punctuation_profile", {})
    excl_diff = abs(float(pp_a.get("exclamation_per_1k", 0.0)) - float(pp_b.get("exclamation_per_1k", 0.0)))
    part_diff = abs(float(live_fp.get("particle_per_1k", 0.0)) - float(target_profile.get("particle_per_1k", 0.0)))
    punct_drift = min(100.0, excl_diff * 4.5 + part_diff * 3.0)

    total_drift = round(
        0.40 * cadence_drift + 0.25 * dialogue_drift + 0.20 * pov_drift + 0.15 * punct_drift,
        2,
    )
    axis_breakdown = {
        "cadence": round(cadence_drift, 1),
        "dialogue": round(dialogue_drift, 1),
        "pov_pronoun": round(pov_drift, 1),
        "punctuation": round(punct_drift, 1),
    }
    top_axis = max(axis_breakdown, key=axis_breakdown.get)
    return {
        "drift_score": total_drift,
        "voice_fit_score": round(max(0.0, 100.0 - total_drift), 1),
        "axis_breakdown": axis_breakdown,
        "top_drifted_axis": top_axis,
    }


def audit_voice_dna(
    text: str,
    domain_id: str = "general_prose_biz",
    *,
    voice_profile: Optional[Mapping[str, Any]] = None,
    original_text: Optional[str] = None,
    extra_anchors: Sequence[str] = (),
    max_drift: float = 35.0,
    strict_voice: bool = False,
) -> Dict[str, Any]:
    """Audit live draft against target Voice DNA profile and/or Voice-Dissolver protected spans."""
    prof = get_domain(domain_id)
    live_fp = _extract_single_fingerprint(text, language=prof.language)
    protected_spans = build_protected_spans(text, extra_anchors=extra_anchors)
    findings: List[Dict[str, Any]] = []

    if original_text is not None and original_text.strip():
        findings.extend(_check_protected_spans_preservation(original_text, text, extra_anchors))

    drift_info: Optional[Dict[str, Any]] = None
    if voice_profile is not None:
        drift_info = _compute_voice_drift(live_fp, voice_profile)
        if float(drift_info["drift_score"]) > max_drift and int(live_fp["char_count"]) >= 120:
            sev = "blocking" if (strict_voice and float(drift_info["drift_score"]) > max_drift * 1.35) else "review_required"
            findings.append(
                {
                    "rule_id": "voice-dna-cadence-drift",
                    "severity": sev,
                    "line": 1,
                    "message": (
                        f"Draft drifted from target Voice DNA '{voice_profile.get('profile_name', 'custom')}' "
                        f"(drift={drift_info['drift_score']} > {max_drift}, top_axis={drift_info['top_drifted_axis']})."
                    ),
                    "excerpt": f"voice_fit={drift_info['voice_fit_score']}/100",
                    "suggestion": f"Recalibrate {drift_info['top_drifted_axis']} toward exemplar cadence and POV pronoun profile.",
                }
            )

    passed = not any(f["severity"] == "blocking" for f in findings)
    metrics: Dict[str, Any] = {
        "domain_id": prof.domain_id,
        "register": prof.register,
        "protected_spans_count": len(protected_spans),
        "live_voice_dna": live_fp,
    }
    if drift_info is not None:
        metrics["drift"] = drift_info

    return {
        "schema_version": SCHEMA_VERSION,
        "plugin": "voice_dna",
        "passed": passed,
        "metrics": metrics,
        "protected_spans": protected_spans,
        "findings": findings,
    }


def run_plugin_audit(
    text: str,
    domain_id: str,
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified WriteHub plugin entrypoint discovered automatically by contracts.discover_plugins()."""
    ctx = dict(context or {})
    voice_profile = ctx.get("voice_profile") if isinstance(ctx.get("voice_profile"), Mapping) else None
    exemplars = ctx.get("exemplars")
    if voice_profile is None and isinstance(exemplars, Sequence) and not isinstance(exemplars, str) and exemplars:
        voice_profile = extract_voice_dna(list(exemplars), profile_name="context_exemplars", domain_id=domain_id)

    original_text = str(ctx["original_text"]) if ctx.get("original_text") is not None else None
    extra_anchors = tuple(str(x) for x in ctx.get("protected_anchors", ())) if isinstance(ctx.get("protected_anchors"), Sequence) else ()
    max_drift = float(ctx.get("max_voice_drift", 35.0))
    strict_voice = bool(ctx.get("strict_voice", False))

    return audit_voice_dna(
        text,
        domain_id=domain_id,
        voice_profile=voice_profile,
        original_text=original_text,
        extra_anchors=extra_anchors,
        max_drift=max_drift,
        strict_voice=strict_voice,
    )


__all__ = [
    "audit_voice_dna",
    "build_protected_spans",
    "extract_voice_dna",
    "run_plugin_audit",
]
