"""Detachable guard preventing unmeasured assignment-prompt targets from silently becoming asserted facts."""

from __future__ import annotations

import re
from itertools import chain
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from ..kernel._cap_handlers import module_manifest
from ..kernel._quant import QUANTITY_RE, canonicalize_unit, parse_number_float, values_close
from ..kernel.contracts import EvidenceLedger, SCHEMA_VERSION
from ..kernel.fast_core import DocumentIR, parse_doc

MODULE_MANIFEST = module_manifest("provenance_boundary", "plugin", fallback="skip_in_audit")

_SENTENCE_END = re.compile(r"[。！？!?；;\n]+|(?<!\d)\.(?!\d)")
_CLAUSE_RE = re.compile(r"[^,，]+")
_NEED_RE = re.compile(r"\[NEED:[^\]]*\]", re.I)
_URL_RE = re.compile(r"https?://\S+", re.I)
_VER_DATE_RE = re.compile(
    r"\bv\d+(?:\.\d+)+\b|\b\d+\.\d+\.\d+(?:\.\d+)*\b|\b(?:19|20)\d{2}[-/.]\d{1,2}(?:[-/.]\d{1,2})?\b|\bport\s+\d{2,5}\b",
    re.I,
)
_BUDGET_RE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:字|词|words?\b|chars?\b|characters?\b)|第\s*\d+\s*[章节回集篇页]",
    re.I,
)
_ZH_PCT_RE = re.compile(r"百分之\s*([零〇一二两三四五六七八九十百点\d.]+)")
_EXTRA_QUANT_RE = re.compile(
    r"(?<![A-Za-z0-9_./\-−])([+\-−])?\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(?!\.\d)\s*"
    r"(％|percent\b|pct\b|×|times\b|hours?\b|minutes?\b|seconds?\b|days?\b)",
    re.I,
)
_EXTRA_UNITS: Dict[str, Tuple[str, float]] = {
    "％": ("%", 1.0), "percent": ("%", 1.0), "pct": ("%", 1.0),
    "×": ("x", 1.0), "times": ("x", 1.0),
    "hour": ("ms", 3_600_000.0), "hours": ("ms", 3_600_000.0),
    "minute": ("ms", 60_000.0), "minutes": ("ms", 60_000.0),
    "second": ("ms", 1000.0), "seconds": ("ms", 1000.0),
    "day": ("days", 1.0), "days": ("days", 1.0),
}
_HEDGE_RE = re.compile(
    r"目标|假设|假如|如果|计划|争取|希望|预计|设想|初衷|期待|能否|是否|可能|或许|未必|不保证|"
    r"尚未|还没|未测|未验证|未经测试|并非|并不|不能|没有|未能|待测|待验证|"
    r"\b(?:aims?|goals?|targets?|hypothes(?:is|ize)|hypothetical|if|suppose|might|could|may|"
    r"plan(?:s|ned)? to|hopes? to|untested|unverified|not yet (?:measured|tested|verified|benchmarked)|"
    r"whether|cannot)\b|^\s*(?:can|does|will|could)\s+(?:it|this|we|you)\b",
    re.I,
)
_TRAIL_CAVEAT_RE = re.compile(
    r"(?:但|不过|只是|然而|目前|暂时|\b(?:but|though|although|however|yet|still)\b)"
    r"[^。！？!?；;\n]{0,36}(?:尚未|还没|未测|未验证|不保证|待测|待验证|没做对照|"
    r"\b(?:untested|unverified|not yet (?:measured|tested|verified|benchmarked)|no benchmark|hasn't been)\b)",
    re.I,
)
_ASSERT_OVERRIDE_RE = re.compile(
    r"实际|实测|结果|最终|\b(?:actually|in practice|measured|benchmarked|in fact)\b",
    re.I,
)
_ZH_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_TRACKED_UNITS = frozenset({"%", "x", "ms", "mb", "hz", "cny", "usd", "eur", "gbp", "days"})


def _zh_num_to_float(token: str) -> Optional[float]:
    t = token.strip()
    if not t:
        return None
    try:
        return float(t)
    except ValueError as exc:
        _ = exc
    int_s, _, dec_s = t.partition("点")
    total, cur = 0, 0
    for ch in int_s:
        if ch in _ZH_DIGITS:
            cur = _ZH_DIGITS[ch]
        elif ch == "十":
            total += (cur or 1) * 10
            cur = 0
        elif ch == "百":
            total += (cur or 1) * 100
            cur = 0
        else:
            return None
    val = float(total + cur)
    if dec_s:
        frac = "".join(str(_ZH_DIGITS[c]) for c in dec_s if c in _ZH_DIGITS)
        if len(frac) != len(dec_s):
            return None
        val += float("0." + frac)
    return val


