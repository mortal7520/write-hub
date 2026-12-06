"""Four-persona cold-read panel, E-C-O gate & Elo ranker."""

from __future__ import annotations
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from ..kernel._cap_handlers import module_manifest
from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.fast_core import WS_RE, get_ir, mk_fnd
from ..kernel.module_bus import invoke_capability
from ..kernel.registry import get_domain

MODULE_MANIFEST = module_manifest(
    "editorial_council", "plugin", fallback="skip_in_audit",
    uses_slots=["council_orchestrator"],
)

_NEED_RE = re.compile(r"\[NEED\s*:?\s*([^\]]+)\]", re.I)
_SYCOPHANCY = ("masterpiece", "flawless", "looks great", "no flaws", "perfect", "整体很好", "没有问题", "非常完美", "写得很好")
_ROSTERS = {r[0]: tuple(tuple(x.split(":", 1)) for x in r[1].split(";")) for ln in """
novel_female|emotional_subtext_reader:Subtext & restraint;serial_retention_reader:8%-24% dialogue & hooks;acoustic_cadence_editor:Cadence & stock tells;hostile_continuity_auditor:Timeline & prop logic
novel_male|cold_prose_gatekeeper:Cold prose & de-translationese;pacing_escalation_reader:Payoff & smart foes;character_consistency_critic:Motive & voice;world_logic_auditor:Scaling & CanonIR
drama_vertical|frame_one_hook_judge:0-3s hook & micro-acting;oral_cadence_director:<=4.2 chars/s & <=30% VO;substyle_firewall_checker:Zero trope bleed;continuity_cliffhanger_editor:Prop reveal & pull
wechat_article|mobile_scroll_skeptic:Cold lead & <=130-char blocks;claim_evidence_prosecutor:EvidenceLedger backing;humanizer_style_critic:Strip signposts;technical_clarity_reviewer:Workflows & caveats
xhs_cards|card_thumbnail_scanner:<=12-char cover & 3:4 cards;peer_sharing_voice:Natural friend tone;trust_compliance_auditor:Ban absolutes;action_conversion_critic:Save/bookmark hook
short_video_script|first_3sec_retention_judge:0-3s hook sync;live_speaker_coach:Breath rhythm;compliance_screener:Claim proof;loop_ending_editor:Replay sting
ecommerce_listing|skeptical_cold_buyer:Files & OS limits;evidence_claim_prosecutor:Reject fake ROI;ad_compliance_checker:Ad-Law bans;human_seller_voice_keeper:Real seller voice
overseas_en_copy|first_fold_visitor:5s clarity;conversion_swap_tester:Swap Test;proof_compliance_auditor:Benchmarks & caveats;en_humanizer_editor:Cut buzzwords & passive
academic_paper|method_rigor_reviewer:Assumptions & ablations;citation_auditor:\\cite/BibTeX & Fig order;cars_novelty_critic:CARS gap contrast;scholarly_clarity_editor:Math & concise prose
default|skeptical_first_reader:BLUF & fit;evidence_fact_prosecutor:Anchor every claim;style_humanizer_critic:Cut symmetry;risk_compliance_auditor:Enforce boundaries
""".strip().splitlines() for r in (ln.split("|"),)}
def _nw(s: str) -> str:
    return WS_RE.sub(" ", s.strip())
def _cmp(s: str) -> str:
    return re.sub(r"[\W_]+", "", s.lower())
def _fam(aid: str, fm: Optional[Mapping[str, str]] = None) -> str:
    if fm and aid in fm:
        return str(fm[aid]).lower()
    low = aid.strip().lower()
    for fam, kws in (("anthropic", ("claude", "sonnet", "opus")), ("openai", ("gpt", "codex", "o1", "o3", "o4")), ("google", ("gemini", "agy", "antigravity")), ("deepseek", ("deepseek", "dsh")), ("qwen", ("qwen", "tongyi"))):
        if any(k in low for k in kws):
            return fam
    return low or "unknown"
def build_council_rubric(domain_id: str = "general_prose_biz") -> Dict[str, Any]:
    prof = get_domain(domain_id)
    raw = _ROSTERS.get(prof.domain_id) or _ROSTERS["academic_paper" if prof.family == "academic_ip" else "default"]
    return {"domain_id": prof.domain_id, "register": prof.register, "blind_eval": True, "require_verbatim_quotes": True, "min_reviewers": 4, "personas": [{"id": i, "focus": f} for i, f in raw]}
def scan_need_tags(text: str) -> List[Dict[str, Any]]:
    if "[need" not in text.lower():
        return []
    ir = get_ir(text)
    return [{"tag": m.group(0), "prompt": m.group(1).strip(), "line": ir.line_at(m.start(), "raw")} for m in _NEED_RE.finditer(text)]
