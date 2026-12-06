"""Absorbed local craft gems: Author Voice DNA, Parallel Span Lock & Anti-Over-Editing Revision Guard."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..core.doc import parse_document, strip_frontmatter
from ..core.manifest import is_module_enabled

_LOCK_BLOCK_RE = re.compile(r"<!--\s*lock:start\b[^>]*-->[\s\S]*?<!--\s*lock:end\s*-->", re.I)
_NUM_RE = re.compile(r"\b\d+(?:[.,]\d+)?(?:\s*(?:%|ms|s|x|倍|万|亿|MB|GB|元))?")
_POV_ZH = (re.compile(r"(?:我|我们|笔者|本人)"), re.compile(r"(?:你|你们|读者)"), re.compile(r"(?:他|她|它|他们|该系统)"))
_POV_EN = (re.compile(r"\b(?:i|we|our|my)\b", re.I), re.compile(r"\b(?:you|your)\b", re.I), re.compile(r"\b(?:he|she|it|they|their)\b", re.I))
_TOK_ZH = re.compile(r"[\u4e00-\u9fff]{2,4}")
_TOK_EN = re.compile(r"\b[a-z]{4,}\b", re.I)
_STOP = frozenset({"that", "this", "with", "from", "have", "were", "their", "about", "which", "我们", "这个", "那个", "可以", "进行"})


def extract_voice_dna(samples: Sequence[str] | str, *, profile_name: str = "custom") -> Dict[str, Any]:
    """Extract statistical Voice DNA fingerprint (rhythm, CV, paragraph length, pronoun mix, punctuation & signature terms)."""
    sl = [samples] if isinstance(samples, str) else [str(s) for s in samples if str(s).strip()]
    if not sl:
        raise ValueError("Provide >= 1 non-empty writing sample.")
    fps: List[Dict[str, Any]] = []
    terms: Counter[str] = Counter()
    for s in sl:
        body = strip_frontmatter(s).strip()
        ir = parse_document(body)
        m = ir.metrics
        scale = max(1.0, len(body) / 1000.0)
        is_en = m["language"] == "en"
        p1, p2, p3 = (len(rx.findall(body)) for rx in (_POV_EN if is_en else _POV_ZH))
        ptot = max(1, p1 + p2 + p3)
        paras = [len(p[2]) for p in ir.paragraphs if not p[2].startswith("#")]
        toks = [t.lower() for t in (_TOK_EN if is_en else _TOK_ZH).findall(body) if t.lower() not in _STOP]
        terms.update(toks)
        fps.append({
            "language": m["language"],
            "sentence_mean": float(m["sentence_mean"]),
            "sentence_cv": float(m["sentence_cv"]),
            "avg_para_chars": round(sum(paras) / max(1, len(paras)), 1),
            "pronoun_mix": {"first": round(p1 / ptot, 3), "second": round(p2 / ptot, 3), "third": round(p3 / ptot, 3)},
            "punctuation_per_1k": {
                "em_dash": round((body.count("——") + body.count("--")) / scale, 2),
                "question": round((body.count("？") + body.count("?")) / scale, 2),
                "exclamation": round((body.count("！") + body.count("!")) / scale, 2),
            },
        })
    n = len(fps)
    return {
        "ok": True,
        "profile_name": profile_name,
        "sample_count": n,
        "language": fps[0]["language"],
        "sentence_mean": round(sum(f["sentence_mean"] for f in fps) / n, 2),
        "sentence_cv": round(sum(f["sentence_cv"] for f in fps) / n, 3),
        "avg_para_chars": round(sum(f["avg_para_chars"] for f in fps) / n, 1),
        "pronoun_mix": {k: round(sum(f["pronoun_mix"][k] for f in fps) / n, 3) for k in ("first", "second", "third")},
        "punctuation_per_1k": {k: round(sum(f["punctuation_per_1k"][k] for f in fps) / n, 2) for k in ("em_dash", "question", "exclamation")},
        "signature_terms": [t for t, _ in terms.most_common(10)],
    }


def audit_voice_drift(text: str, reference_dna: Mapping[str, Any], *, max_drift: float = 35.0) -> Dict[str, Any]:
    """Compare a draft's live fingerprint against a target author Voice DNA profile."""
    live = extract_voice_dna(text, profile_name="draft")
    ref_sl = max(6.0, float(reference_dna.get("sentence_mean") or 18.0))
    sl_delta = abs(live["sentence_mean"] - ref_sl) / ref_sl * 50.0
    cv_delta = abs(live["sentence_cv"] - float(reference_dna.get("sentence_cv") or 0.35)) * 45.0
    ref_p1 = float((reference_dna.get("pronoun_mix") or {}).get("first", 0.33))
    pov_delta = abs(live["pronoun_mix"]["first"] - ref_p1) * 35.0
    drift = round(min(100.0, sl_delta + cv_delta + pov_delta), 2)
    return {"ok": True, "passed": drift <= max_drift, "drift_score": drift, "max_drift": max_drift, "live": live}


