"""CLI v6.0 commands: capture, draftbox, perplexity, evolve-pareto, databind, verify-claims, toulmin, hostile, origin-proof, fdx, golden3, lorebook, sparkline, podcast."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from ..kernel.module_bus import detached_receipt, load_optional_module


def _rtxt(fp: Optional[str], inline: Optional[str]) -> str:
    if inline is not None:
        return inline
    return Path(fp).read_text(encoding="utf-8") if fp else ""


def _call(mod_id: str, fn_name: str, kw: Dict[str, Any], emit: Callable[..., None], as_json: bool) -> int:
    mod = load_optional_module(mod_id)
    if mod is None:
        emit(detached_receipt(mod_id), as_json=as_json)
        return 0
    emit(getattr(mod, fn_name)(**kw), as_json=as_json)
    return 0


def _cmd_capture(a: argparse.Namespace, emit: Callable[..., None]) -> int:
    src = a.text if a.text is not None else (a.source or "")
    tags = [t.strip() for t in (a.tags or "").split(",") if t.strip()]
    return _call(
        "capture_pipeline", "capture_to_kb",
        {"source": src, "kb_dir": Path(a.kb_dir), "kind": a.kind, "title": a.title or "", "tags": tags, "allow_live_tools": bool(a.live)},
        emit, bool(a.json),
    )


def _cmd_draftbox(a: argparse.Namespace, emit: Callable[..., None]) -> int:
    tags = [t.strip() for t in (a.tags or "").split(",") if t.strip()]
    return _call(
        "draftbox_hub", "prepare_draftbox_package",
        {
            "title": a.title or "Untitled Draft",
            "markdown_text": _rtxt(a.file, a.text),
            "target": a.target,
            "out_dir": Path(a.out_dir) if a.out_dir else None,
            "recipient": a.recipient or "",
            "tags": tags,
            "execute_local": bool(a.execute),
        },
        emit, bool(a.json),
    )


def _cmd_databind(a: argparse.Namespace, emit: Callable[..., None]) -> int:
    mod = load_optional_module("data_bound_prose")
    if mod is None:
        emit(detached_receipt("data_bound_prose"), as_json=bool(a.json))
        return 0
    txt = _rtxt(a.file, a.text)
    if a.check_drift:
        mf = json.loads(Path(a.check_drift).read_text(encoding="utf-8"))
        res = mod.check_bound_prose_drift(txt, mf.get("bindings", mf) if isinstance(mf, dict) else mf, base_dir=Path(a.base_dir))
    else:
        res = mod.compile_data_bound_prose(txt, base_dir=Path(a.base_dir), strict=not a.relaxed)
    emit(res, as_json=bool(a.json))
    return 0


def _cmd_fdx(a: argparse.Namespace, emit: Callable[..., None]) -> int:
    mod = load_optional_module("script_fdx")
    if mod is None:
        emit(detached_receipt("script_fdx"), as_json=bool(a.json))
        return 0
    txt = _rtxt(a.file, a.text)
    if a.action == "to-fdx":
        res = mod.fountain_to_fdx(txt, title=a.title or "Untitled Script", out_path=Path(a.out) if a.out else None)
    elif a.action == "to-fountain":
        res = mod.fdx_to_fountain(txt)
    elif a.action == "revision":
        res = mod.build_colored_revision_pages(txt, _rtxt(a.revised, a.revised_text), revision_color=a.color)
    else:
        res = mod.audit_script_coverage(txt)
    emit(res, as_json=bool(a.json))
    return 0


def _cmd_golden3(a: argparse.Namespace, emit: Callable[..., None]) -> int:
    chs = [Path(p).read_text(encoding="utf-8") for p in (a.files or ())] + list(a.chapter_text or ())
    return _call("fiction_craft", "audit_golden_three_chapters", {"chapters": chs, "platform": a.platform}, emit, bool(a.json))


def _cmd_lorebook(a: argparse.Namespace, emit: Callable[..., None]) -> int:
    chs = {Path(p).stem: Path(p).read_text(encoding="utf-8") for p in (a.files or ())}
    if not chs and a.text:
        chs = {"ch01": a.text}
    return _call("fiction_craft", "extract_lorebook", {"chapters": chs}, emit, bool(a.json))


def register_v6_cli(sub: Any, emit_fn: Callable[..., None]) -> None:
    p = sub.add_parser("capture", help="Capture text/voice/highlights/file/URL into local Markdown KB")
    p.add_argument("source", nargs="?")
    p.add_argument("--text")
    p.add_argument("--kb-dir", required=True)
    p.add_argument("--kind", default="auto", choices=["auto", "note", "voice", "highlights", "file", "url"])
    p.add_argument("--title")
    p.add_argument("--tags")
    p.add_argument("--live", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _cmd_capture(a, emit_fn))

    p = sub.add_parser("draftbox", help="Prepare human-gated draftbox bundle (WeChat/Gmail/Feishu/CF Pages/NotebookLM/Ghost)")
    p.add_argument("file", nargs="?")
    p.add_argument("--text")
    p.add_argument("--title", default="Untitled Draft")
    p.add_argument("--target", default="wechat_clipboard", choices=["wechat_clipboard", "gmail_draft", "feishu_tsv", "cf_pages_bundle", "notebooklm_pack", "substack_ghost_md"])
    p.add_argument("--out-dir")
    p.add_argument("--recipient")
    p.add_argument("--tags")
    p.add_argument("--execute", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _cmd_draftbox(a, emit_fn))

    p = sub.add_parser("perplexity", help="Per-sentence cliché/perplexity heatmap (local llama-server or deterministic fallback)")
    p.add_argument("file", nargs="?")
    p.add_argument("--text")
    p.add_argument("--server-url", default="")
    p.add_argument("--live", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _call("local_gpu_engine", "analyze_sentence_perplexity", {"text": _rtxt(a.file, a.text), "server_url": a.server_url, "allow_live_server": bool(a.live)}, emit_fn, bool(a.json)))

    p = sub.add_parser("evolve-pareto", help="GEPA-style Pareto multi-objective evolution across candidate drafts")
    p.add_argument("--draft")
    p.add_argument("--text")
    p.add_argument("--candidate", action="append", default=[])
    p.add_argument("--auto", action="store_true")
    p.add_argument("--domain", default="general_prose_biz")
    p.add_argument("--evidence")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _call("local_gpu_engine", "evolve_candidates_pareto", {"draft_text": _rtxt(a.draft, a.text), "candidates": [_rtxt(c, None) for c in (a.candidate or ())] or None, "domain_id": a.domain, "evidence_text": _rtxt(a.evidence, None) if a.evidence else "", "auto_generate": bool(a.auto or not a.candidate)}, emit_fn, bool(a.json)))

    p = sub.add_parser("databind", help="Compile {{csv:...}}/{{json:...}}/{{kv:...}} living prose or check drift")
    p.add_argument("file", nargs="?")
    p.add_argument("--text")
    p.add_argument("--base-dir", default=".")
    p.add_argument("--check-drift")
    p.add_argument("--relaxed", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _cmd_databind(a, emit_fn))

    p = sub.add_parser("verify-claims", help="Two-stage evidence cards + 4-state atomic claim verifier")
    p.add_argument("--draft")
    p.add_argument("--draft-text")
    p.add_argument("--evidence")
    p.add_argument("--evidence-text")
    p.add_argument("--kb-dir")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _call("four_state_verifier", "verify_claims_four_state", {"draft_text": _rtxt(a.draft, a.draft_text), "evidence_text": _rtxt(a.evidence, a.evidence_text), "kb_dir": Path(a.kb_dir) if a.kb_dir else None}, emit_fn, bool(a.json)))

    p = sub.add_parser("toulmin", help="Toulmin argument dissector (Claim/Data/Warrant/Qualifier/Rebuttal)")
    p.add_argument("file", nargs="?")
    p.add_argument("--text")
    p.add_argument("--domain", default="general_prose_biz")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _call("argument_forensics", "dissect_toulmin_argument", {"text": _rtxt(a.file, a.text), "domain_id": a.domain}, emit_fn, bool(a.json)))

    p = sub.add_parser("hostile", help="Calibrated single-persona hostile reviewer stress test")
    p.add_argument("file", nargs="?")
    p.add_argument("--text")
    p.add_argument("--persona", default="reviewer2", choices=["reviewer2", "hostile_legal", "skeptical_exec", "competitor_teardown"])
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _call("argument_forensics", "run_hostile_review", {"text": _rtxt(a.file, a.text), "persona": a.persona}, emit_fn, bool(a.json)))

    p = sub.add_parser("origin-proof", help="Audit AIGC false-positive risk or build Human Origin Proof ZIP bundle")
    p.add_argument("file", nargs="?")
    p.add_argument("--text")
    p.add_argument("--doc-id", default="document")
    p.add_argument("--out-zip")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _call("argument_forensics", "build_origin_proof_bundle" if a.out_zip else "audit_aigc_false_positive_risk", ({"doc_id": a.doc_id, "current_text": _rtxt(a.file, a.text), "out_zip": Path(a.out_zip)} if a.out_zip else {"text": _rtxt(a.file, a.text)}), emit_fn, bool(a.json)))

    p = sub.add_parser("fdx", help="Fountain <-> Final Draft (.fdx) XML, colored revision pages & script coverage")
    p.add_argument("action", choices=["to-fdx", "to-fountain", "revision", "coverage"])
    p.add_argument("file", nargs="?")
    p.add_argument("--text")
    p.add_argument("--revised")
    p.add_argument("--revised-text")
    p.add_argument("--title", default="Untitled Script")
    p.add_argument("--color", default="Blue")
    p.add_argument("--out")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _cmd_fdx(a, emit_fn))

    p = sub.add_parser("golden3", help="Chinese web-novel Golden Three Chapters (黄金三章) retention audit")
    p.add_argument("files", nargs="*")
    p.add_argument("--chapter-text", action="append", default=[])
    p.add_argument("--platform", default="qidian", choices=["qidian", "fanqie", "jinjiang"])
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _cmd_golden3(a, emit_fn))

    p = sub.add_parser("lorebook", help="Extract multi-chapter Codex / Lorebook seed for CanonIR")
    p.add_argument("files", nargs="*")
    p.add_argument("--text")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _cmd_lorebook(a, emit_fn))

    p = sub.add_parser("sparkline", help="Analyze Duarte Sparkline tension oscillation & CTA")
    p.add_argument("file", nargs="?")
    p.add_argument("--text")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _call("speech_media", "analyze_duarte_sparkline", {"text": _rtxt(a.file, a.text)}, emit_fn, bool(a.json)))

    p = sub.add_parser("podcast", help="Compile dual-host podcast script + synced .srt & local TTS/ffmpeg render")
    p.add_argument("file", nargs="?")
    p.add_argument("--text")
    p.add_argument("--title", default="Episode")
    p.add_argument("--out-dir")
    p.add_argument("--execute-ffmpeg", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=lambda a: _call("speech_media", "build_media_render_plan", {"markdown_text": _rtxt(a.file, a.text), "title": a.title, "out_dir": Path(a.out_dir) if a.out_dir else None, "execute_ffmpeg": bool(a.execute_ffmpeg)}, emit_fn, bool(a.json)))


__all__ = ["register_v6_cli"]
