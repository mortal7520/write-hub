"""Unified 6-gate terminal auditor with detachable module receipts."""

from __future__ import annotations

import re
import sys
from itertools import chain
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..kernel._cap_handlers import module_manifest
from ..kernel.contracts import (
    EvidenceLedger,
    PEER_PLUGIN_SPECS,
    RuleFinding,
    SCHEMA_VERSION,
    TerminalAuditReport,
    _load_overlay_ref,
    run_discovered_plugins,
)
from ..kernel.fast_core import DocumentIR, _fast_key, memoize_call, parse_doc
from ..kernel.module_bus import get_slot_provider, invoke_capability, is_module_enabled, override_state_signature
from ..kernel.registry import check_firewalls_and_blacklist, get_domain
from ..kernel.rule_engine import builtin_packs_gen, lint_text
from .blueprints import _writer_blueprint, dossier_evidence_text

MODULE_MANIFEST = module_manifest(
    "auditor", "surface", fallback="kernel_lint_only",
    uses_slots=["nli_verifier"],
)
_AUDIT_MOD_NAMES: Tuple[str, ...] = tuple(s["module"] for s in PEER_PLUGIN_SPECS) + (
    "writehub.vitality_guard", "writehub.evidence_lock", "writehub.claim_graph", "writehub.provenance_boundary",
)


def filter_editorial_objections(
    all_findings: Sequence[Mapping[str, Any]],
    blocking_reasons: Sequence[str],
) -> List[Dict[str, Any]]:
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
        if (ln, rid) in seen:
            continue
        seen.add((ln, rid))
        filtered.append({
            "severity": sev, "line": ln, "target": rid,
            "action": str(f.get("suggestion") or f.get("need_action") or f.get("message") or ""),
            "guardrail": "Fix the specific span directly without adding defensive apologies or disclaimers.",
        })
        if len(filtered) >= 12:
            break
    return filtered


_SALES_DOMAINS = {"ecommerce_listing", "overseas_en_copy", "email_newsletter_crm"}
_SENTENCE_END = re.compile(r"[。！？!?；;\n]+|\.(?!\d)")
_NON_ASSERTION = re.compile(
    r"目标|假设|假如|如果|计划|争取|希望|预计|能否|是否|可能|未必|不保证|并非|并不|不能|没有|未能|"
    r"\b(?:aims?|goals?|targets?|hypothes(?:is|ize)|hypothetical|if|suppose|might|could|"
    r"plan(?:s|ned)? to|hopes? to|may|not|cannot|whether)\b|^\s*(?:can|does|will|could)\s+(?:it|this|we|you)\b", re.I,
)
_CHANGE = re.compile(r"节省|省下|缩短|减少|降低|提高|提升|增长|加快|"
                     r"\b(?:cuts?|save[sd]?|reduc(?:e[sd]?|tion)|boosts?|increas(?:e[sd]?|ing)|faster)\b", re.I)
_METRIC = re.compile(r"时间|耗时|成本|能耗|效率|速度|转化率|错误率|"
                     r"\b(?:time|costs?|energy|efficiency|speed|conversions?|errors?|throughput)\b", re.I)
_AMOUNT = re.compile(r"\d+(?:\.\d+)?\s*(?:[%％倍×]|percent\b|x\b|小时|分钟|hours?\b|minutes?\b)", re.I)
_AMOUNT_LINK = re.compile(rf"(?:{_CHANGE.pattern}|{_METRIC.pattern})\s*(?:了|约|达|高达|最多|"
                          r"(?:by\s+)?up to|by|as much as)?\s*$", re.I)



