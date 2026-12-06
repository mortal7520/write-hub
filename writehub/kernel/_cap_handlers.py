"""Canonical capability-to-module handler & slot table for WriteHub module_bus."""

from __future__ import annotations

from typing import Dict, Sequence, Tuple

from .. import __version__

_HANDLER_ROWS = (
    "claim_graph:build|claim_graph|build_claim_evidence_graph;"
    "evidence_lock:extract_ledger|evidence_lock|extract_evidence_ledger;"
    "evidence_lock:verify|evidence_lock|verify_against_evidence;"
    "evidence_lock:gaps_markdown|evidence_lock|format_data_gaps_markdown;"
    "provenance_boundary:check|provenance_boundary|check_provenance_boundary;"
    "dynamic_rubric:induce_standard|dynamic_rubric|induce_dynamic_standard;"
    "dynamic_rubric:evaluate|dynamic_rubric|evaluate_against_standard;"
    "dynamic_rubric:audit|dynamic_rubric|audit_dynamic_rubric;"
    "stylometry_v2:analyze|stylometry_v2|analyze_stylometry_v2;"
    "stylometry_v2:audit|stylometry_v2|run_plugin_audit;"
    "voice_dna:extract|voice_dna|extract_voice_dna;"
    "voice_dna:audit|voice_dna|audit_voice_dna;"
    "voice_dna:protected_spans|voice_dna|build_protected_spans;"
    "preference_learner:learn_diff|preference_learner|learn_from_edit_diff;"
    "preference_learner:ingest_anchor_wheel|preference_learner|ingest_anchor_wheel_edits;"
    "preference_learner:retrieve|preference_learner|retrieve_cipher_preferences;"
    "preference_learner:audit|preference_learner|run_plugin_audit;"
    "manuscript_engine:audit_project|manuscript_engine|audit_manuscript_project;"
    "manuscript_engine:audit_unit|manuscript_engine|audit_manuscript_unit;"
    "canon_engine:validate|canon_engine|validate_canon_consistency;"
    "canon_engine:name_hygiene|canon_engine|audit_name_hygiene;"
    "canon_engine:extract_delta|canon_engine|extract_incremental_canon_delta;"
    "vitality_guard:audit|vitality_guard|audit_domain_vitality;"
    "editorial_playbooks:run|editorial_playbooks|run_editorial_playbook;"
    "editorial_playbooks:de_spin|editorial_playbooks|analyze_de_spin;"
    "local_kb:ingest|local_kb|ingest_source;"
    "local_kb:query|local_kb|query_kb;"
    "local_kb:lint|local_kb|lint_kb;"
    "local_kb:docs_drift|local_kb|check_docs_drift;"
    "editorial_council:audit|editorial_council|run_editorial_council;"
    "editorial_council:validate_panel|editorial_council|validate_cold_read_panel;"
    "editorial_council:eco_gate|editorial_council|evaluate_eco_gate;"
    "copy_arena:rank_variants|copy_arena|rank_copy_variants;"
    "copy_arena:compile_funnel|copy_arena|compile_copy_funnel;"
    "copy_arena:audit|copy_arena|run_plugin_audit;"
    "compliance_guard:audit|compliance_guard|run_plugin_audit;"
    "conversion_engine:score|conversion_engine|score_conversion;"
    "conversion_engine:audit|conversion_engine|run_plugin_audit;"
    "degeneration_guard:audit|degeneration_guard|audit_degeneration;"
    "translationese_guard:audit|translationese_guard|audit_translationese;"
    "revision_guard:evaluate_pair|revision_guard|evaluate_revision_pair;"
    "revision_guard:audit|revision_guard|run_plugin_audit;"
    "span_lock:reconcile|span_lock|reconcile_span_edits;"
    "span_lock:audit|span_lock|run_plugin_audit;"
    "script_bridge:lint|script_bridge|lint_script_bridge;"
    "script_bridge:audit|script_bridge|run_plugin_audit;"
    "xray_engine:analyze|xray_engine|analyze_readability_xray;"
    "xray_engine:suggest_rewrites|xray_engine|suggest_span_rewrites;"
    "xray_engine:audit|xray_engine|run_plugin_audit;"
    "renderer:wechat|wechat_html|render_wechat_html;"
    "wechat_html:compat_audit|wechat_html|audit_wechat_html_compat;"
    "renderer:srt|srt_captions|render_srt_captions;"
    "renderer:markdown_views|markdown_views|render_markdown_view;"
    "renderer:docx|docx_native|render_docx_document;"
    "renderer:redline_docx|docx_native|render_redline_docx;"
    "renderer:epub3|epub_native|render_epub3_artifact;"
    "renderer:feishu_tsv|pro_exports|export_feishu_tsv;"
    "renderer:cf_html|pro_exports|build_cf_html_payload;"
    "renderer:llms_bundle|pro_exports|compile_llms_bundle;"
    "renderer:segment_manifest|pro_exports|build_unified_segment_manifest;"
    "renderer:xhs_svg|svg_cards|render_xhs_svg_deck;"
    "renderer:typst_pdf|typst_compiler|render_typst_artifact;"
    "research_engine:recon|research_engine|recon_similar_content;"
    "research_engine:dossier|research_engine|compile_deep_research_dossier;"
    "research_engine:audit|research_engine|run_plugin_audit;"
    "collab_bridge:probe|collab_bridge|probe_collabhub;"
    "collab_bridge:handoff|collab_bridge|build_handoff_contract;"
    "collab_bridge:push|collab_bridge|push_handoff_validation;"
    "collab_bridge:consensus|collab_bridge|dispatch_consensus_round;"
    "cite:verify|cite_verifier|verify_bibliography;"
    "wsc:probe|wsc_bridge|probe_wsc_stack;"
    "wsc:claim_packs|wsc_bridge|fetch_claim_packs;"
    "local_resources:probe|local_resources|probe_local_resources;"
    "local_resources:summary_fidelity|local_resources|summary_fidelity_check;"
    "surface:lsp_server|lsp_server|run_stdio_lsp;"
    "nli_entailment|wsc_bridge|evaluate_nli_entailment;"
    "rewrite:prepare_checkpoint|rewrite_runner|prepare_rewrite_checkpoint;"
    "rewrite:commit_checkpoint|rewrite_runner|commit_rewrite_checkpoint;"
    "rewrite:local_sidecar|rewrite_runner|run_local_sidecar_rewrite;"
    "surface:bootstrap_corpus|bootstrap|bootstrap_from_corpus;"
    "surface:evolve_blueprints|bootstrap|evolve_local_blueprints;"
    "surface:run_unified_audit|auditor|run_unified_audit;"
    "surface:audit_batch_fast|auditor|audit_batch_fast;"
    "surface:compile_writing_brief|blueprints|compile_writing_brief;"
    "surface:plan_longform_document|longform_planner|plan_longform_document;"
    "surface:list_recipes|recipes|list_recipes;"
    "surface:search_recipes|recipes|search_recipes;"
    "surface:derive_multi_views|deriver|derive_multi_views;"
    "surface:run_batch|batch_runner|run_batch;"
    "surface:cli_main|cli|main;"
    "surface:mcp_jsonrpc|mcp_server|handle_jsonrpc_request;"
    "surface:dispatch_tool|mcp_server|dispatch_tool;"
    "surface:http_server|http_server|serve_http;"
    "surface:run_hook|hooks|run_hook;"
    "surface:render_hud|hud|render_hud;"
    "surface:run_tui|tui|run_tui;"
    "surface:profile_pipeline|inspector|profile_pipeline;"
    "surface:build_review_pack|inspector|build_review_pack;"
    "surface:check_upgrade_readiness|inspector|check_upgrade_readiness;"
    "surface:run_writing_pipeline|pipeline|run_writing_pipeline;"
    "surface:isolate_objections|pipeline|isolate_editorial_objections;"
    "capture:to_kb|capture_pipeline|capture_to_kb;"
    "draftbox:prepare|draftbox_hub|prepare_draftbox_package;"
    "gpu:perplexity|local_gpu_engine|analyze_sentence_perplexity;"
    "gpu:pareto_evolve|local_gpu_engine|evolve_candidates_pareto;"
    "prose:data_bind|data_bound_prose|compile_data_bound_prose;"
    "claims:four_state|four_state_verifier|verify_claims_four_state;"
    "argument:toulmin|argument_forensics|dissect_toulmin_argument;"
    "argument:hostile_review|argument_forensics|run_hostile_review;"
    "renderer:script_fdx|script_fdx|fountain_to_fdx;"
    "fiction:golden3|fiction_craft|audit_golden_three_chapters;"
    "fiction:lorebook|fiction_craft|extract_lorebook;"
    "media:sparkline|speech_media|analyze_duarte_sparkline;"
    "media:podcast|speech_media|build_media_render_plan"
)

