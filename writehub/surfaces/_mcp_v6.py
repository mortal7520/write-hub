"""MCP v6.0 grouped tool handlers (6 clean tools keeping core=13/studio=23 KV-cache budgets intact)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

from ..kernel.module_bus import detached_receipt, load_optional_module


def dispatch_v6_tool(
    name: str,
    args: Mapping[str, Any],
    *,
    check_roots_fn: Callable[[str, Mapping[str, Any], str], str],
    settings_fn: Callable[[], Mapping[str, Any]],
) -> Optional[Dict[str, Any]]:
    def s(k: str, d: str = "") -> str:
        v = args.get(k, d)
        return d if v is None else str(v)

    if name == "writehub_capture":
        mod = load_optional_module("capture_pipeline")
        if mod is None:
            return detached_receipt("capture_pipeline")
        kb_dir = Path(check_roots_fn(s("kb_dir", "."), settings_fn(), "kb_dir outside allowed workspace roots."))
        return mod.capture_to_kb(
            s("source") or s("text"), kb_dir, kind=s("kind", "auto"), title=s("title"),
            tags=tuple(str(t) for t in (args.get("tags") or ()) if str(t).strip()),
            allow_live_tools=bool(args.get("allow_live_tools", False)),
        )

    if name == "writehub_draftbox":
        mod = load_optional_module("draftbox_hub")
        if mod is None:
            return detached_receipt("draftbox_hub")
        od_raw = s("out_dir").strip()
        od = Path(check_roots_fn(od_raw, settings_fn(), "out_dir outside allowed workspace roots.")) if od_raw else None
        return mod.prepare_draftbox_package(
            s("title", "Untitled Draft"), s("text"), target=s("target", "wechat_clipboard"),
            out_dir=od, recipient=s("recipient"), execute_local=bool(args.get("execute_local", False)),
        )

    if name == "writehub_verify_claims":
        if s("mode", "four_state").strip().lower() == "databind":
            mod = load_optional_module("data_bound_prose")
            if mod is None:
                return detached_receipt("data_bound_prose")
            bdir = Path(check_roots_fn(s("base_dir", "."), settings_fn(), "base_dir outside allowed workspace roots."))
            return mod.compile_data_bound_prose(s("text"), base_dir=bdir, strict=bool(args.get("strict", True)))
        mod = load_optional_module("four_state_verifier")
        if mod is None:
            return detached_receipt("four_state_verifier")
        return mod.verify_claims_four_state(s("draft_text") or s("text"), s("evidence_text"))

    if name == "writehub_argument_review":
        mod = load_optional_module("argument_forensics")
        if mod is None:
            return detached_receipt("argument_forensics")
        act = s("action", "toulmin").strip().lower()
        if act == "hostile":
            return mod.run_hostile_review(s("text"), persona=s("persona", "reviewer2"))
        if act == "aigc_risk":
            return mod.audit_aigc_false_positive_risk(s("text"))
        if act == "origin_bundle":
            return mod.build_origin_proof_bundle(s("doc_id", "document"), s("text"))
        return mod.dissect_toulmin_argument(s("text"), domain_id=s("domain_id", "general_prose_biz"))

    if name == "writehub_fiction_media":
        act = s("action", "golden3").strip().lower()
        if act in ("to_fdx", "to_fountain", "script_coverage"):
            mod = load_optional_module("script_fdx")
            if mod is None:
                return detached_receipt("script_fdx")
            if act == "to_fdx":
                return mod.fountain_to_fdx(s("text"), title=s("title", "Untitled Script"))
            if act == "to_fountain":
                return mod.fdx_to_fountain(s("text"))
            return mod.audit_script_coverage(s("text"))
        if act in ("sparkline", "podcast"):
            mod = load_optional_module("speech_media")
            if mod is None:
                return detached_receipt("speech_media")
            return mod.analyze_duarte_sparkline(s("text")) if act == "sparkline" else mod.build_media_render_plan(s("text"), title=s("title", "Episode"))
        mod = load_optional_module("fiction_craft")
        if mod is None:
            return detached_receipt("fiction_craft")
        chs = args.get("chapters") if isinstance(args.get("chapters"), list) else [s("text")]
        return mod.extract_lorebook(chs) if act == "lorebook" else mod.audit_golden_three_chapters([str(c) for c in chs], platform=s("platform", "qidian"))

    if name == "writehub_gpu_evolve":
        mod = load_optional_module("local_gpu_engine")
        if mod is None:
            return detached_receipt("local_gpu_engine")
        if s("action", "perplexity").strip().lower() == "pareto":
            cands = args.get("candidates")
            if not isinstance(cands, list) or not cands:
                raise ValueError("candidates list is required for pareto action.")
            return mod.evolve_candidates_pareto(
                s("text"), [str(c) for c in cands], domain_id=s("domain_id", "general_prose_biz"),
                evidence_text=s("evidence_text"),
            )
        return mod.analyze_sentence_perplexity(s("text"), allow_live_server=bool(args.get("allow_live_server", False)))

    return None


__all__ = ["dispatch_v6_tool"]