def _unsupported_sales_claims(ir: DocumentIR, domain_id: str) -> List[Dict[str, Any]]:
    if domain_id not in _SALES_DOMAINS or not _AMOUNT.search(ir.masked_body):
        return []
    findings = []
    start = 0
    for boundary in chain(_SENTENCE_END.finditer(ir.masked_body), (None,)):
        end = boundary.start() if boundary else len(ir.masked_body)
        sentence = ir.masked_body[start:end]
        offset = start
        start = boundary.end() if boundary else end
        if (boundary and any(mark in boundary[0] for mark in "?？")) or _NON_ASSERTION.search(sentence):
            continue
        for clause in re.finditer(r"[^,，]+", sentence):
            observed = clause[0].strip()
            if not (_CHANGE.search(observed) and _METRIC.search(observed)
                    and any(_AMOUNT_LINK.search(observed[:amount.start()]) for amount in _AMOUNT.finditer(observed))):
                continue
            line = ir.line_at(offset + clause.start() + len(clause[0]) - len(clause[0].lstrip()), "body")
            if re.search(r"[\u4e00-\u9fff]", observed):
                action = f"“{observed}”需要实测依据。请注明对照基线、测试条件和结果，或删去这项量化承诺。"
            else:
                action = f'For “{observed}”, cite the baseline, test conditions and measured result, or remove the quantified promise.'
            findings.append({"code": "unsupported-product-outcome", "severity": "blocking", "line": line,
                             "observed": observed, "message": action, "need_action": action})
    return findings


def _collect_blocking(
    lint_rep: Any, fw_rep: Mapping[str, Any], ev_rep: Optional[Mapping[str, Any]],
    plugin_summaries: Sequence[Mapping[str, Any]], plugin_findings: Sequence[Any],
) -> List[str]:
    reasons: List[str] = []
    if not lint_rep.passed:
        reasons.extend(f"[{f.pack}/{f.rule_id}:L{f.line}] {f.message}" for f in lint_rep.findings if f.severity == "blocking")
    if not fw_rep.get("passed", True):
        reasons.extend(f"[{f.get('code')}:L{f.get('line', 1)}] {f.get('message')}" for f in fw_rep.get("findings", ()) if f.get("severity") == "blocking")
    if ev_rep is not None and not ev_rep.get("passed", True):
        reasons.extend(f"[{f.get('code')}] {f.get('message')}" for f in ev_rep.get("findings", ()) if f.get("severity") == "blocking")
    blocking_packs = {pf.pack for pf in plugin_findings if pf.severity == "blocking"}
    reasons.extend(f"[{pf.pack}/{pf.rule_id}:L{pf.line}] {pf.message}" for pf in plugin_findings if pf.severity == "blocking")
    reasons.extend(
        f"[{ps.get('module')}] Plugin reported failed check."
        for ps in plugin_summaries
        if ps.get("passed") is False and str(ps.get("module", "")).rsplit(".", 1)[-1] not in blocking_packs
    )
    return reasons


def _build_reader_check(domain_id: str, text: str, *, has_evidence: bool) -> Dict[str, Any]:
    prof = get_domain(domain_id)
    zh = any("\u3400" <= ch <= "\u9fff" for ch in text) or prof.language == "zh"
    bp = _writer_blueprint(domain_id, text if zh else "")
    readback = bp[3][0] if bp[3] else ""
    if zh:
        scope = "本次机检核查了显性规则、格式与所供材料的事实边界。" if has_evidence else "本次机检核查了显性规则与格式；未提供对照材料，未做事实核验。"
        note = "机检通过只说明未触发明面规则，不能替代目标读者的理解、决定或感受；样式指标与检出率也不是原创性或写作好坏的依据。"
    else:
        scope = "Automated checks covered explicit lint, hygiene, and claim boundaries against supplied evidence." if has_evidence else "Automated checks covered explicit lint and hygiene rules; no source evidence was supplied for fact verification."
        note = "Passing automated checks only means no explicit rule triggered; it cannot replace your intended reader's judgment, and style metrics never establish quality or authorship."
    return {"readback_question": readback, "mechanical_scope": scope, "human_judgment_note": note}


