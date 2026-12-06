"""HTTP v5.0 handlers for /api/resources, /api/playbook, /api/despin, /api/redline, /api/epub, /api/kb, /api/wal, /api/fidelity & /api/export."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Mapping, Optional

from ..kernel.contracts import load_local_overlay, repo_root
from ..kernel.module_bus import detached_receipt, load_optional_module, resolve_home_dir
from ..kernel.store import WriteHubStore
from ._http_v6 import handle_v6_post


def _safe_dir(raw: str, err_msg: str) -> Path:
    tgt = Path(raw).resolve()
    cwd, home = Path.cwd().resolve(), Path.home().resolve()
    ov = load_local_overlay()
    extra = [Path(str(r)).resolve() for r in (ov.get("allowed_workspace_roots") or ()) if str(r).strip()]
    allowed = [repo_root().resolve(), resolve_home_dir().resolve(), *extra]
    if cwd != home and cwd.parent != cwd:
        allowed.append(cwd)
    if not any(tgt == rt or tgt.is_relative_to(rt) for rt in allowed):
        raise ValueError(err_msg)
    return tgt


def handle_v5_get(path: str, qs: Mapping[str, Any], _store: Optional[WriteHubStore]) -> Optional[Dict[str, Any]]:
    if path == "/api/resources":
        mod = load_optional_module("local_resources")
        if mod is None:
            return detached_receipt("local_resources")
        no_gpu = str((qs.get("gpu") or ["1"])[0]).strip() == "0"
        return mod.probe_local_resources(home_dir=resolve_home_dir(), check_gpu=not no_gpu)
    return None


def handle_v5_post(path: str, body: Mapping[str, Any], _store: Optional[WriteHubStore]) -> Optional[Dict[str, Any]]:
    if path == "/api/playbook":
        mod = load_optional_module("editorial_playbooks")
        if mod is None:
            return detached_receipt("editorial_playbooks")
        pb = str(body.get("playbook") or body.get("playbook_id") or "amazon_prfaq").strip()
        txt = str(body.get("text") or "")
        spec = body.get("spec") if isinstance(body.get("spec"), Mapping) else None
        return mod.run_editorial_playbook(txt, pb, spec=spec)

    if path == "/api/despin":
        mod = load_optional_module("editorial_playbooks")
        if mod is None:
            return detached_receipt("editorial_playbooks")
        return mod.analyze_de_spin(str(body.get("text") or body.get("incoming_text") or ""))

    if path == "/api/redline":
        mod = load_optional_module("docx_native")
        if mod is None:
            return detached_receipt("docx_native")
        orig = str(body.get("original_text") or "")
        rev = body.get("revised_text")
        rev_s = str(rev) if rev is not None else None
        edits = body.get("edits") if isinstance(body.get("edits"), list) else ()
        comments = body.get("comments") if isinstance(body.get("comments"), list) else ()
        author = str(body.get("author") or "WriteHub Editor")
        return mod.render_redline_docx(orig, rev_s, edits=edits, comments=comments, author=author)

    if path == "/api/epub":
        mod = load_optional_module("epub_native")
        if mod is None:
            return detached_receipt("epub_native")
        title = str(body.get("title") or "Untitled")
        md = str(body.get("markdown") or body.get("text") or "")
        author = str(body.get("author") or "Author")
        lang = str(body.get("language") or "zh-CN")
        return mod.compile_epub3(md, title=title, author=author, language=lang)

    if path == "/api/kb":
        mod = load_optional_module("local_kb")
        if mod is None:
            return detached_receipt("local_kb")
        act = str(body.get("action") or "lint").strip().lower()
        raw_kb = str(body.get("kb_dir") or "").strip()
        if not raw_kb and body.get("use_default_kb"):
            raw_kb = str(resolve_home_dir() / "local" / "kb")
        kb_dir = _safe_dir(raw_kb or ".", "kb_dir outside allowed workspace roots.")
        if act == "ingest":
            return mod.ingest_source(
                kb_dir,
                title=str(body.get("title") or "Untitled Note"),
                content=str(body.get("content") or body.get("text") or ""),
                source_url=str(body.get("source_url") or ""),
                tags=tuple(str(t) for t in (body.get("tags") or ()) if str(t).strip()),
            )
        if act == "query":
            return mod.query_kb(kb_dir, str(body.get("query") or ""), limit=int(body.get("limit") or 5))
        if act == "lint":
            return mod.lint_kb(kb_dir)
        if act == "expand":
            return mod.expand_partials(str(body.get("text") or ""), kb_dir)
        if act == "bundle":
            rels = [str(x) for x in (body.get("rel_paths") or ()) if str(x).strip()]
            return mod.build_closed_evidence_bundle(kb_dir, rels)
        if act == "drift":
            return mod.check_docs_drift(kb_dir)
        raise ValueError(f"Unsupported kb action: {act}")

    if path == "/api/wal":
        mod = load_optional_module("local_resources")
        if mod is None:
            return detached_receipt("local_resources")
        act = str(body.get("action") or "summarize").strip().lower()
        data_dir = _safe_dir(str(body.get("data_dir") or (resolve_home_dir() / "data")), "data_dir outside allowed roots.")
        if act == "record":
            return mod.TelemetryWAL(data_dir).record_outcome(
                piece_id=str(body.get("piece_id") or "piece"),
                domain_id=str(body.get("domain_id") or "general_prose_biz"),
                channel=str(body.get("channel") or "general"),
                verdict=str(body.get("verdict") or "keep"),
                metrics=body.get("metrics") if isinstance(body.get("metrics"), Mapping) else {},
                lesson=str(body.get("lesson") or ""),
            )
        if act == "summarize":
            return mod.TelemetryWAL(data_dir).summarize(
                domain_id=str(body.get("domain_id") or "").strip() or None,
                limit=int(body.get("limit") or 12),
            )
        if act == "authorship_record":
            return mod.AuthorshipTrail(data_dir).record_event(
                doc_id=str(body.get("doc_id") or "doc"),
                actor=str(body.get("actor") or "human"),
                text_snapshot=str(body.get("text") or body.get("text_snapshot") or ""),
                note=str(body.get("note") or ""),
            )
        if act == "authorship_verify":
            return mod.AuthorshipTrail(data_dir).verify_chain(str(body.get("doc_id") or "doc"))
        raise ValueError(f"Unsupported wal action: {act}")

    if path == "/api/fidelity":
        mod = load_optional_module("local_resources")
        if mod is None:
            return detached_receipt("local_resources")
        sums = body.get("summaries")
        if isinstance(sums, str):
            sums = [sums]
        elif not isinstance(sums, list):
            sums = [str(body.get("summary_text") or "")]
        return mod.summary_fidelity_check(str(body.get("source_text") or ""), [str(x) for x in sums])

    if path == "/api/export":
        mod = load_optional_module("pro_exports")
        if mod is None:
            return detached_receipt("pro_exports")
        fmt = str(body.get("format") or "feishu_tsv").strip().lower()
        txt = str(body.get("text") or body.get("markdown") or "")
        if fmt == "feishu_tsv":
            return mod.export_feishu_tsv(txt)
        if fmt == "cf_html":
            return {"ok": True, "cf_html": mod.build_cf_html_payload(txt)}
        if fmt == "llms_bundle":
            return mod.compile_llms_bundle(txt, project_name=str(body.get("title") or "Project"), base_url=str(body.get("base_url") or ""))
        if fmt == "segment_manifest":
            return mod.build_unified_segment_manifest(txt)
        raise ValueError(f"Unsupported export format: {fmt}")

    return handle_v6_post(path, body, safe_dir_fn=_safe_dir)


__all__ = ["handle_v5_get", "handle_v5_post"]
