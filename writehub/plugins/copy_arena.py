"""14-module copy funnel compiler & Bradley-Terry pairwise copy arena."""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..kernel._cap_handlers import module_manifest
from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.fast_core import get_ir, mk_fnd
from ..kernel.module_bus import invoke_capability
from ..kernel.rule_engine import lint_text

MODULE_MANIFEST = module_manifest(
    "copy_arena", "plugin", fallback="detach_and_return_receipt",
    uses_slots=["council_orchestrator"],
)

AWARENESS_STAGES: Dict[str, str] = {
    "unaware": "Lead with relatable daily friction before naming mechanism.",
    "problem_aware": "Quantify wasted hours/rework cost first, then show concrete tool path.",
    "solution_aware": "Compare alternatives honestly via Cognitive Contrast + workflow proof.",
    "product_aware": "Show exact file inventory, boundaries, and tested outputs upfront.",
    "most_aware": "Skip education; lead directly with SKU bundle, compatibility, and fulfillment.",
}
_FUNNEL_SPECS = (
    ("friend_chat_title", "hook", "Conversational 'you' + everyday situation without clickbait."),
    ("practical_tip_title", "hook", "Specific bottleneck + concrete tested workaround."),
    ("news_editorial_title", "hook", "Release version / empirical shift lead without hype adjectives."),
    ("sensory_occupation", "desire", "Show concrete screen, log, or file output readers can picture."),
    ("pain_consequence", "desire", "State real time/rework failure avoided in plain terms."),
    ("cognitive_contrast", "desire", "Contrast fragile workaround vs deterministic pipeline side-by-side."),
    ("usage_scenario", "desire", "Pinpoint exact workflow trigger when opening this tool."),
    ("peer_proof", "trust", "Cite real environment outputs (OS, runtime version, test pass counts)."),
    ("authority_standard", "trust", "Explain underlying open standard or verification gate concisely."),
    ("data_translation", "trust", "Translate raw counts into plain user minutes saved."),
    ("price_anchor", "action", "Anchor cost transparently against time spent building from scratch."),
    ("daily_cost_accounting", "action", "Break pricing into unambiguous one-time scope vs maintenance."),
    ("justified_purchase", "action", "Name who benefits AND explicitly who should skip buying."),
    ("boundary_disclosure", "action", "State fulfillment flow and virtual-goods boundaries upfront."),
)
FUNNEL_MODULES_14: Tuple[Dict[str, str], ...] = tuple({"id": i, "stage": st, "rule": rl} for i, st, rl in _FUNNEL_SPECS)


def _extract_ledger_bus(evidence_text: str, label: str) -> Any:
    if not evidence_text.strip():
        return None
    return invoke_capability(
        "evidence_lock:extract_ledger",
        {"source_text": evidence_text, "source_label": label},
        fallback_fn=lambda: None,
    )["result"]


def compile_copy_funnel(
    product_summary: str,
    *,
    evidence_text: str = "",
    awareness_stage: str = "problem_aware",
    target_channel: str = "ecommerce_listing",
) -> Dict[str, Any]:
    st = awareness_stage if awareness_stage in AWARENESS_STAGES else "problem_aware"
    ledger = _extract_ledger_bus(evidence_text, "funnel")
    facts = [f.raw_value for f in ledger.facts[:6]] if ledger else []
    slides = [
        {"slide": 1, "role": "Hero Cover", "max_chars": 10, "layout_rule": "1 short core outcome (<=10 Hanzi/4 EN words) + verified output thumbnail."},
        {"slide": 2, "role": "Before / After Comparison", "max_chars": 36, "layout_rule": "Messy raw input vs verified structured output with zero fake numbers."},
        {"slide": 3, "role": "Exact File & Spec Inventory", "max_chars": 45, "layout_rule": f"Real components only ({', '.join(facts) if facts else 'add EvidenceLedger facts'})."},
        {"slide": 4, "role": "Fit & Non-Fit Scope", "max_chars": 40, "layout_rule": "Runtime prerequisites and who should not buy."},
        {"slide": 5, "role": "Fulfillment & Boundaries CTA", "max_chars": 36, "layout_rule": "Delivery path, update policy, and digital reproducibility boundaries."},
    ]
    return {
        "schema_version": SCHEMA_VERSION, "product_summary": product_summary, "awareness_stage": st,
        "awareness_guidance": AWARENESS_STAGES[st], "target_channel": target_channel,
        "locked_evidence_facts": facts, "funnel_modules": list(FUNNEL_MODULES_14), "visual_5slide_deck": slides,
    }