def _mask_non_claims(text: str) -> str:
    s = _NEED_RE.sub(" ", text)
    s = _URL_RE.sub(" ", s)
    s = _VER_DATE_RE.sub(" ", s)
    return _BUDGET_RE.sub(" ", s)


def _extract_quantities(text: str) -> List[Tuple[str, float, str]]:
    cleaned = _mask_non_claims(text)
    out: List[Tuple[str, float, str]] = []
    seen: Set[Tuple[str, float]] = set()
    for zm in _ZH_PCT_RE.finditer(cleaned):
        if (val := _zh_num_to_float(zm.group(1))) is not None:
            sig = ("%", round(val, 6))
            if sig not in seen:
                seen.add(sig)
                out.append(("%", sig[1], zm.group(0)))
    for em in _EXTRA_QUANT_RE.finditer(cleaned):
        sgn, ip, dp, u_raw = em.group(1) or "", em.group(2), em.group(3) or "", em.group(4).lower()
        b_unit, factor = _EXTRA_UNITS[u_raw]
        c_val = round(parse_number_float(ip, dp, "", sgn) * factor, 6)
        sig = (b_unit, c_val)
        if sig not in seen:
            seen.add(sig)
            out.append((b_unit, c_val, em.group(0).strip()))
    for qm in QUANTITY_RE.finditer(cleaned):
        sgn, sym, ip, dp, mag, unit = (
            qm.group(1) or "", qm.group(2) or "", qm.group(3),
            qm.group(4) or "", qm.group(5) or "", qm.group(6) or "",
        )
        if not sym and not unit:
            continue
        b_unit, factor = canonicalize_unit(sym, unit)
        if b_unit not in _TRACKED_UNITS:
            continue
        c_val = round(parse_number_float(ip, dp, mag, sgn) * factor, 6)
        sig = (b_unit, c_val)
        if sig not in seen:
            seen.add(sig)
            out.append((b_unit, c_val, qm.group(0).strip()))
    return out


def _is_supported(unit: str, value: float, evidence_quants: Sequence[Tuple[str, float]]) -> bool:
    return any(eu == unit and values_close(value, ev, rel_tol=0.01) for eu, ev in evidence_quants)


def _iter_asserted_clauses(body: str) -> List[Tuple[int, str]]:
    clauses: List[Tuple[int, str]] = []
    start = 0
    for boundary in chain(_SENTENCE_END.finditer(body), (None,)):
        end = boundary.start() if boundary else len(body)
        sentence = body[start:end]
        offset = start
        start = boundary.end() if boundary else end
        if not sentence.strip():
            continue
        if boundary and any(mark in boundary.group(0) for mark in "?？"):
            continue
        if _TRAIL_CAVEAT_RE.search(sentence):
            continue
        prior_hedged = False
        for cm in _CLAUSE_RE.finditer(sentence):
            raw_c = cm.group(0)
            stripped = raw_c.strip()
            if not stripped:
                continue
            if _HEDGE_RE.search(stripped):
                prior_hedged = True
                continue
            if prior_hedged and not _ASSERT_OVERRIDE_RE.search(stripped):
                continue
            lead = len(raw_c) - len(raw_c.lstrip())
            clauses.append((offset + cm.start() + lead, stripped))
    return clauses


def _extract_vetted_evidence(evidence_text: str, evidence_ledger: Optional[EvidenceLedger]) -> List[Tuple[str, float]]:
    chunks: List[str] = []
    if evidence_text.strip():
        chunks.append(parse_doc(evidence_text).masked_body)
    elif evidence_ledger is not None:
        for f in evidence_ledger.facts:
            ctx = f.context if f.raw_value in f.context else f"{f.raw_value} {f.context}"
            chunks.append(ctx)
    quants: List[Tuple[str, float]] = []
    for chunk in chunks:
        for _, clause in _iter_asserted_clauses(chunk):
            for u, v, _ in _extract_quantities(clause):
                quants.append((u, v))
    return quants


