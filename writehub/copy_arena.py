"""14-module persuasion funnel compiler, 5-slide visual copy deck, and Bradley-Terry variant arena."""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .compliance_guard import run_plugin_audit as run_compliance_audit
from .contracts import SCHEMA_VERSION
from .degeneration_guard import audit_degeneration
from .evidence_lock import extract_evidence_ledger, verify_against_evidence
from .rule_engine import compute_text_metrics, lint_text
from .translationese_guard import audit_translationese

AWARENESS_STAGES: Dict[str, str] = {
    "unaware": "Lead with relatable daily friction scene before naming the mechanism.",
    "problem_aware": "Quantify wasted hours/rework cost first, then show concrete tool path.",
    "solution_aware": "Compare alternatives honestly via Cognitive Contrast + workflow proof.",
    "product_aware": "Show exact file inventory, boundaries, and tested outputs upfront.",
    "most_aware": "Skip education; lead directly with exact SKU bundle, compatibility, and fulfillment.",
}

FUNNEL_MODULES_14: Tuple[Dict[str, str], ...] = (
    {"id": "friend_chat_title", "stage": "hook", "rule": "Conversational 'you' + everyday situation without clickbait."},
    {"id": "practical_tip_title", "stage": "hook", "rule": "Specific bottleneck + concrete tested workaround."},
    {"id": "news_editorial_title", "stage": "hook", "rule": "Release version / empirical shift lead without hype adjectives."},
    {"id": "sensory_occupation", "stage": "desire", "rule": "Show concrete screen, log, or file output readers can picture."},
    {"id": "pain_consequence", "stage": "desire", "rule": "State the real time/rework failure avoided in plain terms."},
    {"id": "cognitive_contrast", "stage": "desire", "rule": "Contrast fragile workaround vs deterministic pipeline side-by-side."},
    {"id": "usage_scenario", "stage": "desire", "rule": "Pinpoint exact workflow trigger when someone opens this tool."},
    {"id": "peer_proof", "stage": "trust", "rule": "Cite real environment outputs (OS, Python/runtime version, test pass counts)."},
    {"id": "authority_standard", "stage": "trust", "rule": "Explain underlying open standard or verification gate concisely."},
    {"id": "data_translation", "stage": "trust", "rule": "Translate raw counts into plain user minutes saved."},
    {"id": "price_anchor", "stage": "action", "rule": "Anchor cost transparently against time spent building from scratch."},
    {"id": "daily_cost_accounting", "stage": "action", "rule": "Break pricing into unambiguous one-time scope vs ongoing maintenance."},
    {"id": "justified_purchase", "stage": "action", "rule": "Name who immediately benefits AND explicitly who should skip buying."},
    {"id": "boundary_disclosure", "stage": "action", "rule": "State exact fulfillment flow and virtual-goods boundaries upfront."},
)


def compile_copy_funnel(
    product_summary: str,
    *,
    evidence_text: str = "",
    awareness_stage: str = "problem_aware",
    target_channel: str = "ecommerce_listing",
) -> Dict[str, Any]:
    """Compile a grounded 4-step copy funnel + 14-module matrix + 5-slide visual copy specification."""
    stage = awareness_stage if awareness_stage in AWARENESS_STAGES else "problem_aware"
    ledger = extract_evidence_ledger(evidence_text, source_label="funnel") if evidence_text.strip() else None
    facts = [f.raw_value for f in ledger.facts[:6]] if ledger else []

    visual_5slides = [
        {
            "slide": 1,
            "role": "Hero Cover",
            "max_chars": 10,
            "layout_rule": "1 short core outcome title (<=10 Hanzi/4 EN words) + verified format badge + real output thumbnail.",
        },
        {
            "slide": 2,
            "role": "Before / After Comparison",
            "max_chars": 36,
            "layout_rule": "Left messy raw input vs Right verified structured output with zero fake numbers.",
        },
        {
            "slide": 3,
            "role": "Exact File & Spec Inventory",
            "max_chars": 45,
            "layout_rule": f"List real components only ({', '.join(facts) if facts else 'add verified EvidenceLedger facts'}).",
        },
        {
            "slide": 4,
            "role": "Fit & Non-Fit Scope",
            "max_chars": 40,
            "layout_rule": "Clearly list runtime prerequisites and who should not buy.",
        },
        {
            "slide": 5,
            "role": "Fulfillment & Boundaries CTA",
            "max_chars": 36,
            "layout_rule": "State delivery path, update policy, and digital reproducibility boundaries plainly.",
        },
    ]

    return {
        "schema_version": SCHEMA_VERSION,
        "product_summary": product_summary,
        "awareness_stage": stage,
        "awareness_guidance": AWARENESS_STAGES[stage],
        "target_channel": target_channel,
        "locked_evidence_facts": facts,
        "funnel_modules": list(FUNNEL_MODULES_14),
        "visual_5slide_deck": visual_5slides,
    }


