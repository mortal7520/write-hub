"""Zero-dependency Writing Language Server (LSP 3.17 JSON-RPC over stdio) for VS Code/Cursor/Obsidian/Neovim."""

from __future__ import annotations

import json
import sys
from typing import Any, BinaryIO, Dict, List, Mapping, Optional, Tuple

from ..kernel._cap_handlers import module_manifest
from ..kernel.polisher_core import polish_text
from ..kernel.rule_engine import lint_text
from ..kernel.module_bus import invoke_capability

MODULE_MANIFEST = module_manifest("lsp_server", "surface", fallback="cli_lint_only")

_SEV_MAP = {"blocking": 1, "review_required": 2, "advisory": 3}


def _guess_domain_from_uri(uri: str, text: str) -> str:
    low = (uri or "").lower()
    if low.endswith((".tex", ".bib")):
        return "academic_paper"
    if "readme" in low or "docs/" in low or low.endswith((".rst", ".adoc")):
        return "open_source_launch"
    if any(k in low for k in ("novel", "chapter", "ch0", "第")):
        return "novel_male"
    if any(k in low for k in ("wechat", "gzh", "article", "post")):
        return "wechat_article"
    if "contract" in low or "agreement" in low:
        return "legal_contract"
    return "general_prose_biz" if any("\u4e00" <= ch <= "\u9fff" for ch in text[:400]) else "tech_security_report"


def diagnose_document(uri: str, text: str, *, domain_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Produce LSP Diagnostic objects (0-based line/character) from fast WriteHub checks."""
    dom = domain_id or _guess_domain_from_uri(uri, text)
    lines = (text or "").splitlines()
    lrep = lint_text(text, dom)
    vg = invoke_capability("vitality_guard:audit", {"text": text, "domain_id": dom}, fallback_fn=lambda: {"findings": []})["result"]
    raw_items: List[Dict[str, Any]] = [f.to_dict() for f in lrep.findings] + list((vg or {}).get("findings") or ())
    diags: List[Dict[str, Any]] = []
    seen: set[Tuple[int, str]] = set()
    for item in raw_items:
        ln0 = max(0, int(item.get("line", 1) or 1) - 1)
        rid = str(item.get("rule_id") or item.get("code") or "writehub-rule")
        if (ln0, rid) in seen:
            continue
        seen.add((ln0, rid))
        line_str = lines[ln0] if ln0 < len(lines) else ""
        excerpt = str(item.get("excerpt") or "")
        col0 = line_str.find(excerpt) if (excerpt and excerpt in line_str) else 0
        col1 = min(len(line_str), col0 + len(excerpt)) if (excerpt and col0 >= 0 and excerpt in line_str) else len(line_str)
        sug = str(item.get("suggestion") or "").strip()
        msg = str(item.get("message") or rid)
        if sug:
            msg = f"{msg} | Fix: {sug}"
        diags.append({
            "range": {"start": {"line": ln0, "character": max(0, col0)}, "end": {"line": ln0, "character": max(col0, col1)}},
            "severity": _SEV_MAP.get(str(item.get("severity", "advisory")), 3),
            "code": rid,
            "source": "writehub",
            "message": msg,
        })
        if len(diags) >= 50:
            break
    return diags


def _build_quick_fix_actions(uri: str, text: str, domain_id: Optional[str] = None) -> List[Dict[str, Any]]:
    dom = domain_id or _guess_domain_from_uri(uri, text)
    pol = polish_text(text, domain_id=dom, mode="subtle")
    fixed = str(pol.get("polished_text") or text)
    if fixed == text:
        return []
    lines = text.splitlines()
    end_line = max(0, len(lines))
    end_char = len(lines[-1]) if lines else 0
    return [{
        "title": "WriteHub: Apply safe punctuation & subtle prose polish",
        "kind": "quickfix",
        "edit": {
            "changes": {
                uri: [{
                    "range": {"start": {"line": 0, "character": 0}, "end": {"line": end_line, "character": end_char}},
                    "newText": fixed,
                }],
            },
        },
    }]


def handle_lsp_message(msg: Mapping[str, Any], state: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Process one LSP JSON-RPC request/notification and return outgoing JSON-RPC messages."""
    method = str(msg.get("method") or "")
    mid = msg.get("id")
    params = dict(msg.get("params") or {})
    docs: Dict[str, str] = state.setdefault("docs", {})
    out: List[Dict[str, Any]] = []

    if method == "initialize":
        out.append({
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "capabilities": {
                    "textDocumentSync": 1,
                    "codeActionProvider": True,
                },
                "serverInfo": {"name": "writehub-lsp", "version": "5.0.0"},
            },
        })
    elif method == "textDocument/didOpen":
        td = dict(params.get("textDocument") or {})
        uri, text = str(td.get("uri") or ""), str(td.get("text") or "")
        docs[uri] = text
        out.append({"jsonrpc": "2.0", "method": "textDocument/publishDiagnostics", "params": {"uri": uri, "diagnostics": diagnose_document(uri, text)}})
    elif method == "textDocument/didChange":
        td = dict(params.get("textDocument") or {})
        uri = str(td.get("uri") or "")
        changes = list(params.get("contentChanges") or ())
        if changes:
            docs[uri] = str(changes[-1].get("text") or "")
        out.append({"jsonrpc": "2.0", "method": "textDocument/publishDiagnostics", "params": {"uri": uri, "diagnostics": diagnose_document(uri, docs.get(uri, ""))}})
    elif method == "textDocument/didSave":
        td = dict(params.get("textDocument") or {})
        uri = str(td.get("uri") or "")
        if "text" in params:
            docs[uri] = str(params["text"] or "")
        out.append({"jsonrpc": "2.0", "method": "textDocument/publishDiagnostics", "params": {"uri": uri, "diagnostics": diagnose_document(uri, docs.get(uri, ""))}})
    elif method == "textDocument/codeAction":
        td = dict(params.get("textDocument") or {})
        uri = str(td.get("uri") or "")
        actions = _build_quick_fix_actions(uri, docs.get(uri, ""))
        out.append({"jsonrpc": "2.0", "id": mid, "result": actions})
    elif method == "shutdown":
        state["shutdown"] = True
        out.append({"jsonrpc": "2.0", "id": mid, "result": None})
    elif method == "exit":
        state["exit"] = True
    elif mid is not None:
        out.append({"jsonrpc": "2.0", "id": mid, "result": None})
    return out


