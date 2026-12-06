"""HTTP v6.0 endpoints for capture, draftbox, perplexity, Pareto evolution, data-bound prose, 4-state verifier, Toulmin/hostile/origin, FDX, Golden-3/Lorebook, Sparkline/Podcast."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

from ..kernel.module_bus import detached_receipt, load_optional_module


def handle_v6_post(
    path: str,
    body: Mapping[str, Any],
    *,
    safe_dir_fn: Callable[[str, str], Path],
) -> Optional[Dict[str, Any]]:
    if path == "/api/capture":
        mod = load_optional_module("capture_pipeline")
        if mod is None:
            return detached_receipt("capture_pipeline")
        kb_dir = safe_dir_fn(str(body.get("kb_dir") or "."), "kb_dir outside allowed workspace roots.")
        return mod.capture_to_kb(
            str(body.get("source") or body.get("text") or ""),
            kb_dir,
            kind=str(body.get("kind") or "auto"),
            title=str(body.get("title") or ""),
            tags=tuple(str(t) for t in (body.get("tags") or ()) if str(t).strip()),
            allow_live_tools=bool(body.get("allow_live_tools", False)),
        )

    if path == "/api/draftbox":
        mod = load_optional_module("draftbox_hub")
        if mod is None:
            return detached_receipt("draftbox_hub")
        od_raw = str(body.get("out_dir") or "").strip()
        out_dir = safe_dir_fn(od_raw, "out_dir outside allowed workspace roots.") if od_raw else None
        return mod.prepare_draftbox_package(
            str(body.get("title") or "Untitled Draft"),
            str(body.get("text") or body.get("markdown") or ""),
            target=str(body.get("target") or "wechat_clipboard"),
            out_dir=out_dir,
            recipient=str(body.get("recipient") or ""),
            execute_local=bool(body.get("execute_local", False)),
        )

    if path == "/api/perplexity":
        mod = load_optional_module("local_gpu_engine")
        if mod is None:
            return detached_receipt("local_gpu_engine")
        return mod.analyze_sentence_perplexity(
            str(body.get("text") or ""),
            server_url=str(body.get("server_url") or ""),
            allow_live_server=bool(body.get("allow_live_server", False)),
        )

    if path == "/api/evolve-pareto":
        mod = load_optional_module("local_gpu_engine")
        if mod is None:
            return detached_receipt("local_gpu_engine")
        cands = body.get("candidates")
        cand_list = [str(c) for c in cands] if isinstance(cands, list) else None
        auto_gen = bool(body.get("auto_generate", not cand_list))
        return mod.evolve_candidates_pareto(
            str(body.get("draft_text") or body.get("text") or ""),
            cand_list,
            domain_id=str(body.get("domain_id") or "general_prose_biz"),
            evidence_text=str(body.get("evidence_text") or ""),
            reference_voice=str(body.get("reference_voice") or ""),
            auto_generate=auto_gen,
        )

    if path == "/api/databind":
        mod = load_optional_module("data_bound_prose")
        if mod is None:
            return detached_receipt("data_bound_prose")
        bdir = safe_dir_fn(str(body.get("base_dir") or "."), "base_dir outside allowed workspace roots.")
        if body.get("bindings_manifest"):
            return mod.check_bound_prose_drift(str(body.get("text") or ""), body["bindings_manifest"], base_dir=bdir)
        return mod.compile_data_bound_prose(str(body.get("text") or ""), base_dir=bdir, strict=bool(body.get("strict", True)))

    if path == "/api/verify-claims":
        mod = load_optional_module("four_state_verifier")
        if mod is None:
            return detached_receipt("four_state_verifier")
        kb_raw = str(body.get("kb_dir") or "").strip()
        kb_p = safe_dir_fn(kb_raw, "kb_dir outside allowed workspace roots.") if kb_raw else None
        return mod.verify_claims_four_state(
            str(body.get("draft_text") or body.get("text") or ""),
            str(body.get("evidence_text") or ""),
            kb_dir=kb_p,
            scope_keywords=tuple(str(k) for k in (body.get("scope_keywords") or ()) if str(k).strip()),
        )

    if path == "/api/toulmin":
        mod = load_optional_module("argument_forensics")
        if mod is None:
            return detached_receipt("argument_forensics")
        return mod.dissect_toulmin_argument(str(body.get("text") or ""), domain_id=str(body.get("domain_id") or "general_prose_biz"))

    if path == "/api/hostile":
        mod = load_optional_module("argument_forensics")
        if mod is None:
            return detached_receipt("argument_forensics")
        return mod.run_hostile_review(
            str(body.get("text") or ""),
            persona=str(body.get("persona") or "reviewer2"),
            prior_question_ids=tuple(str(x) for x in (body.get("prior_question_ids") or ())),
        )

    if path == "/api/origin-proof":
        mod = load_optional_module("argument_forensics")
        if mod is None:
            return detached_receipt("argument_forensics")
        if str(body.get("action") or "audit").strip().lower() == "bundle":
            return mod.build_origin_proof_bundle(
                str(body.get("doc_id") or "document"),
                str(body.get("text") or ""),
                snapshots=body.get("snapshots") if isinstance(body.get("snapshots"), list) else (),
                source_notes=body.get("source_notes") if isinstance(body.get("source_notes"), list) else (),
            )
        return mod.audit_aigc_false_positive_risk(str(body.get("text") or ""))

    if path == "/api/fdx":
        mod = load_optional_module("script_fdx")
        if mod is None:
            return detached_receipt("script_fdx")
        act = str(body.get("action") or "to_fdx").strip().lower()
        txt = str(body.get("text") or "")
        if act == "to_fdx":
            return mod.fountain_to_fdx(txt, title=str(body.get("title") or "Untitled Script"))
        if act == "to_fountain":
            return mod.fdx_to_fountain(txt)
        if act == "revision":
            return mod.build_colored_revision_pages(txt, str(body.get("revised_text") or ""), revision_color=str(body.get("color") or "Blue"))
        return mod.audit_script_coverage(txt)

    if path == "/api/golden3":
        mod = load_optional_module("fiction_craft")
        if mod is None:
            return detached_receipt("fiction_craft")
        chs = body.get("chapters")
        if not isinstance(chs, list) or not chs:
            chs = [str(body.get("text") or "")]
        return mod.audit_golden_three_chapters([str(c) for c in chs], platform=str(body.get("platform") or "qidian"))

    if path == "/api/lorebook":
        mod = load_optional_module("fiction_craft")
        if mod is None:
            return detached_receipt("fiction_craft")
        chs = body.get("chapters")
        if isinstance(chs, (list, dict)) and chs:
            return mod.extract_lorebook(chs)
        return mod.extract_lorebook([str(body.get("text") or "")])

    if path == "/api/sparkline":
        mod = load_optional_module("speech_media")
        if mod is None:
            return detached_receipt("speech_media")
        return mod.analyze_duarte_sparkline(str(body.get("text") or ""))

    if path == "/api/podcast":
        mod = load_optional_module("speech_media")
        if mod is None:
            return detached_receipt("speech_media")
        return mod.build_media_render_plan(str(body.get("text") or ""), title=str(body.get("title") or "Episode"))

    return None


__all__ = ["handle_v6_post"]