def _score_variant(
    text: str,
    *,
    domain_id: str,
    ledger: Any,
) -> Dict[str, Any]:
    extra = ("ad_law_cn",) if domain_id in ("ecommerce_listing", "wechat_article", "xhs_cards", "short_video_script") else ()
    lint_rep = lint_text(text, domain_id, extra_packs=extra)
    comp_rep = run_compliance_audit(text, domain_id)
    degen_rep = audit_degeneration(text, domain_id=domain_id)
    trans_rep = audit_translationese(text, domain_id=domain_id)
    m = compute_text_metrics(text)

    if ledger is not None:
        ev_rep = verify_against_evidence(text, ledger, strict_provenance=True)
        ev_score = 100.0 if ev_rep["passed"] else max(20.0, 100.0 - 25.0 * ev_rep["blocking_count"])
    else:
        ev_score = 78.0

    comp_blocking = int(comp_rep.get("blocking_count", 0))
    comp_review = int(comp_rep.get("review_required_count", 0))
    anti_slop = max(
        0.0,
        100.0
        - 22.0 * lint_rep.blocking_count
        - 28.0 * comp_blocking
        - 8.0 * lint_rep.review_required_count
        - 10.0 * comp_review
        - 3.0 * lint_rep.advisory_count
        - 20.0 * degen_rep["metrics"]["blocking_degeneration"],
    )
    cv = float(m.get("sentence_cv", 0.0))
    burstiness = min(100.0, max(35.0, 55.0 + cv * 90.0)) if m.get("sentence_count", 0) >= 4 else 65.0
    digits_hits = len(re.findall(r"\d+", text[:140]))
    hook_spec = min(100.0, 62.0 + 10.0 * min(3, digits_hits))
    def_penalty = 15.0 * trans_rep["metrics"]["defensive_hedging_hits"] + 8.0 * trans_rep["metrics"]["de_chain_hits"]
    purity = max(10.0, 100.0 - def_penalty)

    composite = round(
        0.28 * ev_score + 0.28 * anti_slop + 0.16 * burstiness + 0.14 * hook_spec + 0.14 * purity,
        2,
    )
    return {
        "composite_score": composite,
        "dimensions": {
            "fact_grounding": round(ev_score, 1),
            "anti_slop_purity": round(anti_slop, 1),
            "rhythm_burstiness": round(burstiness, 1),
            "hook_specificity": round(hook_spec, 1),
            "low_defensiveness": round(purity, 1),
        },
        "blocking_issues": lint_rep.blocking_count + comp_blocking + degen_rep["metrics"]["blocking_degeneration"],
        "excerpt": text.strip().splitlines()[0][:80] if text.strip() else "",
    }