def _read_framed(stream: BinaryIO) -> Optional[Dict[str, Any]]:
    headers: Dict[str, str] = {}
    while True:
        line = stream.readline()
        if not line:
            return None
        s = line.decode("ascii", errors="replace").strip()
        if not s:
            break
        if ":" in s:
            k, v = s.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    clen = int(headers.get("content-length", "0") or "0")
    if clen <= 0:
        return None
    raw = stream.read(clen)
    return json.loads(raw.decode("utf-8")) if raw else None


def _write_framed(stream: BinaryIO, payload: Mapping[str, Any]) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    stream.write(f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body)
    stream.flush()


def run_stdio_lsp(in_stream: Optional[BinaryIO] = None, out_stream: Optional[BinaryIO] = None) -> int:
    """Run WriteHub Writing LSP server over stdio JSON-RPC framing."""
    inp = in_stream if in_stream is not None else sys.stdin.buffer
    outp = out_stream if out_stream is not None else sys.stdout.buffer
    state: Dict[str, Any] = {"docs": {}}
    while not state.get("exit"):
        msg = _read_framed(inp)
        if msg is None:
            break
        for resp in handle_lsp_message(msg, state):
            _write_framed(outp, resp)
    return 0 if state.get("shutdown") else 1


__all__ = ["MODULE_MANIFEST", "diagnose_document", "handle_lsp_message", "run_stdio_lsp"]
