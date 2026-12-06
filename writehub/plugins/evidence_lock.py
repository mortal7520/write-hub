"""EvidenceLedger extractor & fact-drift verifier."""

from __future__ import annotations
import json
import re
from typing import Any, Dict, List, Mapping, Optional, Set, Tuple
from ..kernel._cap_handlers import module_manifest
from ..kernel._quant import QUANTITY_RE, canonicalize_unit, parse_number_float, values_close
from ..kernel.contracts import EvidenceFact, EvidenceLedger, FactDriftFinding
from ..kernel.fast_core import WS_RE

MODULE_MANIFEST = module_manifest("evidence_lock", "plugin", fallback="skip_in_audit")

_PCT_RE = re.compile(r"(?<![A-Za-z0-9_./\-−])[+\-−]?\s*(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?%")
_CURR_RE = re.compile(
    r"(?<![A-Za-z0-9_./\-−])(?:[+\-−]?\s*[¥$€£]\s*(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:\s*[万亿])?"
    r"|[+\-−]?\s*(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:\s*[万亿])?\s*(?:元|美元|欧元|英镑|USD|RMB|CNY|EUR|GBP)\b)",
    re.I,
)
_VER_RE = re.compile(r"\bv?\d+\.\d+(?:\.\d+)?\b", re.I)
_NUM_UNIT_RE = re.compile(
    r"(?<![A-Za-z0-9_./\-−])[+\-−]?\s*(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\s*(?:万|亿)?\s*(?:ms|us|ns|s|sec|secs|min|mins|h|hr|hrs|GB|MB|KB|TB|PB|px|fps|LUFS|x|users?|active\s+users?|nodes?|scripts?|tests?|files?|modules?|chapters?|items?|cards?|slides?|pages?|endpoints?|bugs?|cases?)(?![A-Za-z])"
    r"|(?<![A-Za-z0-9_./\-−])[+\-−]?\s*(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\s*(?:万|亿)"
    r"|(?<![A-Za-z0-9_./\-−])[+\-−]?\s*\d{1,3}(?:,\d{3})+(?:\.\d+)?"
    r"|(?<![A-Za-z0-9_./\-−])[+\-−]?\s*(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\s*(?:万|亿)?\s*(?:毫秒|微秒|秒|分钟|小时|天|个月|年|字|人|名|个节点|个文件|个脚本|个模块|个测试|项测试|项单测|张图|张卡片|项|页|章|篇|集|倍|次|条|行)",
    re.I,
)
_DATE_RE = re.compile(r"\b(?:19|20)\d{2}(?:[-/.]\d{1,2}(?:[-/.]\d{1,2})?)?\b")
_URL_RE = re.compile(r"https?://[^\s)>\]\"']+")
_HTTP_RE = re.compile(r"\bHTTP\s*[1-5]\d{2}\b", re.I)


def _canon_pair(raw_val: str) -> Tuple[Optional[float], str]:
    s = raw_val.strip()
    if re.match(r"^HTTP\s*([1-5]\d{2})$", s, re.I):
        return (float(re.findall(r"\d+", s)[0]), "http_status")
    m = QUANTITY_RE.search(s)
    if not m:
        return (None, WS_RE.sub("", s).lower())
    sgn, sym, ip, dp, mag, unit = m.group(1) or "", m.group(2) or "", m.group(3), m.group(4) or "", m.group(5) or "", m.group(6) or ""
    val = parse_number_float(ip, dp, mag, sgn)
    bu, fac = canonicalize_unit(sym, unit)
    return (round(val * fac, 6), bu or "scalar")


def _units_compat(u1: str, u2: str) -> bool:
    if u1 == u2:
        return True
    compat_scalars = {"scalar", "users", "items", "tests", "modules"}
    return (u1 == "scalar" and u2 in compat_scalars) or (u2 == "scalar" and u1 in compat_scalars)