def rank_copy_variants(
    variants: Sequence[str],
    *,
    domain_id: str = "ecommerce_listing",
    evidence_text: str = "",
) -> Dict[str, Any]:
    """Run deterministic all-pairs WritingPreferenceBench tournament + Bradley-Terry ratings on 2..8 candidates."""
    cleaned = [str(v).strip() for v in variants if str(v).strip()]
    if len(cleaned) < 2:
        raise ValueError("At least 2 non-empty copy variants are required for arena comparison.")
    cleaned = cleaned[:8]
    ledger = extract_evidence_ledger(evidence_text, source_label="arena") if evidence_text.strip() else None

    scored = []
    for idx, txt in enumerate(cleaned):
        ev = _score_variant(txt, domain_id=domain_id, ledger=ledger)
        scored.append({"variant_index": idx, "label": f"Variant_{idx + 1}", "text": txt, **ev})

    n = len(scored)
    pairwise_matches: List[Dict[str, Any]] = []
    wins = [0.0] * n
    for i in range(n):
        for j in range(i + 1, n):
            sa = scored[i]["composite_score"]
            sb = scored[j]["composite_score"]
            diff = sa - sb
            p_win_i = round(1.0 / (1.0 + math.exp(-max(-10.0, min(10.0, diff / 8.0)))), 3)
            winner_idx = i if sa >= sb else j
            wins[i] += 1.0 if sa > sb else (0.5 if sa == sb else 0.0)
            wins[j] += 1.0 if sb > sa else (0.5 if sa == sb else 0.0)

            da = scored[i]["dimensions"]
            db = scored[j]["dimensions"]
            top_deltas = sorted(
                ((k, round(da[k] - db[k], 1)) for k in da),
                key=lambda kv: abs(kv[1]),
                reverse=True,
            )[:2]
            chain = (
                f"{scored[winner_idx]['label']} wins ({sa} vs {sb}): "
                + ", ".join(f"{k} delta={v:+.1f}" for k, v in top_deltas)
            )
            pairwise_matches.append(
                {
                    "pair": [scored[i]["label"], scored[j]["label"]],
                    "winner": scored[winner_idx]["label"],
                    "p_first_wins": p_win_i,
                    "reasoning_chain": chain,
                }
            )

    for idx, item in enumerate(scored):
        item["copeland_wins"] = wins[idx]
        item["elo_estimate"] = round(1500.0 + (item["composite_score"] - 70.0) * 8.5, 1)

    leaderboard = sorted(scored, key=lambda x: (-x["composite_score"], -x["copeland_wins"], x["variant_index"]))
    return {
        "schema_version": SCHEMA_VERSION,
        "domain_id": domain_id,
        "winner_index": leaderboard[0]["variant_index"],
        "winner_label": leaderboard[0]["label"],
        "leaderboard": leaderboard,
        "pairwise_matches": pairwise_matches,
    }


def audit_funnel_completeness(
    text: str,
    domain_id: str = "ecommerce_listing",
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Lightweight plugin check surfacing funnel guidance for commercial copy domains."""
    _ = context
    findings: List[Dict[str, Any]] = []
    if domain_id in ("ecommerce_listing", "overseas_en_copy"):
        has_boundary = any(
            k in text.lower()
            for k in ("适合", "不适合", "注意事项", "前提", "requires", "caveat", "not for", "pricing", "售价", "包含")
        )
        if not has_boundary and len(text.strip()) >= 120:
            findings.append(
                {
                    "rule_id": "funnel-missing-scope-boundary",
                    "severity": "advisory",
                    "line": 1,
                    "message": "Listing copy lacks explicit fit/non-fit or prerequisite boundary block.",
                    "excerpt": text.strip()[:60],
                    "suggestion": "State clearly who benefits and who should skip to cut post-sale disputes.",
                }
            )
    return {
        "schema_version": SCHEMA_VERSION,
        "plugin": "copy_arena",
        "passed": True,
        "findings": findings,
        "metrics": {"funnel_modules_available": len(FUNNEL_MODULES_14)},
    }


def run_plugin_audit(
    text: str,
    domain_id: str,
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    return audit_funnel_completeness(text, domain_id=domain_id, context=context)


__all__ = [
    "AWARENESS_STAGES",
    "FUNNEL_MODULES_14",
    "audit_funnel_completeness",
    "compile_copy_funnel",
    "rank_copy_variants",
    "run_plugin_audit",
]
