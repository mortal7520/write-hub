"""STORM/IMRaD/AgentWrite word-budget DAG planner for longform documents."""

from __future__ import annotations

import math
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.module_bus import invoke_capability
from ..kernel.registry import get_domain, route_task

MODULE_MANIFEST = {
    "id": "longform_planner",
    "slot": "surface",
    "version": "4.0.0",
    "capabilities": ["surface:plan_longform_document"],
    "uses_slots": [],
    "fallback": "detach_and_return_receipt",
}

WEBNOVEL_SUBGENRES: Tuple[str, ...] = (
    "urban-brainhole-system", "urban-everyday-wealth", "urban-high-martial", "xuanhuan-xianxia",
    "xuanhuan-anti-trope", "historical-court-scheme", "apocalypse-rule-scifi", "suspense-rules-horror",
    "western-fantasy-game", "anime-fanfic", "officialdom-business", "male-era-village",
    "modern-quick-transmigration", "angst-restraint-chase", "ancient-household-rebirth", "fantasy-romance",
    "female-era-military", "farming-business-era", "female-apocalypse-hoard", "sweet-campus-entertainment",
    "dual-male-lead", "general-longform-serial",
)
_PERSP = {r[0]: r[1].split(";") for ln in """
academic_paper|Peer Reviewer;Baseline Skeptic;Reproducibility Auditor
academic_thesis_zh|盲审专家（创新性）;答辩委员（统计规范）;后续研究者（可复现）
peer_review_rebuttal|Area Chair;Skeptical Reviewer #1;Methodology Reviewer #2
patent_ip_spec|Examiner (Antecedent);Prior-Art Challenger;Claim-Chart Counsel
legal_contract|Counterparty Counsel;Risk Officer;Contract Ops
gov_official|签发负责人;执行承办单位;GB/T 9704审核员
tech_security_report|Security Reviewer;On-Call Maintainer;Skeptical Auditor
wechat_article|Cold-Open Reader;Practitioner;Trade-Off Skeptic
ecommerce_listing|Budget Buyer;First-Time User;Boundary Guard
overseas_en_copy|5s Buyer Scan;Tech Evaluator;Procurement
open_source_launch|HN First-Impression Dev;License Checker;Install Tester
novel_male|Pressure Hook;Information Asymmetry;Cliffhanger
novel_female|Sensory Subtext;Power Shift;Somatic Ending
""".strip().splitlines() for r in (ln.split("|"),)}


def plan_longform_document(
    prompt: str, *, domain_id: Optional[str] = None, target_words: int = 3000, evidence_text: str = "",
    perspectives: Sequence[str] = (), calibration_spec: Optional[Mapping[str, Any]] = None,
    research_dossier: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    prof = get_domain(route_task(prompt, explicit_domain=domain_id)["domain_id"])
    budget = max(300, min(50000, int(target_words or prof.recommended_length_max)))
    persps = [str(p).strip() for p in perspectives if str(p).strip()] or list(_PERSP.get(prof.domain_id, ["Stakes", "Mechanism & Proof", "Counter-Cases", "Actionable Close"]))
    ev_eff = evidence_text.strip() or str((research_dossier or {}).get("evidence_text") or "").strip()
    led = invoke_capability("evidence_lock:extract_ledger", {"source_text": ev_eff, "source_label": "planner"}, fallback_fn=lambda: None)["result"] if ev_eff else None
    fids = [f.fact_id for f in led.facts] if led else []
    if prof.domain_id in ("academic_paper", "academic_thesis_zh"):
        tpls = [("Abstract & CARS Intro", 0.18, "Establish territory, gap, and contributions."), ("Related Work & Formulation", 0.18, "Contrast prior art cleanly with \\cite{} keys."), ("Method & Complexity", 0.30, "Objective, notation, and formal invariants."), ("Experiments & Limits", 0.34, "Baselines, ablations, CI & honest bounds.")]
    elif prof.domain_id == "patent_ip_spec":
        tpls = [("Field & Background", 0.16, "State prior-art defect without over-conceding."), ("Summary & Claims", 0.36, "Introduce every feature before '所述'/'said'."), ("Embodiments & Figures", 0.48, "Map numerals strictly to concrete components.")]
    elif prof.domain_id in ("novel_male", "novel_female"):
        tpls = [("压迫/错位开场 (Elastic)", 0.18, "前300字落入具体利益冲突或情绪裂痕，禁世界观铺垫。"), ("筹码拉扯与逼压", 0.36, "对手带真实算计施压，用动作与潜台词对话推进，禁大纲总结腔。"), ("预期违背与脆爽兑现", 0.32, "亮底牌/掀桌子或心防破口，穿插单句重锤拉开滑屏节奏。"), ("未完悬念断章", 0.14, "停在异常声响、半截狠话或新危机露头处，严禁总结升华。")]
    elif prof.domain_id in ("drama_vertical", "screenplay_stage"):
        tpls = [("0-3s Visual Open / Slug", 0.18, "Open mid-action on playable turn."), ("Status Reversal", 0.44, "Dialogue delta & reaction beats."), ("Prop Cliffhanger", 0.38, "Physical reveal pulling next scene.")]
    else:
        tpls = [("Cold Lead & Stakes", 0.15, "Drop preamble; open on real shift."), ("Mechanism & Proof", 0.38, "Reproducible commands, specs & timelines."), ("Boundaries & Counter-Cases", 0.30, "Skeptical Q&A without defensiveness."), ("Grounded Close", 0.17, "Converge on next step tied to EvidenceLedger.")]
    allocs = [int(math.floor(budget * w)) for _, w, _ in tpls]
    for i in range(budget - sum(allocs)):
        allocs[i % len(allocs)] += 1
    secs = [
        {
            "section_id": f"S{i}", "order": i, "title": t, "word_budget": w,
            "perspective_lens": persps[(i - 1) % len(persps)], "purpose": role,
            "depends_on": [f"S{i - 1}"] if i > 1 else [],
            "assigned_fact_ids": [fids[j] for j in range(i - 1, len(fids), len(tpls))] if fids else [],
            "anti_bloat_rule": "宁短勿水：张力到位立刻推进或断章，严禁为凑够字数注水过渡段。" if prof.domain_id in ("novel_male", "novel_female") else "Zero recap; advance forward information gain.",
        }
        for i, ((t, _, role), w) in enumerate(zip(tpls, allocs), start=1)
    ]
    qs = [f"[{p}] What concrete proof or turn does '{prompt[:40]}' need next?" for p in persps]
    if isinstance(research_dossier, Mapping):
        for g in (research_dossier.get("knowledge_gaps") or ())[:3]:
            qs.append(f"[Gap] Supply cited evidence resolving missing section '{g}'.")
        for c in (research_dossier.get("contradictions") or ())[:2]:
            qs.append(f"[Conflict] Reconcile {c.get('topic_metric', 'metric')} divergence ({c.get('min_value')} vs {c.get('max_value')}).")
    return {
        "schema_version": SCHEMA_VERSION, "domain_id": prof.domain_id, "prompt": prompt,
        "target_words": budget, "allocated_words_sum": sum(s["word_budget"] for s in secs),
        "perspectives": persps, "sections": secs,
        "webnovel_subgenres_available": list(WEBNOVEL_SUBGENRES) if prof.domain_id in ("novel_male", "novel_female") else [],
        "storm_questions": qs,
        "calibration_spec_id": (calibration_spec or {}).get("spec_id") or ((research_dossier or {}).get("calibration_spec") or {}).get("spec_id"),
    }


__all__ = ["MODULE_MANIFEST", "WEBNOVEL_SUBGENRES", "plan_longform_document"]