def _derived_ledger_quantities(ledger: EvidenceLedger) -> List[Tuple[float, str]]:
    by_u: Dict[str, List[float]] = {}
    for f in ledger.facts:
        if f.kind in ("number_unit", "currency"):
            v, u = _canon_pair(f.raw_value)
            if v is not None and v > 0.0 and u not in ("scalar", "%", "x", "http_status"):
                by_u.setdefault(u, []).append(v)
    derived: List[Tuple[float, str]] = []
    for vals in by_u.values():
        for i in range(len(vals)):
            for j in range(i + 1, len(vals)):
                a, b = vals[i], vals[j]
                if min(a, b) > 1e-9:
                    derived.append((max(a, b) / min(a, b), "x"))
                if a > 1e-9:
                    derived.append((abs(b - a) / a * 100.0, "%"))
    return derived
_INFLATION = (
    ("瞬间", "State exact measured duration."), ("零延迟", "State measured latency metric."),
    ("全网最低", "State verified price instead of absolute claim."), ("绝对稳定", "State verified test conditions."),
    ("100%保证", "Remove unsupported guarantee."), ("永久有效", "State exact validity/billing boundary."),
    ("instantly", "Use measured timing from evidence."), ("guaranteed", "Remove unsupported guarantee; state concrete SLA."),
    ("zero latency", "Use measured benchmark latency."), ("10x faster", "Only state speedup multipliers present in evidence."),
)
def extract_evidence_ledger(source_text: str, source_label: str = "brief") -> EvidenceLedger:
    ledger, seen, cnt = EvidenceLedger(source_label=source_label), set(), 0
    buckets = {"percentage": ledger.percentages, "currency": ledger.currencies, "version": ledger.versions, "date": ledger.dates, "url": ledger.urls, "http_code": ledger.http_codes, "number_unit": ledger.numbers}
    def _add(kind: str, raw: str, ctx: str) -> None:
        nonlocal cnt
        norm = WS_RE.sub("", raw.strip()).lower()
        if not norm or (kind, norm) in seen:
            return
        seen.add((kind, norm))
        cnt += 1
        ledger.facts.append(EvidenceFact(fact_id=f"EV-{cnt:03d}", kind=kind, raw_value=raw.strip(), normalized=norm, context=ctx, source_label=source_label))
        if kind in buckets:
            buckets[kind].append(raw.strip())
    stripped = source_text.strip()
    if stripped.startswith(("{", "[")):
        try:
            if (isinstance((obj := json.loads(stripped)), Mapping) and isinstance(obj.get("facts"), list)
                    and all(isinstance(f, Mapping) and ("value" in f or "raw_value" in f) for f in obj["facts"])):
                for item in obj["facts"]:
                    if isinstance(item, Mapping) and (raw := str(item.get("value", item.get("raw_value", ""))).strip()):
                        _add(str(item.get("kind", "number_unit")).strip(), raw, str(item.get("context", source_label)))
                # Titles, IDs and surrounding notes are metadata, not additional source facts.
                return ledger
        except (ValueError, TypeError) as exc:
            _ = exc  # Fall back to deterministic regex extraction on bracketed prose.
    def add_match(kind: str, match: re.Match[str]) -> None:
        context = source_text[max(0, match.start() - 60):match.end() + 60].replace("\n", " ").strip()
        _add(kind, match.group(), context)

    typed_spans = []
    for kind, pat in (("url", _URL_RE), ("http_code", _HTTP_RE), ("percentage", _PCT_RE), ("currency", _CURR_RE), ("version", _VER_RE), ("date", _DATE_RE)):
        for match in pat.finditer(source_text):
            if kind in ("currency", "percentage"):
                typed_spans.append(match.span())
            add_match(kind, match)

    # A formatted amount supplies one typed fact. The same digits elsewhere can be a separate count.
    spans = iter(sorted(typed_spans))
    span = next(spans, None)
    for match in _NUM_UNIT_RE.finditer(source_text):
        while span is not None and span[1] <= match.start():
            span = next(spans, None)
        if span is None or match.end() <= span[0]:
            add_match("number_unit", match)
    return ledger
