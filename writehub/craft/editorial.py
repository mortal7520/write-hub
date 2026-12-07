"""Master human editorial playbooks (with legal negation guard), Reverse De-Spin, DF-QuAD math & hostile reviewer."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence

from ..core.doc import compile_safe_user_regex, parse_document
from ..core.manifest import is_module_enabled

_LEGAL_NEG_RE = re.compile(r"(?:不得|禁止|不承担|排除|非|无|\b(?:not|no|never|without|exclude[sd]?|shall\s+not|no\s+longer)\b)[^.;,。；，]{0,18}$", re.I)
_LEGAL_RULES: Sequence[Dict[str, Any]] = (
    {"clause": "liability_cap", "red": (r"\bunlimited\s+liability\b", r"无限(?:连带)?责任"), "amber": (r"24\s+months?\s+of\s+fees", r"两倍合同总额"), "fallback": "liability capped at 12 months of fees paid", "rationale": "Cap direct liability at 12 months of fees."},
    {"clause": "payment_terms", "red": (r"\bNet\s*(?:90|120)\b", r"(?:90|120)\s*(?:days|天内付款)"), "amber": (r"\bNet\s*60\b", r"60\s*(?:days|天内付款)"), "fallback": "Net 30 days from receipt of undisputed invoice", "rationale": "Standard cashflow fallback is Net 30."},
    {"clause": "unilateral_change", "red": (r"\bsole\s+discretion\b", r"最终解释权", r"单方(?:随时)?修改"), "amber": (r"提前\s*[1-5]\s*日通知",), "fallback": "mutual written consent with 30 days prior written notice", "rationale": "Require mutual written consent for changes."},
    {"clause": "auto_renewal", "red": (r"automatically\s+renew\s+for\s+(?:additional\s+)?(?:2|3)\s+years", r"自动续期(?:两年|三年)"), "amber": (r"automatically\s+renew", r"自动续期"), "fallback": "renew only upon mutual written confirmation 30 days prior", "rationale": "Avoid silent multi-year lock-in."},
)

_ACTION_TITLE_RE = re.compile(r"(?:\d+(?:\.\d+)?\s*(?:%|％|倍|x|万|亿|ms|s)|提升|降低|减少|增长|驱动|决定|导致|需要|应该|砍掉|替代|高于|低于|\b(?:drives?|cuts?|reduces?|increases?|grows?|exceeds?|lags?|requires?|must|should|replaces?|delivers?|saves?)\b)", re.I)
_LABEL_ONLY_RE = re.compile(r"^(?:市场概览|背景介绍|营收分析|数据总结|方案设计|附录|目录|overview|background|summary|appendix)$", re.I)
_PLURAL_SRC_RE = re.compile(r"(?:\bsources\s+(?:say|said|familiar|close)\b|多位?消息人士|知情人士们)", re.I)
_SENSITIVE_RE = re.compile(r"(?:违法|造假|抄袭|裁员|破产|亏损|侵权|涉案|fraud|illegal|layoff|bankrupt|breach|lawsuit)", re.I)
_NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|％|倍|万|亿|元|美元|\$|ms|s|小时|天|年|million|billion|x\b)", re.I)
_SPIN_RE = re.compile(r"(?:颠覆性|史无前例|行业唯一|全面领先|完美解决|必将|绝对|revolutionary|game-?changing|unprecedented|guaranteed|best-in-class|100%\s+safe)", re.I)
_OMIT_RE = re.compile(r"(?:最终解释权|视情况而定|原则上|保留随时|at our sole discretion|subject to change without notice|up to \d+%)", re.I)

_HOSTILE_PROBES: Dict[str, List[Dict[str, str]]] = {
    "reviewer2": [
        {"id": "r2_baseline", "cue": r"(?:baseline|基线|对比|vs\.?\s+\w+)", "q": "Missing named strongest baseline comparison."},
        {"id": "r2_ablation", "cue": r"(?:ablation|消融|控制变量|without\s+\w+)", "q": "Missing ablation isolating which mechanism drives the gain."},
        {"id": "r2_sample_ci", "cue": r"(?:n\s*=|样本|置信区间|标准差|stdev|p\s*<|runs?)", "q": "Missing sample size, variance, or repeated runs."},
        {"id": "r2_failure", "cue": r"(?:局限|边界|失败案例|不适用|limitation|failure|fails?\s+when|trade-?off)", "q": "Missing failure modes and scope boundaries."},
    ],
    "hostile_legal": [
        {"id": "leg_cap", "cue": r"(?:cap|上限|最高赔偿|capped\s+at|\d+\s+months)", "q": "Monetary liability cap unspecified."},
        {"id": "leg_termination", "cue": r"(?:终止|解除|termination|notice|提前\d+天)", "q": "Termination rights and notice window unspecified."},
        {"id": "leg_ip", "cue": r"(?:知识产权|著作权|归属|intellectual\s+property|ownership|license)", "q": "IP ownership and license scope ambiguous."},
        {"id": "leg_venue", "cue": r"(?:管辖|仲裁|适用法律|governing\s+law|jurisdiction|arbitration)", "q": "Governing law and venue omitted."},
    ],
    "skeptical_exec": [
        {"id": "exec_owner_date", "cue": r"(?:负责人|owner|DRI|Q[1-4]|202\d-\d{2}|deadline)", "q": "Missing named DRI owner and concrete date."},
        {"id": "exec_cost", "cue": r"(?:成本|预算|人天|cost|budget|ROI|不做|out\s+of\s+scope)", "q": "Missing explicit cost and opportunity cost."},
        {"id": "exec_kill", "cue": r"(?:止损|回滚|退出|rollback|kill\s+switch|stop\s+criteria)", "q": "Missing measurable rollback or kill-switch criteria."},
        {"id": "exec_risk", "cue": r"(?:风险|预案|缓解|risk|mitigation|fallback)", "q": "Top execution risks and mitigations omitted."},
    ],
}


def run_editorial_playbook(text: str, playbook: str, *, spec: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Run one of 5 human editorial playbooks (Amazon PR/FAQ, McKinsey Ghost Deck, PM Scope Lock, Controlled Explosion, Legal)."""
    if not is_module_enabled("craft.editorial"):
        return {"ok": True, "status": "detached", "passed": True, "findings": []}
    pb = (playbook or "").strip().lower()
    src = text or ""
    fnds: List[Dict[str, Any]] = []

    if pb == "amazon_prfaq":
        ir = parse_document(src)
        lines = [ln.strip() for ln in ir.masked_raw[ir.body_start :].splitlines() if ln.strip()]
        bullets = sum(1 for ln in lines if re.match(r"^(?:[-*•]|\d+[.)、])\s+", ln))
        ratio = round(bullets / max(1, len(lines)), 3)
        if ratio > 0.45 and len(lines) >= 6:
            fnds.append({"code": "prfaq-bullet-heavy", "severity": "review_required", "message": f"Bullet ratio {ratio:.0%} > 45%; write full narrative sentences."})
        if not re.search(r"(?:external\s+faq|客户常见问题|外部\s*faq)", src, re.I):
            fnds.append({"code": "prfaq-missing-external-faq", "severity": "review_required", "message": "Missing External FAQ (customer objections)."})
        if not re.search(r"(?:internal\s+faq|内部风险|内部\s*faq)", src, re.I):
            fnds.append({"code": "prfaq-missing-internal-faq", "severity": "review_required", "message": "Missing Internal FAQ (delivery/cost/risk)."})
        return {"ok": True, "playbook": pb, "passed": not fnds, "metrics": {"bullet_ratio": ratio}, "findings": fnds}

    if pb == "mckinsey_ghost_deck":
        slides = [(idx, m.group(2).strip()) for idx, ln in enumerate(src.splitlines(), 1) if (m := re.match(r"^(#{1,3})\s+(.+)$", ln.strip()))]
        for ln_no, title in slides:
            if _LABEL_ONLY_RE.match(title) or not _ACTION_TITLE_RE.search(title):
                fnds.append({"code": "ghost-deck-non-action-title", "severity": "review_required", "line": ln_no, "message": f"Heading '{title}' is a label, not an action conclusion."})
        return {"ok": True, "playbook": pb, "passed": not fnds, "storyline": [t for _, t in slides], "findings": fnds}

    if pb == "pm_scope_lock":
        sp = spec or {}
        if not (re.search(r"(?:本期要做|in[\s-]*scope|需求范围)", src, re.I) or sp.get("in_scope")):
            fnds.append({"code": "pm-missing-in-scope", "severity": "blocking", "message": "Missing explicit In-Scope section."})
        if not (re.search(r"(?:本期不做|out[\s-]*of[\s-]*scope|non[\s-]*goals?)", src, re.I) or sp.get("out_of_scope")):
            fnds.append({"code": "pm-missing-out-of-scope", "severity": "blocking", "message": "Missing explicit Out-of-Scope boundary."})
        body_no_out = re.sub(r"(?is)(?:##\s*(?:本期不做|out[\s-]*of[\s-]*scope|non[\s-]*goals?)[\s\S]*?)(?=\n##\s|\Z)", "", src)
        for item in (sp.get("out_of_scope") or ()):
            tok = str(item).strip()
            if len(tok) >= 2 and tok in body_no_out:
                fnds.append({"code": "pm-out-of-scope-leak", "severity": "blocking", "message": f"Out-of-scope item '{tok}' leaked into main body."})
        return {"ok": True, "playbook": pb, "passed": not any(f["severity"] == "blocking" for f in fnds), "findings": fnds}

    if pb == "controlled_explosion":
        urls = set(re.findall(r"https?://\S+", src))
        checks: List[Dict[str, Any]] = []
        for idx, ln in enumerate(src.splitlines(), 1):
            s = ln.strip()
            if not s or s.startswith("```"):
                continue
            if (m := _NUM_RE.search(s)):
                checks.append({"line": idx, "kind": "numeric", "match": m.group(0)})
            if (m := _SENSITIVE_RE.search(s)):
                fnds.append({"code": "controlled-explosion-sensitive", "severity": "review_required", "line": idx, "message": f"High-risk allegation '{m.group(0)}' requires pre-pub primary check."})
            if _PLURAL_SRC_RE.search(s) and len(urls) < 2:
                fnds.append({"code": "reuters-plural-single-source", "severity": "review_required", "line": idx, "message": "Plural attribution ('sources/多位消息人士') with <2 independent URLs."})
        return {"ok": True, "playbook": pb, "passed": not any(f["severity"] == "blocking" for f in fnds), "checklist": checks[:30], "findings": fnds}

    if pb == "legal_playbook":
        custom_rules = (spec or {}).get("rules")
        rules = list(custom_rules or _LEGAL_RULES)
        scan_src = src[:65536] if custom_rules else src
        triage, edits = [], []
        for r in rules:
            tier, span = "green", ""
            for tk, key in (("red", "red"), ("amber", "amber")):
                if tier != "green":
                    break
                for pat in (r.get(key) or ()):
                    rx = compile_safe_user_regex(str(pat), re.I) if custom_rules else re.compile(str(pat), re.I)
                    for m in rx.finditer(scan_src):
                        win = scan_src[max(0, m.start() - 24) : m.start()]
                        if _LEGAL_NEG_RE.search(win):
                            continue  # Negated clause (e.g. "shall NOT have unlimited liability")
                        tier, span = tk, m.group(0)
                        break
                    if tier != "green":
                        break
            triage.append({"clause": r["clause"], "tier": tier, "matched": span, "fallback": r.get("fallback", "")})
            if tier in ("red", "amber"):
                sev = "blocking" if tier == "red" else "review_required"
                fnds.append({"code": f"legal-{tier}-{r['clause']}", "severity": sev, "match": span, "message": f"[{tier.upper()}] {r['clause']}: {r.get('rationale', '')}"})
                if r.get("fallback"):
                    edits.append({"target": span, "replacement": r["fallback"], "rule_id": f"{tier}:{r['clause']}", "comment": r.get("rationale", "")})
        return {"ok": True, "playbook": pb, "passed": not any(t["tier"] == "red" for t in triage), "triage": triage, "redline_edits": edits, "findings": fnds}

    raise KeyError(f"Unknown playbook '{playbook}'.")


