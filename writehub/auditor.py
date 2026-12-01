"""Unified multi-gate audit orchestrator tying together rules, firewalls, evidence lock, and peer plugins."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from .claim_graph import build_claim_evidence_graph
from .contracts import (
    EvidenceLedger,
    SCHEMA_VERSION,
    TerminalAuditReport,
    load_local_overlay,
    run_discovered_plugins,
)
from .evidence_lock import extract_evidence_ledger, verify_against_evidence
from .registry import check_firewalls_and_blacklist
from .rule_engine import lint_text


def filter_editorial_objections(
    all_findings: Sequence[Mapping[str, Any]],
    blocking_reasons: Sequence[str],
) -> List[Dict[str, Any]]:
    """Isolate surgical writer actions from critic noise to prevent over-defensive rewrites (arXiv:2610.36717)."""
    order = {"blocking": 0, "review_required": 1, "advisory": 2}
    seen: set[tuple[int, str]] = set()
    filtered: List[Dict[str, Any]] = []
    has_blocking = len(blocking_reasons) > 0
    for f in sorted(all_findings, key=lambda x: (order.get(str(x.get("severity", "advisory")), 2), int(x.get("line", 1) or 1))):
        sev = str(f.get("severity", "advisory"))
        if has_blocking and sev == "advisory":
            continue
        ln = int(f.get("line", 1) or 1)
        rid = str(f.get("rule_id") or f.get("code") or "rule")
        sig = (ln, rid)
        if sig in seen:
            continue
        seen.add(sig)
        filtered.append(
            {
                "severity": sev,
                "line": ln,
                "target": rid,
                "action": str(f.get("suggestion") or f.get("need_action") or f.get("message") or ""),
                "guardrail": "Fix the specific span directly without adding defensive apologies or disclaimers.",
            }
        )
        if len(filtered) >= 12:
            break
    return filtered


def run_unified_audit(
    text: str,
    domain_id: str,
    *,
    evidence_text: Optional[str] = None,
    evidence_ledger: Optional[EvidenceLedger] = None,
    packs_dir: Optional[Path] = None,
    extra_packs: Sequence[str] = (),
    overlay: Optional[Mapping[str, Any]] = None,
    strict_provenance: bool = True,
    require_anchor_retention: bool = False,
    context: Optional[Mapping[str, Any]] = None,
) -> TerminalAuditReport:
    """Execute rule packs, style firewalls, evidence lock, and peer plugins in one pass."""
    ov = overlay if overlay is not None else load_local_overlay()
    lint_rep = lint_text(
        text,
        domain_id,
        packs_dir=packs_dir,
        extra_packs=extra_packs,
        overlay=ov,
    )
    fw_rep = check_firewalls_and_blacklist(text, domain_id, overlay=ov)

    ledger = evidence_ledger
    if ledger is None and evidence_text is not None and evidence_text.strip():
        ledger = extract_evidence_ledger(evidence_text, source_label="evidence")

    if ledger is not None:
        ev_rep = verify_against_evidence(
            text,
            ledger,
            strict_provenance=strict_provenance,
            require_anchor_retention=require_anchor_retention,
        )
        cg = build_claim_evidence_graph(
            text,
            evidence_ledger=ledger,
            strict_provenance=strict_provenance,
        )
        ev_rep["claim_graph"] = cg
    else:
        cg = build_claim_evidence_graph(text, evidence_text="", strict_provenance=False)
        ev_rep = {
            "passed": True,
            "locked_facts_count": 0,
            "draft_facts_count": 0,
            "dropped_anchors": [],
            "ungrounded_claims": [],
            "blocking_count": 0,
            "findings": [],
            "need_unlocks": [],
            "skipped": True,
            "claim_graph": cg,
        }

    plugin_ctx = dict(context or {})
    plugin_ctx.setdefault("register", lint_rep.register)
    plugin_ctx.setdefault("metrics", lint_rep.metrics)
    plugin_summaries, plugin_findings = run_discovered_plugins(text, domain_id, plugin_ctx)

    blocking_reasons: List[str] = []
    if not lint_rep.passed:
        for f in lint_rep.findings:
            if f.severity == "blocking":
                blocking_reasons.append(f"[{f.pack}/{f.rule_id}:L{f.line}] {f.message}")
    if not fw_rep.get("passed", True):
        for f in fw_rep.get("findings", ()):
            if f.get("severity") == "blocking":
                blocking_reasons.append(f"[{f.get('code')}:L{f.get('line', 1)}] {f.get('message')}")
    if not ev_rep.get("passed", True):
        for f in ev_rep.get("findings", ()):
            if f.get("severity") == "blocking":
                blocking_reasons.append(f"[{f.get('code')}] {f.get('message')}")
    for pf in plugin_findings:
        if pf.severity == "blocking":
            blocking_reasons.append(f"[{pf.pack}/{pf.rule_id}:L{pf.line}] {pf.message}")

    for ps in plugin_summaries:
        if ps.get("passed") is False and ps.get("findings_count", 0) == 0:
            blocking_reasons.append(f"[{ps.get('module')}] Plugin reported failed check.")

    plugin_payloads = list(plugin_summaries)
    lint_dict = lint_rep.to_dict()
    if plugin_findings:
        lint_dict["plugin_findings"] = [pf.to_dict() for pf in plugin_findings]

    combined = (
        [f.to_dict() for f in lint_rep.findings]
        + [pf.to_dict() for pf in plugin_findings]
        + list(fw_rep.get("findings", ()))
        + list(ev_rep.get("findings", ()))
    )
    surgical_brief = filter_editorial_objections(combined, blocking_reasons)
    defensive_cnt = sum(1 for item in combined if str(item.get("rule_id", "")) == "over-defensive-disclaimer")

    return TerminalAuditReport(
        schema_version=SCHEMA_VERSION,
        domain_id=lint_rep.domain_id,
        passed=(len(blocking_reasons) == 0),
        lint=lint_dict,
        firewall=fw_rep,
        evidence=ev_rep,
        plugins=plugin_payloads,
        need_unlocks=list(ev_rep.get("need_unlocks", ())),
        blocking_reasons=blocking_reasons,
        claim_graph=cg,
        writer_surgical_brief=surgical_brief,
        defensive_count=defensive_cnt,
    )
