"""JSON-RPC 2.0 & SEP-1865 MCP server with detachable module dispatch."""

from __future__ import annotations

from copy import deepcopy
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from ..kernel._cap_handlers import module_manifest
from .. import __version__
from ..kernel.contracts import SCHEMA_VERSION, default_packs_dir, discover_plugins, load_local_overlay, repo_root
from ..kernel.fast_core import run_benchmark
from ..kernel.module_bus import (
    detached_receipt,
    discover_slot_modules,
    emit_status_receipt,
    load_optional_module,
    set_module_override,
    swap_slot_provider,
    verify_modules,
)
from ..kernel.polisher_core import compose_everyday_blueprint, polish_text
from ..kernel.registry import compile_context_matrix, list_domains, route_task
from ..kernel.rule_engine import lint_text
from ..kernel.sanitize_audit import audit_repo_sanitization
from ..kernel.store import WriteHubStore
from ._mcp_prompts import get_mcp_prompt, list_mcp_prompts
from ._mcp_schemas import _MCP_RESOURCES, _PROFILE_NAMES, _render_ui, _to_toon, list_mcp_tools, norm_mcp_profile, normalize_str_seq
from ._mcp_v5 import dispatch_v5_tool
from .auditor import run_unified_audit
from .batch_runner import run_batch
from .blueprints import compile_writing_brief
from .deriver import derive_multi_views
from .longform_planner import plan_longform_document
from .pipeline import run_writing_pipeline
from .recipes import get_recipe, list_recipes, search_recipes

MODULE_MANIFEST = module_manifest("mcp_server", "surface", fallback="core_profile_only")


def _check_roots(raw_dir: str, ov: Mapping[str, Any], err_msg: str) -> str:
    tgt = Path(raw_dir).resolve()
    cwd, home = Path.cwd().resolve(), Path.home().resolve()
    roots = [repo_root().resolve()]
    if cwd != home and cwd.parent != cwd:
        roots.append(cwd)
    roots.extend(
        Path(str(w["path"])).resolve() for w in ov.get("workspaces", ()) if isinstance(w, Mapping) and w.get("path")
    )
    if not any(tgt == rt or tgt.is_relative_to(rt) for rt in roots):
        raise ValueError(err_msg)
    return str(tgt)