def validate_cold_read_panel(panel: Mapping[str, Any], source_text: str, *, min_reviewers: int = 4) -> Dict[str, Any]:
    raw_r = panel.get("reviews") or panel.get("reviewers") or panel.get("judges") or []
    revs = [r for r in raw_r if isinstance(r, Mapping)] if isinstance(raw_r, Sequence) else []
    findings: List[Dict[str, Any]] = []
    if len(revs) < min_reviewers:
        findings.append(mk_fnd("council-insufficient-personas", "blocking", 1, f"Editorial council needs >= {min_reviewers} reviewers (got {len(revs)}).", sug="Gather all 4 domain personas."))
    sn, sc, seen, scores, verdicts, q_ok = _nw(source_text), _cmp(source_text), set(), [], {}, 0
    for idx, rev in enumerate(revs, start=1):
        pers = str(rev.get("persona") or rev.get("role") or rev.get("reviewer_id") or f"reviewer_{idx}").strip()
        if (pk := pers.lower()) in seen:
            findings.append(mk_fnd("council-duplicate-persona", "blocking", 1, f"Duplicate persona '{pers}'.", pers, "Assign distinct lenses."))
        seen.add(pk)
        rq = rev.get("quotes") if rev.get("quotes") is not None else ([rev.get("quote")] if rev.get("quote") is not None else ())
        ql = [str(rq).strip()] if isinstance(rq, str) and rq.strip() else ([str(q).strip() for q in rq if str(q).strip()] if isinstance(rq, Sequence) and not isinstance(rq, str) else [])
        if not ql:
            findings.append(mk_fnd("council-missing-verbatim-quote", "review_required", 1, f"Reviewer '{pers}' cited zero verbatim quotes.", pers, "Require exact source quotes."))
        else:
            for q in ql:
                if q in source_text or _nw(q) in sn or (len(_cmp(q)) >= 4 and _cmp(q) in sc):
                    q_ok += 1
                else:
                    findings.append(mk_fnd("hallucinated-review-quote", "blocking", 1, f"Reviewer '{pers}' quote not in source: '{q[:64]}'.", q[:80], "Anchor to disk text."))
        if isinstance(rev.get("score"), (int, float)):
            scores.append((pers, float(rev["score"])))
        if (vv := str(rev.get("verdict", "")).strip().upper()):
            verdicts[pers] = vv
        notes = str(rev.get("notes") or rev.get("summary") or "")
        wk = rev.get("weaknesses") or rev.get("flaws") or rev.get("issues") or []
        if any(h in notes.lower() for h in _SYCOPHANCY) and not (bool(wk) if isinstance(wk, Sequence) and not isinstance(wk, str) else bool(str(wk).strip())):
            findings.append(mk_fnd("council-empty-sycophancy", "review_required", 1, f"Reviewer '{pers}' gave empty praise.", notes[:80], "Cite at least one concrete flaw."))
    dis: List[Dict[str, Any]] = []
    if len(scores) >= 2 and (sp := round((ss := sorted(scores, key=lambda x: x[1]))[-1][1] - ss[0][1], 2)) >= 2.0:
        dis.append({"type": "score_spread", "spread": sp, "lowest": {"persona": ss[0][0], "score": ss[0][1]}, "highest": {"persona": ss[-1][0], "score": ss[-1][1]}})
    if (ps := [p for p, v in verdicts.items() if v in ("PASS", "ACCEPT", "APPROVE")]) and (fs := [p for p, v in verdicts.items() if v in ("FAIL", "REJECT", "REVISE", "BLOCK")]):
        dis.append({"type": "verdict_split", "pass_personas": ps, "fail_personas": fs})
    return {"passed": not any(f["severity"] == "blocking" for f in findings), "reviewers_count": len(revs), "quote_verified_count": q_ok, "disagreements": dis, "mean_score": round(sum(s for _, s in scores) / len(scores), 2) if scores else None, "findings": findings}
