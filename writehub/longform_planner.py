"""STORM multi-perspective outline curation & LongWriter AgentWrite word-budget DAG planner."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .contracts import SCHEMA_VERSION
from .evidence_lock import extract_evidence_ledger
from .registry import get_domain, route_task

WEBNOVEL_SUBGENRES: Tuple[str, ...] = (
    "urban-brainhole-system", "urban-everyday-wealth", "urban-high-martial",
    "xuanhuan-xianxia", "xuanhuan-anti-trope", "historical-court-scheme",
    "apocalypse-rule-scifi", "suspense-rules-horror", "western-fantasy-game",
    "anime-fanfic", "officialdom-business", "male-era-village",
    "modern-quick-transmigration", "angst-restraint-chase", "ancient-household-rebirth",
    "fantasy-romance", "female-era-military", "farming-business-era",
    "female-apocalypse-hoard", "sweet-campus-entertainment", "dual-male-lead",
    "general-longform-serial",
)

_DEFAULT_PERSPECTIVES: Dict[str, List[str]] = {
    "tech_security_report": ["Security Reviewer / Triage Engineer", "On-Call Maintainer", "Skeptical Auditor"],
    "wechat_article": ["First-Time Reader (Cold Open)", "Hands-On Practitioner", "Budget & Trade-Off Skeptic"],
    "ecommerce_listing": ["Budget-Conscious Buyer", "Zero-Setup Beginner Edge Check", "Fulfillment Dispute Guard"],
    "overseas_en_copy": ["Time-Poor Buyer (5s Scan)", "Technical Evaluator", "Procurement / Compliance Reviewer"],
    "open_source_launch": ["HN / GitHub First-Impression Dev", "Contributor Checking License & Deps", "Operator Testing Install"],
    "novel_male": ["Opening Hook & Immediate Pressure", "Information Asymmetry & Antagonist Cost", "Chapter Carryover Cliffhanger"],
    "novel_female": ["Close Sensory Subtext", "Relational Power Shift", "Lingering Somatic Ending"],
}


def plan_longform_document(
    prompt: str,
    *,
    domain_id: Optional[str] = None,
    target_words: int = 3000,
    evidence_text: str = "",
    perspectives: Sequence[str] = (),
) -> Dict[str, Any]:
    """Build a multi-perspective STORM + AgentWrite word-budgeted section DAG summing exactly to target_words."""
    route = route_task(prompt, explicit_domain=domain_id)
    prof = get_domain(route["domain_id"])
    budget_total = max(300, min(50000, int(target_words or prof.recommended_length_max)))

    persps = [str(p).strip() for p in perspectives if str(p).strip()]
    if not persps:
        persps = list(
            _DEFAULT_PERSPECTIVES.get(
                prof.domain_id,
                ["Context & Immediate Stakes", "Core Mechanism & Evidence", "Trade-Offs & Boundary Conditions", "Actionable Close"],
            )
        )

    ledger = extract_evidence_ledger(evidence_text, source_label="planner") if evidence_text.strip() else None
    fact_ids = [f.fact_id for f in ledger.facts] if ledger else []

    if prof.domain_id in ("novel_male", "novel_female"):
        templates = [
            ("Immediate Scene Entry & Physical Hook", 0.16, "Establish location, physical friction, and time pressure."),
            ("Complication & Cost Escalation", 0.34, "Force protagonist choice against independent antagonist motive."),
            ("Pivotal Turn (Bullet-Time Beat)", 0.34, "Slow action to concrete props, subtext, and irreversible shift."),
            ("Chapter Carryover Hook", 0.16, "Close without summary moral; leave unresolved cost or clue."),
        ]
    elif prof.domain_id == "drama_vertical":
        templates = [
            ("0-3s Visual Interrupt Hook", 0.18, "Open mid-action on physical prop or sharp line."),
            ("3-30s Confrontation & Escalation", 0.42, "Visible status turn via dialogue delta and reaction cut."),
            ("30-55s Reveal & Freeze Cliffhanger", 0.40, "Physical proof reversal leading directly into next beat."),
        ]
    else:
        templates = [
            ("Cold Lead & Concrete Stakes", 0.15, "Drop preamble; open directly with real failure cost or measured shift."),
            ("Core Mechanism & Step-by-Step Evidence", 0.38, "Walk through reproducible commands, timelines, or design splits."),
            ("Counter-Cases, Boundaries & Failure Modes", 0.30, "Address skeptical questions honestly without defensive disclaimers."),
            ("Closing Takeaway & Next Action", 0.17, "Converge cleanly to exact takeaway grounded in locked facts."),
        ]

    # Allocate exact integer word budgets summing strictly to budget_total (AgentWrite invariant)
    raw_allocs = [int(math.floor(budget_total * w)) for _, w, _ in templates]
    remainder = budget_total - sum(raw_allocs)
    for i in range(remainder):
        raw_allocs[i % len(raw_allocs)] += 1

    sections: List[Dict[str, Any]] = []
    for idx, ((title, _, role), sec_words) in enumerate(zip(templates, raw_allocs), start=1):
        assigned_facts = [fact_ids[j] for j in range(idx - 1, len(fact_ids), len(templates))] if fact_ids else []
        sections.append(
            {
                "section_id": f"S{idx}",
                "order": idx,
                "title": title,
                "word_budget": sec_words,
                "perspective_lens": persps[(idx - 1) % len(persps)],
                "purpose": role,
                "depends_on": [f"S{idx - 1}"] if idx > 1 else [],
                "assigned_fact_ids": assigned_facts,
                "anti_bloat_rule": "No recap of previous section; maintain forward information gain.",
            }
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "domain_id": prof.domain_id,
        "prompt": prompt,
        "target_words": budget_total,
        "allocated_words_sum": sum(s["word_budget"] for s in sections),
        "perspectives": persps,
        "sections": sections,
        "webnovel_subgenres_available": list(WEBNOVEL_SUBGENRES) if prof.domain_id in ("novel_male", "novel_female") else [],
        "storm_questions": [
            f"[{p}] What concrete evidence, cost, or turn does the reader need next from '{prompt[:48]}'?"
            for p in persps
        ],
    }


__all__ = ["WEBNOVEL_SUBGENRES", "plan_longform_document"]
