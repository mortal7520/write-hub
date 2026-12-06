"""MCP JSON-RPC tool schemas, profile filters, SEP-1865 UI bundler & TOON encoder."""

from __future__ import annotations

from copy import deepcopy
import os
import re
from typing import Any, Dict, List, Mapping, Optional, Tuple

from ..kernel.fast_core import repo_root

_TOOL_ROWS = """
writehub_doctor|Inspect health, 32 domains, 23 packs, 16 plugins & overlays.||
writehub_route|Route prompt across 32 domains.|prompt|prompt,domain_id,channel
writehub_brief|Compile pre-write brief, 4-axis matrix & EvidenceLedger.|prompt|prompt,domain_id,channel,audience,evidence_text,draft_text,voice_sample,target_length:i,calibration_spec:o,research_dossier:o
writehub_lint|Run Trie/Vale packs & hygiene checks.|text,domain_id|text,domain_id,extra_packs:@s
writehub_fact_lock|Verify numbers/versions against EvidenceLedger.|evidence_text,draft_text|evidence_text,draft_text,strict_provenance:b
writehub_derive|Derive 14 views (incl. docx, xhs_svg, typst_pdf) from canonical master.|master_text,targets|master_text,targets:@s,title,evidence_text,wechat_theme:[classic/tech/warm/minimal],docx_style:[gbt9704/academic/memo]
writehub_audit|Run 6-gate audit (rules, firewalls, claim graph, 16 plugins incl. X-Ray, rubric, research, manuscript).|text,domain_id|text,domain_id,evidence_text,assignment_prompt,strict_provenance:b,calibration_spec:o,dossier:o,manuscript_files:o,requirements:@s,exemplars:@s,strict_calibration:b
writehub_polish|Polish prose keeping code, LaTeX, tables, URLs & placeholders.|text|text,domain_id,mode:[subtle/balanced/full/voice-match/formal-safe],quote_mode:[keep/corner/curly],apply_learned:b
writehub_everyday|Build everyday writing blueprint by recipient & intent.|prompt|prompt,recipient,intent,tone,key_points,language
writehub_pipeline|Prepare an original draft with optional research notes, or audit and polish existing writing.|text|text,action:[draft/refactor/polish/audit/commit],domain_id,evidence_text,research_dossier:o,tier:[deterministic/local/agent],checkpoint_id,rewritten_masked_text
writehub_sanitize|Audit repo for secrets, local paths, copyleft or middle dots.||path,extra_denylist:@s,strict:b
writehub_xray|Academic cite/BibTeX, patent, GB/T 9704, clinical, l10n & span rewrites.|text|text,domain_id,source_text
writehub_context_matrix|Compile 4-axis matrix (domain x audience x medium x shift).|domain_id|domain_id,audience,medium,register_shift,goal
writehub_voice_dna|Extract Voice-DNA or audit drift.|text|text,domain_id,reference_text
writehub_learn_diff|Learn style preferences from diffs or AnchorWheel.||before_text,after_text,domain_id,from_anchor_wheel:b,source_label
writehub_plan_longform|Compile STORM/IMRaD/Patent/AgentWrite word-budget DAG.|prompt|prompt,domain_id,target_words:i,evidence_text,perspectives:@s,calibration_spec:o,research_dossier:o
writehub_claim_graph|Verify atomic factual claims against EvidenceLedger.|draft_text|draft_text,evidence_text,strict_provenance:b
writehub_recipes|List, search, or inspect 40 writing workflows.||query,slug,category,domain_id
writehub_memory|Query or upsert governed FTS5/BM25 memories.||action:[list/search/upsert],query,slug,kind,domain_id,title,body,tags:@s,trust_tier:[speculative/observed/verified],supersedes_slug,limit:i
writehub_revision_check|Enforce deletion budget, cut-log, stock tells & glossary.|before_text,after_text|before_text,after_text,domain_id,budget:[light/medium/heavy],cut_log:@o,glossary:@o
writehub_calibrate|Induce/evaluate exemplar-calibrated dynamic rubric without fixed rules.||draft_text,domain_id,goal,audience,exemplars:@s,anti_exemplars:@s,calibration_spec:o,strict_calibration:b
writehub_recon|Autonomously research similar exemplars, build recon queries & induce rubric.|topic|topic,domain_id,draft_text,sources:@o,anti_sources:@o,allow_live_web:b,max_results:i,goal,audience
writehub_cite_check|Verify BibTeX/LaTeX references across 5 indexes, detect hijacked DOIs/retractions/laundering & emit GB/T 7714.|bib_or_tex|bib_or_tex,prose_text,allow_online:b,custom_index:@o
writehub_batch|Batch audit/polish directory or in-memory documents.||directory,action:[audit/polish],domain_id,mode,pattern,in_place:b,confirm_write:b,documents:@o
writehub_bench|Benchmark speed (>=100x) and modular health (<=400 LOC, 0 deps) vs v2.0.||iterations:i
writehub_canon_check|Validate CanonIR consistency, knowledge floors & hygiene.|canon_ir|canon_ir:o,unit_texts:o,commits:@o
writehub_collab_status|Probe sibling CollabHub service offline-safely.||
writehub_collab_handoff|Run audit & build SHA-256 CollabHub handoff + blind review.|text,domain_id|text,domain_id,evidence_text,push_collabhub:b
writehub_arena|Compile 14-module funnel or rank 2-16 variants via Bradley-Terry.||variants:@s,product_summary,domain_id,evidence_text,awareness_stage,target_channel
writehub_deep_research|Multi-hop OpenScholar/RAPID/DataSTORM dossier, contradictions & citations.|topic|topic,domain_id,draft_text,sources:@o,max_hops:i,allow_live_web:b,goal
writehub_manuscript|Multi-file LaTeX/Markdown linker, symbol consistency, RTM & build check.||project_dir,files:o,domain_id,requirements:@s,glossary:@s
writehub_modules|Inspect, verify, enable, disable, or swap detachable v4.0 modules & capability slots.||action:[list/status/verify/enable/disable/swap],module_id,slot,provider_id,include_disabled:b
writehub_playbook|Run master editorial playbook (Amazon PR/FAQ, McKinsey Ghost Deck, PM Scope Lock, Controlled Explosion, Legal Playbook).|text,playbook|text,playbook:[amazon_prfaq/mckinsey_ghost_deck/pm_scope_lock/controlled_explosion/legal_playbook],spec:o
writehub_despin|Reverse-read incoming pitch/PR/email to expose concrete commitments, unbacked promises, omissions & pushback questions.|text|text
writehub_redline|Compile native Word Track Changes (.docx) redline with w:ins/w:del and comment margin bubbles.|original_text|original_text,revised_text,edits:@o,comments:@o,author
writehub_kb|Manage local Obsidian-compatible Markdown knowledge base (ingest, query, lint, expand, bundle, drift).|action|action:[ingest/query/lint/expand/bundle/drift],kb_dir,title,content,text,source_url,tags:@s,query,limit:i,rel_paths:@s
writehub_resources|Probe local GPU/CPU/CLI capability slots (secret-free).||check_gpu:b
writehub_capture|Capture text, voice dictation, highlights, local file, or URL into local Obsidian-compatible KB + evidence snippet.|source|source,text,kb_dir,kind:[auto/note/voice/highlights/file/url],title,tags:@s,allow_live_tools:b
writehub_draftbox|Prepare human-gated draftbox bundle (WeChat clipboard, Gmail draft, Feishu TSV, CF Pages, NotebookLM, Ghost/Substack).|text|title,text,target:[wechat_clipboard/gmail_draft/feishu_tsv/cf_pages_bundle/notebooklm_pack/substack_ghost_md],out_dir,recipient,execute_local:b
writehub_verify_claims|Run two-stage evidence cards + 4-state atomic claim verification or compile {{csv/json/kv}} data-bound prose.|text|mode:[four_state/databind],text,draft_text,evidence_text,base_dir,strict:b
writehub_argument_review|Run Toulmin argument dissection, calibrated hostile reviewer stress test, AIGC false-positive audit, or Origin Proof bundle.|text|action:[toulmin/hostile/aigc_risk/origin_bundle],text,domain_id,persona:[reviewer2/hostile_legal/skeptical_exec/competitor_teardown],doc_id
writehub_fiction_media|Run Golden-3 web-novel audit, Lorebook extractor, Fountain/FDX screenplay compiler, Duarte Sparkline, or dual-host Podcast/ffmpeg plan.|text|action:[golden3/lorebook/to_fdx/to_fountain/script_coverage/sparkline/podcast],text,chapters:@s,title,platform:[qidian/fanqie/jinjiang]
writehub_gpu_evolve|Score per-sentence cliché/perplexity heatmap (local GPU or fallback) or run Pareto multi-objective evolution across candidate drafts.|text|action:[perplexity/pareto],text,candidates:@s,domain_id,evidence_text,allow_live_server:b
""".strip().splitlines()


