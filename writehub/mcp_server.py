"""Zero-dependency JSON-RPC 2.0 MCP server (stdio + HTTP /mcp + SEP-1865 MCP App UI) for WriteHub."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from . import __version__
from .auditor import run_unified_audit
from .blueprints import compile_writing_brief
from .canon_engine import validate_canon_consistency
from .collab_bridge import (
    build_handoff_contract,
    format_cross_family_blind_review_prompt,
    probe_collabhub,
    push_handoff_validation,
)
from .contracts import SCHEMA_VERSION, default_packs_dir, discover_plugins, load_local_overlay, repo_root
from .deriver import derive_multi_views
from .evidence_lock import extract_evidence_ledger, verify_against_evidence
from .registry import list_domains, route_task
from .rule_engine import lint_text
from .sanitize_audit import audit_repo_sanitization

_MCP_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "writehub_doctor",
        "description": "Inspect WriteHub health, loaded rule packs, peer plugins, local overlays, and CollabHub connectivity.",
        "inputSchema": {"type": "object", "properties": {"_format": {"type": "string", "enum": ["json", "toon"]}}},
    },
    {
        "name": "writehub_route",
        "description": "Route a writing or copywriting prompt across all 12 orthogonal domain profiles and style firewalls.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "domain_id": {"type": "string"},
                "channel": {"type": "string"},
                "_format": {"type": "string", "enum": ["json", "toon"]},
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "writehub_brief",
        "description": "Compile a pre-write structural blueprint, Situation A/B/C triage, firewall contract, and EvidenceLedger before drafting.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "domain_id": {"type": "string"},
                "channel": {"type": "string"},
                "audience": {"type": "string"},
                "evidence_text": {"type": "string"},
                "draft_text": {"type": "string"},
                "voice_sample": {"type": "string"},
                "target_length": {"type": "integer"},
                "_format": {"type": "string", "enum": ["json", "toon"]},
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "writehub_lint",
        "description": "Run declarative domain rule packs, protected-span masking, and hygiene checks on text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "domain_id": {"type": "string"},
                "extra_packs": {"type": "array", "items": {"type": "string"}},
                "_format": {"type": "string", "enum": ["json", "toon"]},
            },
            "required": ["text", "domain_id"],
        },
    },
    {
        "name": "writehub_fact_lock",
        "description": "Verify draft copy against a locked EvidenceLedger to catch dropped numbers, inflation, or hallucinated stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "evidence_text": {"type": "string"},
                "draft_text": {"type": "string"},
                "strict_provenance": {"type": "boolean"},
                "_format": {"type": "string", "enum": ["json", "toon"]},
            },
            "required": ["evidence_text", "draft_text"],
        },
    },
    {
        "name": "writehub_derive",
        "description": "Derive multiple channel outputs (wechat, xhs, short_video, ecommerce, overseas_en, tech_security, general_prose) from one master draft.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "master_text": {"type": "string"},
                "targets": {"type": "array", "items": {"type": "string"}},
                "title": {"type": "string"},
                "evidence_text": {"type": "string"},
                "_format": {"type": "string", "enum": ["json", "toon"]},
            },
            "required": ["master_text", "targets"],
        },
    },
    {
        "name": "writehub_audit",
        "description": "Run the unified 6-gate WriteHub audit (rules + style firewalls + overlay blacklist + evidence lock + all 7 peer plugins).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "domain_id": {"type": "string"},
                "evidence_text": {"type": "string"},
                "strict_provenance": {"type": "boolean"},
                "_format": {"type": "string", "enum": ["json", "toon"]},
            },
            "required": ["text", "domain_id"],
        },
    },
    {
        "name": "writehub_voice_dna",
        "description": "Extract executable Voice-DNA cadence and protected anchor terms from a reference human sample, or audit draft drift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "domain_id": {"type": "string"},
                "reference_text": {"type": "string"},
                "_format": {"type": "string", "enum": ["json", "toon"]},
            },
            "required": ["text"],
        },
    },
    {
        "name": "writehub_canon_check",
        "description": "Validate CanonIR consistency, knowledge floor leaks, name hygiene, and EventSourcedCanon commits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "canon_ir": {"type": "object"},
                "unit_texts": {"type": "object"},
                "commits": {"type": "array", "items": {"type": "object"}},
                "_format": {"type": "string", "enum": ["json", "toon"]},
            },
            "required": ["canon_ir"],
        },
    },
    {
        "name": "writehub_sanitize",
        "description": "Audit a repository directory for personal paths, secrets, cookies, copyleft contamination, or forbidden characters prior to GitHub release.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "extra_denylist": {"type": "array", "items": {"type": "string"}},
                "_format": {"type": "string", "enum": ["json", "toon"]},
            },
        },
    },
    {
        "name": "writehub_collab_status",
        "description": "Probe sibling CollabHub HTTP service availability without failing offline execution.",
        "inputSchema": {"type": "object", "properties": {"_format": {"type": "string", "enum": ["json", "toon"]}}},
    },
    {
        "name": "writehub_collab_handoff",
        "description": "Run unified audit, build a CollabHub SHA-256 handoff payload plus spoiler-free blind review prompt, and optionally push to CollabHub.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "domain_id": {"type": "string"},
                "evidence_text": {"type": "string"},
                "push_collabhub": {"type": "boolean"},
                "_format": {"type": "string", "enum": ["json", "toon"]},
            },
            "required": ["text", "domain_id"],
        },
    },
]

_MCP_RESOURCES: List[Dict[str, Any]] = [
    {
        "uri": "ui://write-hub/studio.html",
        "name": "WriteHub Editorial Broadsheet Studio",
        "description": "Interactive 4-workspace writing, 6-gate audit, multi-channel derive, and Voice-DNA studio.",
        "mimeType": "text/html;profile=mcp-app",
    },
    {
        "uri": "ui://write-hub/brief-strip.html",
        "name": "WriteHub Pre-Write Brief Strip",
        "description": "Compact pre-write blueprint and firewall status card.",
        "mimeType": "text/html;profile=mcp-app",
    },
]


def _render_ui_resource(uri: str) -> Optional[str]:
    pub = repo_root() / "public"
    if uri == "ui://write-hub/studio.html":
        html_p = pub / "index.html"
        css_p = pub / "styles.css"
        js_p = pub / "app.js"
        if html_p.is_file():
            raw = html_p.read_text(encoding="utf-8")
            if css_p.is_file():
                css_txt = css_p.read_text(encoding="utf-8")
                raw = raw.replace('<link rel="stylesheet" href="styles.css" />', f"<style>\n{css_txt}\n</style>")
            if js_p.is_file():
                js_txt = js_p.read_text(encoding="utf-8")
                raw = raw.replace('<script src="app.js"></script>', f"<script>\n{js_txt}\n</script>")
            return raw
        return "<!doctype html><html><body><h1>WriteHub Studio</h1><p>Start write-hub serve --port 5292.</p></body></html>"
    if uri == "ui://write-hub/brief-strip.html":
        return (
            "<!doctype html><html><body style=\"font-family:sans-serif;background:#faf9f5;color:#181715;padding:12px;\">"
            "<strong>WriteHub Ready</strong><p>12 domains | 7 specialist plugins | Port 5292</p>"
            "</body></html>"
        )
    return None


def _to_toon(obj: Any, indent: int = 0) -> str:
    pad = "  " * indent
    if isinstance(obj, Mapping):
        lines: List[str] = []
        for k, v in obj.items():
            if isinstance(v, (Mapping, list, tuple)) and v:
                lines.append(f"{pad}{k}:")
                lines.append(_to_toon(v, indent + 1))
            else:
                lines.append(f"{pad}{k}: {v}")
        return "\n".join(lines)
    if isinstance(obj, (list, tuple)):
        lines = []
        for item in obj:
            if isinstance(item, (Mapping, list, tuple)):
                lines.append(f"{pad}-")
                lines.append(_to_toon(item, indent + 1))
            else:
                lines.append(f"{pad}- {item}")
        return "\n".join(lines)
    return f"{pad}{obj}"


def normalize_str_seq(val: Any) -> Tuple[str, ...]:
    """Coerce None, a scalar string, or a sequence into a tuple of non-empty strings."""
    if val is None:
        return ()
    if isinstance(val, str):
        s = val.strip()
        return (s,) if s else ()
    if isinstance(val, (list, tuple, set)):
        return tuple(str(x).strip() for x in val if str(x).strip())
    s = str(val).strip()
    return (s,) if s else ()


def _call_mcp_tool(name: str, args: Mapping[str, Any]) -> Dict[str, Any]:
    ov = load_local_overlay()
    if name == "writehub_doctor":
        pdir = default_packs_dir()
        packs = sorted(p.stem for p in pdir.glob("*.json")) if pdir.is_dir() else []
        return {
            "ok": True,
            "service": "writehub",
            "version": __version__,
            "schema_version": SCHEMA_VERSION,
            "domains_count": len(list_domains()),
            "packs_count": len(packs),
            "packs": packs,
            "plugins": [p.to_dict() for p in discover_plugins()],
            "overlay_loaded": bool(ov.get("loaded_from")),
            "collabhub": probe_collabhub(ov.get("collabhub_url", "http://127.0.0.1:5290")),
        }
    if name == "writehub_route":
        return route_task(
            str(args.get("prompt", "")),
            explicit_domain=args.get("domain_id"),
            channel=args.get("channel"),
        )
    if name == "writehub_brief":
        return compile_writing_brief(
            str(args.get("prompt", "")),
            domain_id=args.get("domain_id"),
            channel=args.get("channel"),
            audience=str(args.get("audience", "")),
            evidence_text=str(args.get("evidence_text", "")),
            draft_text=str(args.get("draft_text", "")),
            voice_sample=str(args.get("voice_sample", "")),
            target_length=int(args.get("target_length", 0) or 0),
        )
    if name == "writehub_lint":
        rep = lint_text(
            str(args.get("text", "")),
            str(args.get("domain_id", "general_prose_biz")),
            extra_packs=normalize_str_seq(args.get("extra_packs")),
            overlay=ov,
        )
        return rep.to_dict()
    if name == "writehub_fact_lock":
        ledger = extract_evidence_ledger(str(args.get("evidence_text", "")), source_label="mcp_evidence")
        return verify_against_evidence(
            str(args.get("draft_text", "")),
            ledger,
            strict_provenance=bool(args.get("strict_provenance", True)),
        )
    if name == "writehub_derive":
        ev_txt = str(args.get("evidence_text", ""))
        ledger = extract_evidence_ledger(ev_txt, source_label="mcp_evidence") if ev_txt.strip() else None
        raw_targets = args.get("targets")
        targets = list(normalize_str_seq(raw_targets)) if raw_targets is not None else []
        arts = derive_multi_views(
            str(args.get("master_text", "")),
            targets,
            title=str(args.get("title", "")),
            ledger=ledger,
        )
        return {"artifacts": [a.to_dict() for a in arts]}
    if name == "writehub_audit":
        rep = run_unified_audit(
            str(args.get("text", "")),
            str(args.get("domain_id", "general_prose_biz")),
            evidence_text=args.get("evidence_text"),
            overlay=ov,
            strict_provenance=bool(args.get("strict_provenance", True)),
        )
        return rep.to_dict()
    if name == "writehub_voice_dna":
        from .voice_dna import audit_voice_dna, extract_voice_dna

        txt = str(args.get("text", ""))
        dom = str(args.get("domain_id", "general_prose_biz"))
        ref = str(args.get("reference_text", ""))
        if ref.strip():
            dna = extract_voice_dna(ref, domain_id=dom)
            return audit_voice_dna(txt, domain_id=dom, context={"voice_dna": dna})
        return extract_voice_dna(txt, domain_id=dom)
    if name == "writehub_canon_check":
        raw_canon = args.get("canon_ir")
        if not isinstance(raw_canon, Mapping) or not raw_canon:
            raise ValueError("canon_ir must be a non-empty mapping.")
        raw_texts = args.get("unit_texts", {})
        if not isinstance(raw_texts, Mapping):
            raise ValueError("unit_texts must be a mapping of unit index to text.")
        unit_texts = {int(k): str(v) for k, v in raw_texts.items()}
        return validate_canon_consistency(
            dict(raw_canon),
            unit_texts,
            commits=args.get("commits"),
        )
    if name == "writehub_sanitize":
        root = repo_root().resolve()
        raw_path = args.get("path")
        target = Path(str(raw_path)).resolve() if raw_path else root
        if raw_path and not target.is_relative_to(root):
            raise ValueError("Sanitize path must stay within the WriteHub repository root.")
        return audit_repo_sanitization(
            target,
            extra_denylist=normalize_str_seq(args.get("extra_denylist")),
            max_files=5000,
        )
    if name == "writehub_collab_status":
        return probe_collabhub(ov.get("collabhub_url", "http://127.0.0.1:5290"))
    if name == "writehub_collab_handoff":
        txt = str(args.get("text", ""))
        dom = str(args.get("domain_id", "general_prose_biz"))
        rep = run_unified_audit(
            txt,
            dom,
            evidence_text=args.get("evidence_text"),
            overlay=ov,
            strict_provenance=True,
        ).to_dict()
        hc = build_handoff_contract(rep)
        res: Dict[str, Any] = {
            "audit_passed": rep["passed"],
            "handoff_contract": hc,
            "blind_review_prompt": format_cross_family_blind_review_prompt(txt, dom),
        }
        if bool(args.get("push_collabhub", False)):
            res["collabhub_push"] = push_handoff_validation(
                hc,
                base_url=ov.get("collabhub_url", "http://127.0.0.1:5290"),
            )
        return res
    raise KeyError(f"Unknown MCP tool: {name}")


def _handle_single_jsonrpc(req: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(req, Mapping):
        return {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32600, "message": "Invalid Request: expected JSON object."},
        }

    method = req.get("method")
    req_id = req.get("id")
    if not isinstance(method, str) or not method:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32600, "message": "Invalid Request: missing string method."},
        }

    params = req.get("params")
    if params is None:
        params = {}
    if not isinstance(params, Mapping):
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32602, "message": "Invalid params: expected JSON object."},
        }

    if req_id is None and method.startswith("notifications/"):
        return None

    try:
        if method == "initialize":
            result: Dict[str, Any] = {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "write-hub", "version": __version__},
                "capabilities": {"tools": {}, "resources": {}},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": _MCP_TOOLS}
        elif method == "resources/list":
            result = {"resources": _MCP_RESOURCES}
        elif method == "resources/read":
            uri = str(params.get("uri", ""))
            html_body = _render_ui_resource(uri)
            if html_body is None:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": f"Unknown resource URI: {uri}"},
                }
            result = {
                "contents": [
                    {"uri": uri, "mimeType": "text/html;profile=mcp-app", "text": html_body}
                ]
            }
        elif method == "tools/call":
            tname = str(params.get("name", ""))
            targs = params.get("arguments")
            if targs is None:
                targs = {}
            if not isinstance(targs, Mapping):
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": "Tool arguments must be a JSON object."},
                }
            fmt = str(targs.get("_format", "json")).lower()
            payload = _call_mcp_tool(tname, targs)
            text_out = _to_toon(payload) if fmt == "toon" else json.dumps(payload, ensure_ascii=False, indent=2)
            result = {
                "content": [{"type": "text", "text": text_out}],
                "structuredContent": payload,
                "isError": False,
            }
        else:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }
        return {"jsonrpc": "2.0", "id": req_id, "result": result}
    except (KeyError, ValueError, TypeError) as exc:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32602, "message": str(exc)},
        }
    except Exception:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32000, "message": "Internal MCP tool error."},
        }


def handle_jsonrpc_request(req: Any) -> Any:
    """Handle one JSON-RPC 2.0 object or batch array cleanly for stdio and HTTP /mcp."""
    if isinstance(req, list):
        if not req:
            return {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": "Invalid Request: empty batch array."},
            }
        responses = [resp for item in req if (resp := _handle_single_jsonrpc(item)) is not None]
        return responses if responses else None
    return _handle_single_jsonrpc(req)


def serve_stdio() -> int:
    """Run newline-delimited JSON-RPC 2.0 MCP server on stdin/stdout."""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception as exc:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
            sys.stdout.write(json.dumps(err, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue
        resp = handle_jsonrpc_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0