def evaluate_eco_gate(producer_id: str, critic_id: str, orchestrator_id: Optional[str] = None, *, family_map: Optional[Mapping[str, str]] = None, require_cross_family: bool = False) -> Dict[str, Any]:
    prod, crit, orch, fnds = producer_id.strip(), critic_id.strip(), (orchestrator_id or "").strip(), []
    if not prod or not crit:
        fnds.append(mk_fnd("eco-missing-identity", "blocking", 1, "producer_id and critic_id required.", sug="Record actor IDs."))
    elif prod.lower() == crit.lower():
        fnds.append(mk_fnd("eco-self-certification-forbidden", "blocking", 1, f"Producer '{prod}' cannot critique itself.", f"producer={prod}, critic={crit}", "Use independent critic."))
    if orch and crit and orch.lower() == crit.lower():
        fnds.append(mk_fnd("eco-orchestrator-critic-overlap", "review_required", 1, f"Orchestrator '{orch}' overlaps critic '{crit}'.", f"orchestrator={orch}", "Separate roles."))
    pf, cf = _fam(prod, family_map), _fam(crit, family_map)
    x_ok = pf != cf
    if require_cross_family and not x_ok and prod and crit and prod.lower() != crit.lower():
        fnds.append(mk_fnd("eco-same-family-critic", "blocking", 1, f"'{prod}' and '{crit}' share family '{pf}'.", f"family={pf}", "Dispatch different family."))
    return {"passed": not any(f["severity"] == "blocking" for f in fnds), "producer": {"id": prod, "family": pf}, "critic": {"id": crit, "family": cf}, "orchestrator": {"id": orch} if orch else None, "cross_family": x_ok, "findings": fnds}
def detect_preference_cycles(matches: Sequence[Mapping[str, Any]]) -> List[List[str]]:
    """Detect directed 3-cycles (Condorcet intransitivity A > B > C > A) in pairwise matches."""
    net: Dict[Tuple[str, str], float] = {}
    nodes: set[str] = set()
    for m in matches:
        a, b = str(m.get("a") or m.get("candidate_a") or "").strip(), str(m.get("b") or m.get("candidate_b") or "").strip()
        if not a or not b or a == b:
            continue
        nodes.update((a, b))
        w = str(m.get("winner", "")).strip().lower()
        if not w and isinstance(m.get("score_a"), (int, float)) and isinstance(m.get("score_b"), (int, float)):
            w = "a" if float(m["score_a"]) > float(m["score_b"]) else ("b" if float(m["score_b"]) > float(m["score_a"]) else "draw")
        if w in ("a", a.lower()):
            net[(a, b)] = net.get((a, b), 0.0) + 1.0
            net[(b, a)] = net.get((b, a), 0.0) - 1.0
        elif w in ("b", b.lower()):
            net[(b, a)] = net.get((b, a), 0.0) + 1.0
            net[(a, b)] = net.get((a, b), 0.0) - 1.0
    beats = {u: {v for v in nodes if net.get((u, v), 0.0) > 0.0} for u in nodes}
    ordered = sorted(nodes)
    idx_of = {u: i for i, u in enumerate(ordered)}
    cycles: List[List[str]] = []
    for a in ordered:
        for b in sorted(beats[a]):
            for c in sorted(beats[b]):
                if a in beats[c] and idx_of[a] < idx_of[b] and idx_of[a] < idx_of[c]:
                    cycles.append([a, b, c])
    return cycles


def rank_candidates_elo(matches: Sequence[Mapping[str, Any]], *, k_factor: float = 24.0, base_rating: float = 1500.0) -> List[Dict[str, Any]]:
    rat, st = {}, {}
    for m in matches:
        a, b = str(m.get("a") or m.get("candidate_a") or "").strip(), str(m.get("b") or m.get("candidate_b") or "").strip()
        if not a or not b or a == b:
            continue
        for c in (a, b):
            rat.setdefault(c, float(base_rating))
            st.setdefault(c, {"wins": 0, "losses": 0, "draws": 0})
        w = str(m.get("winner", "")).strip().lower()
        if not w and isinstance(m.get("score_a"), (int, float)) and isinstance(m.get("score_b"), (int, float)):
            w = "a" if float(m["score_a"]) > float(m["score_b"]) else ("b" if float(m["score_b"]) > float(m["score_a"]) else "draw")
        sa, sb = (1.0, 0.0) if w in ("a", a.lower()) else ((0.0, 1.0) if w in ("b", b.lower()) else (0.5, 0.5))
        st[a]["wins" if sa == 1.0 else "losses" if sa == 0.0 else "draws"] += 1
        st[b]["wins" if sb == 1.0 else "losses" if sb == 0.0 else "draws"] += 1
        ea = 1.0 / (1.0 + 10.0 ** ((rat[b] - rat[a]) / 400.0))
        rat[a] += k_factor * (sa - ea)
        rat[b] += k_factor * (sb - (1.0 - ea))
    return [{"rank": idx, "candidate_id": cid, "rating": round(v, 2), **st[cid]} for idx, (cid, v) in enumerate(sorted(rat.items(), key=lambda kv: (-kv[1], kv[0])), start=1)]
