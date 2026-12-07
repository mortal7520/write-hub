"""WriteHub v8.0 CLI: orthogonal writing verbs + CI/hook/LSP operational entrypoints."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

from .. import __version__
from ..core.arch_audit import run_arch_audit
from ..core.manifest import repo_root, set_module_state, swap_slot_provider, verify_modules
from ..core.sanitize import audit_repo_sanitization
from ..engines.convert_oss import spawn_tinymist_lsp
from ..engines.lint_oss import spawn_harper_ls
from .hooks import build_hud, emit_hook_cli
from .http_server import serve_http
from .mcp_server import run_mcp_stdio
from .service import WriteHubService


def _read_text(text_arg: Optional[str], file_arg: Optional[str]) -> str:
    if file_arg:
        return Path(file_arg).read_text(encoding="utf-8-sig")
    if text_arg is not None:
        return text_arg
    if not sys.stdin.isatty():
        return sys.stdin.read()
    return ""


def _emit(payload: Any, as_json: bool = True) -> None:
    if as_json or isinstance(payload, (dict, list)):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(str(payload))


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="wh", description=f"WriteHub v{__version__} thin writing orchestrator.")
    ap.add_argument("--version", action="version", version=f"write-hub {__version__}")
    sub = ap.add_subparsers(dest="cmd")

    def _add_io(p: argparse.ArgumentParser) -> None:
        p.add_argument("--text", default=None)
        p.add_argument("--file", "-f", default=None)
        p.add_argument("--domain", "-d", default="everyday_bilingual")
        p.add_argument("--json", action="store_true", default=True)

    p = sub.add_parser("lint"); _add_io(p); p.add_argument("--no-oss", action="store_true"); p.add_argument("--links", action="store_true"); p.add_argument("--sarif", action="store_true"); p.add_argument("--rdjsonl", action="store_true")
    p = sub.add_parser("polish"); _add_io(p); p.add_argument("--mode", default="balanced")
    p = sub.add_parser("audit"); _add_io(p); p.add_argument("--evidence", default=""); p.add_argument("--bib", default=""); p.add_argument("--oss", action="store_true"); p.add_argument("--links", action="store_true"); p.add_argument("--live-cite", action="store_true"); p.add_argument("--sarif", action="store_true")
    p = sub.add_parser("fact"); p.add_argument("action", choices=["verify", "cite", "load_retractions", "bind", "drift", "disagreement"]); _add_io(p); p.add_argument("--evidence", default=""); p.add_argument("--base-dir", default="."); p.add_argument("--live-cite", action="store_true"); p.add_argument("--csv-path", default="")
    p = sub.add_parser("editorial"); p.add_argument("action", choices=["playbook", "de_spin", "hostile", "eq_slop", "prewrite"]); _add_io(p); p.add_argument("--playbook", default="amazon_prfaq"); p.add_argument("--persona", default="reviewer2"); p.add_argument("--target-words", type=int, default=3000)
    p = sub.add_parser("narrative"); p.add_argument("action", choices=["golden3", "lorebook", "world_state", "char_card", "ink", "fountain_to_fdx", "fdx_to_fountain", "arc_plan"]); _add_io(p); p.add_argument("--platform", default="qidian"); p.add_argument("--chapter", type=int, default=1); p.add_argument("--name", default="Character")
    p = sub.add_parser("capture"); p.add_argument("source"); p.add_argument("--kind", default="auto"); p.add_argument("--title", default=""); p.add_argument("--kb-dir", default=""); p.add_argument("--live", action="store_true"); p.add_argument("--json", action="store_true", default=True)
    p = sub.add_parser("kb"); p.add_argument("action", choices=["query", "ingest", "reindex", "lint", "graph", "expand", "anchors", "bundle", "drift"]); p.add_argument("--query", default=""); p.add_argument("--title", default=""); p.add_argument("--text", default=""); p.add_argument("--kb-dir", default=""); p.add_argument("--json", action="store_true", default=True)
    p = sub.add_parser("publish"); p.add_argument("format", choices=["typst_pdf", "typst_svg", "weavon_docx", "weavon_epub", "weavon_pdf", "weavon_latex", "weavon_html", "weavon_audit", "tylax_t2l", "tylax_l2t", "typlite", "zhconv", "marp_html", "marp_pptx", "marp_pdf", "wenyan", "afterwriting", "docx", "redline_docx", "epub3", "origin_proof", "views", "svg_card", "svg_png", "resvg", "storyboard", "feeds", "critic_diff", "critic_apply"]); _add_io(p); p.add_argument("--title", default="Document"); p.add_argument("--out", default=""); p.add_argument("--theme", default="default"); p.add_argument("--variant", default="zh-TW"); p.add_argument("--revised", default=None)
    p = sub.add_parser("draftbox"); p.add_argument("target"); _add_io(p); p.add_argument("--title", default="Draft"); p.add_argument("--out-dir", default=""); p.add_argument("--execute-local", action="store_true")
    p = sub.add_parser("gpu"); p.add_argument("action", choices=["perplexity", "local_llm", "read_aloud", "pareto", "av_timeline"]); _add_io(p); p.add_argument("--out-dir", default=""); p.add_argument("--execute-ffmpeg", action="store_true")

    pm = sub.add_parser("module")
    pm.add_argument("action", choices=["list", "verify", "enable", "disable", "swap", "doctor"])
    pm.add_argument("target", nargs="?", default="")
    pm.add_argument("value", nargs="?", default="")
    pm.add_argument("--json", action="store_true", default=True)

    ps = sub.add_parser("serve"); ps.add_argument("--host", default="127.0.0.1"); ps.add_argument("--port", type=int, default=5292)
    sub.add_parser("mcp")
    pl = sub.add_parser("lsp"); pl.add_argument("--engine", choices=["harper", "tinymist"], default="harper")
    sub.add_parser("hud")
    ph = sub.add_parser("hook"); ph.add_argument("event", choices=["session-start", "post-tool-use", "stop"])

    # Operational & CI gate verbs preserved directly at top level.
    pa = sub.add_parser("arch-audit"); pa.add_argument("path", nargs="?", default=""); pa.add_argument("--strict", action="store_true"); pa.add_argument("--json", action="store_true", default=True)
    pz = sub.add_parser("sanitize"); pz.add_argument("path", nargs="?", default="."); pz.add_argument("--strict", action="store_true"); pz.add_argument("--json", action="store_true", default=True)
    pe = sub.add_parser("eval"); pe.add_argument("--strict", action="store_true"); pe.add_argument("--json", action="store_true", default=True)
    pb = sub.add_parser("bench"); pb.add_argument("--iterations", type=int, default=60); pb.add_argument("--json", action="store_true", default=True)
    pmn = sub.add_parser("manuscript"); pmn.add_argument("path", nargs="?", default="."); pmn.add_argument("--domain", "-d", default="technical_doc"); pmn.add_argument("--json", action="store_true", default=True)
    return ap


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = _build_parser()
    a = ap.parse_args(list(argv) if argv is not None else None)
    if not a.cmd:
        ap.print_help()
        return 0

    if a.cmd == "serve":
        return serve_http(a.host, a.port)
    if a.cmd == "mcp":
        return run_mcp_stdio()
    if a.cmd == "lsp":
        return spawn_tinymist_lsp() if a.engine == "tinymist" else spawn_harper_ls()
    if a.cmd == "hud":
        print(build_hud())
        return 0
    if a.cmd == "hook":
        return emit_hook_cli(a.event)
    if a.cmd == "arch-audit":
        res = run_arch_audit(Path(a.path) if a.path else repo_root(), strict=a.strict)
        _emit(res); return 0 if res["passed"] else 1
    if a.cmd == "sanitize":
        res = audit_repo_sanitization(Path(a.path), strict=a.strict)
        _emit(res); return 0 if res["passed"] else 1
    if a.cmd == "eval":
        from evals.run_evals import run_all_evals
        res = run_all_evals(strict=a.strict)
        _emit(res); return 0 if res["passed"] else 1

    svc = WriteHubService(with_store=a.cmd not in ("bench", "manuscript"))
    if a.cmd == "bench":
        res = svc.bench(a.iterations); _emit(res); return 0 if res["passed"] else 1
    if a.cmd == "manuscript":
        res = svc.manuscript_audit(Path(a.path), a.domain); _emit(res); return 0 if res["passed"] else 1
    if a.cmd == "module":
        if a.action in ("list", "verify"):
            res = verify_modules(); _emit(res); return 0 if res["passed"] else 1
        if a.action == "doctor":
            res = svc.doctor(); _emit(res); return 0 if res["ok"] else 1
        if a.action == "enable":
            _emit(set_module_state(a.target, enabled=True)); return 0
        if a.action == "disable":
            _emit(set_module_state(a.target, enabled=False)); return 0
        if a.action == "swap":
            _emit(swap_slot_provider(a.target, a.value)); return 0
    if a.cmd == "lint":
        res = svc.lint(_read_text(a.text, a.file), a.domain, use_oss=not a.no_oss, check_links=a.links, sarif=a.sarif, rdjsonl=a.rdjsonl)
        _emit(res["sarif"] if a.sarif else (res["rdjsonl"] if a.rdjsonl else res), as_json=not a.rdjsonl); return 0 if res["passed"] else 1
    if a.cmd == "polish":
        res = svc.polish(_read_text(a.text, a.file), a.domain, mode=a.mode); _emit(res); return 0 if res["ok"] else 1
    if a.cmd == "audit":
        res = svc.audit(_read_text(a.text, a.file), a.domain, evidence_text=a.evidence, bib_text=a.bib, verify_live_cite=a.live_cite, check_links=a.links, sarif=a.sarif, use_oss=a.oss); _emit(res["sarif"] if a.sarif else res); return 0 if res["passed"] else 1
    if a.cmd == "fact":
        txt = _read_text(a.text, a.file)
        if a.action == "load_retractions" and not a.csv_path:
            _emit({"ok": False, "error": "--csv-path is required for load_retractions"}); return 1
        res = svc.fact(a.action, text=txt, bib_text=txt, source_text=txt, rendered_text=txt, evidence_text=a.evidence, base_dir=a.base_dir, verify_live=a.live_cite, csv_path=a.csv_path); _emit(res); return 0 if res.get("passed", res.get("ok")) else 1
    if a.cmd == "editorial":
        res = svc.editorial(a.action, text=_read_text(a.text, a.file), playbook=a.playbook, persona=a.persona, target_words=a.target_words); _emit(res); return 0 if res.get("passed", res.get("ok")) else 1
    if a.cmd == "narrative":
        txt = _read_text(a.text, a.file)
        chs = [c.strip() for c in txt.split("\n---\n") if c.strip()]
        res = svc.narrative(a.action, text=txt, fdx_xml=txt, chapters=chs, platform=a.platform, current_chapter=a.chapter, name=a.name, description=txt); _emit(res); return 0 if res.get("ok") else 1
    if a.cmd == "capture":
        res = svc.capture(a.source, kb_dir=Path(a.kb_dir) if a.kb_dir else None, kind=a.kind, title=a.title, allow_live_tools=a.live); _emit(res); return 0 if res.get("ok") else 1
    if a.cmd == "kb":
        res = svc.kb(a.action, kb_dir=a.kb_dir or None, query=a.query, title=a.title, content=a.text, text=a.text, anchors_markdown=a.text); _emit(res); return 0 if res.get("ok", True) else 1
    if a.cmd == "publish":
        res = svc.publish(a.format, _read_text(a.text, a.file), title=a.title, out_path=a.out or None, theme=a.theme, variant=a.variant, revised_text=a.revised); _emit(res); return 0 if res.get("ok") else 1
    if a.cmd == "draftbox":
        res = svc.draftbox(a.title, _read_text(a.text, a.file), target=a.target, out_dir=a.out_dir or None, execute_local=a.execute_local); _emit(res); return 0 if res.get("ok") else 1
    if a.cmd == "gpu":
        res = svc.gpu(a.action, text=_read_text(a.text, a.file), out_dir=a.out_dir or None, execute_ffmpeg=a.execute_ffmpeg); _emit(res); return 0 if res.get("ok") else 1
    return 0


__all__ = ["main"]