def _parse_schema(fields: str) -> Dict[str, Any]:
    props: Dict[str, Any] = {}
    for tok in (x for x in fields.split(",") if x):
        k, _, tp = tok.partition(":")
        if tp.startswith("[") and tp.endswith("]"):
            props[k] = {"type": "string", "enum": tp[1:-1].split("/")}
        elif tp == "@s":
            props[k] = {"type": "array", "items": {"type": "string"}}
        elif tp == "@o":
            props[k] = {"type": "array", "items": {"type": "object"}}
        else:
            props[k] = {"type": {"i": "integer", "b": "boolean", "o": "object"}.get(tp, "string")}
    props["_format"] = {"type": "string", "enum": ["json", "toon"]}
    return props


def _load_tools() -> List[Dict[str, Any]]:
    out = []
    for row in _TOOL_ROWS:
        nm, desc, req, flds = row.split("|")
        sc: Dict[str, Any] = {"type": "object", "properties": _parse_schema(flds)}
        if req:
            sc["required"] = req.split(",")
        out.append({"name": nm, "description": desc, "inputSchema": sc})
    return out


_MCP_TOOLS = _load_tools()
_PROFILE_TOOLS = {"core": _MCP_TOOLS[:13], "studio": _MCP_TOOLS[:23], "full": _MCP_TOOLS}
_PROFILE_NAMES = {p: frozenset(t["name"] for t in tools) for p, tools in _PROFILE_TOOLS.items()}
_MCP_RESOURCES = [
    {
        "uri": "ui://write-hub/studio.html",
        "name": "WriteHub v4.0 Studio",
        "description": "6-workspace omni-context studio (32 domains, 17 detachable plugins, 14 derive targets, 40 recipes).",
        "mimeType": "text/html;profile=mcp-app",
        "_meta": {
            "ui": {"resourceUri": "ui://write-hub/studio.html"},
            "com.google.antigravity/ui": {"entrypoint": "aux_pane", "global": True},
        },
    },
    {
        "uri": "ui://write-hub/brief-strip.html",
        "name": "WriteHub Brief Strip",
        "description": "Pre-write blueprint card.",
        "mimeType": "text/html;profile=mcp-app",
    },
]


