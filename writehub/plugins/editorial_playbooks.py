"""Master human editorial playbooks (Amazon, McKinsey, PM, New Yorker, Legal) & reverse de-spin."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence

from ..kernel._cap_handlers import module_manifest
from ..kernel.fast_core import get_ir, mk_fnd

MODULE_MANIFEST = module_manifest("editorial_playbooks", "plugin", fallback="detach_and_return_receipt")

_DEFAULT_LEGAL_RULES: Sequence[Dict[str, Any]] = (
    {
        "clause_type": "liability_cap",
        "red_patterns": (r"\bunlimited\s+liability\b", r"无限(?:连带)?责任", r"liability\s+shall\s+be\s+unlimited"),
        "amber_patterns": (r"24\s+months?\s+of\s+fees", r"两倍合同总额"),
        "fallback": "liability capped at 12 months of fees paid under this Agreement",
        "rationale": "Cap direct liability at 12 months of fees and exclude indirect/consequential damages.",
    },
    {
        "clause_type": "payment_terms",
        "red_patterns": (r"\bNet\s*(?:90|120)\b", r"(?:90|120)\s*(?:days|天内付款)"),
        "amber_patterns": (r"\bNet\s*60\b", r"60\s*(?:days|天内付款)"),
        "fallback": "Net 30 days from receipt of undisputed invoice",
        "rationale": "Standard commercial cashflow fallback is Net 30.",
    },
    {
        "clause_type": "unilateral_change",
        "red_patterns": (r"\bsole\s+discretion\b", r"最终解释权", r"单方(?:随时)?修改(?:本协议|条款)"),
        "amber_patterns": (r"提前\s*[1-5]\s*日通知",),
        "fallback": "mutual written consent with at least 30 days prior written notice",
        "rationale": "Replace unilateral modification rights with mutual written consent.",
    },
    {
        "clause_type": "auto_renewal",
        "red_patterns": (r"automatically\s+renew\s+for\s+(?:additional\s+)?(?:2|3)\s+years", r"自动续期(?:两年|三年)"),
        "amber_patterns": (r"automatically\s+renew", r"自动续期"),
        "fallback": "renew only upon mutual written confirmation 30 days prior to expiration",
        "rationale": "Avoid silent multi-year lock-in renewals.",
    },
)

_ACTION_VERB_RE = re.compile(
    r"(?:\d+(?:\.\d+)?\s*(?:%|％|倍|x|万|亿|ms|s)|"
    r"提升|降低|减少|增长|驱动|决定|导致|需要|应该|砍掉|替代|占|高于|低于|超过|落后|"
    r"\b(?:drives?|cuts?|reduces?|increases?|grows?|exceeds?|lags?|requires?|must|should|replaces?|outperforms?|delivers?|saves?)\b)",
    re.I,
)
_LABEL_ONLY_RE = re.compile(r"^(?:市场概览|背景介绍|营收分析|数据总结|方案设计|附录|目录|overview|background|summary|appendix|revenue by \w+|market analysis)$", re.I)
_PLURAL_SOURCE_RE = re.compile(r"(?:\bsources\s+(?:say|said|familiar|close)\b|多位?消息人士|知情人士们|据知情人士透露)", re.I)
_SENSITIVE_CLAIM_RE = re.compile(r"(?:违法|造假|抄袭|裁员|破产|亏损|侵权|涉案|fraud|illegal|layoff|bankrupt|plagiar|breach|lawsuit)", re.I)
_NUM_CLAIM_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|％|倍|万|亿|元|美元|\$|ms|s|小时|天|年|million|billion|x\b)", re.I)
_FRAMING_SPIN_RE = re.compile(r"(?:颠覆性|史无前例|行业唯一|全面领先|完美解决|必将|绝对|毫不夸张|revolutionary|game-?changing|unprecedented|guaranteed|best-in-class|100%\s+safe)", re.I)
_CAUSAL_SPIN_RE = re.compile(r"(?:因此必然|毫无疑问证明|直接决定了|唯一原因|proves beyond doubt|guarantees that|inevitably leads to)", re.I)
_OMISSION_RE = re.compile(r"(?:最终解释权|视情况而定|原则上|不排除|保留随时|at our sole discretion|subject to change without notice|up to \d+%)", re.I)


def _run_amazon_prfaq(text: str) -> Dict[str, Any]:
    ir = get_ir(text)
    lines = [ln.strip() for ln in ir.masked_body.splitlines() if ln.strip()]
    bullets = sum(1 for ln in lines if re.match(r"^(?:[-*•]|\d+[.)、])\s+", ln))
    prose_lines = max(1, len(lines))
    bullet_ratio = round(bullets / prose_lines, 3)
    low = text.lower()
    fnds: List[Dict[str, Any]] = []
    if bullet_ratio > 0.45 and len(lines) >= 6:
        fnds.append(mk_fnd("prfaq-bullet-heavy", "review_required", 1, f"项目符号行占比 {bullet_ratio:.0%} > 45%；亚马逊 6-Pager 要求完整叙述句以暴露逻辑漏洞。", lines[0][:56], "把关键论点改成完整主谓宾句子，仅在明细清单处用列表。"))
    if not re.search(r"(?:external\s+faq|客户常见问题|外部\s*faq|客户会问)", low):
        fnds.append(mk_fnd("prfaq-missing-external-faq", "review_required", 1, "缺少 External FAQ（客户视角质疑：价格、迁移成本、边界与最坏情况）。", "", "补充 3-5 个真实客户最尖锐的异议问答。"))
    if not re.search(r"(?:internal\s+faq|内部风险|内部\s*faq|单位经济|研发周期|风险与依赖)", low):
        fnds.append(mk_fnd("prfaq-missing-internal-faq", "review_required", 1, "缺少 Internal FAQ（团队内部风险：工期、成本/毛利、依赖项与失败预案）。", "", "补充内部风险与投入产出问答。"))
    if not re.search(r"[“\"「][^”\"」]{12,}[”\"」]", text):
        fnds.append(mk_fnd("prfaq-missing-customer-quote", "advisory", 1, "未检测到客户引语（用客户的大白话而非内部黑话描述价值）。", "", "加一段模拟真实客户的直接引语，检验价值主张是否说人话。"))
    if int(ir.metrics.get("hanzi_count", 0)) > 5500 or int(ir.metrics.get("word_count", 0)) > 3600:
        fnds.append(mk_fnd("prfaq-over-6page-budget", "advisory", 1, "篇幅超出 6 页纸硬上限（约 3,000 英文词 / 5,000 中文字），建议砍掉次要功能。", "", "聚焦核心问题，把次要细节移入附录。"))
    return {"playbook": "amazon_prfaq", "passed": not any(f["severity"] in ("blocking", "review_required") for f in fnds), "metrics": {"bullet_ratio": bullet_ratio, "lines": len(lines)}, "findings": fnds}


def _run_mckinsey_ghost_deck(text: str) -> Dict[str, Any]:
    slides: List[Dict[str, Any]] = []
    cur_t, cur_ln, cur_body = "", 1, []
    for idx, raw in enumerate(text.splitlines(), start=1):
        m = re.match(r"^(#{1,3})\s+(.+)$", raw.strip())
        if m:
            if cur_t:
                slides.append({"title": cur_t, "line": cur_ln, "body": "\n".join(cur_body).strip()})
            cur_t, cur_ln, cur_body = m.group(2).strip(), idx, []
        else:
            cur_body.append(raw)
    if cur_t:
        slides.append({"title": cur_t, "line": cur_ln, "body": "\n".join(cur_body).strip()})
    fnds: List[Dict[str, Any]] = []
    storyline: List[str] = []
    weak_titles = 0
    for sl in slides:
        t = sl["title"]
        storyline.append(t)
        is_label = bool(_LABEL_ONLY_RE.match(t)) or (len(t) <= 8 and not _ACTION_VERB_RE.search(t))
        if is_label or not _ACTION_VERB_RE.search(t):
            weak_titles += 1
            fnds.append(mk_fnd("ghost-deck-non-action-title", "review_required", sl["line"], f"标题 '{t}' 是静态标签而非行动结论句（Action Title）。", t[:60], "改成一句带主语+动词/数字的完整结论，使连读所有标题即可听完整个论证。"))
        if not sl["body"]:
            fnds.append(mk_fnd("ghost-deck-missing-evidence-sticker", "advisory", sl["line"], f"页 '{t}' 缺少正文证据或图表占位说明（Sticker）。", t[:60], "注明该页需要哪张图表或哪组数据来证明标题结论。"))
    if len(slides) < 2:
        fnds.append(mk_fnd("ghost-deck-too-few-slides", "advisory", 1, "未检测到多页结构（至少需要 2 个 ## 结论标题构成横向逻辑链）。", "", "用 ## 写出每页完整结论句标题。"))
    return {"playbook": "mckinsey_ghost_deck", "passed": not any(f["severity"] in ("blocking", "review_required") for f in fnds), "horizontal_storyline": storyline, "metrics": {"slides_count": len(slides), "weak_titles": weak_titles}, "findings": fnds}


def _run_pm_scope_lock(text: str, spec: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    sp = spec or {}
    fnds: List[Dict[str, Any]] = []
    has_in = bool(re.search(r"(?:本期要做|in[\s-]*scope|需求范围|本次包含)", text, re.I)) or bool(sp.get("in_scope"))
    has_out = bool(re.search(r"(?:本期不做|out[\s-]*of[\s-]*scope|明确不做|不包含|non[\s-]*goals?)", text, re.I)) or bool(sp.get("out_of_scope"))
    has_ac = bool(re.search(r"(?:验收标准|acceptance\s+criteria|完成定义|测试通过条件)", text, re.I))
    if not has_in:
        fnds.append(mk_fnd("pm-missing-in-scope", "blocking", 1, "缺少明确的'本期要做（In-Scope）'范围声明。", "", "开头显式列出本期交付项。"))
    if not has_out:
        fnds.append(mk_fnd("pm-missing-out-of-scope", "blocking", 1, "缺少明确的'本期不做（Out-of-Scope）'边界，极易导致研发返工与需求蔓延。", "", "显式列出本期明确不做的 2-5 项边界。"))
    if not has_ac:
        fnds.append(mk_fnd("pm-missing-acceptance-criteria", "review_required", 1, "缺少可验证的验收标准（Acceptance Criteria）。", "", "为每个核心需求补上可测的通过条件。"))
    body_without_out = re.sub(r"(?is)(?:##\s*(?:本期不做|out[\s-]*of[\s-]*scope|non[\s-]*goals?)[\s\S]*?)(?=\n##\s|\Z)", "", text)
    for item in (sp.get("out_of_scope") or ()):
        tok = str(item).strip()
        if len(tok) >= 2 and tok in body_without_out:
            fnds.append(mk_fnd("pm-out-of-scope-leak", "blocking", 1, f"正文在非排除区提及了明确标记为'本期不做'的项目：'{tok}'。", tok, "从本期功能设计中移除，避免研发误实现。"))
    return {"playbook": "pm_scope_lock", "passed": not any(f["severity"] == "blocking" for f in fnds), "metrics": {"has_in_scope": has_in, "has_out_of_scope": has_out, "has_ac": has_ac}, "findings": fnds}


def _run_controlled_explosion(text: str) -> Dict[str, Any]:
    checklist: List[Dict[str, Any]] = []
    fnds: List[Dict[str, Any]] = []
    urls = re.findall(r"https?://\S+", text)
    for idx, raw in enumerate(text.splitlines(), start=1):
        s = raw.strip()
        if not s or s.startswith("```"):
            continue
        if (m := _NUM_CLAIM_RE.search(s)):
            checklist.append({"line": idx, "kind": "numeric_claim", "excerpt": s[:90], "check": f"核对一手原表/原文档中的 '{m.group(0)}' 与统计口径。"})
        if (m := _SENSITIVE_CLAIM_RE.search(s)):
            checklist.append({"line": idx, "kind": "sensitive_allegation", "excerpt": s[:90], "check": f"发前可控引爆：对 '{m.group(0)}' 向当事人或一手记录复核并留存书面回应。"})
            fnds.append(mk_fnd("controlled-explosion-sensitive", "review_required", idx, f"高风险/敏感断言 '{m.group(0)}' 需在发稿前完成一手复核。", s[:70], "核对一手原件或向涉及方发前求证。"))
        if _PLURAL_SOURCE_RE.search(s) and len(set(urls)) < 2:
            fnds.append(mk_fnd("reuters-plural-single-source", "review_required", idx, "正文使用了复数信源表述（如'多位消息人士/sources'），但全文独立出处不足 2 个。", s[:70], "若仅有一位信源请如实改为单数，或补齐第二个独立信源。"))
    return {"playbook": "controlled_explosion", "passed": not any(f["severity"] == "blocking" for f in fnds), "verification_checklist": checklist[:30], "metrics": {"checks_count": len(checklist), "urls_count": len(set(urls))}, "findings": fnds}


def _run_legal_playbook(text: str, spec: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    rules = list((spec or {}).get("rules") or _DEFAULT_LEGAL_RULES)
    triage: List[Dict[str, Any]] = []
    edits: List[Dict[str, Any]] = []
    fnds: List[Dict[str, Any]] = []
    for r in rules:
        ctype = str(r.get("clause_type", "clause"))
        fallback = str(r.get("fallback", ""))
        rationale = str(r.get("rationale", ""))
        matched_tier = "green"
        matched_span = ""
        for pat in (r.get("red_patterns") or ()):
            if (m := re.search(str(pat), text, re.I)):
                matched_tier, matched_span = "red", m.group(0)
                break
        if matched_tier == "green":
            for pat in (r.get("amber_patterns") or ()):
                if (m := re.search(str(pat), text, re.I)):
                    matched_tier, matched_span = "amber", m.group(0)
                    break
        triage.append({"clause_type": ctype, "tier": matched_tier, "matched": matched_span, "fallback": fallback, "rationale": rationale})
        if matched_tier in ("red", "amber"):
            sev = "blocking" if matched_tier == "red" else "review_required"
            fnds.append(mk_fnd(f"legal-{matched_tier}-{ctype}", sev, 1, f"[{matched_tier.upper()}] 条款 '{ctype}' 命中 '{matched_span}'：{rationale}", matched_span, f"建议替换为：{fallback}"))
            if fallback:
                edits.append({"target": matched_span, "replacement": fallback, "rule_id": f"{matched_tier}:{ctype}", "comment": rationale})
    return {"playbook": "legal_playbook", "passed": not any(t["tier"] == "red" for t in triage), "triage": triage, "redline_edits": edits, "findings": fnds}


def run_editorial_playbook(text: str, playbook: str, *, spec: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Run one of 5 battle-tested human editorial playbooks."""
    pb = (playbook or "").strip().lower()
    if pb == "amazon_prfaq":
        return _run_amazon_prfaq(text)
    if pb == "mckinsey_ghost_deck":
        return _run_mckinsey_ghost_deck(text)
    if pb == "pm_scope_lock":
        return _run_pm_scope_lock(text, spec)
    if pb == "controlled_explosion":
        return _run_controlled_explosion(text)
    if pb == "legal_playbook":
        return _run_legal_playbook(text, spec)
    raise KeyError(f"Unknown editorial playbook '{playbook}'. Valid: amazon_prfaq, mckinsey_ghost_deck, pm_scope_lock, controlled_explosion, legal_playbook")