def analyze_de_spin(text: str) -> Dict[str, Any]:
    """Reverse forensic reader: separate concrete numeric commitments from hype spin & omissions."""
    sents = [s.strip() for s in re.split(r"[。！？!?\n]+", text or "") if len(s.strip()) >= 6]
    commitments, unbacked, omissions = [], [], []
    for s in sents:
        has_num = bool(_NUM_RE.search(s))
        if has_num and not _SPIN_RE.search(s):
            commitments.append(s[:120])
        if _SPIN_RE.search(s) and not has_num:
            unbacked.append(s[:120])
        if _OMIT_RE.search(s):
            omissions.append(s[:120])
    pushback = []
    if unbacked:
        pushback.append(f"针对夸大表述“{unbacked[0][:40]}”，具体基线与失败边界是什么？")
    if omissions:
        pushback.append(f"条款“{omissions[0][:40]}”留有单方解释空间，能否写成明确书面触发条件？")
    if not commitments:
        pushback.append("全文缺少可验收的量化指标、截止时间或违约后果。")
    return {"ok": True, "commitments": commitments[:10], "unbacked_promises": unbacked[:10], "omissions": omissions[:10], "pushback_questions": pushback}


def evaluate_dfquad(
    nodes: Sequence[Mapping[str, Any]],
    edges: Sequence[Mapping[str, Any]],
    *,
    iterations: int = 8,
) -> Dict[str, Any]:
    """Neuro-Symbolic DF-QuAD gradual argumentation solver (arXiv:2603.02858).

    Propagates base scores b in [0,1] across support/attack edges via F(v) = 1 - prod(1 - s_i)
    and C(b, va, vs) = b - b*|va-vs| if va > vs else b + (1-b)*|vs-va|.
    """
    base: Dict[str, float] = {str(n["id"]): max(0.0, min(1.0, float(n.get("base_score", 0.5)))) for n in nodes}
    scores = dict(base)
    sup_in: Dict[str, List[str]] = {nid: [] for nid in base}
    att_in: Dict[str, List[str]] = {nid: [] for nid in base}
    for e in edges:
        src, dst, rel = str(e["from"]), str(e["to"]), str(e.get("relation", "support")).lower()
        if src in base and dst in base:
            if rel in ("attack", "undercut", "rebut"):
                att_in[dst].append(src)
            else:
                sup_in[dst].append(src)

    def _agg(vals: List[float]) -> float:
        prod = 1.0
        for v in vals:
            prod *= (1.0 - max(0.0, min(1.0, v)))
        return 1.0 - prod

    for _ in range(max(1, iterations)):
        nxt: Dict[str, float] = {}
        for nid, b in base.items():
            va = _agg([scores[s] for s in att_in[nid]])
            vs = _agg([scores[s] for s in sup_in[nid]])
            if va > vs:
                nxt[nid] = round(b - b * (va - vs), 4)
            elif vs > va:
                nxt[nid] = round(b + (1.0 - b) * (vs - va), 4)
            else:
                nxt[nid] = round(b, 4)
        scores = nxt

    weak = [nid for nid, sc in scores.items() if sc < 0.45]
    return {"ok": True, "semantics": "DF-QuAD", "scores": scores, "weak_nodes": weak, "passed": len(weak) == 0}