def norm_mcp_profile(profile: Optional[str] = None) -> str:
    p = (profile or os.environ.get("WRITEHUB_MCP_PROFILE", "full")).strip().lower()
    if p not in ("core", "studio", "full"):
        raise ValueError(f"Unsupported MCP profile '{p}'. Choose: core, studio, full.")
    return p


def list_mcp_tools(profile: Optional[str] = None) -> List[Dict[str, Any]]:
    return deepcopy(_PROFILE_TOOLS[norm_mcp_profile(profile)])


def _render_ui(uri: str) -> Optional[str]:
    if uri == "ui://write-hub/studio.html":
        pub = repo_root() / "public"
        if (idx := pub / "index.html").is_file():
            raw = idx.read_text(encoding="utf-8")
            if (fp := pub / "styles.css").is_file():
                css = fp.read_text(encoding="utf-8")
                raw = re.sub(r'<link\s+rel="stylesheet"\s+href="styles\.css"\s*/?>', lambda _: f"<style>\n{css}\n</style>", raw)
            for script_name in ("canvas.js", "gutter.js", "author.js", "v5_workbench.js", "v6_studio.js", "app.js"):
                if (fp := pub / script_name).is_file():
                    js = fp.read_text(encoding="utf-8")
                    pat = rf'<script\s+src="{re.escape(script_name)}"></script>'
                    raw = re.sub(pat, lambda _, code=js: f"<script>\n{code}\n</script>", raw)
            return raw
        return "<!doctype html><html><body><h1>WriteHub Studio</h1><p>Run wh serve --port 5292.</p></body></html>"
    if uri == "ui://write-hub/brief-strip.html":
        return (
            "<!doctype html><html><head><style>body{font-family:sans-serif;background:#faf8f4;color:#181715;padding:12px}</style></head>"
            "<body><strong>WriteHub v4.0</strong><p>32 domains | 17 plugins | 14 views | 40 recipes</p>"
            "<script>window.addEventListener('message',e=>{if(e.data&&e.data.method==='ui/initialize')window.parent.postMessage({jsonrpc:'2.0',id:e.data.id,result:{ready:true}},'*');});</script>"
            "</body></html>"
        )
    return None


def _to_toon(obj: Any, ind: int = 0) -> str:
    pad = "  " * ind
    if isinstance(obj, Mapping):
        return "\n".join(f"{pad}{k}:\n{_to_toon(v, ind + 1)}" if isinstance(v, (Mapping, list, tuple)) and v else f"{pad}{k}: {v}" for k, v in obj.items())
    if isinstance(obj, (list, tuple)):
        return "\n".join(f"{pad}-\n{_to_toon(x, ind + 1)}" if isinstance(x, (Mapping, list, tuple)) else f"{pad}- {x}" for x in obj)
    return f"{pad}{obj}"


def normalize_str_seq(val: Any) -> Tuple[str, ...]:
    if val is None:
        return ()
    if isinstance(val, str):
        return (val.strip(),) if val.strip() else ()
    if isinstance(val, (list, tuple, set)):
        return tuple(str(x).strip() for x in val if str(x).strip())
    return (s,) if (s := str(val).strip()) else ()