def reconcile_span_edits(
    source_text: str,
    edits: Sequence[Mapping[str, Any]],
    *,
    raise_on_conflict: bool = True,
) -> Dict[str, Any]:
    """Apply non-overlapping multi-agent span edits while rejecting conflicts on <!-- lock:start --> blocks & protected spans."""
    if not is_module_enabled("craft.voice_span"):
        return {"ok": True, "status": "detached", "text": source_text, "applied": 0}
    ir = parse_document(source_text or "")
    locked: List[Tuple[int, int, str]] = [(sp.start, sp.end, sp.kind) for sp in ir.spans]
    locked.extend((m.start(), m.end(), "author_lock") for m in _LOCK_BLOCK_RE.finditer(ir.raw_text))

    norm: List[Dict[str, Any]] = []
    for idx, ed in enumerate(edits):
        eid = str(ed.get("edit_id") or f"edit-{idx}")
        if "start" in ed and "end" in ed:
            s, e = int(ed["start"]), int(ed["end"])
        elif ed.get("matched_text"):
            mt = str(ed["matched_text"])
            pos = ir.raw_text.find(mt)
            if pos < 0:
                raise ValueError(f"Edit '{eid}' matched_text not found.")
            s, e = pos, pos + len(mt)
        else:
            raise ValueError(f"Edit '{eid}' requires (start, end) or matched_text.")
        if s < 0 or e < s or e > len(ir.raw_text):
            raise ValueError(f"Edit '{eid}' out of bounds.")
        norm.append({"edit_id": eid, "start": s, "end": e, "replacement": str(ed.get("replacement", ""))})

    conflicts: List[Dict[str, Any]] = []
    for ed in norm:
        for ls, le, lk in locked:
            if max(ed["start"], ls) < min(ed["end"], le):
                msg = f"Edit '{ed['edit_id']}' overlaps locked {lk} span ({ls}, {le})."
                if raise_on_conflict:
                    raise ValueError(msg)
                conflicts.append({"code": "locked-span-conflict", "edit_id": ed["edit_id"], "message": msg})

    ordered = sorted(norm, key=lambda x: (x["start"], x["end"]))
    for a, b in zip(ordered, ordered[1:]):
        if a["end"] > b["start"]:
            msg = f"Overlapping span edits '{a['edit_id']}' and '{b['edit_id']}'."
            if raise_on_conflict:
                raise ValueError(msg)
            conflicts.append({"code": "overlapping-edits", "edits": [a["edit_id"], b["edit_id"]], "message": msg})

    if conflicts:
        return {"ok": False, "passed": False, "text": ir.raw_text, "applied": 0, "conflicts": conflicts}

    out = ir.raw_text
    for ed in reversed(ordered):
        out = out[: ed["start"]] + ed["replacement"] + out[ed["end"] :]
    return {"ok": True, "passed": True, "text": out, "applied": len(ordered), "conflicts": []}


def audit_revision_integrity(before_text: str, after_text: str, *, max_bloat_ratio: float = 1.35) -> Dict[str, Any]:
    """Revision Guard: detect AI over-editing (bloat inflation, dropped numeric anchors, or collapsed rhythm CV)."""
    b_ir = parse_document(before_text or "")
    a_ir = parse_document(after_text or "")
    b_len = max(1, len((before_text or "").strip()))
    a_len = len((after_text or "").strip())
    ratio = round(a_len / b_len, 3)
    b_nums = set(_NUM_RE.findall(before_text or ""))
    a_nums = set(_NUM_RE.findall(after_text or ""))
    dropped = sorted(b_nums - a_nums)
    findings: List[Dict[str, Any]] = []
    if ratio > max_bloat_ratio:
        findings.append({"code": "revision-bloat", "severity": "review_required", "ratio": ratio, "message": f"Revised draft inflated {ratio:.2f}x (> {max_bloat_ratio:.2f}x ceiling)."})
    if dropped:
        findings.append({"code": "revision-dropped-numbers", "severity": "blocking", "dropped": dropped, "message": f"Revision dropped concrete numeric anchors: {dropped}"})
    b_cv, a_cv = float(b_ir.metrics["sentence_cv"]), float(a_ir.metrics["sentence_cv"])
    if b_cv >= 0.30 and a_cv < b_cv * 0.55 and int(a_ir.metrics["sentence_count"]) >= 4:
        findings.append({"code": "revision-rhythm-flattened", "severity": "advisory", "before_cv": b_cv, "after_cv": a_cv, "message": f"Sentence rhythm CV collapsed from {b_cv:.2f} to {a_cv:.2f}."})
    return {"ok": True, "passed": not any(f["severity"] == "blocking" for f in findings), "length_ratio": ratio, "dropped_numbers": dropped, "findings": findings}


__all__ = ["audit_revision_integrity", "audit_voice_drift", "extract_voice_dna", "reconcile_span_edits"]