def dispatch_tool(
    name: str,
    args: Mapping[str, Any],
    *,
    store: Optional[WriteHubStore] = None,
    allow_default_store: bool = True,
    overlay: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    def settings() -> Mapping[str, Any]:
        return overlay if overlay is not None else load_local_overlay()

    s = lambda k, d="": str(args.get(k, d))
    i = lambda k, d=0: int(args.get(k, d) or d)

    def b(k: str, d: bool = False) -> bool:
        if k not in args:
            return d
        if isinstance(args[k], bool):
            return args[k]
        raise ValueError(f"Parameter '{k}' requires a boolean.")

    dom = s("domain_id", "general_prose_biz")
    st = store if store is not None else (
        WriteHubStore() if allow_default_store and name in ("writehub_learn_diff", "writehub_memory", "writehub_calibrate", "writehub_recon", "writehub_deep_research", "writehub_cite_check") else None
    )
    if name == "writehub_doctor":
        ov = settings()
        pd = default_packs_dir()
        pk = sorted(p.stem for p in pd.glob("*.json")) if pd.is_dir() else []
        cb = load_optional_module("collab_bridge")
        cb_st = cb.probe_collabhub(ov.get("collabhub_url", "http://127.0.0.1:5290")) if cb is not None else detached_receipt("collab_bridge")
        return {"ok": True, "service": "writehub", "version": __version__, "schema_version": SCHEMA_VERSION, "domains_count": len(list_domains()), "recipes_count": len(list_recipes()), "packs_count": len(pk), "packs": pk, "plugins": [p.to_dict() for p in discover_plugins()], "overlay_loaded": bool(ov.get("loaded_from")), "collabhub": cb_st}
    if name == "writehub_route":
        return route_task(s("prompt"), explicit_domain=args.get("domain_id"), channel=args.get("channel"))
    if name == "writehub_context_matrix":
        return compile_context_matrix(dom, audience=s("audience", "general"), medium=s("medium", "desktop_doc"), register_shift=s("register_shift", "balanced"), goal=s("goal", "inform"))
    if name == "writehub_brief":
        cs = args.get("calibration_spec") if isinstance(args.get("calibration_spec"), Mapping) else None
        rd = args.get("research_dossier") if isinstance(args.get("research_dossier"), Mapping) else None
        return compile_writing_brief(s("prompt"), domain_id=args.get("domain_id"), channel=args.get("channel"), audience=s("audience"), evidence_text=s("evidence_text"), draft_text=s("draft_text"), voice_sample=s("voice_sample"), target_length=i("target_length"), calibration_spec=cs, research_dossier=rd)
    if name == "writehub_lint":
        return lint_text(s("text"), dom, extra_packs=normalize_str_seq(args.get("extra_packs")), overlay=overlay).to_dict()
    if name == "writehub_fact_lock":
        sp = b("strict_provenance", True)
        if (el := load_optional_module("evidence_lock")) is None:
            return detached_receipt("evidence_lock")
        return el.verify_against_evidence(s("draft_text"), el.extract_evidence_ledger(s("evidence_text"), source_label="evidence"), strict_provenance=sp)
    if name == "writehub_derive":
        el = load_optional_module("evidence_lock") if s("evidence_text").strip() else None
        led = el.extract_evidence_ledger(s("evidence_text"), source_label="evidence") if el is not None else None
        tgs = list(normalize_str_seq(args.get("targets"))) or ([] if args.get("targets") is not None else ["wechat", "xhs"])
        recs: List[Dict[str, Any]] = []
        arts = derive_multi_views(s("master_text"), tgs, title=s("title"), ledger=led, wechat_theme=s("wechat_theme", "classic"), docx_style=s("docx_style", "gbt9704"), module_receipts=recs)
        return {"artifacts": [a.to_dict() for a in arts], "module_receipts": recs}
    if name == "writehub_audit":
        cs = args.get("calibration_spec") if isinstance(args.get("calibration_spec"), Mapping) else None
        ds = args.get("dossier") if isinstance(args.get("dossier"), Mapping) else None
        mf = {str(k): str(v) for k, v in args["manuscript_files"].items()} if isinstance(args.get("manuscript_files"), Mapping) else None
        rq = args.get("requirements") if isinstance(args.get("requirements"), Sequence) and not isinstance(args.get("requirements"), str) else None
        ctx: Dict[str, Any] = {}
        if (exs := normalize_str_seq(args.get("exemplars"))):
            ctx["exemplars"] = list(exs)
        if "strict_calibration" in args:
            ctx["strict_calibration"] = b("strict_calibration")
        return run_unified_audit(s("text"), dom, evidence_text=args.get("evidence_text"), assignment_prompt=s("assignment_prompt") or s("prompt"), overlay=overlay, strict_provenance=b("strict_provenance", True), context=ctx or None, calibration_spec=cs, dossier=ds, manuscript_files=mf, requirements=rq).to_dict()
    if name == "writehub_xray":
        if (xr := load_optional_module("xray_engine")) is None:
            return detached_receipt("xray_engine")
        return xr.analyze_readability_xray(s("text"), dom, {"source_text": s("source_text")} if s("source_text") else None)
    if name == "writehub_voice_dna":
        if (vd := load_optional_module("voice_dna")) is None:
            return detached_receipt("voice_dna")
        return vd.audit_voice_dna(s("text"), domain_id=dom, voice_profile=vd.extract_voice_dna(s("reference_text"), domain_id=dom)) if s("reference_text").strip() else vd.extract_voice_dna(s("text"), domain_id=dom)
    if name == "writehub_canon_check":
        rc, rt = args.get("canon_ir"), args.get("unit_texts", {})
        if not isinstance(rc, Mapping) or not rc or not isinstance(rt, Mapping):
            raise ValueError("canon_ir (non-empty object) and unit_texts (object) required.")
        if (ce := load_optional_module("canon_engine")) is None:
            return detached_receipt("canon_engine")
        units = {int(k): str(v) for k, v in rt.items()}
        res = ce.validate_canon_consistency(dict(rc), units, commits=args.get("commits"))
        if len(units) >= 2:
            res["serial_style_stats"] = ce.compute_serial_style_stats([units[k] for k in sorted(units)])
        if (pov := s("pov_actor")):
            res["codex_context"] = ce.select_codex_context(dict(rc), s("scene_text"), pov_actor=pov)
        return res
    if name == "writehub_sanitize":
        root, rp = repo_root().resolve(), args.get("path")
        tgt = Path(str(rp)).resolve() if rp else root
        if rp and not tgt.is_relative_to(root):
            raise ValueError("Sanitize path must stay within repo root.")
        return audit_repo_sanitization(tgt, extra_denylist=normalize_str_seq(args.get("extra_denylist")), max_files=5000, strict=b("strict"))
    if name == "writehub_collab_status":
        if (cb := load_optional_module("collab_bridge")) is None:
            return detached_receipt("collab_bridge")
        return cb.probe_collabhub(settings().get("collabhub_url", "http://127.0.0.1:5290"))
    if name == "writehub_collab_handoff":
        push = b("push_collabhub")
        if (cb := load_optional_module("collab_bridge")) is None:
            return detached_receipt("collab_bridge")
        rep = run_unified_audit(s("text"), dom, evidence_text=args.get("evidence_text"), overlay=overlay, strict_provenance=True).to_dict()
        hc = cb.build_handoff_contract(rep)
        out: Dict[str, Any] = {"audit_passed": rep["passed"], "handoff_contract": hc, "blind_review_prompt": cb.format_cross_family_blind_review_prompt(s("text"), dom)}
        if push:
            out["collabhub_push"] = cb.push_handoff_validation(hc, base_url=settings().get("collabhub_url", "http://127.0.0.1:5290"))
        return out
    if name == "writehub_polish":
        pdom, lr, vp = s("domain_id", "everyday_writing"), [], None
        if b("apply_learned", True) and (st is not None or allow_default_store):
            try:
                st = st if st is not None else WriteHubStore()
                lr = st.list_learned_rules(domain_id=pdom, min_tier="speculative", limit=20)
                vp = (st.list_voice_profiles(domain_id=pdom, active_only=True, limit=1) or [None])[0]
            except Exception as exc:
                _ = exc
                lr = []
        return polish_text(s("text"), domain_id=pdom, mode=s("mode", "balanced"), voice_profile=vp, learned_rules=lr, quote_mode=s("quote_mode", "keep"))
    if name == "writehub_everyday":
        return compose_everyday_blueprint(s("prompt"), recipient=s("recipient", "peer"), intent=s("intent", "reply"), tone=s("tone", "natural"), key_points=s("key_points"), language=s("language", "zh"))
    if name == "writehub_pipeline":
        return run_writing_pipeline(s("text"), action=s("action", "refactor"), domain_id=args.get("domain_id"), evidence_text=s("evidence_text"), research_dossier=args.get("research_dossier"), tier=s("tier", "deterministic"), checkpoint_id=s("checkpoint_id"), rewritten_masked_text=s("rewritten_masked_text"), store=st)
    if name == "writehub_learn_diff":
        fw = b("from_anchor_wheel")
        if (pl := load_optional_module("preference_learner")) is None:
            return detached_receipt("preference_learner")
        ld = s("domain_id", "everyday_writing")
        return pl.ingest_anchor_wheel_edits(domain_id=ld, store=st) if fw else pl.learn_from_edit_diff(s("before_text"), s("after_text"), domain_id=ld, store=st, source_label=s("source_label", "mcp_diff"))
    if name == "writehub_plan_longform":
        cs = args.get("calibration_spec") if isinstance(args.get("calibration_spec"), Mapping) else None
        rd = args.get("research_dossier") if isinstance(args.get("research_dossier"), Mapping) else None
        return plan_longform_document(s("prompt"), domain_id=args.get("domain_id"), target_words=i("target_words", 3000), evidence_text=s("evidence_text"), perspectives=normalize_str_seq(args.get("perspectives")), calibration_spec=cs, research_dossier=rd)
    if name == "writehub_claim_graph":
        sp = b("strict_provenance", True)
        if (cg := load_optional_module("claim_graph")) is None:
            return detached_receipt("claim_graph")
        return cg.build_claim_evidence_graph(s("draft_text"), s("evidence_text"), strict_provenance=sp)
    if name == "writehub_arena":
        if (ca := load_optional_module("copy_arena")) is None:
            return detached_receipt("copy_arena")
        rv, ad = args.get("variants"), s("domain_id", "ecommerce_listing")
        return ca.rank_copy_variants([str(v) for v in rv], domain_id=ad, evidence_text=s("evidence_text")) if isinstance(rv, (list, tuple)) and len(rv) >= 2 else ca.compile_copy_funnel(s("product_summary"), evidence_text=s("evidence_text"), awareness_stage=s("awareness_stage", "problem_aware"), target_channel=s("target_channel", ad))
    if name == "writehub_recipes":
        if s("slug").strip():
            if (rec := get_recipe(s("slug").strip())) is None:
                raise KeyError(f"Unknown recipe slug: {s('slug')}")
            return {"recipe": rec}
        its = search_recipes(s("query").strip()) if s("query").strip() else list_recipes(category=args.get("category"), domain_id=args.get("domain_id"))
        return {"count": len(its), "recipes": its}
    if name == "writehub_memory":
        if st is None:
            raise ValueError("Memory persistence requires active store mode.")
        act = s("action", "list").strip().lower()
        if act == "upsert":
            return {"ok": True, "memory": st.upsert_memory(slug=s("slug"), kind=str(args.get("kind") or "style_note"), domain_id=str(args.get("domain_id") or "global"), title=s("title"), body=s("body"), tags=normalize_str_seq(args.get("tags")), trust_tier=s("trust_tier", "observed"), supersedes_slug=s("supersedes_slug"))}
        its = st.search_memories(s("query"), domain_id=args.get("domain_id"), kind=args.get("kind"), limit=i("limit", 20)) if act == "search" else st.list_memories(domain_id=args.get("domain_id"), kind=args.get("kind"), limit=i("limit", 20))
        return {"count": len(its), "memories": its}
    if name == "writehub_revision_check":
        if (rg := load_optional_module("revision_guard")) is None:
            return detached_receipt("revision_guard")
        return rg.evaluate_revision_pair(s("before_text"), s("after_text"), domain_id=s("domain_id", "novel_male"), budget=s("budget", "medium"), cut_log=args.get("cut_log") or (), glossary=args.get("glossary") or ())
    if name == "writehub_batch":
        dr = args.get("documents")
        if dr is not None and (not isinstance(dr, (list, tuple)) or not all(isinstance(d, Mapping) for d in dr)):
            raise ValueError("documents must be an array of objects.")
        docs = [(str(d.get("name", f"doc_{j}")), str(d.get("text", ""))) for j, d in enumerate(dr)] if dr is not None else None
        raw_dir = s("directory", ".")
        if docs is None:
            raw_dir = _check_roots(raw_dir, settings(), "Batch directory outside allowed workspace roots.")
            if b("in_place") and not b("confirm_write"):
                raise ValueError("MCP batch in_place write requires explicit confirm_write=true.")
        return run_batch(raw_dir, action=s("action", "audit"), domain_id=args.get("domain_id"), mode=s("mode", "balanced"), pattern=s("pattern", "*.md"), in_place=b("in_place"), documents=docs)
    if name == "writehub_bench":
        return run_benchmark(iterations=i("iterations", 60))
    if name == "writehub_calibrate":
        sc = b("strict_calibration")
        if (dr := load_optional_module("dynamic_rubric")) is None:
            return detached_receipt("dynamic_rubric")
        sa = args.get("calibration_spec")
        spec = dict(sa) if isinstance(sa, Mapping) and sa else dr.induce_dynamic_standard(normalize_str_seq(args.get("exemplars")), domain_id=dom, goal=s("goal"), audience=s("audience"), anti_exemplars=normalize_str_seq(args.get("anti_exemplars")))
        if st is not None and not isinstance(sa, Mapping):
            try:
                st.save_calibration_spec(spec)
            except Exception as exc:
                _ = exc
        return {**dr.evaluate_against_standard(s("draft_text"), spec, domain_id=dom, strict_calibration=sc), "calibration_spec": spec} if s("draft_text").strip() else {"calibration_spec": spec, "passed": True}
    if name == "writehub_recon":
        live = b("allow_live_web")
        if (re_mod := load_optional_module("research_engine")) is None:
            return detached_receipt("research_engine")
        res = re_mod.recon_similar_content(s("topic"), domain_id=args.get("domain_id"), sources=args.get("sources") or (), anti_sources=args.get("anti_sources") or (), allow_live_web=live, max_results=i("max_results", 8) or 8, goal=s("goal"), audience=s("audience"))
        if st is not None and isinstance(res.get("calibration_spec"), Mapping):
            try:
                st.save_calibration_spec(res["calibration_spec"])
            except Exception as exc:
                _ = exc
        if s("draft_text").strip() and (dr := load_optional_module("dynamic_rubric")) is not None:
            res["draft_evaluation"] = dr.evaluate_against_standard(s("draft_text"), res["calibration_spec"], domain_id=res["domain_id"])
        return res
    if name == "writehub_deep_research":
        live = b("allow_live_web")
        if (re_mod := load_optional_module("research_engine")) is None:
            return detached_receipt("research_engine")
        dos = re_mod.compile_deep_research_dossier(s("topic"), domain_id=args.get("domain_id"), sources=args.get("sources") or (), draft_text=s("draft_text"), max_hops=i("max_hops", 2) or 2, allow_live_web=live, goal=s("goal"))
        if st is not None:
            try:
                st.save_research_dossier(dos)
                if isinstance(dos.get("calibration_spec"), Mapping):
                    st.save_calibration_spec(dos["calibration_spec"])
            except Exception as exc:
                _ = exc
        return dos
    if name == "writehub_cite_check":
        live = b("allow_online")
        if (cv := load_optional_module("cite_verifier")) is None:
            return detached_receipt("cite_verifier")
        cidx = args.get("custom_index") if isinstance(args.get("custom_index"), Sequence) and not isinstance(args.get("custom_index"), str) else None
        return cv.verify_bibliography(s("bib_or_tex"), prose_text=s("prose_text"), allow_online=live, custom_index=cidx, store=st)
    if name == "writehub_manuscript":
        pdir_raw, rfiles = args.get("project_dir"), args.get("files")
        pdir = _check_roots(str(pdir_raw), settings(), "Manuscript project_dir outside allowed workspace roots.") if pdir_raw else None
        if (me := load_optional_module("manuscript_engine")) is None:
            return detached_receipt("manuscript_engine")
        fmap = {str(k): str(v) for k, v in rfiles.items()} if isinstance(rfiles, Mapping) else None
        return me.audit_manuscript_project(project_dir=pdir, files=fmap, domain_id=dom, requirements=args.get("requirements") or (), glossary=normalize_str_seq(args.get("glossary")))
    if name == "writehub_modules":
        act = s("action", "status").strip().lower()
        if act == "list":
            mods = discover_slot_modules(args.get("slot") or None, include_disabled=b("include_disabled", True))
            return {"ok": True, "count": len(mods), "modules": [m.to_dict() for m in mods]}
        if act == "verify":
            return verify_modules(args.get("module_id") or None)
        if act in ("enable", "disable"):
            if not s("module_id").strip():
                raise ValueError("module_id is required for enable/disable.")
            return set_module_override(s("module_id").strip(), enabled=(act == "enable"))
        if act == "swap":
            if not s("slot").strip() or not s("provider_id").strip():
                raise ValueError("slot and provider_id are required for swap.")
            return swap_slot_provider(s("slot").strip(), s("provider_id").strip())
        return emit_status_receipt()
    if (v5 := dispatch_v5_tool(name, args, check_roots_fn=_check_roots, settings_fn=settings)) is not None:
        return v5
    raise KeyError(f"Unknown MCP tool: {name}")


def _one(req: Any, *, profile: Optional[str] = None, store: Optional[WriteHubStore] = None, allow_default_store: bool = True) -> Optional[Dict[str, Any]]:
    if not isinstance(req, Mapping) or req.get("jsonrpc") != "2.0":
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Expected a JSON-RPC 2.0 object."}}
    m, rid, params = req.get("method"), req.get("id"), req.get("params", {})
    if not isinstance(m, str) or not m:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32600, "message": "Invalid Request: missing method."}}
    if isinstance(rid, bool) or not isinstance(rid, (str, int, float, type(None))):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request ID."}}
    def error(code: int, message: str) -> Optional[Dict[str, Any]]:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}} if "id" in req else None

    if not isinstance(params, Mapping):
        return error(-32602, "Invalid params: expected object.")
    try:
        if m == "initialize":
            req_ver = str(params.get("protocolVersion") or "2025-11-25")
            neg_ver = req_ver if req_ver in ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25") else "2025-11-25"
            res: Dict[str, Any] = {"protocolVersion": neg_ver, "serverInfo": {"name": "write-hub", "version": __version__}, "capabilities": {"tools": {}, "resources": {}, "prompts": {}}}
        elif m == "ping":
            res = {}
        elif m == "tools/list":
            res = {"tools": list_mcp_tools(profile)}
        elif m == "prompts/list":
            res = {"prompts": list_mcp_prompts()}
        elif m == "prompts/get":
            p_args = params.get("arguments", {})
            if not isinstance(p_args, Mapping):
                return error(-32602, "Prompt arguments must be object.")
            res = get_mcp_prompt(str(params.get("name", "")), p_args)
        elif m == "resources/list":
            res = {"resources": deepcopy(_MCP_RESOURCES)}
        elif m == "resources/read":
            if (body := _render_ui(str(params.get("uri", "")))) is None:
                return error(-32602, f"Unknown resource URI: {params.get('uri')}")
            res = {"contents": [{"uri": str(params.get("uri", "")), "mimeType": "text/html;profile=mcp-app", "text": body}]}
        elif m == "tools/call":
            ap, tn, ta = norm_mcp_profile(profile), str(params.get("name", "")), params.get("arguments", {})
            if tn not in _PROFILE_NAMES[ap]:
                raise ValueError(f"Tool '{tn}' is not enabled under MCP profile '{ap}'.")
            if not isinstance(ta, Mapping):
                return error(-32602, "Tool arguments must be object.")
            pay = dispatch_tool(tn, ta, store=store, allow_default_store=allow_default_store)
            txt = _to_toon(pay) if str(ta.get("_format", "json")).lower() == "toon" else json.dumps(pay, ensure_ascii=False, indent=2)
            res = {"content": [{"type": "text", "text": txt}], "structuredContent": pay, "isError": False}
        else:
            return error(-32601, f"Method not found: {m}")
        return {"jsonrpc": "2.0", "id": rid, "result": res} if "id" in req else None
    except (KeyError, ValueError, TypeError) as exc:
        return error(-32602, str(exc))
    except Exception:
        return error(-32000, "Internal MCP tool error.")


def handle_jsonrpc_request(req: Any, *, profile: Optional[str] = None, store: Optional[WriteHubStore] = None, allow_default_store: bool = True) -> Any:
    if isinstance(req, list):
        if not req:
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request: empty batch array."}}
        return [r for it in req if (r := _one(it, profile=profile, store=store, allow_default_store=allow_default_store)) is not None] or None
    return _one(req, profile=profile, store=store, allow_default_store=allow_default_store)


def serve_stdio(*, profile: Optional[str] = None) -> int:
    for ln in sys.stdin:
        if not (st := ln.strip()):
            continue
        try:
            req = json.loads(st)
        except Exception as exc:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue
        if (resp := handle_jsonrpc_request(req, profile=profile)) is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


__all__ = ["MODULE_MANIFEST", "_render_ui", "dispatch_tool", "handle_jsonrpc_request", "list_mcp_tools", "normalize_str_seq", "serve_stdio"]