def diagnose_revision_tier(findings: Sequence[Mapping[str, Any]], metrics: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    blk, rev, adv = sum(1 for f in findings if f.get("severity") == "blocking"), sum(1 for f in findings if f.get("severity") == "review_required"), sum(1 for f in findings if f.get("severity") == "advisory")
    m = dict(metrics or {})
    dis, nt = int(m.get("disagreements_count", 0)), int(m.get("need_tags_count", 0))
    tier, plan = ("A_REBUILD", "Resolve blocking structural/E-C-O failures.") if (blk >= 2 or (blk >= 1 and (dis >= 1 or nt >= 2))) else (("B_PROTECT_VOICE_TRIM", "Keep voice; fix gaps/splits.") if (blk >= 1 or rev >= 1 or nt >= 1) else (("C_MICRO_EDIT", "Tighten isolated lines.") if adv >= 1 else ("PASS", "Cleared council gates.")))
    return {"diagnosis": tier, "plan": plan, "counts": {"blocking": blk, "review_required": rev, "advisory": adv}}
def run_editorial_council(text: str, domain_id: str = "general_prose_biz", context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    ctx = context or {}
    if ctx.get("_fast_audit") and "[" not in text and not isinstance(ctx.get("cold_read_panel"), Mapping) and ctx.get("producer_id") is None and ctx.get("critic_id") is None and not (isinstance(ctx.get("elo_matches"), Sequence) and not isinstance(ctx.get("elo_matches"), str)):
        return {"schema_version": SCHEMA_VERSION, "plugin": "editorial_council", "passed": True, "findings": [], "metrics": {}}
    rub, fnds = build_council_rubric(domain_id), []
    nts, enf = scan_need_tags(text), bool(ctx.get("publish_gate", False) or ctx.get("enforce_need_gate", False))
    fnds.extend(mk_fnd("editorial-unresolved-need-tag", "blocking" if enf else "review_required", int(n["line"]), f"Unresolved provenance: {n['tag']}", n["tag"][:80], f"Supply: {n['prompt']}") for n in nts)
    pan = validate_cold_read_panel(ctx["cold_read_panel"], text, min_reviewers=int(ctx.get("min_reviewers", rub["min_reviewers"]))) if isinstance(ctx.get("cold_read_panel"), Mapping) else None
    if pan:
        fnds.extend(pan["findings"])
    eco = evaluate_eco_gate(str(ctx.get("producer_id", "")), str(ctx.get("critic_id", "")), str(ctx["orchestrator_id"]) if ctx.get("orchestrator_id") is not None else None, family_map=ctx.get("family_map") if isinstance(ctx.get("family_map"), Mapping) else None, require_cross_family=bool(ctx.get("require_cross_family", False))) if (ctx.get("producer_id") is not None or ctx.get("critic_id") is not None) else None
    if eco:
        fnds.extend(eco["findings"])
    elo_in = ctx["elo_matches"] if isinstance(ctx.get("elo_matches"), Sequence) and not isinstance(ctx.get("elo_matches"), str) else ()
    elo = rank_candidates_elo(elo_in) if elo_in else []
    cycles = detect_preference_cycles(elo_in) if elo_in else []
    if cycles:
        fnds.append(mk_fnd("council-preference-cycle", "review_required", 1, f"Intransitive preference cycle detected across {len(cycles)} triple(s): {' > '.join(cycles[0])} > {cycles[0][0]}.", " > ".join(cycles[0]), "Run position-swapped tie-break or human author adjudication."))
    mets: Dict[str, Any] = {"domain_id": rub["domain_id"], "register": rub["register"], "rubric_personas": [p["id"] for p in rub["personas"]], "need_tags_count": len(nts), "disagreements_count": len(pan["disagreements"]) if pan else 0, "preference_cycles_count": len(cycles)}
    if pan:
        mets.update({"panel_reviewers": pan["reviewers_count"], "panel_mean_score": pan["mean_score"], "quote_verified_count": pan["quote_verified_count"]})
    if eco:
        mets["eco_cross_family"] = eco["cross_family"]
    return {"schema_version": SCHEMA_VERSION, "plugin": "editorial_council", "passed": not any(f["severity"] == "blocking" for f in fnds), "rubric": rub, "need_tags": nts, "panel_report": pan, "eco_report": eco, "elo_rankings": elo, "preference_cycles": cycles, "diagnosis": diagnose_revision_tier(fnds, mets), "metrics": mets, "findings": fnds}
def run_plugin_audit(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    return run_editorial_council(text, domain_id=domain_id, context=context)
__all__ = ["build_council_rubric", "detect_preference_cycles", "diagnose_revision_tier", "evaluate_eco_gate", "rank_candidates_elo", "run_editorial_council", "run_plugin_audit", "scan_need_tags", "validate_cold_read_panel"]
