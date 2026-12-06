"""Localhost HTTP studio, Streamable HTTP MCP, A2A card & module switchboard server."""

from __future__ import annotations

import gzip
import hashlib
import importlib
import json
import os
import re
import time
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from ..kernel._cap_handlers import module_manifest
from .. import __version__
from ..kernel.contracts import DEFAULT_HOST, DEFAULT_PORT, SCHEMA_VERSION, default_packs_dir, discover_plugins, load_local_overlay, repo_root
from ..kernel.fast_core import run_benchmark
from ..kernel.module_bus import detached_receipt, emit_status_receipt, load_optional_module
from ..kernel.registry import list_domains
from ..kernel.store import WriteHubStore
from ._http_extra import handle_extra_post
from ._http_v5 import handle_v5_get, handle_v5_post
from .mcp_server import dispatch_tool, handle_jsonrpc_request, list_mcp_tools
from .recipes import get_recipe, list_recipes, search_recipes

MODULE_MANIFEST = module_manifest("http_server", "surface", fallback="stdio_mcp_only")

_MIME = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8", ".json": "application/json; charset=utf-8",
    ".txt": "text/plain; charset=utf-8", ".webmanifest": "application/manifest+json; charset=utf-8",
}
_LOCAL_AUTHORITY = re.compile(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]+)?", re.IGNORECASE | re.ASCII)
_POST_MAP: Dict[str, Tuple[str, Optional[str]]] = {
    "/api/route": ("writehub_route", None), "/api/context-matrix": ("writehub_context_matrix", None),
    "/api/brief": ("writehub_brief", None), "/api/lint": ("writehub_lint", None),
    "/api/fact-lock": ("writehub_fact_lock", None), "/api/derive": ("writehub_derive", None),
    "/api/audit": ("writehub_audit", "audit"), "/api/xray": ("writehub_xray", None),
    "/api/revision-check": ("writehub_revision_check", None), "/api/batch": ("writehub_batch", None),
    "/api/voice-dna": ("writehub_voice_dna", None), "/api/canon": ("writehub_canon_check", None),
    "/api/collab/handoff": ("writehub_collab_handoff", "collab_handoff"), "/api/polish": ("writehub_polish", "polish"),
    "/api/everyday": ("writehub_everyday", "everyday"), "/api/learn-diff": ("writehub_learn_diff", "learn_diff"),
    "/api/plan-longform": ("writehub_plan_longform", "plan_longform"), "/api/claim-graph": ("writehub_claim_graph", "claim_graph"),
    "/api/arena": ("writehub_arena", "arena"), "/api/memories": ("writehub_memory", "memory_upsert"),
    "/api/calibrate": ("writehub_calibrate", "calibrate"), "/api/recon": ("writehub_recon", "recon"),
    "/api/research": ("writehub_deep_research", "deep_research"), "/api/manuscript": ("writehub_manuscript", "manuscript"),
    "/api/modules": ("writehub_modules", "modules"), "/api/pipeline": ("writehub_pipeline", "pipeline"),
    "/api/cite-check": ("writehub_cite_check", "cite_check"),
}


class WriteHubHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, server_address: Tuple[str, int], *, store: Optional[WriteHubStore] = None) -> None:
        self.store = store
        super().__init__(server_address, WriteHubHTTPHandler)


class _RequestError(Exception):
    def __init__(self, status: HTTPStatus, message: str) -> None:
        super().__init__(message)
        self.status, self.message = status, message


