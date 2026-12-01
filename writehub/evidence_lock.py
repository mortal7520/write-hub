"""Fact-lock, provenance extraction, and claim-drift verifier (Timbre + Provenance Lint pattern)."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from .contracts import EvidenceFact, EvidenceLedger, FactDriftFinding

_PCT_RE = re.compile(r"\d+(?:\.\d+)?%")
_CURRENCY_RE = re.compile(r"(?:[¥$€£]\s*\d+(?:\.\d+)?|\d+(?:\.\d+)?\s*(?:元|美元|USD|RMB|CNY))", re.IGNORECASE)
_VERSION_RE = re.compile(r"\bv?\d+\.\d+(?:\.\d+)?\b", re.IGNORECASE)
_NUM_UNIT_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:ms|s|sec|min|h|hr|GB|MB|KB|TB|px|fps|LUFS|"
    r"scripts?|tests?|files?|modules?|chapters?|items?|cards?|slides?|pages?|endpoints?|bugs?|cases?)\b|"
    r"\d+(?:\.\d+)?\s*(?:秒|分钟|小时|天|个月|年|字|个文件|个脚本|个模块|个测试|项测试|张图|张卡片|项|页|章|篇|集|倍|次|条|行)",
    re.IGNORECASE,
)
_DATE_RE = re.compile(r"\b(?:19|20)\d{2}(?:[-/.]\d{1,2}(?:[-/.]\d{1,2})?)?\b")
_URL_RE = re.compile(r"https?://[^\s)>\]\"']+")
_HTTP_CODE_RE = re.compile(r"\bHTTP\s*[1-5]\d{2}\b", re.IGNORECASE)

_INFLATION_TERMS: Tuple[Tuple[str, str], ...] = (
    ("瞬间", "Replace vague speed claim with exact measured duration from evidence."),
    ("零延迟", "Replace 'zero latency' claim with actual measured latency metric."),
    ("全网最低", "Remove unverified price superlative; state exact verified price."),
    ("绝对稳定", "Replace absolute reliability claim with verified test conditions."),
    ("100%保证", "Remove unsupported guarantee."),
    ("永久有效", "State exact actual validity or billing boundary."),
    ("instantly", "Replace 'instantly' with measured timing from evidence (e.g., 1.2s)."),
    ("guaranteed", "Remove unsupported guarantee; state concrete SLA or proof."),
    ("zero latency", "Replace with measured latency from benchmark evidence."),
    ("10x faster", "Only state speedup multipliers explicitly present in evidence."),
)


def _normalize_token(kind: str, raw: str) -> str:
    txt = re.sub(r"\s+", "", raw.strip()).lower()
    if kind == "version" and txt.startswith("v"):
        return txt
    return txt


def _snippet_around(text: str, start: int, end: int, radius: int = 24) -> str:
    lo = max(0, start - radius)
    hi = min(len(text), end + radius)
    return text[lo:hi].replace("\n", " ").strip()


def extract_evidence_ledger(source_text: str, source_label: str = "brief") -> EvidenceLedger:
    """Extract deterministic anchor facts from source brief, JSON spec, or fetched evidence."""
    ledger = EvidenceLedger(source_label=source_label)
    seen: Set[Tuple[str, str]] = set()
    counter = 0

    def _add(kind: str, raw: str, ctx: str) -> None:
        nonlocal counter
        norm = _normalize_token(kind, raw)
        key = (kind, norm)
        if not norm or key in seen:
            return
        seen.add(key)
        counter += 1
        ledger.facts.append(
            EvidenceFact(
                fact_id=f"EV-{counter:03d}",
                kind=kind,
                raw_value=raw.strip(),
                normalized=norm,
                context=ctx,
                source_label=source_label,
            )
        )
        if kind == "percentage":
            ledger.percentages.append(raw.strip())
        elif kind == "currency":
            ledger.currencies.append(raw.strip())
        elif kind == "version":
            ledger.versions.append(raw.strip())
        elif kind == "date":
            ledger.dates.append(raw.strip())
        elif kind == "url":
            ledger.urls.append(raw.strip())
        elif kind == "http_code":
            ledger.http_codes.append(raw.strip())
        elif kind == "number_unit":
            ledger.numbers.append(raw.strip())

    # If source is JSON with explicit facts array, index it cleanly too
    stripped = source_text.strip()
    if stripped.startswith("{") or stripped.startswith("["):
        try:
            obj = json.loads(stripped)
            if isinstance(obj, Mapping):
                for item in obj.get("facts", ()):
                    if isinstance(item, Mapping):
                        raw = str(item.get("value", item.get("raw_value", ""))).strip()
                        kind = str(item.get("kind", "number_unit")).strip()
                        if raw:
                            _add(kind, raw, str(item.get("context", source_label)))
        except (ValueError, TypeError):
            obj = None  # Bracketed non-JSON prose falls back to deterministic regex extraction below.

    for kind, pattern in (
        ("url", _URL_RE),
        ("http_code", _HTTP_CODE_RE),
        ("percentage", _PCT_RE),
        ("currency", _CURRENCY_RE),
        ("version", _VERSION_RE),
        ("date", _DATE_RE),
        ("number_unit", _NUM_UNIT_RE),
    ):
        for m in pattern.finditer(source_text):
            _add(kind, m.group(0), _snippet_around(source_text, m.start(), m.end()))

    return ledger


def verify_against_evidence(
    draft_text: str,
    ledger: EvidenceLedger,
    *,
    strict_provenance: bool = True,
    require_anchor_retention: bool = False,
) -> Dict[str, Any]:
    """Compare draft copy against locked EvidenceLedger to catch drops, inflation, and hallucinations."""
    findings: List[FactDriftFinding] = []
    need_unlocks: List[str] = []

    draft_norm = re.sub(r"\s+", "", draft_text).lower()
    draft_ledger = extract_evidence_ledger(draft_text, source_label="draft")

    # 1. Catch claim inflation (concrete metric swapped for unsupported superlative)
    for term, remediation in _INFLATION_TERMS:
        if term.lower() in draft_text.lower() and term.lower() not in (
            " ".join(f.context for f in ledger.facts).lower()
        ):
            findings.append(
                FactDriftFinding(
                    code="claim-inflation",
                    severity="blocking",
                    message=f"Unsupported absolute/inflated claim '{term}' not grounded in EvidenceLedger.",
                    observed=term,
                    need_action=f"[NEED: {remediation}]",
                )
            )
            need_unlocks.append(f"[NEED: {remediation}]")

    # 2. Check dropped high-signal anchor facts (currencies, percentages, http_codes)
    critical_anchors = [
        f for f in ledger.facts if f.kind in ("currency", "percentage", "http_code")
    ]
    missing_anchors: List[str] = []
    for fact in critical_anchors:
        # Allow minor numeric equivalent without currency prefix if numeric value exists
        digits_match = re.search(r"\d+(?:\.\d+)?", fact.normalized)
        present = fact.normalized in draft_norm or (
            fact.kind == "currency" and digits_match is not None and digits_match.group(0) in draft_norm
        )
        if not present:
            missing_anchors.append(fact.raw_value)
            findings.append(
                FactDriftFinding(
                    code="dropped-anchor-fact",
                    severity="blocking" if require_anchor_retention else "advisory",
                    message=f"Locked anchor fact '{fact.raw_value}' ({fact.kind}) is absent from draft.",
                    expected=fact.raw_value,
                    need_action=f"[NEED: 确认是否在终稿有意省略已锁定的关键事实 {fact.raw_value}，否则请保留原文精准数值]",
                )
            )

    # 3. Check ungrounded new numeric/currency/percentage/http claims invented in draft
    locked_norms_by_kind: Dict[str, Set[str]] = {}
    all_locked_digits: Set[str] = set()
    for f in ledger.facts:
        locked_norms_by_kind.setdefault(f.kind, set()).add(f.normalized)
        for d in re.findall(r"\d+(?:\.\d+)?", f.normalized):
            all_locked_digits.add(d)

    ungrounded: List[str] = []
    for df in draft_ledger.facts:
        if df.kind not in ("percentage", "currency", "number_unit", "http_code"):
            continue
        known_norms = locked_norms_by_kind.get(df.kind, set())
        digits = re.findall(r"\d+(?:\.\d+)?", df.normalized)
        digit_known = bool(digits) and all(d in all_locked_digits for d in digits)
        if df.normalized not in known_norms and not digit_known:
            ungrounded.append(df.raw_value)
            sev = "blocking" if strict_provenance else "review_required"
            need_msg = f"[NEED: 为文案中新增的数值/规格声明 '{df.raw_value}' 补充一手出处或实测记录，禁止凭空编造]"
            findings.append(
                FactDriftFinding(
                    code="ungrounded-numeric-claim",
                    severity=sev,
                    message=f"Claim '{df.raw_value}' ({df.kind}) has no backing entry in EvidenceLedger.",
                    observed=df.raw_value,
                    need_action=need_msg,
                )
            )
            need_unlocks.append(need_msg)

    blocking = sum(1 for f in findings if f.severity == "blocking")
    passed = blocking == 0
    return {
        "passed": passed,
        "locked_facts_count": len(ledger.facts),
        "draft_facts_count": len(draft_ledger.facts),
        "dropped_anchors": missing_anchors,
        "ungrounded_claims": ungrounded,
        "blocking_count": blocking,
        "findings": [f.to_dict() for f in findings],
        "need_unlocks": list(dict.fromkeys(need_unlocks)),
    }


def format_data_gaps_markdown(audit_result: Mapping[str, Any], title: str = "Copy Draft") -> str:
    """Format explicit [NEED: ...] unlocks into a standalone internal _data-gaps.md checklist."""
    unlocks = list(audit_result.get("need_unlocks", ()))
    lines = [
        f"# Data Gaps & Evidence Unlock Checklist ({title})",
        "",
        "Status: BLOCKED_ON_EVIDENCE" if not audit_result.get("passed") else "Status: READY",
        "",
    ]
    if not unlocks:
        lines.append("- Zero missing evidence gaps detected.")
    else:
        for item in unlocks:
            lines.append(f"- {item}")
    return "\n".join(lines) + "\n"
