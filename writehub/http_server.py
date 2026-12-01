"""Local-first zero-dependency HTTP Editorial Studio, REST API, A2A Card, and /mcp bridge for WriteHub."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple
from urllib.parse import urlparse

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
from .contracts import DEFAULT_HOST, DEFAULT_PORT, SCHEMA_VERSION, default_packs_dir, discover_plugins, load_local_overlay, repo_root
from .deriver import derive_multi_views
from .evidence_lock import extract_evidence_ledger, verify_against_evidence
from .mcp_server import handle_jsonrpc_request, normalize_str_seq
from .registry import list_domains, route_task
from .rule_engine import lint_text
from .store import WriteHubStore

_FALLBACK_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8" /><meta name="viewport" content="width=device-width,initial-scale=1" />
<title>WriteHub - Editorial Terminal</title></head>
<body><h1>WriteHub</h1><p>Static assets missing; API endpoints remain active.</p></body></html>
"""

_STATIC_MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
}


class WriteHubHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(
        self,
        server_address: Tuple[str, int],
        *,
        store: Optional[WriteHubStore] = None,
    ) -> None:
        self.store = store
        super().__init__(server_address, WriteHubHTTPHandler)


_MAX_JSON_BYTES = 2_000_000


class _RequestError(Exception):
    def __init__(self, status: HTTPStatus, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


class WriteHubHTTPHandler(BaseHTTPRequestHandler):
    timeout = 15
    server_version = "WriteHub"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return

    def _send_bytes(
        self,
        raw: bytes,
        content_type: str,
        status: int = 200,
        cache_etag: bool = False,
        *,
        head_only: bool = False,
    ) -> None:
        if cache_etag:
            etag = f'W/"{hashlib.sha256(raw).hexdigest()[:16]}"'
            if self.headers.get("If-None-Match") == etag:
                self.send_response(HTTPStatus.NOT_MODIFIED)
                self.send_header("ETag", etag)
                self.send_header("Vary", "Accept-Encoding")
                self.end_headers()
                return
        else:
            etag = None

        accept_enc = self.headers.get("Accept-Encoding", "").lower()
        body = raw
        use_gzip = "gzip" in accept_enc and len(raw) >= 512
        if use_gzip:
            body = gzip.compress(raw, compresslevel=5)

        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Vary", "Accept-Encoding")
        if getattr(self, "close_connection", False):
            self.send_header("Connection", "close")
        if etag:
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "no-cache")
        if use_gzip:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if not head_only:
            self.wfile.write(body)

    def _send_json(self, payload: Any, status: int = 200, *, head_only: bool = False) -> None:
        raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self._send_bytes(raw, "application/json; charset=utf-8", status=status, head_only=head_only)

    def _send_static_file(self, file_path: Path, *, head_only: bool = False) -> bool:
        if not file_path.is_file():
            return False
        mime = _STATIC_MIME.get(file_path.suffix.lower(), "application/octet-stream")
        self._send_bytes(file_path.read_bytes(), mime, status=200, cache_etag=True, head_only=head_only)
        return True

    def _read_json_raw(self) -> Any:
        raw_len = (self.headers.get("Content-Length") or "0").strip()
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise _RequestError(HTTPStatus.BAD_REQUEST, "Invalid Content-Length header") from exc
        if length < 0:
            raise _RequestError(HTTPStatus.BAD_REQUEST, "Negative Content-Length header")
        if length > _MAX_JSON_BYTES:
            self.close_connection = True
            raise _RequestError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Request payload exceeds 2 MB limit")
        if length == 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise _RequestError(HTTPStatus.BAD_REQUEST, "Malformed JSON payload") from exc

    def _agent_card(self, bound_port: int) -> Dict[str, Any]:
        return {
            "name": "WriteHub",
            "version": __version__,
            "description": "Independent local-first universal writing, copywriting, stylometry, evidence-lock, and multi-channel derivation terminal.",
            "url": f"http://127.0.0.1:{bound_port}",
            "protocol": "a2a/1.0",
            "capabilities": {
                "domains": len(list_domains()),
                "plugins_loaded": [p.module for p in discover_plugins() if p.loaded],
                "mcp_endpoint": f"http://127.0.0.1:{bound_port}/mcp",
                "sep1865_ui": True,
                "standalone": True,
            },
            "skills": [
                {"id": "route_writing_task", "name": "12-Domain Writing Router"},
                {"id": "compile_prewrite_brief", "name": "Pre-Write Blueprint & Evidence Lock"},
                {"id": "unified_six_gate_audit", "name": "Six-Gate Prose & Compliance Audit"},
                {"id": "derive_multi_views", "name": "Single-Master Multi-Channel Derivation"},
                {"id": "extract_voice_dna", "name": "Author Voice-DNA Extractor"},
            ],
        }

    def do_HEAD(self) -> None:  # noqa: N802
        self._handle_read(head_only=True)

    def do_GET(self) -> None:  # noqa: N802
        self._handle_read(head_only=False)

    def _handle_read(self, *, head_only: bool = False) -> None:
        path = urlparse(self.path).path
        ov = load_local_overlay()
        bound_port = self.server.server_address[1]
        pub = repo_root() / "public"

        if path in ("/", "/index.html"):
            if not self._send_static_file(pub / "index.html", head_only=head_only):
                self._send_bytes(_FALLBACK_HTML.encode("utf-8"), "text/html; charset=utf-8", status=200, head_only=head_only)
            return

        if path in ("/styles.css", "/app.js"):
            if self._send_static_file(pub / path.lstrip("/"), head_only=head_only):
                return
            self._send_json({"error": f"Asset not found: {path}"}, status=HTTPStatus.NOT_FOUND, head_only=head_only)
            return

        if path == "/.well-known/agent-card.json":
            self._send_json(self._agent_card(bound_port), head_only=head_only)
            return

        if path in ("/health", "/api/health"):
            pdir = default_packs_dir()
            packs = sorted(p.stem for p in pdir.glob("*.json")) if pdir.is_dir() else []
            self._send_json(
                {
                    "ok": True,
                    "service": "writehub",
                    "version": __version__,
                    "schema_version": SCHEMA_VERSION,
                    "port": bound_port,
                    "domains_count": len(list_domains()),
                    "packs_count": len(packs),
                    "plugins_loaded": [p.module for p in discover_plugins() if p.loaded],
                    "overlay_loaded": bool(ov.get("loaded_from")),
                    "collabhub": probe_collabhub(ov.get("collabhub_url", "http://127.0.0.1:5290"), timeout=0.6),
                },
                head_only=head_only,
            )
            return

        if path == "/api/domains":
            self._send_json({"domains": [d.to_dict() for d in list_domains()]}, head_only=head_only)
            return

        if path == "/api/plugins":
            self._send_json({"plugins": [p.to_dict() for p in discover_plugins()]}, head_only=head_only)
            return

        if path == "/api/runs":
            st = getattr(self.server, "store", None)
            if st is None:
                self._send_json({"runs": [], "note": "ephemeral mode"}, head_only=head_only)
            else:
                self._send_json({"runs": st.recent_runs(20), "stats": st.stats()}, head_only=head_only)
            return

        self._send_json({"error": f"Not found: {path}"}, status=HTTPStatus.NOT_FOUND, head_only=head_only)

    def _is_trusted_origin(self) -> bool:
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        parsed = urlparse(origin)
        host = (parsed.hostname or "").lower()
        return parsed.scheme in ("http", "https") and host in ("127.0.0.1", "localhost", "::1")

    def do_POST(self) -> None:  # noqa: N802
        if not self._is_trusted_origin():
            self.close_connection = True
            self._send_json({"error": "Cross-origin POST rejected"}, status=HTTPStatus.FORBIDDEN)
            return

        path = urlparse(self.path).path
        try:
            raw_payload = self._read_json_raw()
        except _RequestError as exc:
            self._send_json({"error": exc.message}, status=exc.status)
            return

        ov = load_local_overlay()
        try:
            if path == "/mcp":
                resp = handle_jsonrpc_request(raw_payload)
                if resp is None:
                    self.send_response(HTTPStatus.NO_CONTENT)
                    self.end_headers()
                else:
                    self._send_json(resp)
                return

            if not isinstance(raw_payload, Mapping):
                self._send_json({"error": "Expected JSON object body"}, status=HTTPStatus.BAD_REQUEST)
                return
            body = raw_payload

            if path == "/api/route":
                res = route_task(
                    str(body.get("prompt", "")),
                    explicit_domain=body.get("domain_id"),
                    channel=body.get("channel"),
                )
                self._send_json(res)
                return

            if path == "/api/brief":
                res = compile_writing_brief(
                    str(body.get("prompt", "")),
                    domain_id=body.get("domain_id"),
                    channel=body.get("channel"),
                    audience=str(body.get("audience", "")),
                    evidence_text=str(body.get("evidence_text", "")),
                    draft_text=str(body.get("draft_text", "")),
                    voice_sample=str(body.get("voice_sample", "")),
                    target_length=int(body.get("target_length", 0) or 0),
                )
                self._send_json(res)
                return

            if path == "/api/lint":
                rep = lint_text(
                    str(body.get("text", "")),
                    str(body.get("domain_id", "general_prose_biz")),
                    extra_packs=normalize_str_seq(body.get("extra_packs")),
                    overlay=ov,
                )
                self._send_json(rep.to_dict())
                return

            if path == "/api/fact-lock":
                ledger = extract_evidence_ledger(str(body.get("evidence_text", "")), source_label="http_evidence")
                res = verify_against_evidence(
                    str(body.get("draft_text", "")),
                    ledger,
                    strict_provenance=bool(body.get("strict_provenance", True)),
                )
                self._send_json(res)
                return

            if path == "/api/derive":
                ev_txt = str(body.get("evidence_text", ""))
                ledger = extract_evidence_ledger(ev_txt, source_label="http_evidence") if ev_txt.strip() else None
                raw_targets = body.get("targets")
                targets = list(normalize_str_seq(raw_targets)) if raw_targets is not None else ["wechat", "xhs"]
                arts = derive_multi_views(
                    str(body.get("master_text", "")),
                    targets,
                    title=str(body.get("title", "")),
                    ledger=ledger,
                )
                self._send_json({"artifacts": [a.to_dict() for a in arts]})
                return

            if path == "/api/audit":
                rep = run_unified_audit(
                    str(body.get("text", "")),
                    str(body.get("domain_id", "general_prose_biz")),
                    evidence_text=body.get("evidence_text"),
                    overlay=ov,
                    strict_provenance=bool(body.get("strict_provenance", True)),
                )
                payload = rep.to_dict()
                st = getattr(self.server, "store", None)
                if st is not None:
                    payload["run_id"] = st.record_audit_run(
                        domain_id=rep.domain_id,
                        passed=rep.passed,
                        blocking_count=len(rep.blocking_reasons),
                        payload=payload,
                        source_label="http_api",
                    )
                self._send_json(payload)
                return

            if path == "/api/voice-dna":
                from .voice_dna import audit_voice_dna, extract_voice_dna

                txt = str(body.get("text", ""))
                dom = str(body.get("domain_id", "general_prose_biz"))
                ref = str(body.get("reference_text", ""))
                if ref.strip():
                    dna = extract_voice_dna(ref, domain_id=dom)
                    self._send_json(audit_voice_dna(txt, domain_id=dom, context={"voice_dna": dna}))
                else:
                    self._send_json(extract_voice_dna(txt, domain_id=dom))
                return

            if path == "/api/canon":
                raw_canon = body.get("canon_ir")
                if not isinstance(raw_canon, Mapping) or not raw_canon:
                    raise ValueError("canon_ir must be a non-empty JSON object.")
                raw_texts = body.get("unit_texts", {})
                if not isinstance(raw_texts, Mapping):
                    raise ValueError("unit_texts must be a JSON object mapping unit indices to strings.")
                unit_texts = {int(k): str(v) for k, v in raw_texts.items()}
                res = validate_canon_consistency(
                    dict(raw_canon),
                    unit_texts,
                    commits=body.get("commits"),
                )
                self._send_json(res)
                return

            if path == "/api/collab/handoff":
                txt = str(body.get("text", ""))
                dom = str(body.get("domain_id", "general_prose_biz"))
                rep = run_unified_audit(
                    txt,
                    dom,
                    evidence_text=body.get("evidence_text"),
                    overlay=ov,
                    strict_provenance=True,
                ).to_dict()
                hc = build_handoff_contract(rep)
                out: Dict[str, Any] = {
                    "audit_passed": rep["passed"],
                    "handoff_contract": hc,
                    "blind_review_prompt": format_cross_family_blind_review_prompt(txt, dom),
                }
                if bool(body.get("push_collabhub", False)):
                    out["collabhub_push"] = push_handoff_validation(
                        hc,
                        base_url=ov.get("collabhub_url", "http://127.0.0.1:5290"),
                    )
                self._send_json(out)
                return

            self._send_json({"error": f"Unknown endpoint: {path}"}, status=HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        except Exception:
            self._send_json({"error": "Internal server error"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)


def create_http_server(
    host: str = DEFAULT_HOST,
    port: Optional[int] = None,
    *,
    with_store: bool = True,
) -> WriteHubHTTPServer:
    resolved_port = int(os.environ.get("WRITEHUB_PORT", DEFAULT_PORT)) if port is None else int(port)
    store = WriteHubStore() if with_store else None
    return WriteHubHTTPServer((host, resolved_port), store=store)


def serve_http(host: str = DEFAULT_HOST, port: Optional[int] = None) -> int:
    srv = create_http_server(host=host, port=port, with_store=True)
    actual_port = srv.server_address[1]
    print(f"WriteHub HTTP server listening on http://{host}:{actual_port} (GET /health ready)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt as _kb_err:
        _ = _kb_err  # Graceful Ctrl+C exit before closing server socket.
    finally:
        srv.server_close()
    return 0
