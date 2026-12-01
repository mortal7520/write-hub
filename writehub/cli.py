"""Command-line interface (write-hub / wh) for WriteHub."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from . import __version__
from .auditor import run_unified_audit
from .blueprints import compile_writing_brief
from .canon_engine import validate_canon_consistency
from .claim_graph import build_claim_evidence_graph
from .collab_bridge import build_handoff_contract, probe_collabhub, push_handoff_validation
from .contracts import (
    DEFAULT_HOST,
    DEFAULT_PORT,
    SCHEMA_VERSION,
    default_packs_dir,
    discover_plugins,
    load_local_overlay,
    repo_root,
)
from .copy_arena import compile_copy_funnel, rank_copy_variants
from .deriver import derive_multi_views
from .evidence_lock import extract_evidence_ledger, format_data_gaps_markdown, verify_against_evidence
from .hooks import run_hook
from .http_server import serve_http
from .hud import render_hud
from .longform_planner import plan_longform_document
from .mcp_server import serve_stdio
from .polisher import compose_everyday_blueprint, polish_text
from .preference_learner import ingest_anchor_wheel_edits, learn_from_edit_diff
from .recipes import get_recipe, list_recipes, search_recipes
from .registry import get_domain, list_domains, route_task
from .rule_engine import lint_text
from .sanitize_audit import audit_repo_sanitization
from .store import WriteHubStore
from .tui import run_tui


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError) as _stream_err:
                _ = _stream_err  # Stream does not support UTF-8 reconfigure; keep existing encoding.


def _emit(payload: Any, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    if isinstance(payload, dict):
        for k, v in payload.items():
            if isinstance(v, (dict, list)):
                print(f"{k}: {json.dumps(v, ensure_ascii=False)}")
            else:
                print(f"{k}: {v}")
    else:
        print(str(payload))


def _read_text_arg(file_path: Optional[str], inline_text: Optional[str]) -> str:
    if inline_text is not None:
        return inline_text
    if file_path:
        return Path(file_path).read_text(encoding="utf-8-sig")
    return sys.stdin.read()


def _cmd_doctor(args: argparse.Namespace) -> int:
    ov = load_local_overlay()
    pdir = default_packs_dir()
    packs = sorted(p.stem for p in pdir.glob("*.json")) if pdir.is_dir() else []
    plugins = [p.to_dict() for p in discover_plugins()]
    collab = probe_collabhub(ov.get("collabhub_url", "http://127.0.0.1:5290"), timeout=0.8)
    payload = {
        "ok": True,
        "service": "writehub",
        "version": __version__,
        "schema_version": SCHEMA_VERSION,
        "repo_root": str(repo_root()),
        "packs_dir": str(pdir),
        "packs_count": len(packs),
        "packs": packs,
        "domains_count": len(list_domains()),
        "plugins_loaded": sum(1 for p in plugins if p["loaded"]),
        "plugins": plugins,
        "overlay_loaded_from": ov.get("loaded_from", []),
        "overlay_workspaces_count": len(ov.get("workspaces", [])),
        "collabhub": collab,
    }
    _emit(payload, as_json=args.json)
    return 0


def _cmd_domains(args: argparse.Namespace) -> int:
    doms = [d.to_dict() for d in list_domains()]
    if args.json:
        _emit({"domains": doms}, as_json=True)
    else:
        for d in doms:
            print(f"{d['domain_id']:20s} [{d['language']}/{d['register']:17s}] {d['display_name']}")
    return 0


def _cmd_route(args: argparse.Namespace) -> int:
    res = route_task(args.prompt, explicit_domain=args.domain, channel=args.channel)
    _emit(res, as_json=args.json)
    return 0


def _cmd_init(args: argparse.Namespace) -> int:
    ws = Path(args.workspace)
    prof = get_domain(args.domain)
    for sub in ("brief", "drafts", "derived", "reviews"):
        (ws / sub).mkdir(parents=True, exist_ok=True)
    brief_path = ws / "brief" / "brief.md"
    if not brief_path.exists():
        brief_path.write_text(
            f"# {args.title}\n\n"
            f"- Domain: `{prof.domain_id}` ({prof.register})\n"
            f"- Language: `{prof.language}`\n"
            f"- Core Rules: {'; '.join(prof.audience_rules)}\n\n"
            "## Locked Evidence & Constraints\n"
            "- Replace this placeholder with real verified figures, specs, or narrative constraints.\n",
            encoding="utf-8",
        )
    ev_path = ws / "brief" / "evidence.json"
    if not ev_path.exists():
        ev_path.write_text(
            json.dumps(
                {
                    "schema_version": SCHEMA_VERSION,
                    "domain_id": prof.domain_id,
                    "title": args.title,
                    "facts": [],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    meta = {
        "workspace": str(ws.resolve()),
        "domain_id": prof.domain_id,
        "title": args.title,
        "created_files": [str(brief_path), str(ev_path)],
    }
    _emit(meta, as_json=args.json)
    return 0


def _cmd_brief(args: argparse.Namespace) -> int:
    if args.prompt:
        ev_txt = Path(args.evidence).read_text(encoding="utf-8-sig") if args.evidence else ""
        draft_txt = Path(args.draft).read_text(encoding="utf-8-sig") if args.draft else ""
        voice_txt = Path(args.voice_sample).read_text(encoding="utf-8-sig") if args.voice_sample else ""
        out = compile_writing_brief(
            args.prompt,
            domain_id=args.domain,
            audience=args.audience or "",
            evidence_text=ev_txt,
            draft_text=draft_txt,
            voice_sample=voice_txt,
        )
        _emit(out, as_json=args.json)
        return 0

    ws = Path(args.project or ".")
    brief_path = ws / "brief" / "brief.md"
    ev_path = ws / "brief" / "evidence.json"
    brief_txt = brief_path.read_text(encoding="utf-8-sig") if brief_path.is_file() else ""
    ev_txt = ev_path.read_text(encoding="utf-8-sig") if ev_path.is_file() else ""
    dom_id = args.domain
    if not dom_id and ev_txt.strip():
        try:
            dom_id = json.loads(ev_txt).get("domain_id")
        except Exception:
            dom_id = None
    prof = get_domain(dom_id or "general_prose_biz")
    ledger = extract_evidence_ledger(brief_txt + "\n" + ev_txt, source_label=ws.name)
    out = {
        "project": str(ws),
        "domain_id": prof.domain_id,
        "register": prof.register,
        "recommended_length": [prof.recommended_length_min, prof.recommended_length_max],
        "dialogue_range": [prof.dialogue_min, prof.dialogue_max],
        "audience_rules": list(prof.audience_rules),
        "forbidden_cross_domain_terms": list(prof.forbidden_cross_domain_terms),
        "evidence_ledger": ledger.to_dict(),
    }
    _emit(out, as_json=args.json)
    return 0


def _cmd_voice_dna(args: argparse.Namespace) -> int:
    from .voice_dna import audit_voice_dna, extract_voice_dna

    txt = _read_text_arg(args.file, args.text)
    if args.reference:
        ref_txt = Path(args.reference).read_text(encoding="utf-8-sig")
        dna = extract_voice_dna(ref_txt, domain_id=args.domain)
        out = audit_voice_dna(txt, domain_id=args.domain, context={"voice_dna": dna})
    else:
        out = extract_voice_dna(txt, domain_id=args.domain)
    _emit(out, as_json=args.json)
    return 0


def _cmd_lint(args: argparse.Namespace) -> int:
    text = _read_text_arg(args.file, args.text)
    rep = lint_text(text, args.domain, extra_packs=args.pack or ())
    _emit(rep.to_dict(), as_json=args.json)
    if args.fail_on_block and not rep.passed:
        return 1
    return 0


def _cmd_fact_lock(args: argparse.Namespace) -> int:
    ev_txt = Path(args.evidence).read_text(encoding="utf-8-sig")
    draft_txt = _read_text_arg(args.draft, args.draft_text)
    ledger = extract_evidence_ledger(ev_txt, source_label=Path(args.evidence).name)
    res = verify_against_evidence(
        draft_txt,
        ledger,
        strict_provenance=not args.relaxed,
        require_anchor_retention=args.require_anchors,
    )
    if args.gaps_out:
        Path(args.gaps_out).write_text(format_data_gaps_markdown(res, title=args.evidence), encoding="utf-8")
    _emit(res, as_json=args.json)
    if args.fail_on_block and not res["passed"]:
        return 1
    return 0


def _cmd_derive(args: argparse.Namespace) -> int:
    master_txt = _read_text_arg(args.master, args.text)
    ledger = None
    if args.evidence:
        ev_txt = Path(args.evidence).read_text(encoding="utf-8-sig")
        ledger = extract_evidence_ledger(ev_txt, source_label=Path(args.evidence).name)
    targets = [t.strip() for t in args.targets.split(",") if t.strip()]
    out_dir = Path(args.out) if args.out else None
    arts = derive_multi_views(master_txt, targets, title=args.title or "", ledger=ledger, out_dir=out_dir)
    payload = {
        "out_dir": str(out_dir) if out_dir else None,
        "artifacts": [a.to_dict() for a in arts],
    }
    _emit(payload, as_json=args.json)
    return 0


def _cmd_audit(args: argparse.Namespace) -> int:
    text = _read_text_arg(args.file, args.text)
    ev_txt = Path(args.evidence).read_text(encoding="utf-8-sig") if args.evidence else None
    rep = run_unified_audit(
        text,
        args.domain,
        evidence_text=ev_txt,
        extra_packs=args.pack or (),
        strict_provenance=not args.relaxed,
        require_anchor_retention=args.require_anchors,
    )
    payload = rep.to_dict()
    if args.persist:
        st = WriteHubStore()
        payload["run_id"] = st.record_audit_run(
            domain_id=rep.domain_id,
            passed=rep.passed,
            blocking_count=len(rep.blocking_reasons),
            payload=payload,
            source_label=args.file or "inline",
        )
    if args.push_collabhub:
        hc = build_handoff_contract(payload, modified_files=[args.file] if args.file else ())
        ov = load_local_overlay()
        payload["collabhub_handoff"] = push_handoff_validation(
            hc,
            base_url=ov.get("collabhub_url", "http://127.0.0.1:5290"),
        )
    _emit(payload, as_json=args.json)
    if args.fail_on_block and not rep.passed:
        return 1
    return 0


def _cmd_canon_check(args: argparse.Namespace) -> int:
    ir = json.loads(Path(args.canon_ir).read_text(encoding="utf-8-sig"))
    commits = None
    if args.commits:
        raw_c = json.loads(Path(args.commits).read_text(encoding="utf-8-sig"))
        commits = raw_c.get("commits", raw_c) if isinstance(raw_c, dict) else raw_c
    unit_texts: Dict[int, str] = {}
    if args.chapters_dir:
        import re

        for p in sorted(Path(args.chapters_dir).glob("*.md")):
            m = re.search(r"0*(\d+)", p.stem)
            if m:
                unit_texts[int(m.group(1))] = p.read_text(encoding="utf-8-sig")
    res = validate_canon_consistency(ir, unit_texts, commits=commits)
    _emit(res, as_json=args.json)
    return 0 if res["passed"] or not args.fail_on_block else 1


def _cmd_sanitize(args: argparse.Namespace) -> int:
    target = Path(args.path or repo_root())
    denylist: List[str] = []
    if args.denylist:
        raw = json.loads(Path(args.denylist).read_text(encoding="utf-8-sig"))
        if isinstance(raw, list):
            denylist.extend(str(x) for x in raw)
    res = audit_repo_sanitization(target, extra_denylist=denylist)
    _emit(res, as_json=args.json)
    return 0 if res["passed"] else 1


def _cmd_collab_status(args: argparse.Namespace) -> int:
    ov = load_local_overlay()
    res = probe_collabhub(ov.get("collabhub_url", "http://127.0.0.1:5290"))
    _emit(res, as_json=args.json)
    return 0


def _cmd_polish(args: argparse.Namespace) -> int:
    txt = _read_text_arg(args.file, args.text)
    learned: List[Dict[str, Any]] = []
    voice_prof: Optional[Dict[str, Any]] = None
    try:
        st = WriteHubStore()
        learned = st.list_learned_rules(domain_id=args.domain, min_tier="speculative", limit=20)
        voices = st.list_voice_profiles(domain_id=args.domain, active_only=True, limit=1)
        voice_prof = voices[0] if voices else None
    except Exception:
        learned = []
    res = polish_text(
        txt,
        domain_id=args.domain,
        mode=args.mode,
        voice_profile=voice_prof,
        learned_rules=learned,
        quote_mode=args.quote_mode,
    )
    if args.in_place and args.file and res["invariants_verified"]:
        Path(args.file).write_text(res["polished_text"], encoding="utf-8")
    if args.json:
        _emit(res, as_json=True)
    elif args.diff:
        print(res["unified_diff"], end="")
    else:
        print(res["polished_text"], end="" if res["polished_text"].endswith("\n") else "\n")
    return 0


def _cmd_everyday(args: argparse.Namespace) -> int:
    res = compose_everyday_blueprint(
        args.prompt,
        recipient=args.recipient,
        intent=args.intent,
        tone=args.tone,
        key_points=args.key_points or "",
        language=args.language,
    )
    _emit(res, as_json=args.json)
    return 0


def _cmd_learn_diff(args: argparse.Namespace) -> int:
    st = WriteHubStore()
    if args.from_anchor_wheel:
        hist_p = Path(args.history_file) if args.history_file else None
        res = ingest_anchor_wheel_edits(edit_history_path=hist_p, domain_id=args.domain, store=st)
    else:
        if not args.before or not args.after:
            raise ValueError("Provide before and after file paths, or pass --from-anchor-wheel.")
        before_txt = Path(args.before).read_text(encoding="utf-8-sig")
        after_txt = Path(args.after).read_text(encoding="utf-8-sig")
        res = learn_from_edit_diff(before_txt, after_txt, domain_id=args.domain, store=st, source_label="cli_diff")
    _emit(res, as_json=args.json)
    return 0


def _cmd_plan_longform(args: argparse.Namespace) -> int:
    ev_txt = Path(args.evidence).read_text(encoding="utf-8-sig") if args.evidence else ""
    res = plan_longform_document(
        args.prompt,
        domain_id=args.domain,
        target_words=args.words,
        evidence_text=ev_txt,
    )
    _emit(res, as_json=args.json)
    return 0


def _cmd_claim_graph(args: argparse.Namespace) -> int:
    draft_txt = _read_text_arg(args.draft, args.text)
    ev_txt = Path(args.evidence).read_text(encoding="utf-8-sig") if args.evidence else ""
    res = build_claim_evidence_graph(
        draft_txt,
        ev_txt,
        strict_provenance=not args.relaxed,
    )
    _emit(res, as_json=args.json)
    return 0


def _cmd_arena(args: argparse.Namespace) -> int:
    ev_txt = Path(args.evidence).read_text(encoding="utf-8-sig") if args.evidence else ""
    if args.funnel:
        res = compile_copy_funnel(
            args.product or "",
            evidence_text=ev_txt,
            awareness_stage=args.awareness,
            target_channel=args.domain,
        )
    else:
        texts = [Path(vp).read_text(encoding="utf-8-sig") for vp in (args.variants or ())]
        res = rank_copy_variants(texts, domain_id=args.domain, evidence_text=ev_txt)
    _emit(res, as_json=args.json)
    return 0


def _cmd_recipes(args: argparse.Namespace) -> int:
    if args.query:
        single = get_recipe(args.query)
        if single is not None:
            _emit({"recipe": single}, as_json=args.json)
            return 0
        items = search_recipes(args.query)
    else:
        items = list_recipes(category=args.category, domain_id=args.domain)
    _emit({"count": len(items), "recipes": items}, as_json=args.json)
    return 0


def _cmd_memory(args: argparse.Namespace) -> int:
    st = WriteHubStore()
    if args.action == "add":
        if not args.slug or not args.body:
            raise ValueError("memory add requires --slug and --body.")
        res = st.upsert_memory(
            slug=args.slug,
            kind=args.kind,
            domain_id=args.domain,
            title=args.title or args.slug,
            body=args.body,
            tags=[t.strip() for t in (args.tags or "").split(",") if t.strip()],
            trust_tier=args.trust,
            supersedes_slug=args.supersedes or "",
        )
        _emit({"ok": True, "memory": res}, as_json=args.json)
        return 0
    if args.action == "search":
        hits = st.search_memories(args.query or "", domain_id=args.domain if args.domain != "all" else None, limit=args.limit)
        _emit({"count": len(hits), "memories": hits}, as_json=args.json)
        return 0
    items = st.list_memories(domain_id=args.domain if args.domain != "all" else None, limit=args.limit)
    _emit({"count": len(items), "memories": items}, as_json=args.json)
    return 0


def _cmd_hook(args: argparse.Namespace) -> int:
    res = run_hook(args.event)
    msg = str(res.get("message", "") or "").strip()
    if msg:
        print(msg)
    return 0


def _cmd_hud(args: argparse.Namespace) -> int:
    print(render_hud(args.format))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="write-hub", description="WriteHub global writing & copywriting terminal")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("doctor", help="Inspect health, packs, peer plugins, overlays, and CollabHub bridge")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_doctor)

    sp = sub.add_parser("domains", help="List all 12 supported writing/copywriting domains")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_domains)

    sp = sub.add_parser("route", help="Route a prompt/brief to a domain profile")
    sp.add_argument("--prompt", required=True)
    sp.add_argument("--domain")
    sp.add_argument("--channel")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_route)

    sp = sub.add_parser("init", help="Scaffold a standalone writing project workspace")
    sp.add_argument("workspace")
    sp.add_argument("--domain", default="general_prose_biz")
    sp.add_argument("--title", default="Untitled Project")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_init)

    sp = sub.add_parser("brief", help="Compile pre-write brief from --prompt or --project workspace")
    sp.add_argument("--project")
    sp.add_argument("--prompt")
    sp.add_argument("--domain")
    sp.add_argument("--audience")
    sp.add_argument("--evidence")
    sp.add_argument("--draft")
    sp.add_argument("--voice-sample")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_brief)

    sp = sub.add_parser("voice-dna", help="Extract Voice-DNA profile or check drift against reference corpus")
    sp.add_argument("file", nargs="?")
    sp.add_argument("--text")
    sp.add_argument("--reference")
    sp.add_argument("--domain", default="general_prose_biz")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_voice_dna)

    sp = sub.add_parser("lint", help="Run declarative rule packs and hygiene checks")
    sp.add_argument("file", nargs="?")
    sp.add_argument("--text")
    sp.add_argument("--domain", required=True)
    sp.add_argument("--pack", action="append")
    sp.add_argument("--fail-on-block", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_lint)

    sp = sub.add_parser("fact-lock", help="Verify copy against locked EvidenceLedger")
    sp.add_argument("--evidence", required=True)
    sp.add_argument("--draft")
    sp.add_argument("--draft-text")
    sp.add_argument("--relaxed", action="store_true")
    sp.add_argument("--require-anchors", action="store_true")
    sp.add_argument("--gaps-out")
    sp.add_argument("--fail-on-block", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_fact_lock)

    sp = sub.add_parser("derive", help="Derive multi-channel assets from one canonical master document")
    sp.add_argument("master", nargs="?")
    sp.add_argument("--text")
    sp.add_argument("--targets", required=True)
    sp.add_argument("--title")
    sp.add_argument("--evidence")
    sp.add_argument("--out")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_derive)

    sp = sub.add_parser("audit", help="Run unified audit (rules + firewalls + overlay blacklist + evidence + plugins)")
    sp.add_argument("file", nargs="?")
    sp.add_argument("--text")
    sp.add_argument("--domain", required=True)
    sp.add_argument("--evidence")
    sp.add_argument("--pack", action="append")
    sp.add_argument("--relaxed", action="store_true")
    sp.add_argument("--require-anchors", action="store_true")
    sp.add_argument("--persist", action="store_true")
    sp.add_argument("--push-collabhub", action="store_true")
    sp.add_argument("--fail-on-block", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_audit)

    sp = sub.add_parser("canon-check", help="Validate CanonIR and EventSourcedCanon commits")
    sp.add_argument("--canon-ir", required=True)
    sp.add_argument("--commits")
    sp.add_argument("--chapters-dir")
    sp.add_argument("--fail-on-block", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_canon_check)

    sp = sub.add_parser("sanitize", help="Run pre-GitHub-release sanitization scanner on repository")
    sp.add_argument("path", nargs="?")
    sp.add_argument("--denylist")
    sp.add_argument("--strict", action="store_true", help="Exit non-zero on any finding (always enforced)")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_sanitize)

    sp = sub.add_parser("collab-status", help="Check sibling CollabHub control plane availability")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_collab_status)

    sp = sub.add_parser("serve", help="Start local WriteHub HTTP workbench & REST/MCP server")
    sp.add_argument("--host", default=DEFAULT_HOST)
    sp.add_argument("--port", type=int, default=DEFAULT_PORT)
    sp.set_defaults(func=lambda a: serve_http(host=a.host, port=a.port))

    sp = sub.add_parser("mcp", help="Run WriteHub stdio MCP JSON-RPC 2.0 server")
    sp.add_argument("--profile", choices=["core", "studio", "full"], default="full")
    sp.set_defaults(func=lambda a: serve_stdio(profile=a.profile))

    sp = sub.add_parser("tui", help="Launch interactive terminal UI or --demo preview")
    sp.add_argument("--demo", action="store_true")
    sp.set_defaults(func=lambda a: run_tui(demo=a.demo))

    sp = sub.add_parser("polish", help="Deterministically polish prose with byte-identical invariant proof")
    sp.add_argument("file", nargs="?")
    sp.add_argument("--text")
    sp.add_argument("--domain", default="everyday_writing")
    sp.add_argument("--mode", choices=["subtle", "balanced", "full", "voice-match", "formal-safe"], default="balanced")
    sp.add_argument("--quote-mode", choices=["keep", "corner", "curly"], default="keep")
    sp.add_argument("--in-place", action="store_true")
    sp.add_argument("--diff", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_polish)

    sp = sub.add_parser("everyday", help="Build calibrated everyday writing ('写字') blueprint")
    sp.add_argument("--prompt", required=True)
    sp.add_argument("--recipient", default="peer")
    sp.add_argument("--intent", default="reply")
    sp.add_argument("--tone", default="natural")
    sp.add_argument("--key-points", default="")
    sp.add_argument("--language", default="zh")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_everyday)

    sp = sub.add_parser("learn-diff", help="Learn writing preferences from edit diffs or AnchorWheel history")
    sp.add_argument("before", nargs="?")
    sp.add_argument("after", nargs="?")
    sp.add_argument("--domain", default="everyday_writing")
    sp.add_argument("--from-anchor-wheel", action="store_true")
    sp.add_argument("--history-file")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_learn_diff)

    sp = sub.add_parser("plan-longform", help="Plan multi-perspective STORM + AgentWrite word-budget DAG")
    sp.add_argument("--prompt", required=True)
    sp.add_argument("--domain")
    sp.add_argument("--words", type=int, default=3000)
    sp.add_argument("--evidence")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_plan_longform)

    sp = sub.add_parser("claim-graph", help="Verify atomic factual claims against EvidenceLedger")
    sp.add_argument("draft", nargs="?")
    sp.add_argument("--text")
    sp.add_argument("--evidence")
    sp.add_argument("--relaxed", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_claim_graph)

    sp = sub.add_parser("arena", help="Compile copy funnel/visual deck or run Bradley-Terry variant comparison")
    sp.add_argument("variants", nargs="*")
    sp.add_argument("--domain", default="ecommerce_listing")
    sp.add_argument("--evidence")
    sp.add_argument("--funnel", action="store_true")
    sp.add_argument("--product", default="")
    sp.add_argument("--awareness", default="problem_aware")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_arena)

    sp = sub.add_parser("recipes", help="Browse or search 24 built-in writing workflows")
    sp.add_argument("query", nargs="?")
    sp.add_argument("--category")
    sp.add_argument("--domain")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_recipes)

    sp = sub.add_parser("memory", help="Manage governed FTS5/BM25 writing memories and glossaries")
    sp.add_argument("action", choices=["list", "search", "add"])
    sp.add_argument("--slug")
    sp.add_argument("--kind", default="style_note")
    sp.add_argument("--domain", default="global")
    sp.add_argument("--title")
    sp.add_argument("--body")
    sp.add_argument("--tags")
    sp.add_argument("--trust", choices=["speculative", "observed", "verified"], default="observed")
    sp.add_argument("--supersedes")
    sp.add_argument("--query", default="")
    sp.add_argument("--limit", type=int, default=20)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_memory)

    sp = sub.add_parser("hook", help="Run fail-open SessionStart/PostToolUse/Stop host integration hooks")
    sp.add_argument("event", choices=["session-start", "post-tool-use", "stop"])
    sp.add_argument("--client", default="cli")
    sp.set_defaults(func=_cmd_hook)

    sp = sub.add_parser("hud", help="Render compact ANSI TrueColor status bar")
    sp.add_argument("--format", choices=["statusline", "plain", "json"], default="statusline")
    sp.set_defaults(func=_cmd_hud)

    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
