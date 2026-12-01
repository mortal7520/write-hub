"""Four-persona blind editorial council, E/C/O separation gate, [NEED] provenance check, and Elo ranker."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence

from .contracts import SCHEMA_VERSION
from .registry import get_domain

_NEED_TAG_RE = re.compile(r"\[NEED\s*:?\s*([^\]]+)\]", re.IGNORECASE)

_ROSTER_MAP: Dict[str, Sequence[Dict[str, str]]] = {
    "novel_female": (
        {"id": "emotional_subtext_reader", "focus": "Sensory subtext, restrained grief, and unearned moralizing check"},
        {"id": "serial_retention_reader", "focus": "Chapter hook propulsion, mobile paragraph density, and 8%-24% dialogue ceiling"},
        {"id": "acoustic_cadence_editor", "focus": "Listen-aloud rhythm, short-long sentence variance, and stock tell removal"},
        {"id": "hostile_continuity_auditor", "focus": "Timeline/prop/knowledge-state consistency with zero tolerance for retcons"},
    ),
    "novel_male": (
        {"id": "cold_prose_gatekeeper", "focus": "Modern standard Chinese cold narration and anti-translationese check"},
        {"id": "pacing_escalation_reader", "focus": "Payoff density, antagonist competence, and hook strength"},
        {"id": "character_consistency_critic", "focus": "Motive coherence, clue payoff, and dialogue differentiation"},
        {"id": "hostile_logic_auditor", "focus": "Detect convenience coincidences, broken numbers, or sudden power jumps"},
    ),
    "drama_vertical": (
        {"id": "hook_3sec_director", "focus": "Opening 3-second visual conflict and scene turn density"},
        {"id": "tts_table_read_actor", "focus": "Spoken dialogue breathability, turn limits, and emotion lock contrast"},
        {"id": "visual_storyboard_lead", "focus": "Camera cue clarity, lighting/style consistency, and zero prose narration leak"},
        {"id": "platform_compliance_reviewer", "focus": "Safety boundaries, copyright separation, and export bridge readiness"},
    ),
    "wechat_article": (
        {"id": "column_voice_reader", "focus": "Opinion sharpness, concrete evidence grounding, and zero brochure hype"},
        {"id": "mobile_skimmer", "focus": "Subhead rhythm, visual breathing room, and clarity of the central thesis"},
        {"id": "skeptical_fact_checker", "focus": "Source verification, claim-to-evidence alignment, and hype removal"},
        {"id": "anti_slop_stylist", "focus": "Purge announcement signposts, buzzwords, and symmetrical template pairs"},
    ),
    "xhs_cards": (
        {"id": "scroll_stopper", "focus": "Cover headline pull, slide-by-slide hierarchy, and dense scannability"},
        {"id": "peer_sharing_voice", "focus": "Natural human friend-tone cadence without corporate brochure stiffness"},
        {"id": "trust_compliance_auditor", "focus": "Flag absolute medical/wealth promises and ungrounded claims"},
        {"id": "action_conversion_critic", "focus": "Clear takeaway and frictionless bookmark/comment hook"},
    ),
    "short_video_script": (
        {"id": "first_3sec_retention_judge", "focus": "Opening hook speed and visual-oral synchronization"},
        {"id": "live_speaker_coach", "focus": "Oral breath rhythm, pause markers, and conversational filler realism"},
        {"id": "compliance_screener", "focus": "Platform sensitivity and claim substantiation check"},
        {"id": "loop_ending_editor", "focus": "Memorable sting or open question driving replay and comments"},
    ),
    "ecommerce_listing": (
        {"id": "skeptical_cold_buyer", "focus": "Verify deliverables, file counts, OS limits, and absence of vague fluff"},
        {"id": "evidence_claim_prosecutor", "focus": "Reject invented sales, testimonials, or unverified speed/ROI multiples"},
        {"id": "ad_compliance_checker", "focus": "Flag banned superlatives and unsupported guarantees"},
        {"id": "human_seller_voice_keeper", "focus": "Preserve sincere seller voice and eliminate leaked internal checklists"},
    ),
    "overseas_en_copy": (
        {"id": "first_fold_visitor", "focus": "5-second value clarity, buyer persona fit, and zero abstract buzzwords"},
        {"id": "conversion_swap_tester", "focus": "Swap test: could a competitor paste their name in with zero rewrites"},
        {"id": "proof_compliance_auditor", "focus": "Verify benchmarks, SLA limits, and explicit caveats"},
        {"id": "en_humanizer_editor", "focus": "Eliminate AI buzzwords, false contrast crutches, and passive filler"},
    ),
    "tech_security_report": (
        {"id": "triage_engineer", "focus": "Deterministic reproduction steps, exact HTTP/code anchors, and root cause"},
        {"id": "severity_scope_verifier", "focus": "Validate CVSS/impact bounds against actual target privilege boundary"},
        {"id": "remediation_reviewer", "focus": "Check actionable concrete patch advice instead of vague generic warnings"},
        {"id": "clinical_prose_editor", "focus": "Zero exclamation marks, zero hype adjectives, strict factual precision"},
    ),
    "general_prose_biz": (
        {"id": "executive_decision_maker", "focus": "Bottom-line-up-front clarity and explicit decision ownership"},
        {"id": "operational_risk_auditor", "focus": "Verify timelines, budgets, dependencies, and open assumptions"},
        {"id": "clarity_concision_editor", "focus": "Strip bureaucracy, padding verbs, and duplicated points"},
        {"id": "hostile_stakeholder", "focus": "Expose unstated edge cases and hand-waved tradeoffs"},
    ),
    "everyday_writing": (
        {"id": "direct_recipient", "focus": "Natural human warmth, immediate intent, zero robotic greeting or sign-off"},
        {"id": "concision_friend", "focus": "Cut bloated transitions and unnecessary bullet decks"},
        {"id": "tone_boundary_reader", "focus": "Respect relationship distance without stiff corporate jargon"},
        {"id": "clarity_verifier", "focus": "Confirm dates, locations, or requests are unambiguous"},
    ),
    "open_source_launch": (
        {"id": "skeptical_maintainer", "focus": "Zero hype adjectives; verify architecture, license, and dependency claims"},
        {"id": "first_time_installer", "focus": "Verify copy-pasteable quickstart commands and port/env clarity"},
        {"id": "benchmark_auditor", "focus": "Confirm every metric or test count traces to real repository verification"},
        {"id": "bilingual_docs_editor", "focus": "Ensure EN/ZH README parity and zero middle-dot or emoji clutter"},
    ),
}

_SYCOPHANTIC_HINTS = (
    "masterpiece", "flawless", "no issues", "perfect in every way", "10/10",
    "无可挑剔", "毫无瑕疵", "非常完美", "没有任何问题", "满分神作",
)


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _infer_model_family(agent_id: str, family_map: Optional[Mapping[str, str]]) -> str:
    low = agent_id.strip().lower()
    if family_map:
        for key, fam in family_map.items():
            if key.strip().lower() == low:
                return str(fam).strip().lower()
    for fam in ("claude", "gemini", "gpt", "codex", "openai", "deepseek", "qwen", "llama", "human"):
        if fam in low:
            return "openai" if fam in ("gpt", "codex") else fam
    return low


def build_council_rubric(domain_id: str) -> Dict[str, Any]:
    """Return a domain-tailored 4-persona blind evaluation rubric."""
    prof = get_domain(domain_id)
    personas = list(_ROSTER_MAP.get(prof.domain_id, _ROSTER_MAP["general_prose_biz"]))
    return {
        "schema_version": SCHEMA_VERSION,
        "domain_id": prof.domain_id,
        "register": prof.register,
        "language": prof.language,
        "min_reviewers": len(personas),
        "personas": personas,
        "rules": [
            "Evaluate blind without reading outlines or hidden author intentions.",
            "Every claim or score must anchor to at least one verbatim substring quote from the draft.",
            "Preserve genuine reviewer disagreements; never average away split verdicts.",
        ],
    }


def scan_need_tags(text: str) -> List[Dict[str, Any]]:
    """Locate unresolved [NEED: ...] provenance/detail requests inside a draft."""
    hits: List[Dict[str, Any]] = []
    for m in _NEED_TAG_RE.finditer(text):
        line_no = text[: m.start()].count("\n") + 1
        hits.append(
            {
                "line": line_no,
                "tag": m.group(0),
                "prompt": m.group(1).strip(),
            }
        )
    return hits


def validate_cold_read_panel(
    panel: Mapping[str, Any],
    source_text: str,
    *,
    min_reviewers: int = 4,
) -> Dict[str, Any]:
    """Validate blind cold-read council JSON, verify verbatim quotes, and mine reviewer disagreements."""
    reviews_raw = panel.get("reviews") or panel.get("reviewers") or panel.get("judges") or []
    findings: List[Dict[str, Any]] = []
    reviews = [r for r in reviews_raw if isinstance(r, Mapping)] if isinstance(reviews_raw, Sequence) else []

    if len(reviews) < min_reviewers:
        findings.append(
            {
                "rule_id": "council-insufficient-personas",
                "severity": "blocking",
                "line": 1,
                "message": f"Editorial council requires >= {min_reviewers} independent blind reviewers (got {len(reviews)}).",
                "excerpt": "",
                "suggestion": "Gather blind feedback across all 4 domain personas before finalizing.",
            }
        )

    src_norm = _norm_ws(source_text)
    src_compact = _compact(source_text)

    seen_personas: set[str] = set()
    scores: List[Tuple[str, float]] = []
    verdicts: Dict[str, str] = {}
    quote_verified_count = 0

    for idx, rev in enumerate(reviews, start=1):
        persona = str(rev.get("persona") or rev.get("role") or rev.get("reviewer_id") or f"reviewer_{idx}").strip()
        pkey = persona.lower()
        if pkey in seen_personas:
            findings.append(
                {
                    "rule_id": "council-duplicate-persona",
                    "severity": "blocking",
                    "line": 1,
                    "message": f"Duplicate council persona '{persona}' compromises blind diversity.",
                    "excerpt": persona,
                    "suggestion": "Assign strictly distinct evaluation lenses to each seat.",
                }
            )
        seen_personas.add(pkey)

        raw_quotes = rev.get("quotes")
        if raw_quotes is None and rev.get("quote") is not None:
            raw_quotes = [rev.get("quote")]
        quote_list = [str(q).strip() for q in raw_quotes if str(q).strip()] if isinstance(raw_quotes, Sequence) and not isinstance(raw_quotes, str) else (
            [str(raw_quotes).strip()] if isinstance(raw_quotes, str) and raw_quotes.strip() else []
        )

        if not quote_list:
            findings.append(
                {
                    "rule_id": "council-missing-verbatim-quote",
                    "severity": "review_required",
                    "line": 1,
                    "message": f"Reviewer '{persona}' cited no verbatim substring quote from draft.",
                    "excerpt": persona,
                    "suggestion": "Require every reviewer to cite at least one exact quote supporting their verdict.",
                }
            )
        else:
            for q in quote_list:
                if q in source_text or _norm_ws(q) in src_norm or (len(_compact(q)) >= 4 and _compact(q) in src_compact):
                    quote_verified_count += 1
                else:
                    findings.append(
                        {
                            "rule_id": "hallucinated-review-quote",
                            "severity": "blocking",
                            "line": 1,
                            "message": f"Reviewer '{persona}' cited quote not found verbatim in source text: '{q[:64]}'.",
                            "excerpt": q[:80],
                            "suggestion": "Reject fabricated review quote and re-run review strictly on disk text.",
                        }
                    )

        score_val = rev.get("score")
        if isinstance(score_val, (int, float)):
            scores.append((persona, float(score_val)))
        verdict_val = str(rev.get("verdict", "")).strip().upper()
        if verdict_val:
            verdicts[persona] = verdict_val

        notes = str(rev.get("notes") or rev.get("summary") or "")
        weaknesses = rev.get("weaknesses") or rev.get("flaws") or rev.get("issues") or []
        has_flaws = bool(weaknesses) if isinstance(weaknesses, Sequence) and not isinstance(weaknesses, str) else bool(str(weaknesses).strip())
        if any(h in notes.lower() for h in _SYCOPHANTIC_HINTS) and not has_flaws:
            findings.append(
                {
                    "rule_id": "council-empty-sycophancy",
                    "severity": "review_required",
                    "line": 1,
                    "message": f"Reviewer '{persona}' returned generic praise without citing any concrete flaw or friction.",
                    "excerpt": notes[:80],
                    "suggestion": "Force hostile critique: identify at least one structural or line-level weakness.",
                }
            )

    disagreements: List[Dict[str, Any]] = []
    if len(scores) >= 2:
        sorted_scores = sorted(scores, key=lambda x: x[1])
        spread = round(sorted_scores[-1][1] - sorted_scores[0][1], 2)
        if spread >= 2.0:
            disagreements.append(
                {
                    "type": "score_spread",
                    "spread": spread,
                    "lowest": {"persona": sorted_scores[0][0], "score": sorted_scores[0][1]},
                    "highest": {"persona": sorted_scores[-1][0], "score": sorted_scores[-1][1]},
                }
            )
    pass_seats = [p for p, v in verdicts.items() if v in ("PASS", "ACCEPT", "APPROVE")]
    fail_seats = [p for p, v in verdicts.items() if v in ("FAIL", "REJECT", "REVISE", "BLOCK")]
    if pass_seats and fail_seats:
        disagreements.append(
            {
                "type": "verdict_split",
                "pass_personas": pass_seats,
                "fail_personas": fail_seats,
            }
        )

    passed = not any(f["severity"] == "blocking" for f in findings)
    return {
        "passed": passed,
        "reviewers_count": len(reviews),
        "quote_verified_count": quote_verified_count,
        "disagreements": disagreements,
        "mean_score": round(sum(s for _, s in scores) / len(scores), 2) if scores else None,
        "findings": findings,
    }


def evaluate_eco_gate(
    producer_id: str,
    critic_id: str,
    orchestrator_id: Optional[str] = None,
    *,
    family_map: Optional[Mapping[str, str]] = None,
    require_cross_family: bool = False,
) -> Dict[str, Any]:
    """Enforce Execution / Critique / Orchestration (E/C/O) separation against self-certification."""
    prod = producer_id.strip()
    crit = critic_id.strip()
    orch = orchestrator_id.strip() if orchestrator_id else ""
    findings: List[Dict[str, Any]] = []

    if not prod or not crit:
        findings.append(
            {
                "rule_id": "eco-missing-identity",
                "severity": "blocking",
                "line": 1,
                "message": "Both producer_id and critic_id must be specified for E/C/O gate verification.",
                "excerpt": "",
                "suggestion": "Record explicit Execution and Critique actor identifiers.",
            }
        )
    elif prod.lower() == crit.lower():
        findings.append(
            {
                "rule_id": "eco-self-certification-forbidden",
                "severity": "blocking",
                "line": 1,
                "message": f"Strict E/C/O violation: producer '{prod}' cannot act as its own critic/grader.",
                "excerpt": f"producer={prod}, critic={crit}",
                "suggestion": "Dispatch an independent or cross-family critic for blind grading.",
            }
        )

    if orch and crit and orch.lower() == crit.lower():
        findings.append(
            {
                "rule_id": "eco-orchestrator-critic-overlap",
                "severity": "review_required",
                "line": 1,
                "message": f"Orchestrator '{orch}' overlaps with critic seat '{crit}'.",
                "excerpt": f"orchestrator={orch}",
                "suggestion": "Separate orchestration routing from independent critique where possible.",
            }
        )

    prod_fam = _infer_model_family(prod, family_map)
    crit_fam = _infer_model_family(crit, family_map)
    cross_family_ok = prod_fam != crit_fam

    if require_cross_family and not cross_family_ok and prod and crit and prod.lower() != crit.lower():
        findings.append(
            {
                "rule_id": "eco-same-family-critic",
                "severity": "blocking",
                "line": 1,
                "message": f"Cross-family audit required, but producer '{prod}' and critic '{crit}' share family '{prod_fam}'.",
                "excerpt": f"family={prod_fam}",
                "suggestion": "Route final verification to a model from a different family.",
            }
        )

    passed = not any(f["severity"] == "blocking" for f in findings)
    return {
        "passed": passed,
        "producer": {"id": prod, "family": prod_fam},
        "critic": {"id": crit, "family": crit_fam},
        "orchestrator": {"id": orch} if orch else None,
        "cross_family": cross_family_ok,
        "findings": findings,
    }


def rank_candidates_elo(
    matches: Sequence[Mapping[str, Any]],
    *,
    k_factor: float = 24.0,
    base_rating: float = 1500.0,
) -> List[Dict[str, Any]]:
    """Compute Elo ratings across pairwise blind draft comparisons."""
    ratings: Dict[str, float] = {}
    stats: Dict[str, Dict[str, int]] = {}

    def _ensure(cid: str) -> None:
        if cid not in ratings:
            ratings[cid] = float(base_rating)
            stats[cid] = {"wins": 0, "losses": 0, "draws": 0}

    for match in matches:
        a = str(match.get("a") or match.get("candidate_a") or "").strip()
        b = str(match.get("b") or match.get("candidate_b") or "").strip()
        if not a or not b or a == b:
            continue
        _ensure(a)
        _ensure(b)

        winner = str(match.get("winner", "")).strip().lower()
        if not winner and isinstance(match.get("score_a"), (int, float)) and isinstance(match.get("score_b"), (int, float)):
            sa_num, sb_num = float(match["score_a"]), float(match["score_b"])
            if sa_num > sb_num:
                winner = "a"
            elif sb_num > sa_num:
                winner = "b"
            else:
                winner = "draw"

        if winner in ("a", a.lower()):
            sa, sb = 1.0, 0.0
            stats[a]["wins"] += 1
            stats[b]["losses"] += 1
        elif winner in ("b", b.lower()):
            sa, sb = 0.0, 1.0
            stats[b]["wins"] += 1
            stats[a]["losses"] += 1
        else:
            sa, sb = 0.5, 0.5
            stats[a]["draws"] += 1
            stats[b]["draws"] += 1

        ra, rb = ratings[a], ratings[b]
        ea = 1.0 / (1.0 + 10.0 ** ((rb - ra) / 400.0))
        eb = 1.0 - ea
        ratings[a] = ra + k_factor * (sa - ea)
        ratings[b] = rb + k_factor * (sb - eb)

    ordered = sorted(ratings.items(), key=lambda kv: (-kv[1], kv[0]))
    return [
        {
            "rank": idx,
            "candidate_id": cid,
            "rating": round(val, 2),
            **stats[cid],
        }
        for idx, (cid, val) in enumerate(ordered, start=1)
    ]


def diagnose_revision_tier(
    findings: Sequence[Mapping[str, Any]],
    metrics: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Assign A/B/C revision diagnosis from council findings, disagreement splits, and draft metrics."""
    blocking = sum(1 for f in findings if f.get("severity") == "blocking")
    review_req = sum(1 for f in findings if f.get("severity") == "review_required")
    advisory = sum(1 for f in findings if f.get("severity") == "advisory")
    m = dict(metrics or {})
    disagreements = int(m.get("disagreements_count", 0))
    need_count = int(m.get("need_tags_count", 0))

    if blocking >= 2 or (blocking >= 1 and (disagreements >= 1 or need_count >= 2)):
        tier = "A_REBUILD"
        plan = "Blocking structural/fact/E-C-O failures require architectural rework before surface polish."
    elif blocking >= 1 or review_req >= 1 or need_count >= 1:
        tier = "B_PROTECT_VOICE_TRIM"
        plan = "Preserve core intent and protected anchors; resolve flagged provenance gaps or council splits."
    elif advisory >= 1:
        tier = "C_MICRO_EDIT"
        plan = "Tighten isolated lines only; avoid rewriting working voice or structure."
    else:
        tier = "PASS"
        plan = "Cleared editorial council gates."

    return {
        "diagnosis": tier,
        "plan": plan,
        "counts": {"blocking": blocking, "review_required": review_req, "advisory": advisory},
    }


