"""CLI v5.0 command registration: redline, epub, playbook, despin, kb, lsp, wal, resources, export, fidelity."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from ..kernel.module_bus import detached_receipt, load_optional_module, resolve_home_dir
from ._cli_v6 import register_v6_cli


def _read_text(fp: Optional[str], inline: Optional[str]) -> str:
    if inline is not None:
        return inline
    if fp:
        return Path(fp).read_text(encoding="utf-8")
    return ""


def _call_opt(mod_id: str, fn_name: str, kwargs: Dict[str, Any], emit_fn: Callable[..., None], as_json: bool) -> int:
    mod = load_optional_module(mod_id)
    if mod is None:
        emit_fn(detached_receipt(mod_id), as_json=as_json)
        return 0
    res = getattr(mod, fn_name)(**kwargs)
    emit_fn(res, as_json=as_json)
    return 0


def _cmd_redline(a: argparse.Namespace, emit: Callable[..., None]) -> int:
    mod = load_optional_module("docx_native")
    if mod is None:
        emit(detached_receipt("docx_native"), as_json=bool(a.json))
        return 0
    orig = _read_text(a.original, a.original_text)
    rev = _read_text(a.revised, a.revised_text) if (a.revised or a.revised_text is not None) else None
    edits = json.loads(Path(a.edits).read_text(encoding="utf-8")) if a.edits else ()
    out_p = Path(a.out) if a.out else None
    res = mod.render_redline_docx(orig, rev, edits=edits, author=a.author, out_path=out_p)
    out = {k: v for k, v in res.items() if k != "docx_base64"} if (out_p and not a.include_base64) else res
    emit(out, as_json=bool(a.json))
    return 0


def _cmd_epub(a: argparse.Namespace, emit: Callable[..., None]) -> int:
    mod = load_optional_module("epub_native")
    if mod is None:
        emit(detached_receipt("epub_native"), as_json=bool(a.json))
        return 0
    md = _read_text(a.file, a.text)
    out_p = Path(a.out) if a.out else None
    res = mod.compile_epub3(md, title=a.title, author=a.author, language=a.lang, out_path=out_p)
    out = {k: v for k, v in res.items() if k != "epub_base64"} if (out_p and not a.include_base64) else res
    emit(out, as_json=bool(a.json))
    return 0


def _cmd_playbook(a: argparse.Namespace, emit: Callable[[Any, bool], None]) -> int:
    txt = _read_text(a.file, a.text)
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8")) if a.spec else None
    return _call_opt(
        "editorial_playbooks",
        "run_editorial_playbook",
        {"text": txt, "playbook": a.playbook, "spec": spec},
        emit,
        bool(a.json),
    )


def _cmd_despin(a: argparse.Namespace, emit: Callable[[Any, bool], None]) -> int:
    return _call_opt(
        "editorial_playbooks",
        "analyze_de_spin",
        {"incoming_text": _read_text(a.file, a.text)},
        emit,
        bool(a.json),
    )


def _cmd_kb(a: argparse.Namespace, emit: Callable[[Any, bool], None]) -> int:
    mod = load_optional_module("local_kb")
    if mod is None:
        emit(detached_receipt("local_kb"), as_json=bool(a.json))
        return 0
    kb_dir = Path(a.dir)
    act = a.action
    if act == "ingest":
        content = _read_text(a.file, a.text)
        tags = [t.strip() for t in (a.tags or "").split(",") if t.strip()]
        res = mod.ingest_source(kb_dir, title=a.title or "Untitled Note", content=content, source_url=a.source_url or "", tags=tags)
    elif act == "query":
        res = mod.query_kb(kb_dir, a.query or "", limit=a.limit)
    elif act == "lint":
        res = mod.lint_kb(kb_dir)
    elif act == "expand":
        res = mod.expand_partials(_read_text(a.file, a.text), kb_dir)
    elif act == "bundle":
        rels = [x.strip() for x in (a.files or []) if x.strip()]
        res = mod.build_closed_evidence_bundle(kb_dir, rels)
    else:
        res = mod.check_docs_drift(Path(a.repo_root or a.dir))
    emit(res, as_json=bool(a.json))
    return 0


def _cmd_lsp(_a: argparse.Namespace, emit: Callable[..., None]) -> int:
    mod = load_optional_module("lsp_server")
    if mod is None:
        emit(detached_receipt("lsp_server"), as_json=True)
        return 0
    return int(mod.run_stdio_lsp())


def _cmd_wal(a: argparse.Namespace, emit: Callable[..., None]) -> int:
    mod = load_optional_module("local_resources")
    if mod is None:
        emit(detached_receipt("local_resources"), as_json=bool(a.json))
        return 0
    data_dir = Path(a.data_dir) if a.data_dir else (resolve_home_dir() / "data")
    act = a.action
    if act == "record":
        metrics = json.loads(a.metrics) if a.metrics else {}
        res = mod.TelemetryWAL(data_dir).record_outcome(
            piece_id=a.piece_id or "piece", domain_id=a.domain, channel=a.channel,
            verdict=a.verdict, metrics=metrics, lesson=a.lesson or "",
        )
    elif act == "summarize":
        res = mod.TelemetryWAL(data_dir).summarize(domain_id=a.domain or None, limit=a.limit)
    elif act == "authorship-record":
        res = mod.AuthorshipTrail(data_dir).record_event(
            doc_id=a.doc_id or "doc", actor=a.actor, text_snapshot=_read_text(a.file, a.text), note=a.note or "",
        )
    else:
        res = mod.AuthorshipTrail(data_dir).verify_chain(a.doc_id or "doc")
    emit(res, as_json=bool(a.json))
    return 0


def _cmd_resources(a: argparse.Namespace, emit: Callable[[Any, bool], None]) -> int:
    home = Path(a.home) if a.home else resolve_home_dir()
    return _call_opt(
        "local_resources",
        "probe_local_resources",
        {"home_dir": home, "extra_bin_dirs": tuple(a.extra_dir or ()), "check_gpu": not a.no_gpu},
        emit,
        bool(a.json),
    )


def _cmd_fidelity(a: argparse.Namespace, emit: Callable[[Any, bool], None]) -> int:
    src = _read_text(a.source, a.source_text)
    sums = [Path(p).read_text(encoding="utf-8") for p in (a.summary or ())] + list(a.summary_text or ())
    return _call_opt("local_resources", "summary_fidelity_check", {"source_text": src, "summaries": sums}, emit, bool(a.json))


def _cmd_export(a: argparse.Namespace, emit: Callable[..., None]) -> int:
    mod = load_optional_module("pro_exports")
    if mod is None:
        emit(detached_receipt("pro_exports"), as_json=bool(a.json))
        return 0
    txt = _read_text(a.file, a.text)
    fmt = a.format
    if fmt == "feishu_tsv":
        res = mod.export_feishu_tsv(txt)
        out_str = res["tsv"]
    elif fmt == "cf_html":
        res = mod.copy_html_to_windows_clipboard(txt) if a.clipboard else {"ok": True, "cf_html": mod.build_cf_html_payload(txt)}
        out_str = res.get("cf_html") or ""
    elif fmt == "llms_bundle":
        res = mod.compile_llms_bundle(txt or Path(a.dir or "."), project_name=a.title or "Project", base_url=a.base_url or "")
        out_str = res.get("llms_txt", "")
    else:
        res = mod.build_unified_segment_manifest(txt)
        out_str = res.get("srt", "")
    if a.out and out_str:
        out_p = Path(a.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(out_str, encoding="utf-8", newline="\n")
        res["out_path"] = str(out_p)
    emit(res, as_json=bool(a.json))
    return 0


def register_v5_cli(sub: Any, emit_fn: Callable[[Any, bool], None]) -> None:
    p = sub.add_parser("redline", help="Generate native Word Track Changes (.docx) redline")
    p.add_argument("original", nargs="?")
    p.add_argument("revised", nargs="?")
    p.add_argument("--original-text")
    p.add_argument("--revised-text")
    p.add_argument("--edits")
    p.add_argument("--author", default="WriteHub Editor")
    p.add_argument("--out")
    p.add_argument("--include-base64", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _cmd_redline(a, emit_fn))

    p = sub.add_parser("epub", help="Compile spec-valid EPUB 3 ebook")
    p.add_argument("file", nargs="?")
    p.add_argument("--text")
    p.add_argument("--title", default="Untitled")
    p.add_argument("--author", default="Author")
    p.add_argument("--lang", default="zh-CN")
    p.add_argument("--out")
    p.add_argument("--include-base64", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _cmd_epub(a, emit_fn))

    p = sub.add_parser("playbook", help="Run master editorial playbook (PR/FAQ, Ghost Deck, Scope Lock, Legal)")
    p.add_argument("playbook", choices=["amazon_prfaq", "mckinsey_ghost_deck", "pm_scope_lock", "controlled_explosion", "legal_playbook"])
    p.add_argument("file", nargs="?")
    p.add_argument("--text")
    p.add_argument("--spec")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _cmd_playbook(a, emit_fn))

    p = sub.add_parser("despin", help="Reverse-read incoming pitch/PR/email to expose promises & omissions")
    p.add_argument("file", nargs="?")
    p.add_argument("--text")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _cmd_despin(a, emit_fn))

    p = sub.add_parser("kb", help="Local living Markdown knowledge base (Obsidian-compatible)")
    p.add_argument("action", choices=["ingest", "query", "lint", "expand", "bundle", "drift"])
    p.add_argument("--dir", default=".")
    p.add_argument("--file")
    p.add_argument("--text")
    p.add_argument("--title")
    p.add_argument("--source-url")
    p.add_argument("--tags")
    p.add_argument("--query")
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--files", nargs="*")
    p.add_argument("--repo-root")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _cmd_kb(a, emit_fn))

    p = sub.add_parser("lsp", help="Run stdio JSON-RPC 2.0 Writing Language Server")
    p.set_defaults(func=lambda a: _cmd_lsp(a, emit_fn))

    p = sub.add_parser("wal", help="Append-only telemetry WAL & authorship hash-chain trail")
    p.add_argument("action", choices=["record", "summarize", "authorship-record", "authorship-verify"])
    p.add_argument("--data-dir")
    p.add_argument("--piece-id")
    p.add_argument("--domain", default="general_prose_biz")
    p.add_argument("--channel", default="general")
    p.add_argument("--verdict", default="keep")
    p.add_argument("--metrics")
    p.add_argument("--lesson")
    p.add_argument("--limit", type=int, default=12)
    p.add_argument("--doc-id")
    p.add_argument("--actor", default="human")
    p.add_argument("--file")
    p.add_argument("--text")
    p.add_argument("--note")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _cmd_wal(a, emit_fn))

    p = sub.add_parser("resources", help="Probe local GPU/CPU/CLI capability slots (secret-free)")
    p.add_argument("--home")
    p.add_argument("--extra-dir", action="append", default=[])
    p.add_argument("--no-gpu", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _cmd_resources(a, emit_fn))

    p = sub.add_parser("fidelity", help="Check summary fidelity for dropped caveats or polarity flips")
    p.add_argument("--source")
    p.add_argument("--source-text")
    p.add_argument("--summary", action="append", default=[])
    p.add_argument("--summary-text", action="append", default=[])
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _cmd_fidelity(a, emit_fn))

    p = sub.add_parser("export", help="Pro exports: feishu_tsv, cf_html, llms_bundle, segment_manifest")
    p.add_argument("file", nargs="?")
    p.add_argument("--text")
    p.add_argument("--format", required=True, choices=["feishu_tsv", "cf_html", "llms_bundle", "segment_manifest"])
    p.add_argument("--title", default="Project")
    p.add_argument("--base-url", default="")
    p.add_argument("--dir")
    p.add_argument("--out")
    p.add_argument("--clipboard", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _cmd_export(a, emit_fn))
    register_v6_cli(sub, emit_fn)


__all__ = ["register_v5_cli"]