def analyze_de_spin(incoming_text: str) -> Dict[str, Any]:
    """Reverse forensic reader: strip rhetoric fluff and surface commitments, hype, omissions & pushback."""
    sents = [s.strip() for s in re.split(r"[。！？!?\n]+", incoming_text or "") if len(s.strip()) >= 6]
    commitments, unbacked, omissions, framing, causal = [], [], [], [], []
    for s in sents:
        has_num = bool(_NUM_CLAIM_RE.search(s))
        if has_num and not _FRAMING_SPIN_RE.search(s):
            commitments.append(s[:120])
        if _FRAMING_SPIN_RE.search(s):
            framing.append(s[:120])
            if not has_num:
                unbacked.append(s[:120])
        if _CAUSAL_SPIN_RE.search(s):
            causal.append(s[:120])
        if _OMISSION_RE.search(s):
            omissions.append(s[:120])
    pushback: List[str] = []
    if unbacked:
        pushback.append(f"针对夸大表述“{unbacked[0][:40]}”，具体的测试基线、样本量和失败边界是什么？")
    if omissions:
        pushback.append(f"条款/表述“{omissions[0][:40]}”留有单方解释空间，能否写成明确书面触发条件？")
    if causal:
        pushback.append(f"因果断言“{causal[0][:40]}”是否排除了其他混淆因素？")
    if not commitments:
        pushback.append("全文缺少可验收的量化交付标准、截止时间或违约后果，建议要求补充书面指标。")
    return {
        "ok": True,
        "concrete_commitments": commitments[:10],
        "unbacked_promises": unbacked[:10],
        "hidden_assumptions_and_omissions": omissions[:10],
        "manipulation_tiers": {
            "framing_spin": framing[:8],
            "causal_distortion": causal[:8],
            "omission_smuggling": omissions[:8],
        },
        "pushback_questions": pushback,
    }


__all__ = ["MODULE_MANIFEST", "analyze_de_spin", "run_editorial_playbook"]
