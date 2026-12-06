"""MCP v5.0 tool handlers: writehub_playbook, writehub_despin, writehub_redline, writehub_kb, writehub_resources."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

from ..kernel.module_bus import detached_receipt, load_optional_module, resolve_home_dir
from ._mcp_v6 import dispatch_v6_tool


def dispatch_v5_tool(
    name: str,
    args: Mapping[str, Any],
    *,
    check_roots_fn: Callable[[str, Mapping[str, Any], str], str],
    settings_fn: Callable[[], Mapping[str, Any]],
) -> Optional[Dict[str, Any]]:
    def s(k: str, d: str = "") -> str:
        v = args.get(k, d)
        return d if v is None else str(v)

    if name == "writehub_playbook":
        mod = load_optional_module("editorial_playbooks")
        if mod is None:
            return detached_receipt("editorial_playbooks")
        spec = args.get("spec") if isinstance(args.get("spec"), Mapping) else None
        return mod.run_editorial_playbook(s("text"), s("playbook", "amazon_prfaq").strip(), spec=spec)

    if name == "writehub_despin":
        mod = load_optional_module("editorial_playbooks")
        if mod is None:
            return detached_receipt("editorial_playbooks")
        return mod.analyze_de_spin(s("text"))

    if name == "writehub_redline":
        mod = load_optional_module("docx_native")
        if mod is None:
            return detached_receipt("docx_native")
        rev = args.get("revised_text")
        edits = args.get("edits") if isinstance(args.get("edits"), list) else ()
        comments = args.get("comments") if isinstance(args.get("comments"), list) else ()
        return mod.render_redline_docx(
            s("original_text"),
            str(rev) if rev is not None else None,
            edits=edits,
            comments=comments,
            author=s("author", "WriteHub Editor"),
        )

    if name == "writehub_kb":
        mod = load_optional_module("local_kb")
        if mod is None:
            return detached_receipt("local_kb")
        raw_dir = s("kb_dir", ".")
        safe_dir = Path(check_roots_fn(raw_dir, settings_fn(), "kb_dir outside allowed workspace roots."))
        act = s("action", "lint").strip().lower()
        if act == "ingest":
            return mod.ingest_source(
                safe_dir,
                title=s("title", "Untitled Note"),
                content=s("content") or s("text"),
                source_url=s("source_url"),
                tags=tuple(str(t) for t in (args.get("tags") or ()) if str(t).strip()),
            )
        if act == "query":
            return mod.query_kb(safe_dir, s("query"), limit=int(args.get("limit") or 5))
        if act == "lint":
            return mod.lint_kb(safe_dir)
        if act == "expand":
            return mod.expand_partials(s("text"), safe_dir)
        if act == "bundle":
            rels = [str(x) for x in (args.get("rel_paths") or ()) if str(x).strip()]
            return mod.build_closed_evidence_bundle(safe_dir, rels)
        if act == "drift":
            return mod.check_docs_drift(safe_dir)
        raise ValueError(f"Unsupported kb action: {act}")

    if name == "writehub_resources":
        mod = load_optional_module("local_resources")
        if mod is None:
            return detached_receipt("local_resources")
        check_gpu = bool(args.get("check_gpu", True))
        return mod.probe_local_resources(home_dir=resolve_home_dir(), check_gpu=check_gpu)

    return dispatch_v6_tool(name, args, check_roots_fn=check_roots_fn, settings_fn=settings_fn)


__all__ = ["dispatch_v5_tool"]