CAPABILITY_HANDLERS: Dict[str, Tuple[str, str]] = {
    r[0]: (r[1], r[2]) for ln in _HANDLER_ROWS.split(";") for r in (ln.split("|"),)
}
CAPABILITY_SLOTS: Dict[str, Tuple[str, Tuple[str, ...]]] = {
    "nli_entailment": ("nli_verifier", ("noop", "deterministic-5tuple")),
    "cite:verify": ("citation_index", ("noop",)),
    "wsc:claim_packs": ("search_crawl", ("noop", "offline")),
    "research_engine:recon": ("search_crawl", ("noop",)),
    "collab_bridge:consensus": ("council_orchestrator", ("noop", "local-panel")),
    "rewrite:local_sidecar": ("rewrite_llm", ("noop", "deterministic-polisher")),
    "renderer:docx": ("docx_renderer", ("noop",)),
    "renderer:xhs_svg": ("visual_card_renderer", ("noop",)),
    "renderer:typst_pdf": ("pdf_typesetter", ("noop",)),
    "renderer:wechat": ("wechat_publisher", ("noop",)),
}

# Module descriptors describe the built-in contract even after a runtime handler override.
_BUILTIN_CAPABILITIES: Dict[str, list[str]] = {}
for capability, (module_id, _) in CAPABILITY_HANDLERS.items():
    _BUILTIN_CAPABILITIES.setdefault(module_id, []).append(capability)


def module_manifest(module_id: str, slot: str, *, fallback: str, uses_slots: Sequence[str] = ()) -> dict:
    """Return a caller-owned descriptor without filesystem access or plugin imports."""
    return {
        "id": module_id, "slot": slot, "version": __version__,
        "capabilities": list(_BUILTIN_CAPABILITIES.get(module_id, ())),
        "uses_slots": list(uses_slots), "fallback": fallback,
    }


__all__ = ["CAPABILITY_HANDLERS", "CAPABILITY_SLOTS", "module_manifest"]
