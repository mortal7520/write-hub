"""Workspace-confined batch audit & polish runner for directories and document streams."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..kernel.contracts import SCHEMA_VERSION, _load_overlay_ref
from ..kernel.fast_core import parse_doc
from ..kernel.polisher_core import polish_text
from ..kernel.registry import route_task
from .auditor import audit_batch_fast, run_unified_audit

MODULE_MANIFEST = {
    "id": "batch_runner",
    "slot": "surface",
    "version": "4.0.0",
    "capabilities": ["surface:run_batch"],
    "uses_slots": ["rewrite_llm"],
    "fallback": "single_doc_fallback",
}

_SKIP = frozenset({".git", "node_modules", "__pycache__", ".pytest_cache", "out", "dist", "build", ".venv", "venv", ".superpowers", ".mypy_cache", ".ruff_cache"})


def run_batch(
    directory: str | Path, *, action: str = "audit", domain_id: Optional[str] = None,
    mode: str = "balanced", pattern: str = "*.md", in_place: bool = False,
    evidence_text: str = "", max_files: int = 200,
    documents: Optional[Sequence[Tuple[str, str]]] = None,
) -> Dict[str, Any]:
    if (act := action.strip().lower()) not in ("audit", "polish"):
        raise ValueError(f"Unsupported batch action '{action}'. Use 'audit' or 'polish'.")
    items: List[Tuple[Optional[Path], str, str]] = []
    if documents is not None:
        items, base = [(None, str(n), str(t)) for n, t in documents[:max_files]], "memory_stream"
    else:
        rroot = Path(directory).resolve()
        if not rroot.is_dir():
            raise ValueError(f"Batch directory not found: {directory}")
        lim = max(1, min(2000, int(max_files)))

        def _safe_file(p: Path) -> Optional[Path]:
            if p.is_symlink():
                return None
            try:
                relp = p.relative_to(rroot)
            except ValueError:
                return None
            if any(sp in _SKIP for sp in relp.parts[:-1]):
                return None
            cur = rroot
            for part in relp.parts:
                cur = cur / part
                if cur.is_symlink():
                    return None
            try:
                rp = p.resolve()
            except OSError:
                return None
            return rp if rp.is_relative_to(rroot) and rp.is_file() else None

        for fp in sorted(rroot.rglob(pattern)):
            if (rp := _safe_file(fp)) is None:
                continue
            try:
                items.append((rp, rp.relative_to(rroot).as_posix(), rp.read_text(encoding="utf-8-sig")))
            except Exception as exc:
                items.append((rp, rp.relative_to(rroot).as_posix(), ""))
                _ = exc
            if len(items) >= lim:
                break
        base = str(rroot)
    res, ops, phs, ok_n, up_n, ov, pm = [], {}, {}, 0, 0, _load_overlay_ref(), {}
    for fp, rel, txt in items:
        ir = parse_doc(txt, bypass_cache=(documents is not None)) if act == "audit" else None
        ne = ir.paragraphs if ir is not None else [ln.strip() for ln in txt.splitlines() if ln.strip() and not ln.strip().startswith("#")]
        if ne and len(ne[0]) >= 12:
            ops.setdefault(ne[0][:32], []).append(rel)
        for p in ne:
            if len(p) >= 28:
                phs.setdefault(p, []).append(rel)
        dom = domain_id or route_task(txt[:1000] or rel)["domain_id"]
        if act == "audit":
            if not evidence_text and ir is not None:
                passed, reasons, fcnt = audit_batch_fast(txt, dom, overlay=ov, doc_ir=ir, pack_memo=pm)
                ok_n += int(passed)
                res.append({"file": rel, "domain_id": dom, "passed": passed, "blocking_count": len(reasons), "blocking_reasons": reasons[:5], "findings_count": fcnt})
            else:
                rep = run_unified_audit(txt, dom, evidence_text=evidence_text, overlay=ov, strict_provenance=True, doc_ir=ir, pack_memo=pm)
                ok_n += int(rep.passed)
                res.append({"file": rel, "domain_id": dom, "passed": rep.passed, "blocking_count": len(rep.blocking_reasons), "blocking_reasons": rep.blocking_reasons[:5], "findings_count": len(rep.lint.get("findings", [])) + len(rep.lint.get("plugin_findings", []))})
        else:
            pr = polish_text(txt, domain_id=dom, mode=mode)
            ch = pr["polished_text"] != txt
            if pr["invariants_verified"]:
                ok_n += 1
                if in_place and ch and fp is not None and not fp.is_symlink() and (wfp := fp.resolve()).is_relative_to(Path(base)):
                    wfp.write_text(pr["polished_text"], encoding="utf-8")
                    up_n += 1
            res.append({"file": rel, "domain_id": dom, "invariants_verified": pr["invariants_verified"], "changed": ch, "char_delta": pr["char_delta"], "fixes_count": len(pr["applied_fixes"])})
    return {
        "schema_version": SCHEMA_VERSION, "action": act, "directory": base,
        "files_processed": len(res), "files_passed": ok_n, "files_updated": up_n,
        "cross_file_duplicate_openers": [{"opener": k, "files": v} for k, v in ops.items() if len(v) > 1],
        "cross_file_duplicate_paragraphs": [{"para_sha": hashlib.blake2s(k.encode("utf-8", errors="replace"), digest_size=6).hexdigest(), "files": sorted(set(v))} for k, v in phs.items() if len(set(v)) > 1],
        "results": res,
    }


__all__ = ["MODULE_MANIFEST", "run_batch"]