def run_hostile_review(text: str, *, persona: str = "reviewer2", use_local_llm: bool = False) -> Dict[str, Any]:
    """Calibrated single-skeptical-reader checklist with optional loopback local-LLM semantic critique."""
    p = (persona or "reviewer2").strip().lower()
    if p not in _HOSTILE_PROBES:
        raise ValueError(f"Unsupported persona '{persona}'. Choose: {', '.join(_HOSTILE_PROBES)}")
    src = text or ""
    objections = [
        {"id": pr["id"], "question": pr["q"]}
        for pr in _HOSTILE_PROBES[p]
        if not re.search(pr["cue"], src, re.I)
    ]
    mode = "structural_heuristic"
    llm_note = ""
    if use_local_llm:
        from ..engines.media_gpu import call_local_llm
        resp = call_local_llm(f"Critique this draft as a sharp {p}. Return 3 concise concrete objections:\n\n{src[:6000]}", system="You are an adversarial editorial reviewer.")
        if resp.get("ok") and resp.get("content"):
            mode = "local_llm+structural"
            llm_note = str(resp["content"])
    return {
        "ok": True,
        "mode": mode,
        "persona": p,
        "probes_checked": len(_HOSTILE_PROBES[p]),
        "passed": len(objections) == 0,
        "open_objections": objections,
        "local_llm_critique": llm_note,
    }