def run_editorial_council(
    text: str,
    domain_id: str = "general_prose_biz",
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Run blind council validation, E/C/O separation, [NEED] provenance scan, and Elo ranking."""
    ctx = dict(context or {})
    rubric = build_council_rubric(domain_id)
    findings: List[Dict[str, Any]] = []

    need_tags = scan_need_tags(text)
    enforce_need = bool(ctx.get("publish_gate", False) or ctx.get("enforce_need_gate", False))
    for nt in need_tags:
        findings.append(
            {
                "rule_id": "editorial-unresolved-need-tag",
                "severity": "blocking" if enforce_need else "review_required",
                "line": int(nt["line"]),
                "message": f"Unresolved provenance tag requires primary evidence before publishing: {nt['tag']}",
                "excerpt": nt["tag"][:80],
                "suggestion": f"Supply verified source data for: {nt['prompt']}",
            }
        )

    panel_report: Optional[Dict[str, Any]] = None
    if isinstance(ctx.get("cold_read_panel"), Mapping):
        min_rev = int(ctx.get("min_reviewers", rubric["min_reviewers"]))
        panel_report = validate_cold_read_panel(ctx["cold_read_panel"], text, min_reviewers=min_rev)
        findings.extend(panel_report["findings"])

    eco_report: Optional[Dict[str, Any]] = None
    if ctx.get("producer_id") is not None or ctx.get("critic_id") is not None:
        eco_report = evaluate_eco_gate(
            str(ctx.get("producer_id", "")),
            str(ctx.get("critic_id", "")),
            str(ctx["orchestrator_id"]) if ctx.get("orchestrator_id") is not None else None,
            family_map=ctx.get("family_map") if isinstance(ctx.get("family_map"), Mapping) else None,
            require_cross_family=bool(ctx.get("require_cross_family", False)),
        )
        findings.extend(eco_report["findings"])

    elo_rankings: List[Dict[str, Any]] = []
    if isinstance(ctx.get("elo_matches"), Sequence) and not isinstance(ctx.get("elo_matches"), str):
        elo_rankings = rank_candidates_elo(ctx["elo_matches"])

    disagreements_count = len(panel_report["disagreements"]) if panel_report else 0
    metrics: Dict[str, Any] = {
        "domain_id": rubric["domain_id"],
        "register": rubric["register"],
        "rubric_personas": [p["id"] for p in rubric["personas"]],
        "need_tags_count": len(need_tags),
        "disagreements_count": disagreements_count,
    }
    if panel_report is not None:
        metrics["panel_reviewers"] = panel_report["reviewers_count"]
        metrics["panel_mean_score"] = panel_report["mean_score"]
        metrics["quote_verified_count"] = panel_report["quote_verified_count"]
    if eco_report is not None:
        metrics["eco_cross_family"] = eco_report["cross_family"]

    diagnosis = diagnose_revision_tier(findings, metrics)
    passed = not any(f["severity"] == "blocking" for f in findings)
    return {
        "schema_version": SCHEMA_VERSION,
        "plugin": "editorial_council",
        "passed": passed,
        "rubric": rubric,
        "need_tags": need_tags,
        "panel_report": panel_report,
        "eco_report": eco_report,
        "elo_rankings": elo_rankings,
        "diagnosis": diagnosis,
        "metrics": metrics,
        "findings": findings,
    }


def run_plugin_audit(
    text: str,
    domain_id: str,
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified WriteHub plugin entrypoint discovered automatically by contracts.discover_plugins()."""
    return run_editorial_council(text, domain_id=domain_id, context=context)


__all__ = [
    "build_council_rubric",
    "diagnose_revision_tier",
    "evaluate_eco_gate",
    "rank_candidates_elo",
    "run_editorial_council",
    "run_plugin_audit",
    "scan_need_tags",
    "validate_cold_read_panel",
]