def _score_variant(text: str, *, domain_id: str, ledger: Any) -> Dict[str, Any]:
    ir = get_ir(text)
    ex = ("ad_law_cn",) if domain_id in ("ecommerce_listing", "wechat_article", "xhs_cards", "short_video_script") else ()
    lr = lint_text(text, domain_id, extra_packs=ex, doc_ir=ir)
    cr = invoke_capability("compliance_guard:audit", {"text": text, "domain_id": domain_id, "context": {"_doc_ir": ir}}, fallback_fn=lambda: {"blocking_count": 0, "review_required_count": 0})["result"]
    dr = invoke_capability("degeneration_guard:audit", {"text": text, "domain_id": domain_id, "context": {"_doc_ir": ir}}, fallback_fn=lambda: {"metrics": {"blocking_degeneration": 0}})["result"]
    tr = invoke_capability("translationese_guard:audit", {"text": text, "domain_id": domain_id, "context": {"_doc_ir": ir}}, fallback_fn=lambda: {"metrics": {"defensive_hedging_hits": 0, "de_chain_hits": 0}})["result"]
    ev_blk = 0
    if ledger is not None:
        evr = invoke_capability("evidence_lock:verify", {"draft_text": text, "ledger": ledger, "strict_provenance": True}, fallback_fn=lambda: {"passed": True, "blocking_count": 0})["result"]
        ev_blk = 0 if evr["passed"] else max(1, int(evr.get("blocking_count", 1)))
        ev_sc = 100.0 if evr["passed"] else max(20.0, 100.0 - 25.0 * ev_blk)
    else:
        ev_sc = 78.0
    cb, crv = int(cr.get("blocking_count", 0)), int(cr.get("review_required_count", 0))
    blk_deg = int((dr.get("metrics") or {}).get("blocking_degeneration", 0))
    slop = max(0.0, 100.0 - 22.0 * lr.blocking_count - 28.0 * cb - 8.0 * lr.review_required_count - 10.0 * crv - 3.0 * lr.advisory_count - 20.0 * blk_deg)
    burst = min(100.0, max(35.0, 55.0 + float(ir.metrics.get("sentence_cv", 0.0)) * 90.0)) if ir.metrics.get("sentence_count", 0) >= 4 else 65.0
    hook = min(100.0, 62.0 + 10.0 * min(3, len(re.findall(r"\d+", text[:140]))))
    tr_m = tr.get("metrics") or {}
    pure = max(10.0, 100.0 - 15.0 * int(tr_m.get("defensive_hedging_hits", 0)) - 8.0 * int(tr_m.get("de_chain_hits", 0)))
    total_blk = lr.blocking_count + cb + blk_deg + ev_blk
    fcp_gated = total_blk > 0
    comp = round(0.28 * ev_sc + 0.28 * slop + 0.16 * burst + 0.14 * hook + 0.14 * pure, 2)
    if fcp_gated:
        comp = min(comp, max(10.0, round(45.0 - 5.0 * (total_blk - 1), 2)))
    return {
        "composite_score": comp,
        "fcp_gated": fcp_gated,
        "dimensions": {"fact_grounding": round(ev_sc, 1), "anti_slop_purity": round(slop, 1), "rhythm_burstiness": round(burst, 1), "hook_specificity": round(hook, 1), "low_defensiveness": round(pure, 1)},
        "blocking_issues": total_blk,
        "excerpt": text.strip().splitlines()[0][:80] if text.strip() else "",
    }


JUDGE_PROFILES: Tuple[Tuple[str, Dict[str, float]], ...] = (
    ("fact_prosecutor", {"fact_grounding": 0.55, "anti_slop_purity": 0.25, "low_defensiveness": 0.20}),
    ("anti_slop_purist", {"anti_slop_purity": 0.60, "low_defensiveness": 0.25, "rhythm_burstiness": 0.15}),
    ("cadence_director", {"rhythm_burstiness": 0.55, "hook_specificity": 0.25, "anti_slop_purity": 0.20}),
    ("cold_scroll_reader", {"hook_specificity": 0.55, "fact_grounding": 0.25, "rhythm_burstiness": 0.20}),
    ("skeptical_editor", {"low_defensiveness": 0.50, "fact_grounding": 0.30, "anti_slop_purity": 0.20}),
)


def _judge_score(dims: Mapping[str, float], weights: Mapping[str, float]) -> float:
    return sum(float(dims.get(k, 0.0)) * w for k, w in weights.items())