_EQ_MORAL_CLOSER_RE = re.compile(r"(?:总的来说|归根结底|总而言之|综上所述|由此可见|in\s+conclusion|ultimately,\s+the\s+future|it\s+reminds\s+us\s+that|testament\s+to\s+the\s+power\s+of)", re.I)
_EQ_PURPLE_RE = re.compile(r"(?:tapestry\s+of|symphony\s+of|beacon\s+of|labyrinth\s+of|delve\s+into|unwavering\s+commitment|璀璨的明珠|波澜壮阔的画卷|交织成一幅)", re.I)
_EQ_TELL_RE = re.compile(r"(?:felt\s+a\s+surge\s+of\s+(?:anger|sadness|joy|fear)|was\s+overwhelmed\s+with\s+emotion|心里涌起一阵难以言喻的|感到无比的愤怒和悲伤)", re.I)


def audit_eq_slop(text: str) -> Dict[str, Any]:
    """EQ-Bench v3 negative anti-slop rubric + Arena-Hard style-control bloat detector (skips code/frontmatter)."""
    ir = parse_document(text or "")
    src = ir.masked_raw[ir.body_start :].strip()
    findings: List[Dict[str, Any]] = []
    tail = src[-320:] if len(src) > 320 else src
    if (m := _EQ_MORAL_CLOSER_RE.search(tail)):
        findings.append({"code": "eq-incongruent-moral-closer", "severity": "review_required", "match": m.group(0), "message": "Ending uses tidy moralizing / summary-wrap cliché (EQ-Bench v3)."})
    for m in _EQ_PURPLE_RE.finditer(src):
        findings.append({"code": "eq-purple-prose", "severity": "review_required", "match": m.group(0), "message": f"Purple-prose cliché '{m.group(0)}' detected."})
    for m in _EQ_TELL_RE.finditer(src):
        findings.append({"code": "eq-tell-dont-show", "severity": "advisory", "match": m.group(0), "message": f"Abstract tell-don't-show emotion phrasing '{m.group(0)}'."})
    lines = [ln for ln in src.splitlines() if ln.strip()]
    md_heavy = sum(1 for ln in lines if re.match(r"^(?:[-*#]|\d+\.)\s+", ln.strip()))
    if len(lines) >= 10 and (md_heavy / len(lines)) > 0.65:
        findings.append({"code": "style-control-markdown-bloat", "severity": "advisory", "message": f"Heading/bullet density {md_heavy}/{len(lines)} (>65%) triggers Arena-Hard style-control bloat."})
    return {"ok": True, "passed": not any(f["severity"] == "review_required" for f in findings), "findings_count": len(findings), "findings": findings[:30]}


