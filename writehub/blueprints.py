"""Pre-write brief compiler, Situation A/B/C diagnosis, and 12-domain blueprint builder."""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence

from .contracts import SCHEMA_VERSION
from .evidence_lock import extract_evidence_ledger

_DOMAIN_BLUEPRINTS: Dict[str, Dict[str, Any]] = {
    "novel_male": {
        "pipeline_role": "Longform Male-Skew Serial Fiction (Cold Standard Chinese)",
        "beats": [
            "Open inside immediate physical scene tension or world anomaly within 300 chars.",
            "Constrain chapter to 2-3 Pressure Units (Goal -> Obstacle -> Turn -> Carryover).",
            "Slow down pivotal turning moments into concrete sensory beats (Bullet-Time).",
            "Close on an unresolved action, cost, or asymmetric clue hook.",
        ],
        "hard_limits": [
            "Dialogue ratio 14%-35%; avoid rural dialect padding and screenplay tags.",
            "Track physical injuries, prop anchors, and knowledge boundaries in CanonIR.",
        ],
        "cold_read_checks": [
            "Does the antagonist act from independent self-interest rather than delivering clues?",
            "Can every key prop on the character be traced to an earlier unit?",
        ],
    },
    "novel_female": {
        "pipeline_role": "Literary Emotional & Slow-Burn Fiction (Close FID)",
        "beats": [
            "Anchor scene in close third-person or first-person sensory micro-detail.",
            "Earn emotional rupture with lived warmth before irreversible loss.",
            "Deliver confrontation through subtext, withheld replies, and physical objects.",
            "Leave emotional resonance in an unstated gesture rather than an explicit moral.",
        ],
        "hard_limits": [
            "Dialogue ratio 8%-24%; zero gamified system popups or drama camera tags.",
            "Guard against >14-char pre-nominal modifier stacking and abstract emotion labels.",
        ],
        "cold_read_checks": [
            "Would deleting the last explanatory line make the scene hit harder?",
            "Does each character carry an audible voice separation?",
        ],
    },
    "drama_vertical": {
        "pipeline_role": "9:16 Vertical Micro-Drama Audiovisual Script",
        "beats": [
            "Second 0-3: Visual hook or sharp verbal interruption right on frame one.",
            "Second 3-25: Escalate immediate stakes with externalized micro-acting.",
            "Second 25-60: Mid-scene reversal anchored by a physical prop or reveal.",
            "Ending Beat: Hard freeze-frame hook pulling into next episode.",
        ],
        "hard_limits": [
            "Dialogue ratio 35%-90%; spoken cadence <= 4.2 chars/sec; VO/OS <= 30%.",
            "Every action line must be shootable via delta/camera cues, zero unfilmable inner essays.",
        ],
        "cold_read_checks": [
            "Can a viewer understand the conflict muted in 3 seconds?",
            "Is every line short enough to deliver cleanly at 1.5x pace?",
        ],
    },
    "wechat_article": {
        "pipeline_role": "WeChat Column & Technical/Analytical Longform",
        "beats": [
            "Title: Low-defense conversational clarity + 10-char search short-title variant.",
            "Lead (<= 3 mobile paragraphs): Concrete pitfall, cost, or tested finding.",
            "Evidence Body: Grounded measurements, workflows, and comparison tables.",
            "Close: Plain engineering or practical takeaway with zero moralizing fluff.",
        ],
        "hard_limits": [
            "Paragraphs <= 4 mobile lines (~120 chars); zero invented numbers.",
            "Render derived output with 2026 WeChat editor safe <section><p> markup.",
        ],
        "cold_read_checks": [
            "Does every percentage, price, or version trace back to EvidenceLedger?",
            "Are empty signpost transitions ('let us delve into') stripped out?",
        ],
    },
    "xhs_cards": {
        "pipeline_role": "Xiaohongshu 3:4 Visual Card Deck & Note",
        "beats": [
            "Card 1 Cover: <= 12-char specific hook + single visual proof.",
            "Cards 2-4: Before/after steps or crisp checklists (<= 45 chars per card).",
            "Final Card: Clear scope/boundary note and natural bookmark CTA.",
        ],
        "hard_limits": [
            "Zero Ad-Law absolutes or homophone off-platform diversion phrases.",
            "Respect 12-char cover budget and 45-char card body readability.",
        ],
        "cold_read_checks": [
            "Does the cover survive at 360px phone preview width?",
        ],
    },
    "short_video_script": {
        "pipeline_role": "Spoken Short-Video Hook & Narration Script",
        "beats": [
            "[0-3s] Cold Hook: Counter-intuitive fact, visible loss, or verified test result.",
            "[3-25s] Concrete Breakdown: Show exact step, change, or command without essay glue.",
            "[25-50s] Outcome & Loop: Concrete comparison and one natural takeaway.",
        ],
        "hard_limits": [
            "Format beats as [Visual Cue | Est. Seconds | Spoken Line].",
            "Target 180-220 spoken chars/min; strip written conjunctions.",
        ],
        "cold_read_checks": [
            "Read aloud with a stopwatch: does any single spoken line exceed 12 seconds?",
        ],
    },
    "ecommerce_listing": {
        "pipeline_role": "Peer-to-Peer Digital & Product Listing Copy",
        "beats": [
            "Headline + First 125-char fold: Exact deliverable + verified compatibility.",
            "Package Inventory: Exact file count, formats, and tested version.",
            "Fit & Non-Fit Boundary: Who benefits immediately and who should skip.",
            "Fulfillment Flow: Exact delivery path and virtual-goods boundaries.",
        ],
        "hard_limits": [
            "Zero internal draft/QA disclaimers, zero unverified sales/ROI hype, zero Ad-Law bans.",
        ],
        "cold_read_checks": [
            "Does it read like a practical builder explaining real inspected files?",
        ],
    },
    "overseas_en_copy": {
        "pipeline_role": "English SaaS Landing Page & Conversion Copy",
        "beats": [
            "Hero Above-the-Fold: Specific persona + mechanism + measurable outcome.",
            "Problem / Mechanism Split: Replace generic claims with workflow proof.",
            "Proof Block & Caveats: Exact numbers, runtime limits, and transparent trade-offs.",
            "Action CTA: Specific next step matched to buyer readiness.",
        ],
        "hard_limits": [
            "Pass Competitor Swap Test and Seven Sweeps; zero AI buzzword soup.",
        ],
        "cold_read_checks": [
            "Could a direct competitor paste their logo onto this hero unchanged?",
        ],
    },
    "tech_security_report": {
        "pipeline_role": "Clinical Engineering Spec, RFC, Postmortem, or Security Report",
        "beats": [
            "Summary: Affected component, exact condition, and real impact boundary.",
            "Deterministic Reproduction / Design Contract: Step-by-step inputs, requests, outputs.",
            "Root Cause & Verification: Line/symbol anchor + observed post-fix test count.",
        ],
        "hard_limits": [
            "Preserve exact technical terms and clinical tone; zero hype or forced chat filler.",
        ],
        "cold_read_checks": [
            "Can another engineer reproduce or verify every claim from this document alone?",
        ],
    },
    "general_prose_biz": {
        "pipeline_role": "Executive Memo, Proposal, Policy, or Formal Correspondence",
        "beats": [
            "BLUF (Bottom Line Up Front): Decision requested or core conclusion in 2 sentences.",
            "Supporting Structure: Concrete options, constraints, dates, and owners.",
            "Open Risks & Next Action: Specific owner + deadline.",
        ],
        "hard_limits": [
            "Preserve formal register accuracy without chatbot signposts.",
        ],
        "cold_read_checks": [
            "Does the first paragraph carry the main decision even if the reader stops there?",
        ],
    },
    "everyday_writing": {
        "pipeline_role": "Everyday Writing: Messages, Emails, Replies, Notes & Personal Prose",
        "beats": [
            "Direct Entry: Start directly with the real context, answer, or feeling.",
            "Natural Body: Mix short plain lines with lived detail; skip redundant bold-bullet decks.",
            "Clean Close: End with one concrete next step or natural human closing.",
        ],
        "hard_limits": [
            "Ban robotic openers ('I hope this email finds you well') and customer-service sign-offs.",
        ],
        "cold_read_checks": [
            "Would you actually say or send these exact words to a friend or colleague?",
        ],
    },
    "open_source_launch": {
        "pipeline_role": "Bilingual GitHub README, Release Notes, and Show HN Copy",
        "beats": [
            "What & Why in 2 Lines: Exact problem solved + runtime/dependency footprint.",
            "Architecture & Verified Capabilities: Concrete modules, ports, protocols, test counts.",
            "Copy-Pasteable Quickstart: Minimal runnable command block.",
            "License, Boundaries & Provenance: Honest limits and clean attribution.",
        ],
        "hard_limits": [
            "Ban 'thrilled to announce', unquantified superlatives, stacked rockets/emojis, and middle dots.",
        ],
        "cold_read_checks": [
            "Does a skeptical engineer know how it installs, runs, and verifies in 20 seconds?",
        ],
    },
}