def run_unified_audit(
    text: str,
    domain_id: str,
    *,
    evidence_text: Optional[str] = None,
    evidence_ledger: Optional[EvidenceLedger] = None,
    assignment_prompt: str = "",
    packs_dir: Optional[Path] = None,
    extra_packs: Sequence[str] = (),
    overlay: Optional[Mapping[str, Any]] = None,
    strict_provenance: bool = True,
    require_anchor_retention: bool = False,
    context: Optional[Mapping[str, Any]] = None,
    doc_ir: Optional[DocumentIR] = None,
    calibration_spec: Optional[Mapping[str, Any]] = None,
    dossier: Optional[Mapping[str, Any]] = None,
    manuscript_files: Optional[Mapping[str, str]] = None,
    requirements: Optional[Sequence[Any]] = None,
    pack_memo: Optional[Dict[Any, Any]] = None,
) -> TerminalAuditReport:
    ov = overlay if overlay is not None else _load_overlay_ref()
    prompt_str = (assignment_prompt or "").strip() or str((context or {}).get("assignment_prompt") or (context or {}).get("prompt") or "").strip()
    can_memo = (
        evidence_ledger is None and packs_dir is None and overlay is None and doc_ir is None
        and not ov.get("extra_packs_dirs") and not context and calibration_spec is None and dossier is None
        and manuscript_files is None and not requirements and pack_memo is None
    )

    def _run() -> TerminalAuditReport:
        ir = doc_ir if doc_ir is not None else parse_doc(text)
        lint_rep = lint_text(text, domain_id, packs_dir=packs_dir, extra_packs=extra_packs, overlay=ov, doc_ir=ir, pack_memo=pack_memo)
        fw_rep = check_firewalls_and_blacklist(text, domain_id, overlay=ov, doc_ir=ir)
        receipts: List[Dict[str, Any]] = []
        ledger = evidence_ledger
        ev_raw = evidence_text if (evidence_text is not None and evidence_text.strip()) else (dossier_evidence_text(dossier) if isinstance(dossier, Mapping) else "")
        if ledger is None and ev_raw.strip():
            ev_call = invoke_capability(
                "evidence_lock:extract_ledger",
                {"source_text": ev_raw, "source_label": "dossier" if evidence_text is None and isinstance(dossier, Mapping) else "evidence"},
                fallback_fn=lambda: None,
            )
            ledger = ev_call["result"]
            receipts.append({"module_id": "evidence_lock", "status": "DETACHED" if ev_call["used_fallback"] else "READY"})
        else:
            receipts.append({"module_id": "evidence_lock", "status": "READY" if is_module_enabled("evidence_lock") else "DETACHED"})
        if ledger is not None:
            v_call = invoke_capability(
                "evidence_lock:verify",
                {"draft_text": text, "ledger": ledger, "strict_provenance": strict_provenance, "require_anchor_retention": require_anchor_retention},
                fallback_fn=lambda: {"passed": True, "locked_facts_count": len(ledger.facts), "draft_facts_count": 0, "dropped_anchors": [], "ungrounded_claims": [], "blocking_count": 0, "findings": [], "need_unlocks": []},
            )
            ev_rep = dict(v_call["result"])
            use_nli = get_slot_provider("nli_verifier") not in ("noop", "deterministic-5tuple")
            cg_call = invoke_capability(
                "claim_graph:build",
                {"draft_text": text, "evidence_text": ev_raw, "evidence_ledger": ledger, "strict_provenance": strict_provenance, "doc_ir": ir, "use_local_nli": use_nli},
                fallback_fn=lambda: {"schema_version": SCHEMA_VERSION, "skipped": True, "passed": True, "claims_count": 0, "nodes": [], "edges": []},
            )
            cg = dict(cg_call["result"])
            receipts.append({"module_id": "claim_graph", "status": "DETACHED" if cg_call["used_fallback"] else "READY"})
            ev_rep["claim_graph"] = cg
            if strict_provenance and not cg.get("passed", True):
                ev_rep["passed"] = False
                for nd in cg.get("nodes", ()):
                    if nd.get("status") in ("contradicted", "unverified"):
                        ev_rep["blocking_count"] = int(ev_rep.get("blocking_count", 0)) + 1
                        na = nd.get("need_action", "")
                        if na and na not in ev_rep["need_unlocks"]:
                            ev_rep["need_unlocks"].append(na)
                        ev_rep["findings"].append({"code": f"claim-graph-{nd['status']}", "severity": "blocking", "line": nd.get("line", 1), "message": f"Claim {nd.get('claim_id', '')} ({nd['status']}): {nd.get('conflict') or nd.get('text', '')[:80]}", "observed": nd.get("text", "")[:80], "need_action": na})
        else:
            cg_call = invoke_capability(
                "claim_graph:build",
                {"draft_text": text, "evidence_text": "", "strict_provenance": False, "doc_ir": ir},
                fallback_fn=lambda: {"schema_version": SCHEMA_VERSION, "skipped": True, "claims_count": 0, "nodes": [], "edges": []},
            )
            cg = dict(cg_call["result"])
            receipts.append({"module_id": "claim_graph", "status": "DETACHED" if cg_call["used_fallback"] else "READY"})
            ev_rep = {"passed": True, "locked_facts_count": 0, "draft_facts_count": 0, "dropped_anchors": [], "ungrounded_claims": [], "blocking_count": 0, "findings": [], "need_unlocks": [], "skipped": True, "claim_graph": cg}
        if prompt_str:
            pb_call = invoke_capability(
                "provenance_boundary:check",
                {"draft_text": text, "assignment_prompt": prompt_str, "evidence_text": ev_raw, "evidence_ledger": ledger, "domain_id": lint_rep.domain_id, "strict_provenance": strict_provenance, "doc_ir": ir},
                fallback_fn=lambda: None,
            )
            receipts.append({"module_id": "provenance_boundary", "status": "DETACHED" if pb_call["used_fallback"] else "READY"})
            if isinstance(pb_call["result"], Mapping) and pb_call["result"].get("findings"):
                pb_res = pb_call["result"]
                pb_fnds = list(pb_res["findings"])
                ev_rep["skipped"] = False
                ev_rep["findings"].extend(pb_fnds)
                ev_rep["need_unlocks"].extend(u for u in pb_res.get("need_unlocks", ()) if u and u not in ev_rep["need_unlocks"])
                ev_rep["ungrounded_claims"].extend(pb_res.get("ungrounded_claims", ()))
                if strict_provenance and not pb_res.get("passed", True):
                    ev_rep["passed"] = False
                    ev_rep["blocking_count"] = int(ev_rep.get("blocking_count", 0)) + sum(1 for x in pb_fnds if x.get("severity") == "blocking")
        if ledger is None or not ledger.facts:
            promises = _unsupported_sales_claims(ir, lint_rep.domain_id)
            if promises:
                ev_rep.update(passed=False, skipped=False)
                ev_rep["blocking_count"] += len(promises)
                if ledger is None:
                    ev_rep["draft_facts_count"] = len(promises)
                ev_rep["findings"].extend(promises)
                ev_rep["need_unlocks"].extend(item["need_action"] for item in promises)
                ev_rep["ungrounded_claims"].extend(item["observed"] for item in promises)
        plugin_ctx: Dict[str, Any] = {"_doc_ir": ir, "register": lint_rep.register, "metrics": lint_rep.metrics, "_module_receipts": receipts}
        if context:
            plugin_ctx.update(context)
            plugin_ctx["_doc_ir"] = ir
            plugin_ctx["register"] = context.get("register", lint_rep.register)
            plugin_ctx["metrics"] = context.get("metrics", lint_rep.metrics)
            plugin_ctx["_module_receipts"] = receipts
        if calibration_spec is not None:
            plugin_ctx["calibration_spec"] = dict(calibration_spec)
        elif isinstance(dossier, Mapping) and isinstance(dossier.get("calibration_spec"), Mapping) and int(dossier["calibration_spec"].get("exemplar_count", 0) or 0) > 0:
            plugin_ctx["calibration_spec"] = dict(dossier["calibration_spec"])
        if dossier is not None:
            plugin_ctx["dossier"] = dict(dossier)
        if manuscript_files is not None:
            plugin_ctx["manuscript_files"] = dict(manuscript_files)
        if requirements:
            plugin_ctx["requirements"] = list(requirements)
        plugin_summaries, plugin_findings = run_discovered_plugins(text, domain_id, plugin_ctx)
        vg_call = invoke_capability("vitality_guard:audit", {"text": text, "domain_id": domain_id, "context": plugin_ctx}, fallback_fn=lambda: None)
        receipts.append({"module_id": "vitality_guard", "status": "DETACHED" if vg_call["used_fallback"] else "READY"})
        if isinstance(vg_call["result"], Mapping):
            for vf in vg_call["result"].get("findings") or ():
                if isinstance(vf, Mapping):
                    plugin_findings.append(RuleFinding(str(vf.get("rule_id", "vitality")), "vitality_guard", str(vf.get("severity", "advisory")), int(vf.get("line", 1) or 1), str(vf.get("message", "")), str(vf.get("excerpt", "")), str(vf.get("suggestion", ""))))
        rw_call = invoke_capability("xray_engine:suggest_rewrites", {"text": text, "domain_id": domain_id, "doc_ir": ir}, fallback_fn=lambda: [])
        span_rws = list(rw_call["result"]) if isinstance(rw_call["result"], list) else []
        blocking_reasons = _collect_blocking(lint_rep, fw_rep, ev_rep, plugin_summaries, plugin_findings)
        lint_dict = lint_rep.to_dict()
        pf_dicts = [pf.to_dict() for pf in plugin_findings]
        if pf_dicts:
            lint_dict["plugin_findings"] = pf_dicts
        combined = list(lint_dict["findings"]) + pf_dicts + list(fw_rep.get("findings", ())) + list(ev_rep.get("findings", ()))
        surgical_brief = filter_editorial_objections(combined, blocking_reasons)
        defensive_cnt = sum(1 for item in combined if str(item.get("rule_id", "")) == "over-defensive-disclaimer")
        return TerminalAuditReport(
            schema_version=SCHEMA_VERSION,
            domain_id=lint_rep.domain_id,
            passed=(len(blocking_reasons) == 0),
            lint=lint_dict,
            firewall=fw_rep,
            evidence=ev_rep,
            plugins=list(plugin_summaries),
            need_unlocks=list(ev_rep.get("need_unlocks", ())),
            blocking_reasons=blocking_reasons,
            claim_graph=cg,
            writer_surgical_brief=surgical_brief,
            defensive_count=defensive_cnt,
            module_receipts=receipts,
            span_rewrites=span_rws,
            reader_check=_build_reader_check(lint_rep.domain_id, text, has_evidence=bool(ledger is not None or ev_raw.strip())),
        )

    if can_memo:
        ev_k = _fast_key(evidence_text) if evidence_text else (0, b"")
        pr_k = _fast_key(prompt_str) if prompt_str else (0, b"")
        mod_ids = (override_state_signature(), *(id(sys.modules.get(m)) for m in _AUDIT_MOD_NAMES))
        pg = builtin_packs_gen()
        key = (*_fast_key(text), domain_id.strip().lower(), tuple(extra_packs), ev_k, pr_k, strict_provenance, require_anchor_retention, ov.get("_ov_sig", ""), mod_ids, pg)
        return memoize_call("audit", key, _run)
    return _run()


def audit_batch_fast(
    text: str, domain_id: str, *, overlay: Mapping[str, Any], doc_ir: DocumentIR, pack_memo: Dict[Any, Any],
) -> Tuple[bool, List[str], int]:
    lint_rep = lint_text(text, domain_id, overlay=overlay, doc_ir=doc_ir, pack_memo=pack_memo)
    fw_rep = check_firewalls_and_blacklist(text, domain_id, overlay=overlay, doc_ir=doc_ir)
    ov_sig = pack_memo.setdefault("_ov_sig", override_state_signature())
    psums, pfnds = run_discovered_plugins(text, domain_id, {"_doc_ir": doc_ir, "_fast_audit": True, "_ov_sig": ov_sig, "register": lint_rep.register, "metrics": lint_rep.metrics})
    promises = _unsupported_sales_claims(doc_ir, lint_rep.domain_id)
    br = _collect_blocking(lint_rep, fw_rep, {"passed": not promises, "findings": promises}, psums, pfnds)
    return len(br) == 0, br, len(lint_rep.findings) + len(pfnds) + len(promises)


__all__ = ["MODULE_MANIFEST", "audit_batch_fast", "filter_editorial_objections", "run_unified_audit"]
