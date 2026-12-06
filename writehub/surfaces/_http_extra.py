"""HTTP helper handlers for <2ms /api/hook, /api/span-apply, /api/bootstrap & /api/evolve."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Mapping, Optional

from .. import __version__
from ..kernel.contracts import discover_plugins, load_local_overlay, repo_root
from ..kernel.module_bus import invoke_capability, load_optional_module
from ..kernel.registry import list_domains, route_task
from ..kernel.rule_engine import lint_text
from ..kernel.store import WriteHubStore
from .bootstrap import bootstrap_from_corpus, evolve_local_blueprints
from .recipes import list_recipes


def handle_extra_post(path: str, body: Mapping[str, Any], store: Optional[WriteHubStore]) -> Optional[Dict[str, Any]]:
    if path == "/api/hook":
        ev = str(body.get("event") or "post-tool-use").strip().lower()
        if ev == "session-start":
            stats = store.stats() if store is not None else {"learned_diff_rules": 0, "active_memories": 0}
            ov = load_local_overlay()
            msg = (
                f"[WriteHub v{__version__} Brief] {len(list_domains())} domains | "
                f"{sum(1 for p in discover_plugins() if p.loaded)} plugins | {len(list_recipes())} recipes | "
                f"Learned={stats.get('learned_diff_rules', 0)} Memories={stats.get('active_memories', 0)} | "
                f":5292=UP | Overlay={'on' if ov.get('loaded_from') else 'off'}"
            )
            return {"ok": True, "event": ev, "message": msg}
        if ev == "stop":
            aw = (
                invoke_capability("preference_learner:ingest_anchor_wheel", {"store": store}, fallback_fn=lambda: {"found": False, "new_events": 0})["result"]
                if store is not None
                else {"found": False, "new_events": 0}
            )
            return {"ok": True, "event": ev, "message": "", "anchor_wheel": aw}
        txt = str(body.get("content") or body.get("text") or "")
        fp_name = str(body.get("file_name") or body.get("file_path") or "draft.md")
        if not txt.strip():
            return {"ok": True, "event": ev, "message": ""}
        dom = str(body.get("domain_id") or route_task(txt[:800] or fp_name)["domain_id"])
        lr = lint_text(txt[:25000], dom)
        vg = invoke_capability("vitality_guard:audit", {"text": txt[:25000], "domain_id": dom}, fallback_fn=lambda: {"findings": []})["result"]
        blk = [f.rule_id for f in lr.findings if f.severity == "blocking"][:3]
        vit = [f["rule_id"] for f in (vg.get("findings") or ()) if f.get("severity") == "review_required"][:2]
        tags = blk + vit
        msg = f"[WriteHub v{__version__} Gate] {Path(fp_name).name} ({dom}): {', '.join(tags)}" if tags else ""
        return {"ok": True, "event": ev, "domain_id": dom, "blocking": blk, "vitality_hints": vit, "message": msg}

    if path == "/api/span-apply":
        sl = load_optional_module("span_lock")
        if sl is None:
            return {"ok": False, "status": "module_detached", "module_id": "span_lock"}
        src = str(body.get("source_text") or body.get("text") or "")
        edits = body.get("edits", [])
        prot = body.get("protected_spans", [])
        if not isinstance(edits, list) or not all(isinstance(edit, Mapping) for edit in edits):
            raise ValueError("edits must be an array of objects.")
        if not isinstance(prot, list) or not all(isinstance(span, Mapping) for span in prot):
            raise ValueError("protected_spans must be an array of objects.")
        res = sl.reconcile_span_edits(src, edits, protected_spans=prot, raise_on_conflict=False)
        return {"ok": bool(res.get("passed")), **res}

    if path == "/api/bootstrap":
        raw_dir = str(body.get("corpus_dir") or ".")
        tgt = Path(raw_dir).resolve()
        cwd, home = Path.cwd().resolve(), Path.home().resolve()
        allowed = [repo_root().resolve()] + ([cwd] if (cwd != home and cwd.parent != cwd) else [])
        if not any(tgt == rt or tgt.is_relative_to(rt) for rt in allowed):
            raise ValueError("Bootstrap corpus_dir outside allowed workspace roots.")
        return bootstrap_from_corpus(tgt, domain_id=body.get("domain_id"), store=store, max_files=int(body.get("max_files", 80) or 80))

    if path == "/api/evolve":
        dom = str(body.get("domain_id") or "general_prose_biz")
        return evolve_local_blueprints(dom, store=store)

    if path == "/api/learned-rules":
        if store is None:
            return {"ok": True, "count": 0, "rules": [], "note": "ephemeral mode"}
        act = str(body.get("action") or "list").strip().lower()
        if act == "delete":
            rk = str(body.get("rule_key") or "").strip()
            return {"ok": True, "deleted": store.delete_learned_rule(rk), "rule_key": rk}
        dom = str(body.get("domain_id") or "").strip() or None
        rules = store.list_learned_rules(domain_id=dom, limit=int(body.get("limit", 40) or 40))
        return {"ok": True, "count": len(rules), "rules": rules}

    return None


__all__ = ["handle_extra_post"]