def rank_copy_variants(
    variants: Sequence[str],
    *,
    domain_id: str = "ecommerce_listing",
    evidence_text: str = "",
    dispatch_collabhub: bool = False,
) -> Dict[str, Any]:
    all_c = [str(v).strip() for v in variants if str(v).strip()]
    if len(all_c) < 2:
        raise ValueError("At least 2 non-empty copy variants are required for arena comparison.")
    cl = all_c[:16]
    ledger = _extract_ledger_bus(evidence_text, "arena")
    scored = [{"variant_index": i, "label": f"Variant_{i + 1}", "text": t, **_score_variant(t, domain_id=domain_id, ledger=ledger)} for i, t in enumerate(cl)]
    n = len(scored)
    wm, wins, pairs, beats = [[0.0] * n for _ in range(n)], [0.0] * n, [], {i: set() for i in range(n)}
    for i in range(n):
        for j in range(i + 1, n):
            da, db = scored[i]["dimensions"], scored[j]["dimensions"]
            ga, gb = bool(scored[i]["fcp_gated"]), bool(scored[j]["fcp_gated"])
            votes_i, votes_j = 0.0, 0.0
            j_votes: Dict[str, str] = {}
            for jid, wmap in JUDGE_PROFILES:
                ja, jb = _judge_score(da, wmap), _judge_score(db, wmap)
                if ga != gb:
                    ja, jb = (ja - 35.0, jb) if ga else (ja, jb - 35.0)
                p_ij = 1.0 / (1.0 + math.exp(-max(-10.0, min(10.0, (ja - jb) / 6.0))))
                votes_i += p_ij
                votes_j += 1.0 - p_ij
                j_votes[jid] = scored[i]["label"] if ja > jb + 0.05 else (scored[j]["label"] if jb > ja + 0.05 else "tie")
            wm[i][j], wm[j][i] = votes_i + 0.05, votes_j + 0.05
            wi = i if votes_i >= votes_j else j
            if votes_i > votes_j + 1e-6:
                beats[i].add(j)
            elif votes_j > votes_i + 1e-6:
                beats[j].add(i)
            wins[i] += 1.0 if votes_i > votes_j else (0.5 if votes_i == votes_j else 0.0)
            wins[j] += 1.0 if votes_j > votes_i else (0.5 if votes_i == votes_j else 0.0)
            td = sorted(((k, round(da[k] - db[k], 1)) for k in da), key=lambda kv: abs(kv[1]), reverse=True)[:2]
            pairs.append((i, j, wi, j_votes, f"{scored[wi]['label']} wins ({round(votes_i, 2)}-{round(votes_j, 2)} judges): " + ", ".join(f"{k} delta={v:+.1f}" for k, v in td)))
    cycles: List[List[str]] = []
    for a in range(n):
        for b in beats[a]:
            for c in beats[b]:
                if a in beats[c] and a < b and a < c:
                    cycles.append([scored[a]["label"], scored[b]["label"], scored[c]["label"]])
    pi = [1.0 / n] * n
    for _ in range(30):
        nxt = [sum(wm[i][j] for j in range(n) if j != i) / max(1e-12, sum((wm[i][j] + wm[j][i]) / (pi[i] + pi[j]) for j in range(n) if j != i)) for i in range(n)]
        tot = sum(nxt) or 1.0
        nxt = [v / tot for v in nxt]
        if sum(abs(a - b) for a, b in zip(pi, nxt)) < 1e-9:
            pi = nxt
            break
        pi = nxt
    matches = [{"pair": [scored[i]["label"], scored[j]["label"]], "winner": scored[wi]["label"], "p_first_wins": round(pi[i] / (pi[i] + pi[j]), 3) if (pi[i] + pi[j]) > 0.0 else 0.5, "judge_votes": jv, "reasoning_chain": ch} for i, j, wi, jv, ch in pairs]
    for i, item in enumerate(scored):
        item.update({"copeland_wins": wins[i], "bt_strength": round(pi[i], 4), "elo_estimate": round(1500.0 + (item["composite_score"] - 70.0) * 8.5, 1)})
    lb = sorted(scored, key=lambda x: (bool(x["fcp_gated"]), -x["bt_strength"], -x["composite_score"], -x["copeland_wins"], x["text"]))
    out: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION, "domain_id": domain_id, "input_count": len(all_c),
        "truncated_count": max(0, len(all_c) - n), "judge_profiles": [j[0] for j in JUDGE_PROFILES],
        "winner_index": lb[0]["variant_index"], "winner_label": lb[0]["label"],
        "has_preference_cycle": bool(cycles), "preference_cycles": cycles,
        "leaderboard": lb, "pairwise_matches": matches,
    }
    if dispatch_collabhub:
        out["collabhub_consensus"] = invoke_capability(
            "collab_bridge:consensus",
            {"variants": cl, "domain_id": domain_id},
            fallback_fn=lambda: {"dispatched": False, "status": "standalone_offline"},
        )["result"]
    return out


def audit_funnel_completeness(text: str, domain_id: str = "ecommerce_listing", context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    _ = context
    findings: List[Dict[str, Any]] = []
    if domain_id in ("ecommerce_listing", "overseas_en_copy") and len(text.strip()) >= 120 and not any(k in text.lower() for k in ("适合", "不适合", "注意事项", "前提", "requires", "caveat", "not for", "pricing", "售价", "包含")):
        findings.append(mk_fnd("funnel-missing-scope-boundary", "advisory", 1, "Listing lacks fit/non-fit or prerequisite boundary block.", text.strip()[:60], "State clearly who benefits and who should skip."))
    return {"schema_version": SCHEMA_VERSION, "plugin": "copy_arena", "passed": True, "findings": findings, "metrics": {"funnel_modules_available": len(FUNNEL_MODULES_14)}}


def run_plugin_audit(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    return audit_funnel_completeness(text, domain_id=domain_id, context=context)


__all__ = ["AWARENESS_STAGES", "FUNNEL_MODULES_14", "MODULE_MANIFEST", "audit_funnel_completeness", "compile_copy_funnel", "rank_copy_variants", "run_plugin_audit"]