def build_prewrite_plan(topic: str, *, target_words: int = 3000, perspectives: int = 3) -> Dict[str, Any]:
    """STORM/Co-STORM + LongWriter + WriteHERE pre-write planner with word budgets & [RETRIEVE:]/[REASON:] slots."""
    t = (topic or "Untitled Topic").strip()
    tw = max(400, int(target_words))
    roles = ["Primary Practitioner", "Hostile Skeptic / Auditor", "Adjacent Industry Operator", "End-User / Regulator"][: max(2, min(4, int(perspectives)))]
    questions = [
        {"perspective": r, "questions": [f"What concrete failure mode or bottleneck defines '{t}' from a {r} view?", f"What primary metric or counter-example invalidates naive advice on '{t}'?"]}
        for r in roles
    ]
    sec_specs = [
        ("1. Thesis & Concrete Stakes", 0.15, f"[RETRIEVE: baseline metrics and failure case for {t}]"),
        ("2. Mechanism & Evidence", 0.35, f"[RETRIEVE: primary source data and benchmark numbers for {t}]"),
        ("3. Trade-Offs & Hostile Objections", 0.25, f"[REASON: strongest counter-argument and failure boundary for {t}]"),
        ("4. Actionable Playbook & Verification", 0.25, f"[REASON: concrete step-by-step acceptance criteria for {t}]"),
    ]
    sections = [{"heading": h, "word_budget": int(round(tw * w)), "marker": m} for h, w, m in sec_specs]
    md = f"# {t}\n\n" + "\n\n".join(f"## {s['heading']} (~{s['word_budget']} words)\n\n{s['marker']}" for s in sections) + "\n"
    return {"ok": True, "topic": t, "target_words": tw, "perspectives": questions, "sections": sections, "outline_markdown": md}


