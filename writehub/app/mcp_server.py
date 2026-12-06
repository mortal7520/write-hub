"""12 KV-cache-friendly MCP tools (JSON-RPC 2.0 stdio + HTTP /mcp) & SEP-1865 Studio resource."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from ..core.arch_audit import run_arch_audit
from ..core.manifest import asset_path, load_manifest, set_module_state, swap_slot_provider, verify_modules
from ..core.profiles import list_profiles
from ..core.sanitize import audit_repo_sanitization
from .service import WriteHubService

_TOOL_SPECS: Tuple[Tuple[str, str, Dict[str, Any]], ...] = (
    ("wh_lint", "Run real Harper + Vale English lint plus Chinese/vertical compliance gates.", {"text": "string", "domain_id": "string", "use_oss": "boolean"}),
    ("wh_polish", "PUA-safe idempotent CJK/bilingual polisher & CIPHER diff learner.", {"text": "string", "domain_id": "string", "mode": "string", "learn_before": "string", "learn_after": "string"}),
    ("wh_audit", "Unified document audit (lint + 5-state fact verification + BibTeX check + AIGC FP risk).", {"text": "string", "domain_id": "string", "evidence_text": "string", "bib_text": "string", "use_oss": "boolean"}),
    ("wh_fact", "Fact engine: verify (5-state), cite (BibTeX), bind ({{csv/json/kv}}), drift, disagreement.", {"action": "string", "text": "string", "evidence_text": "string", "bib_text": "string", "base_dir": "string"}),
    ("wh_editorial", "Editorial playbooks (amazon_prfaq/mckinsey_ghost_deck/pm_scope_lock/controlled_explosion/legal_playbook), de_spin, dfquad, hostile.", {"action": "string", "text": "string", "playbook": "string", "persona": "string"}),
    ("wh_narrative", "Narrative craft: golden3, lorebook, pov_firewall, arc_plan, fountain_to_fdx, fdx_to_fountain, revision_pages.", {"action": "string", "text": "string", "chapters": "array", "pov_character": "string", "chapter_num": "integer"}),
    ("wh_capture", "Capture note, voice dictation, highlights, file (MarkItDown/Defuddle), URL (wsc/crawl), or video subtitles into local KB.", {"source": "string", "kind": "string", "title": "string", "kb_dir": "string", "allow_live_tools": "boolean"}),
    ("wh_kb", "Living Obsidian KB: query (FTS5), ingest, reindex, lint (wikilinks/orphans/conflicts), expand, anchors, bundle, drift.", {"action": "string", "query": "string", "kb_dir": "string", "title": "string", "content": "string"}),
    ("wh_publish", "Compile via real Typst (PDF/SVG), Marp (HTML/PPTX/PDF), Wenyan (WeChat), Afterwriting (PDF), native Redline DOCX, EPUB 3, or Origin Proof.", {"format": "string", "text": "string", "title": "string", "out_path": "string", "theme": "string"}),
    ("wh_draftbox", "Human-gated Draftbox: wechat_clipboard (CF_HTML), gmail_draft, feishu_tsv, cf_pages_bundle, notebooklm_pack, substack_ghost_md.", {"title": "string", "text": "string", "target": "string", "out_dir": "string", "execute_local": "boolean"}),
    ("wh_gpu", "Local Vulkan GPU perplexity (llama-server/llama-perplexity), FCP-gated Pareto ranker & ffmpeg/SAPI AV timeline.", {"action": "string", "text": "string", "candidates": "array", "evidence_text": "string", "execute_ffmpeg": "boolean"}),
    ("wh_admin", "Doctor, module verify/enable/disable/swap, profiles, memories search/upsert, arch_audit & sanitize.", {"action": "string", "module_id": "string", "slot": "string", "provider": "string", "query": "string"}),
)


def _build_tools() -> List[Dict[str, Any]]:
    tools: List[Dict[str, Any]] = []
    for name, desc, props in _TOOL_SPECS:
        schema_props = {k: {"type": v} for k, v in props.items()}
        tools.append({"name": name, "description": desc, "inputSchema": {"type": "object", "properties": schema_props, "additionalProperties": True}})
    return tools


def _dispatch_tool(name: str, args: Mapping[str, Any], svc: WriteHubService) -> Dict[str, Any]:
    a = dict(args or {})
    if name == "wh_lint":
        return svc.lint(a.get("text", ""), a.get("domain_id", "everyday_bilingual"), use_oss=bool(a.get("use_oss", True)))
    if name == "wh_polish":
        if a.get("learn_before") and a.get("learn_after"):
            return svc.learn_diff(a["learn_before"], a["learn_after"], domain_id=a.get("domain_id", "general"), rationale=a.get("rationale", ""))
        if a.get("span_edits"):
            return svc.span_edits(a.get("text", ""), a["span_edits"], raise_on_conflict=bool(a.get("raise_on_conflict", False)))
        if a.get("voice_samples"):
            return svc.voice_dna(a["voice_samples"], profile_name=a.get("profile_name", "custom"), draft_text=a.get("text", ""))
        if a.get("before_text") and a.get("after_text"):
            return svc.revision_guard(a["before_text"], a["after_text"])
        return svc.polish(a.get("text", ""), a.get("domain_id", "everyday_bilingual"), mode=a.get("mode", "balanced"))
    if name == "wh_audit":
        return svc.audit(a.get("text", ""), a.get("domain_id", "everyday_bilingual"), evidence_text=a.get("evidence_text", ""), bib_text=a.get("bib_text", ""), custom_bib_index=a.get("custom_bib_index"), use_oss=bool(a.get("use_oss", False)))
    if name == "wh_fact":
        return svc.fact(a.pop("action", "verify"), **a)
    if name == "wh_editorial":
        return svc.editorial(a.pop("action", "playbook"), **a)
    if name == "wh_narrative":
        return svc.narrative(a.pop("action", "golden3"), **a)
    if name == "wh_capture":
        kb_p = Path(a["kb_dir"]) if a.get("kb_dir") else None
        return svc.capture(a.get("source", ""), kb_dir=kb_p, kind=a.get("kind", "auto"), title=a.get("title", ""), tags=a.get("tags") or (), source_url=a.get("source_url", ""), allow_live_tools=bool(a.get("allow_live_tools", False)))
    if name == "wh_kb":
        return svc.kb(a.pop("action", "query"), **a)
    if name == "wh_publish":
        return svc.publish(a.pop("format", "typst_pdf"), a.pop("text", ""), **a)
    if name == "wh_draftbox":
        return svc.draftbox(a.pop("title", "Draft"), a.pop("text", ""), **a)
    if name == "wh_gpu":
        return svc.gpu(a.pop("action", "perplexity"), **a)
    if name == "wh_admin":
        act = str(a.get("action") or "doctor").strip().lower()
        if act == "doctor":
            return svc.doctor()
        if act == "verify":
            return verify_modules()
        if act == "profiles":
            return {"ok": True, "profiles": list_profiles()}
        if act == "enable":
            return set_module_state(a["module_id"], enabled=True)
        if act == "disable":
            return set_module_state(a["module_id"], enabled=False)
        if act == "swap":
            return swap_slot_provider(a["slot"], a["provider"])
        if act == "arch_audit":
            return run_arch_audit(strict=bool(a.get("strict", True)))
        if act == "sanitize":
            return audit_repo_sanitization(asset_path().parent if asset_path().is_file() else asset_path(), strict=bool(a.get("strict", True)))
        if act == "memory_search" and svc.store:
            return {"ok": True, "memories": svc.store.search_memories(a.get("query", ""), limit=int(a.get("limit", 8)))}
        if act == "memory_upsert" and svc.store:
            return svc.store.upsert_memory(a["slug"], a["title"], a["content"], domain=a.get("domain", "general"), tags=a.get("tags") or ())
        if act == "diff_rules" and svc.store:
            return {"ok": True, "rules": svc.store.list_diff_rules(include_disabled=True)}
        raise ValueError(f"Unknown admin action: {act}")
    raise KeyError(f"Unknown MCP tool: {name}")


def handle_jsonrpc_request(req: Mapping[str, Any], *, service: Optional[WriteHubService] = None) -> Dict[str, Any]:
    """Handle one MCP JSON-RPC 2.0 request."""
    rid = req.get("id")
    method = str(req.get("method") or "")
    params = req.get("params") if isinstance(req.get("params"), Mapping) else {}
    svc = service if service is not None else WriteHubService(with_store=False)

    if method == "initialize":
        man = load_manifest()
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "protocolVersion": "2025-11-25",
                "serverInfo": {"name": "write-hub", "version": str(man.get("version", "7.0.0"))},
                "capabilities": {"tools": {}, "resources": {}},
            },
        }
    if method == "notifications/initialized":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": _build_tools()}}
    if method == "resources/list":
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"resources": [{"uri": "ui://writehub/studio.html", "name": "WriteHub v7 Studio", "mimeType": "text/html;profile=mcp-app"}]},
        }
    if method == "resources/read":
        pub = asset_path("public")
        html_p = pub / "index.html"
        txt = html_p.read_text(encoding="utf-8", errors="replace") if html_p.is_file() else "<h1>WriteHub Studio</h1>"
        css_p, pjs_p, ajs_p = pub / "styles.css", pub / "panels.js", pub / "app.js"
        if css_p.is_file():
            txt = txt.replace('<link rel="stylesheet" href="styles.css">', f"<style>\n{css_p.read_text(encoding='utf-8')}\n</style>")
        if pjs_p.is_file():
            txt = txt.replace('<script src="panels.js"></script>', f"<script>\n{pjs_p.read_text(encoding='utf-8')}\n</script>")
        if ajs_p.is_file():
            txt = txt.replace('<script src="app.js"></script>', f"<script>\n{ajs_p.read_text(encoding='utf-8')}\n</script>")
        return {"jsonrpc": "2.0", "id": rid, "result": {"contents": [{"uri": "ui://writehub/studio.html", "mimeType": "text/html;profile=mcp-app", "text": txt}]}}
    if method == "tools/call":
        tname = str(params.get("name") or "")
        targs = params.get("arguments") if isinstance(params.get("arguments"), Mapping) else {}
        try:
            payload = _dispatch_tool(tname, targs, svc)
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
                    "structuredContent": payload,
                },
            }
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32000, "message": f"{type(exc).__name__}: {exc}"}}
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def run_mcp_stdio() -> int:
    """Serve newline-delimited JSON-RPC 2.0 MCP server over stdin/stdout."""
    svc = WriteHubService(with_store=True)
    for line in sys.stdin:
        s = line.strip()
        if not s:
            continue
        try:
            req = json.loads(s)
        except ValueError:
            continue
        resp = handle_jsonrpc_request(req, service=svc)
        if req.get("id") is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


__all__ = ["handle_jsonrpc_request", "run_mcp_stdio"]
