"""CJK/EN anti-translationese & defensive hedging guard."""

from __future__ import annotations
import re
from typing import Any, Dict, List, Mapping, Optional
from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.fast_core import HANZI_RE, get_ir, mk_fnd
from ..kernel.registry import get_domain

MODULE_MANIFEST = {
    "id": "translationese_guard",
    "slot": "plugin",
    "version": "4.0.0",
    "capabilities": ['translationese_guard:audit'],
    "uses_slots": [],
    "fallback": "skip_in_audit",
}

_DE_CHAIN_RE = re.compile(r"([\u4e00-\u9fff]{7,})的([\u4e00-\u9fff]{7,})的([\u4e00-\u9fff]{4,})")
_COMPOUND_OK = ("的安全边界", "的可用性", "的高可用", "的可观测性", "的可维护性", "的稳定性")
_NOMINAL_RE = re.compile(r"(进行|予以|加以)了?([\u4e00-\u9fff]{2,6})(?:的?(?:处理|操作|探讨|剖析|分析))?")
_SAFE_FORMAL = ("进行安全评估", "进行评估", "予以处置", "进行取证", "进行单元测试", "进行回归测试", "进行脱敏", "予以驳回", "加以区分")
_DOUBLE_PASSIVE_RE = re.compile(r"被[^，。！？\n]{1,18}所[\u4e00-\u9fff]{1,6}")
_PRONOUN_RE = re.compile(r"(?:他们|她们|它们)")
_DEF_ZH_RE = re.compile(r"(?:需要(?:特别)?(?:说明|强调|指出)的是[^。！？\n]{0,24}(?:并不|并非|不能)|当然[^，。！？\n]{0,10}(?:并不意味着|不能一概而论)|(?:不要误会|请勿误解)[，,]?我并不是说)")
_DEF_EN_RE = re.compile(r"\b(?:it is important to note that this does not|results may vary depending on|don't get me wrong,\s*i(?:'m| am) not saying|while this is true,\s*it should be noted that)\b", re.I)
_FORMAL_REGS = frozenset({"formal_prose", "en_clinical", "academic_scholarly", "academic_zh", "legal_normative", "official_document", "patent_claims", "clinical_health"})
def audit_translationese(text: str, domain_id: str = "general_prose_biz", context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    prof, ir = get_domain(domain_id), get_ir(text, context)
    clean, findings = ir.masked_body, []
    is_frm = prof.register in _FORMAL_REGS
    hz = int(ir.metrics.get("hanzi_count", len(ir.hanzi)))
    scale = max(1.0, hz / 1000.0)
    ln = lambda pos: ir.line_at(max(0, pos), "clean")
    de_n = nom_n = 0
    if clean.count("的") >= 2:
        for m in _DE_CHAIN_RE.finditer(clean):
            if any((s := m.group(0)).endswith(sfx) for sfx in _COMPOUND_OK):
                continue
            de_n += 1
            if de_n == 1:
                findings.append(mk_fnd("translationese-de-chain", "advisory" if is_frm else "review_required", ln(m.start()), "Long stacked '的' modifier chain reads like translationese.", s[:64], "Split pre-modifiers into short subject-verb clauses."))
    if not is_frm and ("进行" in clean or "予以" in clean or "加以" in clean):
        for m in _NOMINAL_RE.finditer(clean):
            if any((ph := m.group(0)).startswith(ok) or ok in ph for ok in _SAFE_FORMAL):
                continue
            nom_n += 1
            if nom_n == 1:
                findings.append(mk_fnd("translationese-light-verb-pad", "advisory", ln(m.start()), f"Reducible light-verb nominalization '{ph}'.", ph, f"Use direct verb '{m.group(2)}' instead of '{m.group(1)}...'."))
    dp = list(_DOUBLE_PASSIVE_RE.finditer(clean)) if ("被" in clean and "所" in clean) else []
    if dp:
        findings.append(mk_fnd("translationese-double-passive", "review_required", ln(dp[0].start()), "Calque double passive ('被...所') detected.", dp[0].group(0)[:60], "Rewrite in active voice or drop '所'."))
    dz = list(_DEF_ZH_RE.finditer(clean)) if any(w in clean for w in ("并不", "并非", "不能", "误会", "误解")) else []
    ml = ir.masked_low or clean.lower()
    de = list(_DEF_EN_RE.finditer(clean)) if ("note" in ml or "vary" in ml or "wrong" in ml) else []
    dt = len(dz) + len(de)
    if dt:
        fm = dz[0] if dz else de[0]
        findings.append(mk_fnd("over-defensive-disclaimer", "review_required" if dt >= 2 else "advisory", ln(fm.start()), "Over-defensive claim-then-disclaim hedging weakens conviction.", fm.group(0)[:72], "State scope/boundary once up front."))
    pr = list(_PRONOUN_RE.finditer(clean)) if "们" in clean else []
    pr_1k = round(len(pr) / scale, 2)
    if hz >= 180 and pr_1k > 28.0:
        findings.append(mk_fnd("translationese-pronoun-bloat", "advisory", ln(pr[0].start()), f"Over-explicit plural pronoun frequency ({pr_1k}/1k Hanzi).", pr[0].group(0), "Omit redundant pronouns when subject is clear."))
    return {"schema_version": SCHEMA_VERSION, "plugin": "translationese_guard", "passed": not any(f["severity"] == "blocking" for f in findings), "findings": findings, "metrics": {"de_chain_hits": de_n, "reducible_nominalizations": nom_n, "double_passive_hits": len(dp), "pronoun_per_1k": pr_1k, "defensive_hedging_hits": dt}}
def run_plugin_audit(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    return audit_translationese(text, domain_id=domain_id, context=context)
__all__ = ["audit_translationese", "run_plugin_audit"]