class WriteHubHTTPHandler(BaseHTTPRequestHandler):
    timeout = 15
    server_version = "WriteHub"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return

    def _send_bytes(self, raw: bytes, ct: str, status: int = 200, etag_on: bool = False, *, head_only: bool = False, extra: Optional[Mapping[str, str]] = None) -> None:
        etag = f'W/"{hashlib.sha256(raw).hexdigest()[:16]}"' if etag_on else None
        if etag and self.headers.get("If-None-Match") == etag:
            self.send_response(HTTPStatus.NOT_MODIFIED)
            self.send_header("ETag", etag)
            self.send_header("Vary", "Accept-Encoding")
            self.end_headers()
            return
        gz = "gzip" in self.headers.get("Accept-Encoding", "").lower() and len(raw) >= 512
        body = gzip.compress(raw, compresslevel=5) if gz else raw
        self.send_response(status)
        self.send_header("Content-Type", ct)
        self.send_header("Vary", "Accept-Encoding")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        if getattr(self, "close_connection", False):
            self.send_header("Connection", "close")
        if etag:
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "no-cache")
        if gz:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if not head_only:
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError, OSError) as exc:
                self._last_write_err = type(exc).__name__

    def _json(self, pay: Any, status: int = 200, *, head_only: bool = False, extra: Optional[Mapping[str, str]] = None) -> None:
        self._send_bytes(json.dumps(pay, ensure_ascii=False, indent=2).encode("utf-8"), "application/json; charset=utf-8", status=status, head_only=head_only, extra=extra)

    def _static(self, fp: Path, *, head_only: bool = False) -> bool:
        if not fp.is_file():
            return False
        self._send_bytes(fp.read_bytes(), _MIME.get(fp.suffix.lower(), "application/octet-stream"), etag_on=True, head_only=head_only)
        return True

    def _read_json(self) -> Any:
        try:
            length = int((self.headers.get("Content-Length") or "0").strip())
        except ValueError as exc:
            raise _RequestError(HTTPStatus.BAD_REQUEST, "Invalid Content-Length") from exc
        if length < 0:
            raise _RequestError(HTTPStatus.BAD_REQUEST, "Negative Content-Length")
        if length > 2_000_000:
            self.close_connection = True
            raise _RequestError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Payload exceeds 2 MB limit")
        if length == 0:
            return {}
        try:
            body = self.rfile.read(length)
            if len(body) != length:
                raise _RequestError(HTTPStatus.BAD_REQUEST, "Incomplete JSON payload")
            return json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
            raise _RequestError(HTTPStatus.BAD_REQUEST, "Malformed JSON payload") from exc

    def _span(self, op: str, start_ns: int, dom: str = "general") -> None:
        if (st := getattr(self.server, "store", None)) is None:
            return
        try:
            st.record_otlp_span(name=op, start_ns=start_ns, end_ns=time.time_ns(), attributes={"gen_ai.operation.name": op, "writehub.domain": dom})
        except Exception as exc:
            self._last_span_err = type(exc).__name__

    def _trusted(self) -> bool:
        if (self.headers.get("Sec-Fetch-Site") or "").strip().lower() == "cross-site":
            return False
        for key in ("Host", "Origin"):
            values = self.headers.get_all(key, [])
            if not values:
                continue
            if len(values) != 1:
                return False
            value = values[0].strip()
            try:
                parsed = urlparse("//" + value if key == "Host" else value)
                if not _LOCAL_AUTHORITY.fullmatch(parsed.netloc):
                    return False
                if parsed.path and (key != "Origin" or parsed.path != "/"):
                    return False
                if parsed.query or parsed.fragment or parsed.params:
                    return False
                if key == "Origin" and parsed.scheme not in ("http", "https"):
                    return False
                port = parsed.port
                if key == "Origin" and port is None:
                    port = 443 if parsed.scheme == "https" else 80
                if port is not None and port != self.server.server_address[1]:
                    return False
            except ValueError:
                return False
        return True

    def do_HEAD(self) -> None:  # noqa: N802
        self._get(head_only=True)

    def do_GET(self) -> None:  # noqa: N802
        self._get(head_only=False)

    def _get(self, *, head_only: bool = False) -> None:
        if not self._trusted():
            self._json({"error": "Untrusted Host or Origin rejected"}, status=HTTPStatus.FORBIDDEN, head_only=head_only)
            return
        parsed = urlparse(self.path)
        path, qs, port, pub = parsed.path, parse_qs(parsed.query), self.server.server_address[1], repo_root() / "public"
        st = getattr(self.server, "store", None)
        if path in ("/", "/index.html"):
            if not self._static(pub / "index.html", head_only=head_only):
                self._send_bytes(b"<!doctype html><html><body><h1>WriteHub</h1></body></html>", "text/html; charset=utf-8", head_only=head_only)
            return
        if path in ("/styles.css", "/canvas.js", "/gutter.js", "/author.js", "/app.js", "/manifest.webmanifest"):
            if not self._static(pub / path.lstrip("/"), head_only=head_only):
                self._json({"error": f"Asset not found: {path}"}, status=HTTPStatus.NOT_FOUND, head_only=head_only)
            return
        if path == "/llms.txt":
            if not self._static(pub / "llms.txt", head_only=head_only):
                self._send_bytes(f"# WriteHub v{__version__}\n32 domains, 16 plugins, 40 recipes, 32 MCP tools.\n".encode("utf-8"), "text/plain; charset=utf-8", head_only=head_only)
            return
        if path == "/mcp":
            sid, prof = self.headers.get("Mcp-Session-Id") or f"wh-{uuid.uuid4().hex[:12]}", (qs.get("profile", ["full"])[0] or "full").lower()
            try:
                cnt = len(list_mcp_tools(prof))
            except ValueError as exc:
                self._json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST, head_only=head_only)
                return
            if "text/event-stream" in (self.headers.get("Accept") or "").lower():
                self._json({"error": "SSE stream not offered; use POST /mcp"}, status=HTTPStatus.METHOD_NOT_ALLOWED, head_only=head_only, extra={"Allow": "POST", "Mcp-Session-Id": sid})
                return
            self._json({"transport": "streamable-http", "server": "write-hub", "version": __version__, "profile": prof, "tools_count": cnt}, head_only=head_only, extra={"Mcp-Session-Id": sid})
            return
        if path == "/.well-known/agent-card.json":
            self._json({"name": "WriteHub", "version": __version__, "description": "Independent local-first 32-domain modular writing, research, manuscript & 14-view derivation terminal.", "url": f"http://127.0.0.1:{port}", "protocol": "a2a/1.0", "capabilities": {"domains": len(list_domains()), "recipes": len(list_recipes()), "plugins_loaded": [p.module for p in discover_plugins() if p.loaded], "mcp_endpoint": f"http://127.0.0.1:{port}/mcp", "llms_txt": f"http://127.0.0.1:{port}/llms.txt", "traces_otlp": f"http://127.0.0.1:{port}/api/traces/otlp", "sep1865_ui": True, "standalone": True}, "skills": [{"id": "route_writing_task", "name": "32-Domain Router"}, {"id": "dynamic_calibrate_and_recon", "name": "Exemplar Rubric & Similar Recon"}, {"id": "deep_research_dossier", "name": "Multi-Hop Dossier & Citations"}, {"id": "manuscript_systems_engineering", "name": "Multi-File Cross-Ref, Symbols & RTM"}, {"id": "unified_six_gate_audit", "name": "6-Gate Audit + 17 Detachable Plugins"}, {"id": "derive_multi_views", "name": "14-Target Deriver & Arena"}]}, head_only=head_only)
            return
        if path in ("/health", "/api/health"):
            ov = load_local_overlay()
            pd = default_packs_dir()
            pks = sorted(p.stem for p in pd.glob("*.json")) if pd.is_dir() else []
            cb = load_optional_module("collab_bridge")
            cb_st = cb.probe_collabhub(ov.get("collabhub_url", "http://127.0.0.1:5290"), timeout=0.6) if cb is not None else detached_receipt("collab_bridge")
            self._json({"ok": True, "service": "writehub", "version": __version__, "schema_version": SCHEMA_VERSION, "port": port, "domains_count": len(list_domains()), "recipes_count": len(list_recipes()), "packs_count": len(pks), "plugins_loaded": [p.module for p in discover_plugins() if p.loaded], "overlay_loaded": bool(ov.get("loaded_from")), "collabhub": cb_st}, head_only=head_only)
            return
        if path == "/api/domains":
            self._json({"domains": [d.to_dict() for d in list_domains()]}, head_only=head_only)
            return
        if path == "/api/plugins":
            self._json({"plugins": [p.to_dict() for p in discover_plugins()]}, head_only=head_only)
            return
        if path == "/api/modules":
            self._json(emit_status_receipt(), head_only=head_only)
            return
        if path == "/api/eval":
            ev_mod = importlib.import_module("evals.run_evals")
            self._json(ev_mod.run_all_evals(strict=qs.get("strict", ["1"])[0] != "0"), head_only=head_only)
            return
        if self._get_governance_or_store(path, qs, st, head_only=head_only):
            return
        self._json({"error": f"Not found: {path}"}, status=HTTPStatus.NOT_FOUND, head_only=head_only)

    def _get_governance_or_store(self, path: str, qs: Dict[str, Any], st: Optional[WriteHubStore], *, head_only: bool) -> bool:
        if path in ("/api/arch-audit", "/api/profile", "/api/review-pack", "/api/upgrade-check"):
            insp = load_optional_module("inspector")
            if insp is None:
                self._json(detached_receipt("inspector"), head_only=head_only)
                return True
            if path == "/api/arch-audit":
                from ..kernel.arch_linter import audit_architecture
                self._json(audit_architecture(strict=qs.get("strict", ["1"])[0] != "0"), head_only=head_only)
            elif path == "/api/profile":
                try:
                    p_iters = int(qs.get("iterations", ["10"])[0] or 10)
                except ValueError:
                    self._json({"error": "Invalid iterations parameter"}, status=HTTPStatus.BAD_REQUEST, head_only=head_only)
                    return True
                self._json(insp.profile_pipeline(domain_id=qs.get("domain", ["tech_security_report"])[0], iterations=p_iters), head_only=head_only)
            elif path == "/api/review-pack":
                try:
                    rp = insp.build_review_pack(git_range=qs.get("range", [""])[0])
                except ValueError as exc:
                    self._json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST, head_only=head_only)
                    return True
                self._json(rp, head_only=head_only)
            else:
                self._json(insp.check_upgrade_readiness(read_only=True), head_only=head_only)
            return True
        if path == "/api/bench":
            try:
                it = int(qs.get("iterations", ["40"])[0] or 40)
            except ValueError:
                self._json({"error": "Invalid iterations parameter"}, status=HTTPStatus.BAD_REQUEST, head_only=head_only)
                return True
            self._json(run_benchmark(iterations=it), head_only=head_only)
            return True
        if path == "/api/recipes":
            if (slug := qs.get("slug", [""])[0].strip()):
                rec = get_recipe(slug)
                self._json({"recipe": rec} if rec else {"error": f"Unknown recipe: {slug}"}, status=200 if rec else HTTPStatus.NOT_FOUND, head_only=head_only)
                return True
            q = qs.get("q", [""])[0].strip()
            its = search_recipes(q) if q else list_recipes(category=qs.get("category", [""])[0].strip() or None, domain_id=qs.get("domain", [""])[0].strip() or None)
            self._json({"count": len(its), "recipes": its}, head_only=head_only)
            return True
        if path == "/api/memories":
            if st is None:
                self._json({"count": 0, "memories": [], "note": "ephemeral mode"}, head_only=head_only)
                return True
            q, dom, kd = qs.get("q", [""])[0].strip(), qs.get("domain", [""])[0].strip() or None, qs.get("kind", [""])[0].strip() or None
            its = st.search_memories(q, domain_id=dom, kind=kd) if q else st.list_memories(domain_id=dom, kind=kd)
            self._json({"count": len(its), "memories": its}, head_only=head_only)
            return True
        list_map = {
            "/api/voice-profiles": ("voice_profiles", lambda s: s.list_voice_profiles()),
            "/api/projects": ("projects", lambda s: s.list_projects()),
            "/api/calibration-specs": ("calibration_specs", lambda s: s.list_calibration_specs()),
            "/api/research-dossiers": ("research_dossiers", lambda s: s.list_research_dossiers()),
        }
        if path in list_map:
            key_nm, getter = list_map[path]
            its = getter(st) if st else []
            self._json({"count": len(its), key_nm: its}, head_only=head_only)
            return True
        if path == "/api/traces/otlp":
            self._json(st.export_otlp_traces() if st else {"resourceSpans": []}, head_only=head_only)
            return True
        if path == "/api/runs":
            self._json({"runs": st.recent_runs(20), "stats": st.stats()} if st else {"runs": [], "note": "ephemeral mode"}, head_only=head_only)
            return True
        if (v5g := handle_v5_get(path, qs, st)) is not None:
            self._json(v5g, head_only=head_only)
            return True
        return False

    def do_POST(self) -> None:  # noqa: N802
        if not self._trusted():
            self.close_connection = True
            self._json({"error": "Cross-origin or untrusted Host POST rejected"}, status=HTTPStatus.FORBIDDEN)
            return
        parsed = urlparse(self.path)
        path, qs, start_ns, st = parsed.path, parse_qs(parsed.query), time.time_ns(), getattr(self.server, "store", None)
        try:
            raw = self._read_json()
        except _RequestError as exc:
            self._json({"error": exc.message}, status=exc.status)
            return
        try:
            if path == "/mcp":
                sid, prof = self.headers.get("Mcp-Session-Id") or f"wh-{uuid.uuid4().hex[:12]}", (qs.get("profile", ["full"])[0] or "full").lower()
                if (resp := handle_jsonrpc_request(raw, profile=prof, store=st, allow_default_store=(st is not None))) is None:
                    self.send_response(HTTPStatus.ACCEPTED)
                    self.send_header("Content-Length", "0")
                    self.send_header("Mcp-Session-Id", sid)
                    self.end_headers()
                else:
                    self._json(resp, extra={"Mcp-Session-Id": sid})
                self._span("mcp", start_ns, prof)
                return
            if not isinstance(raw, Mapping):
                self._json({"error": "Expected JSON object body"}, status=HTTPStatus.BAD_REQUEST)
                return
            b = dict(raw)
            if path == "/api/projects":
                if st is None:
                    raise ValueError("Project persistence requires active store mode.")
                self._json({"ok": True, "project_id": st.save_project(title=str(b.get("title", "Untitled")), domain_id=str(b.get("domain_id", "general_prose_biz")), target_words=int(b.get("target_words", 3000) or 3000), outline=b.get("outline") or {})})
                return
            if (extra_res := handle_extra_post(path, b, st)) is not None:
                self._json(extra_res)
                return
            if (v5_res := handle_v5_post(path, b, st)) is not None:
                self._json(v5_res)
                return
            if path not in _POST_MAP:
                self._json({"error": f"Unknown endpoint: {path}"}, status=HTTPStatus.NOT_FOUND)
                return
            tname, span_op = _POST_MAP[path]
            if path == "/api/memories":
                b["action"] = "upsert"
            elif path == "/api/learn-diff" and "source_label" not in b:
                b["source_label"] = "http_diff"
            res = dispatch_tool(tname, b, store=st, allow_default_store=False)
            if path == "/api/audit" and st is not None:
                res["run_id"] = st.record_audit_run(domain_id=res["domain_id"], passed=bool(res["passed"]), blocking_count=len(res.get("blocking_reasons", [])), payload=res, source_label="http_api")
            self._json(res)
            if span_op:
                self._span(span_op, start_ns, "everyday_writing" if span_op == "everyday" else str(res.get("domain_id") or b.get("domain_id") or "general"))
        except (ValueError, KeyError, TypeError) as exc:
            self._json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            self._json({"error": f"Internal server error: {type(exc).__name__}"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)


def create_http_server(host: str = DEFAULT_HOST, port: Optional[int] = None, *, with_store: bool = True) -> WriteHubHTTPServer:
    rp = int(os.environ.get("WRITEHUB_PORT", DEFAULT_PORT)) if port is None else int(port)
    return WriteHubHTTPServer((host, rp), store=WriteHubStore() if with_store else None)


def serve_http(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, *, with_store: bool = True) -> int:
    srv = create_http_server(host=host, port=port, with_store=with_store)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        return 0
    finally:
        srv.server_close()
    return 0


__all__ = ["MODULE_MANIFEST", "WriteHubHTTPHandler", "WriteHubHTTPServer", "create_http_server", "serve_http"]