def compare_drafts_style_controlled(draft_a: str, draft_b: str, *, evidence_text: str = "") -> Dict[str, Any]:
    """Arena-Hard-v2.0 Style-Controlled + WritingBench 5-dimension comparator (strips length & bullet bloat bias)."""
    ev_nums = set(_NUM_RE.findall(evidence_text or ""))

    def _score(txt: str) -> Dict[str, Any]:
        ir = parse_document(txt or "")
        slop = audit_eq_slop(txt or "")
        nums = set(_NUM_RE.findall(txt or ""))
        fact_s = round(100.0 * len(nums & ev_nums) / max(1, len(ev_nums)), 1) if ev_nums else (85.0 if nums else 60.0)
        clean_s = max(0.0, 100.0 - 25.0 * sum(1 for f in slop["findings"] if f["severity"] == "review_required") - 10.0 * sum(1 for f in slop["findings"] if f["severity"] == "advisory"))
        cv = float(ir.metrics["sentence_cv"])
        rhythm_s = round(min(100.0, 55.0 + cv * 95.0), 1)
        lines = [ln.strip() for ln in ir.masked_raw[ir.body_start :].splitlines() if ln.strip()]
        md_ratio = sum(1 for ln in lines if re.match(r"^(?:[-*#]|\d+\.)\s+", ln)) / max(1, len(lines))
        style_ctrl_pen = round(max(0.0, (md_ratio - 0.55) * 40.0), 1)
        density_s = round(min(100.0, len(nums) * 14.0 + 40.0), 1)
        total = round((fact_s * 0.35 + clean_s * 0.25 + rhythm_s * 0.2 + density_s * 0.2) - style_ctrl_pen, 2)
        return {"total": total, "fact_fidelity": fact_s, "anti_slop": clean_s, "rhythm": rhythm_s, "info_density": density_s, "style_control_penalty": style_ctrl_pen, "chars": len(txt or "")}

    sa, sb = _score(draft_a), _score(draft_b)
    winner = "A" if sa["total"] > sb["total"] else ("B" if sb["total"] > sa["total"] else "tie")
    return {"ok": True, "methodology": "Arena-Hard-v2.0+WritingBench", "winner": winner, "margin": round(abs(sa["total"] - sb["total"]), 2), "draft_a": sa, "draft_b": sb}


__all__ = ["analyze_de_spin", "audit_eq_slop", "build_prewrite_plan", "compare_drafts_style_controlled", "evaluate_dfquad", "run_editorial_playbook", "run_hostile_review"]