def verify_against_evidence(draft_text: str, ledger: EvidenceLedger, *, strict_provenance: bool = True, require_anchor_retention: bool = False) -> Dict[str, Any]:
    findings, unlocks = [], []
    d_led = extract_evidence_ledger(draft_text, source_label="draft")
    ev_ctx = " ".join(f.context for f in ledger.facts).lower()
    d_low = draft_text.lower()
    for term, rem in _INFLATION:
        if term.lower() in d_low and term.lower() not in ev_ctx:
            na = f"[NEED: {rem}]"
            findings.append(FactDriftFinding("claim-inflation", "blocking", f"Unsupported claim '{term}' not in EvidenceLedger.", observed=term, need_action=na))
            unlocks.append(na)
    locked_pairs: List[Tuple[str, Optional[float], str]] = [(f.kind, *_canon_pair(f.raw_value)) for f in ledger.facts]
    derived_pairs = None
    protected = {"currency", "percentage", "http_code"}
    draft_anchors = {(fact.kind, *_canon_pair(fact.raw_value)) for fact in d_led.facts if fact.kind in protected}
    missing: List[str] = []
    for fact in ledger.facts:
        if fact.kind in protected and (fact.kind, *_canon_pair(fact.raw_value)) not in draft_anchors:
            missing.append(fact.raw_value)
            findings.append(FactDriftFinding("dropped-anchor-fact", "blocking" if require_anchor_retention else "advisory", f"Locked fact '{fact.raw_value}' ({fact.kind}) absent from draft.", expected=fact.raw_value, need_action=f"[NEED: 确认是否省略已锁定事实 {fact.raw_value}]"))
    ungrounded: List[str] = []
    for df in d_led.facts:
        if df.kind not in ("percentage", "currency", "number_unit", "http_code"):
            continue
        dv, du = _canon_pair(df.raw_value)
        matched = False
        if dv is not None:
            matched = any(
                lv is not None and _units_compat(du, lu) and values_close(dv, lv)
                for _, lv, lu in locked_pairs
            )
            if not matched and du in ("x", "%"):
                if derived_pairs is None:
                    derived_pairs = _derived_ledger_quantities(ledger)
                matched = any(du == d_u and values_close(dv, d_v, rel_tol=0.03) for d_v, d_u in derived_pairs)
        else:
            matched = any(df.normalized == WS_RE.sub("", lf.raw_value).lower() for lf in ledger.facts if lf.kind == df.kind)
        if not matched:
            ungrounded.append(df.raw_value)
            na = f"[NEED: 为新增声明 '{df.raw_value}' 补充实测出处，禁止编造]"
            findings.append(FactDriftFinding("ungrounded-numeric-claim", "blocking" if strict_provenance else "review_required", f"Claim '{df.raw_value}' ({df.kind}) has no backing entry.", observed=df.raw_value, need_action=na))
            unlocks.append(na)
    blk = sum(1 for f in findings if f.severity == "blocking")
    return {"passed": blk == 0, "locked_facts_count": len(ledger.facts), "draft_facts_count": len(d_led.facts), "dropped_anchors": missing, "ungrounded_claims": ungrounded, "blocking_count": blk, "findings": [f.to_dict() for f in findings], "need_unlocks": list(dict.fromkeys(unlocks))}
def format_data_gaps_markdown(audit_result: Mapping[str, Any], title: str = "Copy Draft") -> str:
    unlocks = list(audit_result.get("need_unlocks", ()))
    hdr = f"# Data Gaps & Evidence Unlock Checklist ({title})\n\nStatus: {'READY' if audit_result.get('passed') else 'BLOCKED_ON_EVIDENCE'}\n\n"
    return hdr + ("\n".join(f"- {u}" for u in unlocks) if unlocks else "- Zero missing evidence gaps detected.") + "\n"