def diagnose_situation(draft_text: str, voice_sample: str = "") -> Dict[str, str]:
    """Classify writing request into MarketingSkills-style Situation A/B/C editing triage."""
    clean = draft_text.strip()
    if not clean:
        return {
            "mode": "A_blank_slate_build",
            "strategy": "Compile structural beats and EvidenceLedger first, then draft voice-first before linting.",
        }
    if voice_sample.strip() or len(clean) >= 240:
        return {
            "mode": "B_voice_preserving_surgery",
            "strategy": "Preserve author sentence cadence and protected spans; trim slop and lock ungrounded claims.",
        }
    return {
        "mode": "C_surgical_point_edit",
        "strategy": "Run targeted rule and clarity fixes without flattening crisp short phrasing.",
    }


def compile_writing_brief(
    prompt: str,
    *,
    domain_id: Optional[str] = None,
    channel: Optional[str] = None,
    audience: str = "",
    evidence_text: str = "",
    draft_text: str = "",
    voice_sample: str = "",
    target_length: int = 0,
    canon_summary: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Compile an executable pre-writing brief across all 12 WriteHub domains."""
    # Lazy import prevents circular import with upgraded registry.py.
    from .registry import get_domain, route_task

    routed = route_task(prompt or draft_text, explicit_domain=domain_id, channel=channel)
    dom_id = str(routed["domain_id"])
    prof = get_domain(dom_id)
    blueprint = _DOMAIN_BLUEPRINTS.get(dom_id, _DOMAIN_BLUEPRINTS["general_prose_biz"])
    triage = diagnose_situation(draft_text, voice_sample)

    ev_source = evidence_text.strip() or prompt.strip()
    ledger = extract_evidence_ledger(ev_source, source_label="brief_input") if ev_source else None
    locked_facts = [f.to_dict() for f in ledger.facts[:24]] if ledger is not None else []

    voice_summary: Optional[Dict[str, Any]] = None
    if voice_sample.strip():
        try:
            from .voice_dna import extract_voice_dna

            voice_summary = extract_voice_dna(voice_sample, domain_id=dom_id)
        except Exception:
            voice_summary = None

    rec_min = prof.recommended_length_min
    rec_max = prof.recommended_length_max
    if target_length > 0:
        rec_min = max(40, int(target_length * 0.85))
        rec_max = max(rec_min + 40, int(target_length * 1.15))

    prewrite_checklist: List[str] = [
        f"Lock domain register '{prof.register}' ({prof.language}) and avoid {len(prof.forbidden_cross_domain_terms)} cross-domain bleed markers.",
        "Quote only numbers, dates, prices, and test counts anchored in EvidenceLedger or mark gaps with [NEED: ...].",
        "Run writehub audit after drafting before external delivery or publication.",
    ]
    if canon_summary:
        prewrite_checklist.append("Verify CanonIR physical state, prop materials, and knowledge floor before drafting next unit.")

    from .recipes import list_recipes

    dom_recipes = list_recipes(domain_id=dom_id)
    learned_summary: Dict[str, Any] = {"learned_rules_count": 0, "learned_rules": [], "voice_profiles": []}
    try:
        from .preference_learner import retrieve_cipher_preferences

        learned_summary = retrieve_cipher_preferences(dom_id, limit=5)
    except Exception as exc:
        # Fail-open fallback when local SQLite store is unavailable or locked
        learned_summary["fallback_reason"] = type(exc).__name__

    return {
        "schema_version": SCHEMA_VERSION,
        "domain_id": dom_id,
        "routing": {
            "confidence": routed.get("confidence", 0.5),
            "matched_by": routed.get("matched_by", "default"),
            "matched_terms": routed.get("matched_terms", []),
        },
        "profile": prof.to_dict(),
        "audience": audience.strip() or "Primary domain reader",
        "diagnosis": triage,
        "pipeline_role": blueprint["pipeline_role"],
        "length_budget": {"min": rec_min, "max": rec_max},
        "dialogue_budget": {"min": prof.dialogue_min, "max": prof.dialogue_max},
        "structural_beats": list(blueprint["beats"]),
        "hard_limits": list(blueprint["hard_limits"]),
        "cold_read_questions": list(blueprint["cold_read_checks"]),
        "locked_evidence_count": len(locked_facts),
        "locked_evidence": locked_facts,
        "voice_dna": voice_summary,
        "learned_preferences": learned_summary,
        "recommended_recipes": dom_recipes[:4],
        "canon_context": dict(canon_summary) if canon_summary else None,
        "prewrite_checklist": prewrite_checklist,
    }
