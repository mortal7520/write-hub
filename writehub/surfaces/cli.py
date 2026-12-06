"""WriteHub v4.0 command-line interface including detachable module management."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from ..kernel._cap_handlers import module_manifest
from ..kernel.contracts import SCHEMA_VERSION, default_packs_dir, discover_plugins, load_local_overlay, repo_root
from ..kernel.fast_core import run_benchmark
from ..kernel.module_bus import detached_receipt, load_optional_module
from ..kernel.polisher_core import compose_everyday_blueprint
from ..kernel.registry import compile_context_matrix, get_domain, list_domains, route_task
from ..kernel.rule_engine import lint_text
from ..kernel.sanitize_audit import audit_repo_sanitization
from ..kernel._file_io import replace_text
from ..kernel.store import WriteHubStore
from .auditor import run_unified_audit
from .batch_runner import run_batch
from .blueprints import compile_writing_brief, dossier_evidence_text, format_writer_audit, format_writer_study, route_brief, study_for_writer
from .bootstrap import register_bootstrap_cli
from ._cli_v5 import register_v5_cli
from .deriver import derive_multi_views
from .hooks import run_hook
from .hud import render_hud
from .inspector import register_governance_cli
from .longform_planner import plan_longform_document
from .mcp_server import dispatch_tool, serve_stdio
from .pipeline import register_pipeline_cli
from .recipes import get_recipe
from .tui import run_tui

MODULE_MANIFEST = module_manifest("cli", "surface", fallback="direct_inproc")


def _emit(pay: Any, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(pay, ensure_ascii=False, indent=2))
    elif isinstance(pay, dict):
        print("\n".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" if isinstance(v, (dict, list)) else f"{k}: {v}" for k, v in pay.items()))
    else:
        print(str(pay))


def _rtxt(fp: Optional[str], inline: Optional[str]) -> str:
    return inline if inline is not None else (Path(fp).read_text(encoding="utf-8-sig") if (fp and fp != "-") else sys.stdin.read())


def _rfile(fp: Optional[str]) -> str:
    return Path(fp).read_text(encoding="utf-8-sig") if fp else ""


def _fast_post(path: str, pay: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{os.environ.get('WRITEHUB_PORT', '5292')}{path}", data=json.dumps(pay, ensure_ascii=False).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=1.5) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as exc:
        _ = exc
        return None


def _ret(res: Any, a: argparse.Namespace) -> int:
    if a.command == "research" and not a.json and isinstance(res.get("work_study"), dict):
        zh = any("\u3400" <= ch <= "\u9fff" for ch in a.topic)
        print(format_writer_study(res["work_study"], zh))
    elif a.command == "audit" and not a.json and isinstance(res, dict) and "reader_check" in res:
        zh = any("\u3400" <= ch <= "\u9fff" for ch in str(res.get("reader_check", {}).get("readback_question", "")))
        print(format_writer_audit(res, zh))
    else:
        _emit(res, as_json=getattr(a, "json", False))
    return 1 if (getattr(a, "fail_on_block", False) and not res.get("passed", True)) else 0


def _cmd_init(a: argparse.Namespace) -> int:
    ws, prof = Path(a.workspace), get_domain(a.domain)
    for sub in ("brief", "drafts", "derived", "reviews"):
        (ws / sub).mkdir(parents=True, exist_ok=True)
    bp, ep = ws / "brief" / "brief.md", ws / "brief" / "evidence.json"
    if not bp.exists():
        bp.write_text(f"# {a.title}\n\n- Domain: `{prof.domain_id}` ({prof.register})\n- Rules: {'; '.join(prof.audience_rules)}\n", encoding="utf-8")
    if not ep.exists():
        ep.write_text(json.dumps({"schema_version": SCHEMA_VERSION, "domain_id": prof.domain_id, "title": a.title, "facts": []}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return _ret({"workspace": str(ws.resolve()), "domain_id": prof.domain_id, "title": a.title, "created_files": [str(bp), str(ep)]}, a)


def _cmd_brief(a: argparse.Namespace) -> int:
    dossier = _rjson(a.dossier)
    if dossier is not None and not isinstance(dossier, dict):
        raise ValueError("--dossier must contain a JSON object")
    if a.prompt:
        brief = compile_writing_brief(a.prompt, domain_id=a.domain, audience=a.audience or "", evidence_text=_rfile(a.evidence), draft_text=_rfile(a.draft), voice_sample=_rfile(a.voice_sample), research_dossier=dossier)
        if a.json:
            return _ret(brief, a)
        zh = any("\u3400" <= ch <= "\u9fff" for ch in a.prompt)
        fields = [
            ("你想写的" if zh else "Your request", [brief["author_request"]]),
            ("写给" if zh else "Reader", [a.audience] if a.audience else []),
            ("可以这样起笔" if zh else "One way to begin", brief["structural_beats"][:1]),
            ("材料中有" if zh else "In your sources", [f["raw_value"] for f in brief["locked_evidence"]]),
            ("要求中提到" if zh else "Mentioned in your request", [f["raw_value"] for f in brief["prompt_claims"]]),
            ("写完读一遍" if zh else "Read it back", brief["cold_read_questions"][:1]),
        ]
        for label, items in fields:
            if items:
                print(label + "\n" + "\n".join(items) + "\n")
        if brief.get("work_study"):
            print(format_writer_study(brief["work_study"], zh))
        return 0
    ws = Path(a.project or ".")
    bt = _rfile(str(ws / "brief" / "brief.md")) if (ws / "brief" / "brief.md").is_file() else ""
    et = _rfile(str(ws / "brief" / "evidence.json")) if (ws / "brief" / "evidence.json").is_file() else ""
    did = a.domain
    if not did and et.strip():
        try:
            did = json.loads(et).get("domain_id")
        except Exception as exc:
            _ = exc
            did = None
    prof = get_domain(route_brief(bt, did, None, dossier)["domain_id"] if dossier else did or "general_prose_biz")
    el = load_optional_module("evidence_lock")
    led_dict = el.extract_evidence_ledger(et or dossier_evidence_text(dossier), source_label="supplied_material" if et else "research_dossier").to_dict() if el is not None else detached_receipt("evidence_lock")
    result = {"project": str(ws), "author_request": bt, "domain_id": prof.domain_id, "register": prof.register, "recommended_length": [prof.recommended_length_min, prof.recommended_length_max], "dialogue_range": [prof.dialogue_min, prof.dialogue_max], "audience_rules": list(prof.audience_rules), "forbidden_cross_domain_terms": list(prof.forbidden_cross_domain_terms), "evidence_ledger": led_dict}
    if (study := study_for_writer(dossier, bt, prof.domain_id)) is not None:
        if not a.json:
            if bt:
                print(bt)
            print(format_writer_study(study, any("\u3400" <= ch <= "\u9fff" for ch in (bt or str(study["original_assignment"])))))
            return 0
        result["work_study"] = study
    return _ret(result, a)


def _cmd_fact_lock(a: argparse.Namespace) -> int:
    if (el := load_optional_module("evidence_lock")) is None:
        return _ret(detached_receipt("evidence_lock"), a)
    res = el.verify_against_evidence(_rtxt(a.draft, a.draft_text), el.extract_evidence_ledger(_rfile(a.evidence), source_label=Path(a.evidence).name), strict_provenance=not a.relaxed, require_anchor_retention=a.require_anchors)
    if a.gaps_out:
        Path(a.gaps_out).write_text(el.format_data_gaps_markdown(res, title=a.evidence), encoding="utf-8")
    return _ret(res, a)


def _cmd_derive(a: argparse.Namespace) -> int:
    el = load_optional_module("evidence_lock") if a.evidence else None
    led = el.extract_evidence_ledger(_rfile(a.evidence), source_label=Path(a.evidence).name) if el is not None else None
    od = Path(a.out) if a.out else None
    recs: list[Dict[str, Any]] = []
    arts = derive_multi_views(_rtxt(a.master, a.text), [t.strip() for t in a.targets.split(",") if t.strip()], title=a.title or "", ledger=led, out_dir=od, wechat_theme=a.wechat_theme, docx_style=a.docx_style, module_receipts=recs)
    return _ret({"out_dir": str(od) if od else None, "artifacts": [x.to_dict() for x in arts], "module_receipts": recs}, a)


def _rjson(fp: Optional[str]) -> Optional[Dict[str, Any]]:
    return json.loads(_rfile(fp)) if fp else None


def _rsrcs(raw: Optional[Sequence[str]]) -> list[Any]:
    out: list[Any] = []
    for item in raw or ():
        p = Path(item)
        if p.is_file():
            txt = p.read_text(encoding="utf-8-sig")
            if p.suffix.lower() == ".json":
                v = json.loads(txt)
                out.extend(v if isinstance(v, list) else [v])
            else:
                out.append({"title": p.name, "text": txt, "url": ""})
        else:
            out.append(item)
    return out


def _cmd_lint(a: argparse.Namespace) -> int:
    txt = _rtxt(a.file, a.text)
    if a.fast and not a.pack and not getattr(a, "profile", False) and (hit := _fast_post("/api/lint", {"text": txt, "domain_id": a.domain})) is not None:
        return _ret(hit, a)
    return _ret(lint_text(txt, a.domain, extra_packs=a.pack or (), profile=bool(getattr(a, "profile", False))).to_dict(), a)


def _cmd_xray(a: argparse.Namespace) -> int:
    txt, src = _rtxt(a.file, a.text), (_rfile(a.source) if a.source else "")
    if a.fast and (hit := _fast_post("/api/xray", {"text": txt, "domain_id": a.domain, "source_text": src})) is not None:
        return _ret(hit, a)
    if (xr := load_optional_module("xray_engine")) is None:
        return _ret(detached_receipt("xray_engine"), a)
    return _ret(xr.analyze_readability_xray(txt, domain_id=a.domain, context={"source_text": src} if src else None), a)


def _cmd_audit(a: argparse.Namespace) -> int:
    txt, ev = _rtxt(a.file, a.text), (_rfile(a.evidence) if a.evidence else None)
    pr = getattr(a, "prompt", None) or ""
    spec, dos = _rjson(a.spec), _rjson(a.dossier)
    exs = [_rfile(x) if Path(x).is_file() else x for x in (getattr(a, "exemplar", None) or ())]
    if a.fast and not a.pack and not a.persist and not a.push_collabhub and not a.require_anchors and spec is None and dos is None and (hit := _fast_post("/api/audit", {"text": txt, "domain_id": a.domain, "evidence_text": ev, "assignment_prompt": pr, "strict_provenance": not a.relaxed, **({"exemplars": exs} if exs else {})})) is not None:
        return _ret(hit, a)
    rep = run_unified_audit(txt, a.domain, evidence_text=ev, assignment_prompt=pr, extra_packs=a.pack or (), strict_provenance=not a.relaxed, require_anchor_retention=a.require_anchors, context={"exemplars": exs} if exs else None, calibration_spec=spec, dossier=dos)
    pay = rep.to_dict()
    if a.persist:
        pay["run_id"] = WriteHubStore().record_audit_run(domain_id=rep.domain_id, passed=rep.passed, blocking_count=len(rep.blocking_reasons), payload=pay, source_label=a.file or "inline")
    if a.push_collabhub:
        cb = load_optional_module("collab_bridge")
        pay["collabhub_handoff"] = cb.push_handoff_validation(cb.build_handoff_contract(pay, modified_files=[a.file] if a.file else ()), base_url=load_local_overlay().get("collabhub_url", "http://127.0.0.1:5290")) if cb is not None else detached_receipt("collab_bridge")
    return _ret(pay, a)


def _cmd_polish(a: argparse.Namespace) -> int:
    target = Path(a.file).resolve() if a.in_place and a.file and a.file != "-" else None
    original = target.read_bytes() if target and (a.text is None or target.exists()) else None
    if a.text is None and original is not None:
        txt = original.decode("utf-8-sig")
    else:
        txt = _rtxt(a.file, a.text)
    args = {"text": txt, "domain_id": a.domain, "mode": a.mode, "quote_mode": a.quote_mode}
    res = _fast_post("/api/polish", args) if a.fast and not a.in_place else None
    if res is None:
        res = dispatch_tool("writehub_polish", args)
    if target and res["invariants_verified"]:
        replace_text(target, original, res["polished_text"])
    if a.json:
        _emit(res, as_json=True)
    elif a.diff:
        print(res["unified_diff"], end="")
    else:
        print(res["polished_text"], end="" if res["polished_text"].endswith("\n") else "\n")
    return 0


def _cmd_canon(a: argparse.Namespace) -> int:
    if (ce := load_optional_module("canon_engine")) is None:
        return _ret(detached_receipt("canon_engine"), a)
    rc = json.loads(_rfile(a.commits)) if a.commits else None
    cm = rc.get("commits", rc) if isinstance(rc, dict) else rc
    units = {int(m.group(1)): p.read_text(encoding="utf-8-sig") for p in (sorted(Path(a.chapters_dir).glob("*.md")) if a.chapters_dir else ()) if (m := re.search(r"0*(\d+)", p.stem))}
    res = ce.validate_canon_consistency(json.loads(_rfile(a.canon_ir)), units, commits=cm)
    if len(units) >= 2:
        res["serial_style_stats"] = ce.compute_serial_style_stats([units[k] for k in sorted(units)])
    return _ret(res, a)


def _cmd_learn(a: argparse.Namespace) -> int:
    if (pl := load_optional_module("preference_learner")) is None:
        return _ret(detached_receipt("preference_learner"), a)
    st = WriteHubStore()
    if a.from_anchor_wheel:
        return _ret(pl.ingest_anchor_wheel_edits(edit_history_path=Path(a.history_file) if a.history_file else None, domain_id=a.domain, store=st), a)
    if not a.before or not a.after:
        raise ValueError("Provide before and after file paths, or --from-anchor-wheel.")
    return _ret(pl.learn_from_edit_diff(_rfile(a.before), _rfile(a.after), domain_id=a.domain, store=st, source_label="cli_diff"), a)


def _cmd_calibrate(a: argparse.Namespace) -> int:
    if (dr := load_optional_module("dynamic_rubric")) is None:
        return _ret(detached_receipt("dynamic_rubric"), a)
    exs = [_rfile(x) if Path(x).is_file() else x for x in (a.exemplar or ())]
    aex = [_rfile(x) if Path(x).is_file() else x for x in (a.anti_exemplar or ())]
    spec = _rjson(a.spec) or dr.induce_dynamic_standard(exs, domain_id=a.domain, goal=a.goal or "", audience=a.audience or "", anti_exemplars=aex)
    res = {**dr.evaluate_against_standard(_rtxt(a.draft, a.text), spec, domain_id=a.domain, strict_calibration=a.strict), "calibration_spec": spec} if (a.draft or a.text is not None) else {"calibration_spec": spec, "passed": True}
    return _ret(res, a)


def _cmd_memory(a: argparse.Namespace) -> int:
    st = WriteHubStore()
    if a.action == "add":
        if not a.slug or not a.body:
            raise ValueError("memory add requires --slug and --body.")
        return _ret({"ok": True, "memory": st.upsert_memory(slug=a.slug, kind=a.kind, domain_id=a.domain, title=a.title or a.slug, body=a.body, tags=[t.strip() for t in (a.tags or "").split(",") if t.strip()], trust_tier=a.trust, supersedes_slug=a.supersedes or "")}, a)
    dom = a.domain if a.domain != "all" else None
    its = st.search_memories(a.query or "", domain_id=dom, limit=a.limit) if a.action == "search" else st.list_memories(domain_id=dom, limit=a.limit)
    return _ret({"count": len(its), "memories": its}, a)


def _cmd_module(a: argparse.Namespace) -> int:
    args = {"action": a.action, "module_id": a.target, "slot": a.target if a.action == "swap" else a.slot, "provider_id": a.provider}
    result = dispatch_tool("writehub_modules", {key: value for key, value in args.items() if value is not None})
    _emit(result, as_json=a.json)
    return int(a.action == "verify" and not result["passed"])


def _add_opt(sp: argparse.ArgumentParser, tok: str) -> None:
    if tok == "J":
        sp.add_argument("--json", action="store_true")
        return
    if tok == "FB":
        sp.add_argument("--fail-on-block", action="store_true")
        return
    name, _, spec = tok.partition("=")
    if spec == "!":
        sp.add_argument(name, action="store_true")
    elif spec == "+":
        sp.add_argument(name, action="append")
    elif spec == "*":
        sp.add_argument(name, nargs="*")
    elif spec == "?":
        sp.add_argument(name, nargs="?")
    elif spec == "REQ":
        sp.add_argument(name, required=True)
    elif spec.startswith("[") and "]" in spec:
        ch, _, tail = spec[1:].partition("]")
        kw: Dict[str, Any] = {"choices": ch.split("/")}
        if tail == "?":
            kw["nargs"], kw["default"] = "?", kw["choices"][0]
        elif tail:
            kw["default"] = tail
        sp.add_argument(name, **kw)
    elif spec.startswith("int:"):
        sp.add_argument(name, type=int, default=int(spec[4:]))
    elif spec:
        sp.add_argument(name, default=spec)
    else:
        sp.add_argument(name)


def _opt_call(mod_id: str, fn_name: str, kwargs: Dict[str, Any], a: argparse.Namespace) -> int:
    mod = load_optional_module(mod_id)
    return _ret(detached_receipt(mod_id) if mod is None else getattr(mod, fn_name)(**kwargs), a)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="write-hub", description="WriteHub v4.0 modular omni-context writing terminal")
    p.add_argument("--fast", action="store_true", help="Prefer resident daemon")
    sub = p.add_subparsers(dest="command", required=True)
    specs = (
        ("doctor", "Health, 32 domains & 16 plugins", lambda a: _ret({**dispatch_tool("writehub_doctor", {}), "repo_root": str(repo_root()), "packs_dir": str(default_packs_dir()), "plugins_loaded": sum(1 for x in discover_plugins() if x.loaded)}, a), "J"),
        ("domains", "List 32 domain profiles", lambda a: _ret({"domains": [d.to_dict() for d in list_domains()]}, a) if a.json else (print("\n".join(f"{d.domain_id:24s} [{d.language}/{d.register:20s}] {d.display_name}" for d in list_domains())) or 0), "J"),
        ("route", "Route prompt across 32 domains", lambda a: _ret((_fast_post("/api/route", {"prompt": a.prompt, "domain_id": a.domain, "channel": a.channel}) if a.fast else None) or route_task(a.prompt, explicit_domain=a.domain, channel=a.channel), a), "--prompt=REQ", "--domain", "--channel", "J"),
        ("context", "Compile 4-axis context matrix", lambda a: _ret(compile_context_matrix(a.domain, audience=a.audience, medium=a.medium, register_shift=a.shift, goal=a.goal), a), "--domain=general_prose_biz", "--audience=general", "--medium=desktop_doc", "--shift=balanced", "--goal=inform", "J"),
        ("init", "Scaffold project workspace", _cmd_init, "workspace", "--domain=general_prose_biz", "--title=Untitled Project", "J"),
        ("brief", "Compile pre-write brief", _cmd_brief, "--project", "--prompt", "--domain", "--audience", "--evidence", "--draft", "--voice-sample", "--dossier", "J"),
        ("voice-dna", "Extract Voice-DNA or check drift", lambda a: _ret(dispatch_tool("writehub_voice_dna", {"text": _rtxt(a.file, a.text), "domain_id": a.domain, "reference_text": _rfile(a.reference)}), a), "file=?", "--text", "--reference", "--domain=general_prose_biz", "J"),
        ("lint", "Run rule packs & hygiene", _cmd_lint, "file=?", "--text", "--domain=REQ", "--pack=+", "--profile=!", "FB", "J"),
        ("fact-lock", "Verify draft against EvidenceLedger", _cmd_fact_lock, "--evidence=REQ", "--draft", "--draft-text", "--relaxed=!", "--require-anchors=!", "--gaps-out", "FB", "J"),
        ("derive", "Derive 14 channel views", _cmd_derive, "master=?", "--text", "--targets=REQ", "--title", "--evidence", "--out", "--wechat-theme=classic", "--docx-style=[gbt9704/academic/memo]gbt9704", "J"),
        ("audit", "Run unified 6-gate audit", _cmd_audit, "file=?", "--text", "--domain=REQ", "--prompt", "--evidence", "--spec", "--dossier", "--exemplar=+", "--pack=+", "--relaxed=!", "--require-anchors=!", "--persist=!", "--push-collabhub=!", "FB", "J"),
        ("xray", "Academic/patent/gov/l10n X-Ray", _cmd_xray, "file=?", "--text", "--domain=general_prose_biz", "--source", "FB", "J"),
        ("revision-check", "Enforce deletion budget & glossary", lambda a: _opt_call("revision_guard", "evaluate_revision_pair", {"before_text": _rfile(a.before), "after_text": _rfile(a.after), "domain_id": a.domain, "budget": a.budget, "cut_log": json.loads(_rfile(a.cut_log)) if a.cut_log else (), "glossary": json.loads(_rfile(a.glossary)) if a.glossary else ()}, a), "before", "after", "--domain=novel_male", "--budget=[light/medium/heavy]medium", "--cut-log", "--glossary", "FB", "J"),
        ("batch", "Batch audit/polish directory", lambda a: _ret(run_batch(a.directory, action=a.action, domain_id=a.domain, mode=a.mode, pattern=a.pattern, in_place=a.in_place), a), "directory", "--action=[audit/polish]audit", "--domain", "--mode=balanced", "--pattern=*.md", "--in-place=!", "J"),
        ("project", "List/save projects", lambda a: _ret({"ok": True, "project_id": WriteHubStore().save_project(title=a.title, domain_id=a.domain, target_words=a.words, outline={})} if a.action == "save" else (lambda it: {"count": len(it), "projects": it})(WriteHubStore().list_projects(limit=a.limit)), a), "action=[list/save]?", "--title=Untitled Project", "--domain=general_prose_biz", "--words=int:3000", "--limit=int:20", "J"),
        ("bench", "Benchmark speed (>=100x) & modular health (<=400 LOC)", lambda a: _ret(run_benchmark(iterations=a.iterations), a), "--iterations=int:60", "J"),
        ("canon-check", "Validate CanonIR & commits", _cmd_canon, "--canon-ir=REQ", "--commits", "--chapters-dir", "FB", "J"),
        ("sanitize", "Release sanitization scanner", lambda a: (lambda res: _emit(res, as_json=a.json) or (0 if res["passed"] else 1))(audit_repo_sanitization(Path(a.path or repo_root()), extra_denylist=json.loads(_rfile(a.denylist)) if a.denylist else [], strict=bool(a.strict))), "path=?", "--denylist", "--strict=!", "J"),
        ("collab-status", "Probe sibling CollabHub", lambda a: _ret(dispatch_tool("writehub_collab_status", {}), a), "J"),
        ("serve", "Start HTTP studio/API/MCP", lambda a: load_optional_module("http_server").serve_http(host=a.host, port=a.port), "--host=127.0.0.1", "--port=int:5292"),
        ("mcp", "Run stdio MCP JSON-RPC 2.0", lambda a: serve_stdio(profile=a.profile), "--profile=[core/studio/full]full"),
        ("tui", "Launch TrueColor TUI or --demo", lambda a: run_tui(demo=a.demo), "--demo=!"),
        ("polish", "Deterministic LaTeX-safe polisher", _cmd_polish, "file=?", "--text", "--domain=everyday_writing", "--mode=[subtle/balanced/full/voice-match/formal-safe]balanced", "--quote-mode=[keep/corner/curly]keep", "--in-place=!", "--diff=!", "J"),
        ("everyday", "Build everyday writing blueprint", lambda a: _ret(compose_everyday_blueprint(a.prompt, recipient=a.recipient, intent=a.intent, tone=a.tone, key_points=a.key_points or "", language=a.language), a), "--prompt=REQ", "--recipient=peer", "--intent=reply", "--tone=natural", "--key-points=", "--language=zh", "J"),
        ("learn-diff", "Learn style preferences", _cmd_learn, "before=?", "after=?", "--domain=everyday_writing", "--from-anchor-wheel=!", "--history-file", "J"),
        ("plan-longform", "Plan STORM/IMRaD/AgentWrite DAG", lambda a: _ret(plan_longform_document(a.prompt, domain_id=a.domain, target_words=a.words, evidence_text=_rfile(a.evidence)), a), "--prompt=REQ", "--domain", "--words=int:3000", "--evidence", "J"),
        ("claim-graph", "Verify atomic factual claims", lambda a: _opt_call("claim_graph", "build_claim_evidence_graph", {"draft_text": _rtxt(a.draft, a.text), "evidence_text": _rfile(a.evidence), "strict_provenance": not a.relaxed}, a), "draft=?", "--text", "--evidence", "--relaxed=!", "J"),
        ("arena", "Compile funnel or rank variants", lambda a: _opt_call("copy_arena", "compile_copy_funnel" if a.funnel else "rank_copy_variants", ({"product_summary": a.product or "", "evidence_text": _rfile(a.evidence), "awareness_stage": a.awareness, "target_channel": a.domain} if a.funnel else {"variants": [_rfile(vp) for vp in (a.variants or ())], "domain_id": a.domain, "evidence_text": _rfile(a.evidence)}), a), "variants=*", "--domain=ecommerce_listing", "--evidence", "--product", "--awareness=problem_aware", "--funnel=!", "J"),
        ("recipes", "List/search 40 workflows", lambda a: _ret(dispatch_tool("writehub_recipes", {"query": a.query or "", "category": a.category, "domain_id": a.domain} if not get_recipe(a.query or "") else {"slug": a.query}), a), "query=?", "--category", "--domain", "J"),
        ("memory", "Query/manage FTS5 memories", _cmd_memory, "action=[list/search/add]?", "--query=", "--slug", "--kind=style_note", "--domain=global", "--title", "--body", "--tags", "--trust=[speculative/observed/verified]observed", "--supersedes=", "--limit=int:20", "J"),
        ("calibrate", "Induce/evaluate exemplar dynamic rubric", _cmd_calibrate, "draft=?", "--text", "--domain=general_prose_biz", "--exemplar=+", "--anti-exemplar=+", "--spec", "--goal=", "--audience=", "--strict=!", "FB", "J"),
        ("recon", "Research similar exemplars & induce rubric", lambda a: _opt_call("research_engine", "recon_similar_content", {"topic_or_prompt": a.topic, "domain_id": a.domain, "sources": _rsrcs(a.source), "allow_live_web": a.live, "max_results": a.max, "goal": a.goal or ""}, a), "--topic=REQ", "--domain", "--source=+", "--live=!", "--max=int:8", "--goal=", "J"),
        ("research", "Multi-hop deep research dossier & BibTeX", lambda a: _opt_call("research_engine", "compile_deep_research_dossier", {"topic": a.topic, "domain_id": a.domain, "sources": _rsrcs(a.source), "draft_text": _rfile(a.draft), "max_hops": a.hops, "allow_live_web": a.live, "goal": a.goal or ""}, a), "--topic=REQ", "--domain", "--draft", "--source=+", "--hops=int:2", "--live=!", "--goal=", "J"),
        ("manuscript", "Multi-file LaTeX/MD cross-ref, symbol & RTM audit", lambda a: _opt_call("manuscript_engine", "audit_manuscript_project", {"project_dir": a.project_dir or ".", "domain_id": a.domain, "requirements": a.req or (), "glossary": a.glossary or ()}, a), "project_dir=?", "--domain=academic_paper", "--req=+", "--glossary=+", "FB", "J"),
        ("cite-check", "Verify BibTeX/LaTeX citations & retractions", lambda a: _opt_call("cite_verifier", "verify_bibliography", {"bib_or_tex": _rtxt(a.file, a.text), "prose_text": _rfile(a.prose) if a.prose else "", "allow_online": bool((a.online or a.verify_online) and not a.offline), "store": WriteHubStore() if ((a.online or a.verify_online) and not a.offline) else None}, a), "file=?", "--text", "--prose", "--online=!", "--verify-online=!", "--offline=!", "FB", "J"),
        ("hook", "Execute fail-open hook", lambda a: (print(msg) if (msg := str(run_hook(a.event).get("message", "") or "").strip()) else None) or 0, "event=[session-start/post-tool-use/stop]"),
        ("hud", "Render TrueColor StatusLine/HUD", lambda a: print(render_hud(a.format)) or 0, "--format=[statusline/json/plain]statusline"),
    )
    for name, ht, fn, *opts in specs:
        sp = sub.add_parser(name, aliases=(["context-matrix"] if name == "context" else []), help=ht)
        for o in opts:
            _add_opt(sp, o)
        sp.set_defaults(func=fn)
    mp = sub.add_parser("module", aliases=["modules"], help="Manage detachable modules & capability slots")
    mp.add_argument("action", nargs="?", choices=["list", "status", "verify", "enable", "disable", "swap"], default="status")
    mp.add_argument("target", nargs="?")
    mp.add_argument("provider", nargs="?")
    mp.add_argument("--slot", default="")
    mp.add_argument("--json", action="store_true")
    mp.set_defaults(func=_cmd_module)
    register_governance_cli(sub, _emit)
    register_pipeline_cli(sub, _emit)
    register_bootstrap_cli(sub, _emit)
    register_v5_cli(sub, _emit)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    for st in (sys.stdout, sys.stderr):
        if hasattr(st, "reconfigure"):
            try:
                st.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError) as exc:
                _ = exc
    args = build_parser().parse_args(argv)
    if os.environ.get("WRITEHUB_FAST") == "1":
        args.fast = True
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