def check_provenance_boundary(
    draft_text: str,
    *,
    assignment_prompt: str = "",
    evidence_text: str = "",
    evidence_ledger: Optional[EvidenceLedger] = None,
    domain_id: str = "general_prose_biz",
    strict_provenance: bool = True,
    doc_ir: Optional[DocumentIR] = None,
) -> Dict[str, Any]:
    _ = domain_id
    prompt = (assignment_prompt or "").strip()
    if not prompt:
        return {
            "schema_version": SCHEMA_VERSION, "plugin": "provenance_boundary",
            "passed": True, "skipped": True, "skipped_reason": "no_assignment_prompt",
            "findings": [], "need_unlocks": [], "ungrounded_claims": [],
            "metrics": {"prompt_targets_checked": 0, "ungrounded_prompt_targets": 0},
        }
    prompt_quants = _extract_quantities(prompt)
    if not prompt_quants:
        return {
            "schema_version": SCHEMA_VERSION, "plugin": "provenance_boundary",
            "passed": True, "skipped": True, "skipped_reason": "no_quantified_prompt_targets",
            "findings": [], "need_unlocks": [], "ungrounded_claims": [],
            "metrics": {"prompt_targets_checked": 0, "ungrounded_prompt_targets": 0},
        }
    ev_quants = _extract_vetted_evidence(evidence_text or "", evidence_ledger)
    unmeasured_targets = [(u, v, raw) for u, v, raw in prompt_quants if not _is_supported(u, v, ev_quants)]
    if not unmeasured_targets:
        return {
            "schema_version": SCHEMA_VERSION, "plugin": "provenance_boundary",
            "passed": True, "skipped": False,
            "findings": [], "need_unlocks": [], "ungrounded_claims": [],
            "metrics": {"prompt_targets_checked": len(prompt_quants), "ungrounded_prompt_targets": 0},
        }
    ir = doc_ir if (doc_ir is not None and doc_ir.raw == draft_text) else parse_doc(draft_text)
    sev = "blocking" if strict_provenance else "review_required"
    findings: List[Dict[str, Any]] = []
    need_unlocks: List[str] = []
    ungrounded_claims: List[str] = []
    for pos, clause in _iter_asserted_clauses(ir.masked_body):
        clause_quants = _extract_quantities(clause)
        if not clause_quants:
            continue
        hit = next(
            (
                raw
                for cu, cv, raw in clause_quants
                if any(tu == cu and values_close(cv, tv, rel_tol=0.01) for tu, tv, _ in unmeasured_targets)
            ),
            None,
        )
        if hit is None:
            continue
        line = ir.line_at(pos, "body")
        if re.search(r"[\u4e00-\u9fff]", clause):
            action = f"「{clause[:60]}」中的 {hit} 仅出现在写作要求里，所供材料并未实测验证。请补充对照测试数据，或改写为未验证目标/删去。"
        else:
            action = f'"{clause[:60]}" asserts {hit} from the assignment prompt without measured evidence. Add measured data, hedge as an untested goal, or remove it.'
        findings.append({
            "code": "prompt-target-asserted-as-fact",
            "rule_id": "prompt-target-asserted-as-fact",
            "severity": sev,
            "line": line,
            "observed": clause[:80],
            "message": action,
            "need_action": action,
            "suggestion": action,
        })
        need_unlocks.append(action)
        ungrounded_claims.append(clause[:80])
    return {
        "schema_version": SCHEMA_VERSION,
        "plugin": "provenance_boundary",
        "passed": not (strict_provenance and bool(findings)),
        "skipped": False,
        "findings": findings,
        "need_unlocks": need_unlocks,
        "ungrounded_claims": ungrounded_claims,
        "metrics": {
            "prompt_targets_checked": len(prompt_quants),
            "ungrounded_prompt_targets": len(findings),
        },
    }


def run_plugin_audit(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    ctx = context or {}
    return check_provenance_boundary(
        text,
        assignment_prompt=str(ctx.get("assignment_prompt") or ctx.get("prompt") or ""),
        evidence_text=str(ctx.get("evidence_text") or ""),
        evidence_ledger=ctx.get("evidence_ledger"),
        domain_id=domain_id,
        strict_provenance=bool(ctx.get("strict_provenance", True)),
        doc_ir=ctx.get("_doc_ir"),
    )


__all__ = ["MODULE_MANIFEST", "check_provenance_boundary", "run_plugin_audit"]
