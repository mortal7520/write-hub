"""Deletion budget, cut-log verifier & narrative quirk/glossary guard."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence

from ..kernel._cap_handlers import module_manifest
from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.fast_core import HANZI_RE, LATIN_WORD_RE, get_ir
from ..kernel.module_bus import invoke_capability
from ..kernel.registry import get_domain

MODULE_MANIFEST = module_manifest("revision_guard", "plugin", fallback="skip_in_audit")

DELETION_CAPS: Dict[str, float] = {"light": 0.15, "medium": 0.25, "heavy": 0.35}
VALID_CUT_TYPES = frozenset({"FAT", "REDUNDANT", "OVER-EXPLAIN", "GENERIC", "TELL", "CLICHE", "STRUCTURAL"})
_STOCK_RE = re.compile(r"(?:目光瞬间一凝|目光一凝|神色彻底沉冷|神色沉冷|脸色瞬间白透|脸色骤变|背脊一寸寸绷直|瞳孔微缩|瞳孔骤缩|喉结滚动|眸色一暗|呼吸一滞|下颌紧绷)")
_PILEUP_RE = re.compile(r"[\u4e00-\u9fff]{4}(?:[ \t、，]+[\u4e00-\u9fff]{4}){2,}")
_ARC_RE = re.compile(r"(?:这些天(?:他|她)一直|(?:他|她)暗中已盘算|由此可见|说到底全|不难看出|归根结底)")
_REP_RE = re.compile(r"^\s*([^\s:：=]{2,24})\s*(?:->|=>|改为|替换为)\s*([^\s:：=]{2,24})\s*$")
_BAN_RE = re.compile(r"^\s*(?:BAN|AVOID|禁用)\s*[:：]\s*(.+)$", re.IGNORECASE)


def _hanzi_count(text: str, ctx: Optional[Mapping[str, Any]] = None) -> int:
    return len(HANZI_RE.findall(get_ir(text, ctx).masked_body))


def _unit_count(text: str, ctx: Optional[Mapping[str, Any]] = None) -> int:
    clean = get_ir(text, ctx).masked_body
    hz = len(HANZI_RE.findall(clean))
    return hz if hz >= 10 else len(LATIN_WORD_RE.findall(clean))


def _fnd(rid: str, sev: str, clean: str, pos: int, msg: str, ex: str, sug: str) -> Dict[str, Any]:
    return {"rule_id": rid, "severity": sev, "line": clean[:pos].count("\n") + 1, "message": msg, "excerpt": ex, "suggestion": sug}


def check_deletion_budget(before_text: str, after_text: str, *, level: str = "medium", min_hanzi_floor: int = 0) -> Dict[str, Any]:
    lv = level.strip().lower()
    if lv not in DELETION_CAPS:
        raise ValueError(f"Unsupported revision level '{level}'; choose from {sorted(DELETION_CAPS)}")
    b_cnt, a_cnt = _unit_count(before_text), _unit_count(after_text)
    deleted = max(0, b_cnt - a_cnt)
    ratio, cap = (round(deleted / b_cnt, 4) if b_cnt > 0 else 0.0), DELETION_CAPS[lv]
    passed, reason = True, "Deletion budget and content floor satisfied."
    if b_cnt > 0 and ratio > cap:
        passed, reason = False, f"Net deletion ratio {ratio:.1%} exceeds {lv} budget cap {cap:.0%}."
    elif min_hanzi_floor > 0 and b_cnt >= min_hanzi_floor and a_cnt < min_hanzi_floor:
        passed, reason = False, f"After revision only {a_cnt} units remain, below floor {min_hanzi_floor}."
    return {
        "level": lv, "before_count": b_cnt, "after_count": a_cnt, "net_deleted": deleted,
        "net_deletion_ratio": ratio, "max_deletion_ratio": cap, "min_floor": min_hanzi_floor,
        "passed": passed, "reason": reason,
    }


def validate_cut_log(before_text: str, after_text: str, cut_log: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    verified, invalid = [], []
    for idx, entry in enumerate(cut_log):
        if not isinstance(entry, Mapping):
            continue
        q, ct = str(entry.get("quote", "")).strip(), str(entry.get("type", "")).strip().upper()
        if not q or ct not in VALID_CUT_TYPES:
            invalid.append({"index": idx, "reason": "Missing quote or invalid cut type", "entry": dict(entry)})
        elif q in before_text and q not in after_text:
            verified.append({"index": idx, "type": ct, "quote": q[:60]})
        else:
            invalid.append({"index": idx, "reason": "Quote not present in before_text or still present in after_text", "quote": q[:60]})
    return {"submitted": len(cut_log), "verified_count": len(verified), "invalid_count": len(invalid), "verified": verified, "invalid": invalid, "passed": not invalid}


def _stylometry_bus(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    def _fb() -> Dict[str, Any]:
        ir = get_ir(text, context)
        return {"metrics": {"sentence_cv": ir.metrics.get("sentence_cv", 0.0), "ai_cliche_hits": 0, "lexical_density_delta": 0.0, "char_entropy_delta": 0.0}, "findings": []}

    return invoke_capability("stylometry_v2:analyze", {"text": text, "domain_id": domain_id, "context": context}, fallback_fn=_fb)["result"]


def compare_revision_delta(
    before_text: str, after_text: str, *, domain_id: str = "general_prose_biz",
    level: str = "medium", min_hanzi_floor: int = 0, cut_log: Sequence[Mapping[str, Any]] = (),
) -> Dict[str, Any]:
    budget = check_deletion_budget(before_text, after_text, level=level, min_hanzi_floor=min_hanzi_floor)
    b_sty = _stylometry_bus(before_text, domain_id)
    a_sty = _stylometry_bus(after_text, domain_id, {"source_text": before_text, "edit_mode": True})
    bm, am = b_sty["metrics"], a_sty["metrics"]
    cv_d = round(float(am.get("sentence_cv", 0.0)) - float(bm.get("sentence_cv", 0.0)), 3)
    cl_d = int(am.get("ai_cliche_hits", 0)) - int(bm.get("ai_cliche_hits", 0))
    fd_d = len(a_sty["findings"]) - len(b_sty["findings"])
    imp, reg = [], []
    if cv_d > 0.02:
        imp.append("sentence_burstiness_cv")
    elif cv_d < -0.05:
        reg.append("sentence_burstiness_cv")
    if cl_d < 0:
        imp.append("ai_cliche_reduction")
    elif cl_d > 0:
        reg.append("ai_cliche_increase")
    if fd_d < 0:
        imp.append("stylometry_findings_reduced")
    elif fd_d > 0:
        reg.append("stylometry_findings_increased")
    cut_rep = validate_cut_log(before_text, after_text, cut_log) if cut_log else None
    return {
        "schema_version": SCHEMA_VERSION, "domain_id": domain_id,
        "passed": budget["passed"] and (cut_rep["passed"] if cut_rep is not None else True),
        "deletion_budget": budget,
        "metrics_delta": {"sentence_cv_delta": cv_d, "ai_cliche_delta": cl_d, "findings_delta": fd_d, "lexical_density_delta": am.get("lexical_density_delta", 0.0), "char_entropy_delta": am.get("char_entropy_delta", 0.0)},
        "improved_dimensions": imp, "regressed_dimensions": reg, "cut_log_report": cut_rep,
    }


def parse_glossary_entries(memories: Sequence[Any]) -> List[Dict[str, str]]:
    rules: List[Dict[str, str]] = []
    for item in memories:
        if isinstance(item, str):
            srcs = (item.strip(),)
        elif isinstance(item, Mapping):
            kind = str(item.get("kind", "")).lower()
            if kind and kind != "glossary":
                continue
            srcs = (str(item.get("title", "")).strip(), str(item.get("body", "")).strip())
        else:
            continue
        for src in srcs:
            for line in src.splitlines():
                if (m_r := _REP_RE.match(line)):
                    rules.append({"kind": "replace", "wrong": m_r.group(1), "right": m_r.group(2)})
                if (m_b := _BAN_RE.match(line)) and len(t := m_b.group(1).strip()) >= 2:
                    rules.append({"kind": "ban", "wrong": t, "right": ""})
    return rules


_SAFETY_NEG_RE = re.compile(r"(?:❌|✗|别|不要|切勿|严禁|禁止|不得|不可|禁忌|禁用|避免)")
_SAFETY_AFF_RE = re.compile(r"(?:可以|不妨|建议|放心)")


def _check_safety_conservation(before_text: str, after_text: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    after_clauses = [c.strip() for c in re.split(r"[。！？!?\n；;]+", after_text) if c.strip()]
    neg_lines = [ln.strip() for ln in before_text.splitlines() if "❌" in ln or "✗" in ln]
    for nln in neg_lines:
        core = re.sub(r"^[❌✗\s\-*•\d.、:：]+", "", nln)
        core = re.sub(r"[。！？!?；;，,\s]+$", "", core)
        hz_phrase = "".join(re.findall(r"[\u4e00-\u9fff]+", core))[:8]
        if len(hz_phrase) >= 3:
            matching_cls = [cl for cl in after_clauses if hz_phrase in cl or hz_phrase[-4:] in cl]
            if not matching_cls or any(not _SAFETY_NEG_RE.search(cl) or (_SAFETY_AFF_RE.search(cl) and not _SAFETY_NEG_RE.search(cl)) for cl in matching_cls):
                out.append(_fnd("revision-safety-negation-stripped", "blocking", after_text, max(0, after_text.find(hz_phrase[-4:])), f"Safety negation on '{core[:24]}' was stripped or inverted.", nln[:40], "Keep ❌ or explicit '不得/切勿/禁止' on the same action."))
                break
        elif ("❌" not in after_text and "✗" not in after_text) and not _SAFETY_NEG_RE.search(after_text):
            out.append(_fnd("revision-safety-negation-stripped", "blocking", after_text, 0, "Safety negation symbol (❌/✗) was stripped without preserving explicit verbal negation.", "❌", "Keep ❌ or replace with explicit '不得/切勿/禁止'."))
            break
    if ("及时就医" in before_text or "立即就医" in before_text) and ("就医" not in after_text):
        out.append(_fnd("revision-clinical-escalation-dropped", "blocking", after_text, 0, "Critical clinical escalation notice ('及时就医') was deleted during revision.", "及时就医", "Restore the clinical escalation line."))
    before_cls = [c.strip() for c in re.split(r"[。！？!?\n；;]+", before_text) if c.strip()]
    hedged_subjs = {t for cl in before_cls if re.search(r"(?:可能|或许|有助于)", cl) and not re.search(r"(?:必然|一定能|100%|彻底根治)", cl) for t in re.findall(r"[\u4e00-\u9fff]{2,4}", re.sub(r"(?:可能|或许|有助于).*", "", cl))}
    for acl in after_clauses:
        if re.search(r"(?:必然|一定能|100%有效|彻底根治)", acl):
            if not hedged_subjs or any(hs in acl for hs in hedged_subjs) or "100%有效" in acl or "彻底根治" in acl:
                if acl not in before_cls and (any(hs in acl for hs in hedged_subjs) or "100%有效" in acl or "彻底根治" in acl):
                    out.append(_fnd("revision-claim-strength-inflated", "blocking", after_text, max(0, after_text.find(acl)), "Revision inflated hedged claim ('可能/有助于') into absolute certainty.", acl[:48], "Preserve original epistemic claim strength."))
                    break
    return out


def audit_revision_and_quirks(text: str, domain_id: str = "general_prose_biz", context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    ctx = context or {}
    prof, ir = get_domain(domain_id), get_ir(text, ctx)
    clean, findings = ir.masked_body, []
    is_fic = prof.register in ("fiction_cold", "fiction_angst")
    stock = list(_STOCK_RE.finditer(clean)) if is_fic else []
    pile = list(_PILEUP_RE.finditer(clean)) if is_fic else []
    arc = list(_ARC_RE.finditer(clean)) if is_fic else []
    if len(stock) >= 3:
        findings.append({"rule_id": "revision-webnovel-stock-tells", "severity": "review_required" if len(stock) >= 4 else "advisory", "line": ir.line_at(stock[0].start(), "body"), "message": f"Repeated stock tells ({len(stock)} hits).", "excerpt": stock[0].group(0), "suggestion": "Use physical action."})
    if len(pile) >= 4:
        findings.append({"rule_id": "revision-four-char-pileup", "severity": "advisory", "line": ir.line_at(pile[0].start(), "body"), "message": f"4-char idiom pileups ({len(pile)} hits).", "excerpt": pile[0].group(0)[:48], "suggestion": "Use concrete action."})
    if arc:
        findings.append(_fnd("revision-arc-summary-telling", "review_required", clean, arc[0].start(), "Explanatory arc telling in fiction.", arc[0].group(0), "Show through action."))
    before_text = str(ctx.get("before_text") or ctx.get("source_text") or "").strip()
    b_res = None
    if before_text:
        b_res = check_deletion_budget(before_text, text, level=str(ctx.get("revision_level", "medium")), min_hanzi_floor=int(ctx.get("min_hanzi_floor", 0) or 0))
        if not b_res["passed"]:
            findings.append(_fnd("revision-deletion-budget-exceeded", "blocking", clean, 0, b_res["reason"], f"{b_res['before_count']} -> {b_res['after_count']}", "Restore trimmed details."))
        findings.extend(_check_safety_conservation(before_text, text))
    if isinstance((gm := ctx.get("glossary_memories")), Sequence):
        for r in parse_glossary_entries(gm):
            if (pos := clean.find(w := r["wrong"])) >= 0:
                findings.append(_fnd("glossary-term-violation", "review_required", clean, pos, f"Non-canonical term '{w}'.", w, f"Use '{r['right']}'." if r["right"] else f"Remove '{w}'."))
    blocking = sum(1 for f in findings if f["severity"] == "blocking")
    return {
        "schema_version": SCHEMA_VERSION, "plugin": "revision_guard", "domain_id": prof.domain_id,
        "passed": blocking == 0, "blocking_count": blocking, "findings": findings, "deletion_budget": b_res,
        "metrics": {"stock_tell_hits": len(stock), "four_char_pileups": len(pile), "arc_summary_hits": len(arc), "hanzi_count": _hanzi_count(text, ctx) if is_fic or before_text else int(ir.metrics.get("hanzi_count", len(ir.hanzi))), "sentence_count": ir.metrics.get("sentence_count", 0)},
    }


def evaluate_revision_pair(
    before_text: str, after_text: str, *, domain_id: str = "novel_male",
    budget: str = "medium", cut_log: Sequence[Mapping[str, Any]] = (), glossary: Sequence[Any] = (),
) -> Dict[str, Any]:
    delta = compare_revision_delta(before_text, after_text, domain_id=domain_id, level=budget, cut_log=cut_log)
    quirks = audit_revision_and_quirks(after_text, domain_id=domain_id, context={"before_text": before_text, "revision_level": budget, "glossary_memories": list(glossary)})
    return {
        "schema_version": SCHEMA_VERSION, "plugin": "revision_guard", "domain_id": quirks["domain_id"],
        "passed": delta["passed"] and quirks["passed"], "blocking_count": quirks["blocking_count"],
        "deletion_budget": delta["deletion_budget"], "cut_log_report": delta["cut_log_report"],
        "metrics_delta": delta["metrics_delta"], "improved_dimensions": delta["improved_dimensions"],
        "regressed_dimensions": delta["regressed_dimensions"], "findings": quirks["findings"], "metrics": quirks["metrics"],
    }


def run_plugin_audit(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    return audit_revision_and_quirks(text, domain_id=domain_id, context=context)


__all__ = [
    "DELETION_CAPS", "MODULE_MANIFEST", "VALID_CUT_TYPES", "audit_revision_and_quirks",
    "check_deletion_budget", "compare_revision_delta", "evaluate_revision_pair",
    "parse_glossary_entries", "run_plugin_audit", "validate_cut_log",
]
