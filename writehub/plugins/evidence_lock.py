"""EvidenceLedger extractor & fact-drift verifier."""

from __future__ import annotations
import json
import re
from typing import Any, Dict, List, Mapping, Set, Tuple
from ..kernel.contracts import EvidenceFact, EvidenceLedger, FactDriftFinding
from ..kernel.fast_core import WS_RE

MODULE_MANIFEST = {
    "id": "evidence_lock",
    "slot": "plugin",
    "version": "4.0.0",
    "capabilities": ['evidence_lock:extract_ledger', 'evidence_lock:verify', 'evidence_lock:gaps_markdown'],
    "uses_slots": [],
    "fallback": "skip_in_audit",
}

_PCT_RE = re.compile(r"\d+(?:\.\d+)?%")
_CURR_RE = re.compile(r"(?:[¥$€£]\s*\d+(?:\.\d+)?|\d+(?:\.\d+)?\s*(?:元|美元|USD|RMB|CNY))", re.I)
_VER_RE = re.compile(r"\bv?\d+\.\d+(?:\.\d+)?\b", re.I)
_NUM_UNIT_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:ms|s|sec|min|h|hr|GB|MB|KB|TB|px|fps|LUFS|scripts?|tests?|files?|modules?|chapters?|items?|cards?|slides?|pages?|endpoints?|bugs?|cases?)\b|\d+(?:\.\d+)?\s*(?:秒|分钟|小时|天|个月|年|字|个文件|个脚本|个模块|个测试|项测试|张图|张卡片|项|页|章|篇|集|倍|次|条|行)", re.I)
_DATE_RE = re.compile(r"\b(?:19|20)\d{2}(?:[-/.]\d{1,2}(?:[-/.]\d{1,2})?)?\b")
_URL_RE = re.compile(r"https?://[^\s)>\]\"']+")
_HTTP_RE = re.compile(r"\bHTTP\s*[1-5]\d{2}\b", re.I)
_DIGITS_RE = re.compile(r"\d+(?:\.\d+)?")
_UALIAS = {"sec": "s", "secs": "s", "hr": "h", "hrs": "h", "script": "scripts", "个脚本": "scripts", "file": "files", "个文件": "files", "module": "modules", "个模块": "modules", "test": "tests", "个测试": "tests", "项测试": "tests", "项单测": "tests", "item": "items", "项": "items", "bug": "bugs", "case": "cases", "card": "cards", "张图": "cards", "张卡片": "cards", "slide": "slides", "page": "pages", "chapter": "chapters", "endpoint": "endpoints"}
def _canon_val(kind: str, norm: str) -> str:
    if kind == "currency":
        if (m := re.match(r"^[¥](.+)|^(.+?)(?:元|rmb|cny)$", norm)):
            return "cny:" + (m.group(1) or m.group(2))
        if (m := re.match(r"^[$](.+)|^(.+?)(?:usd|美元)$", norm)):
            return "usd:" + (m.group(1) or m.group(2))
    if kind == "number_unit" and (m := re.match(r"^(\d+(?:\.\d+)?)(.+)$", norm)):
        return m.group(1) + _UALIAS.get(m.group(2), m.group(2))
    return norm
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
            if isinstance((obj := json.loads(stripped)), Mapping):
                for item in obj.get("facts", ()):
                    if isinstance(item, Mapping) and (raw := str(item.get("value", item.get("raw_value", ""))).strip()):
                        _add(str(item.get("kind", "number_unit")).strip(), raw, str(item.get("context", source_label)))
        except (ValueError, TypeError) as exc:
            _ = exc  # Fall back to deterministic regex extraction on bracketed prose.
    for kind, pat in (("url", _URL_RE), ("http_code", _HTTP_RE), ("percentage", _PCT_RE), ("currency", _CURR_RE), ("version", _VER_RE), ("date", _DATE_RE), ("number_unit", _NUM_UNIT_RE)):
        for m in pat.finditer(source_text):
            _add(kind, m.group(0), source_text[max(0, m.start() - 24) : min(len(source_text), m.end() + 24)].replace("\n", " ").strip())
    return ledger
def verify_against_evidence(draft_text: str, ledger: EvidenceLedger, *, strict_provenance: bool = True, require_anchor_retention: bool = False) -> Dict[str, Any]:
    findings, unlocks = [], []
    d_norm = WS_RE.sub("", draft_text).lower()
    d_led = extract_evidence_ledger(draft_text, source_label="draft")
    ev_ctx = " ".join(f.context for f in ledger.facts).lower()
    d_low = draft_text.lower()
    for term, rem in _INFLATION:
        if term.lower() in d_low and term.lower() not in ev_ctx:
            na = f"[NEED: {rem}]"
            findings.append(FactDriftFinding("claim-inflation", "blocking", f"Unsupported claim '{term}' not in EvidenceLedger.", observed=term, need_action=na))
            unlocks.append(na)
    locked_k: Dict[str, Set[str]] = {}
    for f in ledger.facts:
        locked_k.setdefault(f.kind, set()).add(_canon_val(f.kind, f.normalized))
    d_canons = {_canon_val(df.kind, df.normalized) for df in d_led.facts if df.kind == "currency"}
    missing: List[str] = []
    for fact in ledger.facts:
        if fact.kind not in ("currency", "percentage", "http_code"):
            continue
        dm = _DIGITS_RE.search(fact.normalized)
        if fact.normalized not in d_norm and not (fact.kind == "currency" and (_canon_val("currency", fact.normalized) in d_canons or (dm is not None and dm.group(0) in d_norm))):
            missing.append(fact.raw_value)
            findings.append(FactDriftFinding("dropped-anchor-fact", "blocking" if require_anchor_retention else "advisory", f"Locked fact '{fact.raw_value}' ({fact.kind}) absent from draft.", expected=fact.raw_value, need_action=f"[NEED: 确认是否省略已锁定事实 {fact.raw_value}]"))
    ungrounded: List[str] = []
    for df in d_led.facts:
        if df.kind not in ("percentage", "currency", "number_unit", "http_code"):
            continue
        if _canon_val(df.kind, df.normalized) not in locked_k.get(df.kind, set()):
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
