"""Unified writing pipeline (`wh run` / `writehub_pipeline`) with Objection-Isolation Harness."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional

from ..kernel._cap_handlers import module_manifest
from ..kernel.module_bus import invoke_capability
from ..kernel.polisher_core import polish_text
from ..kernel.registry import route_task
from ..kernel.store import WriteHubStore
from .auditor import run_unified_audit
from .blueprints import compile_writing_brief, dossier_evidence_text

MODULE_MANIFEST = module_manifest(
    "pipeline", "surface", fallback="deterministic_polisher",
    uses_slots=["rewrite_llm", "nli_verifier"],
)

_META_NOISE_RE = re.compile(
    r"(?:\bReviewer\s*#\d+\s*:?|\bscore\s*=\s*\d+(?:/\d+)?\s*:?|\bblocking\s*:?|\bseverity\s*=\s*[a-z_]+\s*:?|\[\w[\w/-]*:L\d+\])",
    re.I,
)


def isolate_editorial_objections(audit_report: Mapping[str, Any], *, max_items: int = 5) -> List[Dict[str, Any]]:
    lint_part = audit_report.get("lint") if isinstance(audit_report.get("lint"), Mapping) else {}
    raw_fnds = list(lint_part.get("findings") or ()) + list(lint_part.get("plugin_findings") or ()) + list((audit_report.get("evidence") or {}).get("findings") or ())
    sev_rank = {"blocking": 0, "review_required": 1, "advisory": 2}
    raw_fnds.sort(key=lambda f: (sev_rank.get(str(f.get("severity", "advisory")), 2), int(f.get("line", 1) or 1)))
    isolated: List[Dict[str, Any]] = []
    seen: set[tuple[int, str]] = set()
    for f in raw_fnds:
        ln = int(f.get("line", 1) or 1)
        rid = str(f.get("rule_id") or f.get("code") or "span-edit")
        if (ln, rid) in seen:
            continue
        seen.add((ln, rid))
        raw_inst = str(f.get("suggestion") or f.get("need_action") or f.get("message") or "").strip()
        cleaned = _META_NOISE_RE.sub("", raw_inst).strip(" :;-")
        if not cleaned:
            cleaned = "State the concrete factual claim directly at this span."
        isolated.append({
            "line": ln,
            "target_rule": rid,
            "positive_instruction": cleaned,
            "anti_hedge_guardrail": "Apply the edit directly without adding defensive disclaimers ('It should be noted that...') or meta-commentary.",
        })
        if len(isolated) >= max(1, int(max_items)):
            break
    return isolated


def run_writing_pipeline(
    text_or_prompt: str,
    *,
    action: str = "refactor",
    domain_id: Optional[str] = None,
    evidence_text: str = "",
    research_dossier: Optional[Mapping[str, Any]] = None,
    tier: str = "deterministic",
    checkpoint_id: str = "",
    rewritten_masked_text: str = "",
    store: Optional[WriteHubStore] = None,
) -> Dict[str, Any]:
    act = action.strip().lower()
    tr = tier.strip().lower()
    if act == "draft":
        result = {"action": "draft", "tier": tr, "final_text": "", "invariants_verified": False}
        if not text_or_prompt.strip():
            return {**result, "ok": False, "status": "needs_author_request", "domain_id": domain_id,
                    "brief": {}, "message": "Describe what you want written."}
        brief = compile_writing_brief(text_or_prompt, domain_id=domain_id, evidence_text=evidence_text,
                                      research_dossier=research_dossier)
        if not evidence_text.strip():
            evidence_text = dossier_evidence_text(research_dossier)
        study_instruction = ("Use brief.work_study to examine how the works handle a writing choice. "
                             "Choose what fits your subject, then build the piece from your own material and judgment. "
                             "Check for borrowed wording, examples or scene sequences before delivery. "
                             if brief.get("work_study") else "")
        return {
            **result, "ok": True, "status": "awaiting_draft", "domain_id": brief["domain_id"], "brief": brief,
            "writer_handoff": {
                "instruction": "Write the piece requested in brief.author_request in the language and voice requested. "
                               "Use the brief and supplied source material. " + study_instruction + "When the draft is ready, add it as text "
                               "to the review call below.",
                "review_call": {"tool": "writehub_pipeline", "arguments": {
                    "action": "audit", "domain_id": brief["domain_id"],
                    "evidence_text": evidence_text,
                }},
            },
        }

    dom = domain_id or route_task(text_or_prompt[:1000] or "general")["domain_id"]

    if act == "commit" or (checkpoint_id and rewritten_masked_text):
        cm_res = invoke_capability(
            "rewrite:commit_checkpoint",
            {"checkpoint_id": checkpoint_id, "rewritten_masked_text": rewritten_masked_text, "store": store},
            fallback_fn=lambda: {"ok": False, "invariants_verified": False, "rolled_back": True, "final_text": text_or_prompt, "reason": "rewrite_runner_detached"},
        )["result"]
        post = run_unified_audit(str(cm_res.get("final_text", "")), dom, evidence_text=evidence_text or None).to_dict()
        return {**dict(cm_res), "domain_id": dom, "action": "commit", "tier": "agent", "audit_passed": post["passed"], "post_audit": post}

    pre_audit = run_unified_audit(text_or_prompt, dom, evidence_text=evidence_text or None).to_dict()
    objections = isolate_editorial_objections(pre_audit)
    if act == "audit":
        return {"ok": True, "domain_id": dom, "action": "audit", "tier": tr, "audit_passed": pre_audit["passed"], "isolated_objections": objections, "invariants_verified": True, "final_text": text_or_prompt, "audit": pre_audit}

    if tr == "agent":
        cp_call = invoke_capability(
            "rewrite:prepare_checkpoint",
            {"text": text_or_prompt, "domain_id": dom, "operation": act, "surgical_brief": objections, "store": store},
            fallback_fn=lambda: {"ok": False, "status": "module_detached", "module_id": "rewrite_runner"},
        )
        return {
            "ok": bool(cp_call["result"].get("ok", False)),
            "status": "checkpoint_prepared" if cp_call["result"].get("ok") else "module_detached",
            "domain_id": dom,
            "action": act,
            "tier": "agent",
            "checkpoint": cp_call["result"],
            "isolated_objections": objections,
            "invariants_verified": True,
            "final_text": text_or_prompt,
        }

    if tr == "local":
        loc_res = invoke_capability(
            "rewrite:local_sidecar",
            {"text": text_or_prompt, "domain_id": dom},
            fallback_fn=lambda: polish_text(text_or_prompt, domain_id=dom, mode="full"),
        )["result"]
        final_txt = str(loc_res.get("polished_text", text_or_prompt))
        inv_ok = bool(loc_res.get("invariants_verified", True))
        fixes = list(loc_res.get("applied_fixes", ()))
    else:
        pol_mode = "full" if act == "refactor" else "balanced"
        pol_res = polish_text(text_or_prompt, domain_id=dom, mode=pol_mode)
        final_txt = pol_res["polished_text"]
        inv_ok = bool(pol_res["invariants_verified"])
        fixes = list(pol_res["applied_fixes"])

    post_audit = pre_audit if final_txt == text_or_prompt else run_unified_audit(final_txt, dom, evidence_text=evidence_text or None).to_dict()
    return {
        "ok": True,
        "domain_id": dom,
        "action": act,
        "tier": tr,
        "final_text": final_txt,
        "invariants_verified": inv_ok,
        "applied_fixes": fixes,
        "isolated_objections": objections,
        "audit_passed": post_audit["passed"],
        "remaining_objections": isolate_editorial_objections(post_audit),
    }


def register_pipeline_cli(sub: Any, emit_fn: Callable[..., None]) -> None:
    p_run = sub.add_parser("run", aliases=["pipeline"], help="Unified writing/refactor/polish/commit pipeline with PUA checkpoints")
    p_run.add_argument("file", nargs="?")
    p_run.add_argument("--text", default=None)
    p_run.add_argument("--action", choices=["draft", "refactor", "polish", "audit", "commit"], default="refactor",
                       help="draft hands a writing request to the caller; audit checks a written draft")
    p_run.add_argument("--domain", default=None)
    p_run.add_argument("--evidence", default="")
    p_run.add_argument("--dossier", help="Research dossier JSON for preparing an original draft")
    p_run.add_argument("--tier", choices=["deterministic", "local", "agent"], default="deterministic")
    p_run.add_argument("--checkpoint-id", default="")
    p_run.add_argument("--json", action="store_true")

    def _cmd_run(a: argparse.Namespace) -> int:
        raw = a.text if a.text is not None else (Path(a.file).read_text(encoding="utf-8-sig") if a.file else "")
        ev = Path(a.evidence).read_text(encoding="utf-8-sig") if (a.evidence and Path(a.evidence).is_file()) else str(a.evidence or "")
        res = run_writing_pipeline(
            raw,
            action=a.action,
            domain_id=a.domain,
            evidence_text=ev,
            research_dossier=json.loads(Path(a.dossier).read_text(encoding="utf-8-sig")) if a.dossier else None,
            tier=a.tier,
            checkpoint_id=a.checkpoint_id,
            rewritten_masked_text=raw if a.action == "commit" else "",
        )
        emit_fn(res, as_json=a.json)
        return 0 if res.get("ok", True) else 1

    p_run.set_defaults(func=_cmd_run)


__all__ = ["MODULE_MANIFEST", "isolate_editorial_objections", "register_pipeline_cli", "run_writing_pipeline"]
