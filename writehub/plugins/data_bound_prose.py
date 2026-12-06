"""Data-bound living prose compiler (CSV/JSON/KV placeholders with SHA-256 drift verification)."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from ..kernel._cap_handlers import module_manifest

MODULE_MANIFEST = module_manifest("data_bound_prose", "plugin", fallback="static_prose_only")

_BIND_RE = re.compile(r"\{\{\s*(csv|json|kv)\s*:\s*([^#}\s]+)#([^}]+)\}\}")


def _resolve_confined(base_dir: Path, rel_path: str) -> Path:
    root = Path(base_dir).resolve()
    cand = (root / rel_path.strip()).resolve()
    if cand != root and root not in cand.parents:
        raise ValueError(f"Data binding path escapes base_dir: {rel_path}")
    if not cand.is_file():
        raise FileNotFoundError(f"Bound data file not found: {rel_path}")
    return cand


def _file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _query_csv(path: Path, expr: str) -> str:
    params = dict(kv.split("=", 1) for kv in expr.split(",") if "=" in kv)
    col = params.get("col", "").strip()
    if not col:
        raise ValueError(f"CSV binding missing col=: {expr}")
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise ValueError(f"CSV file is empty: {path.name}")
    if "where" in params and ":" in params["where"]:
        wk, wv = params["where"].split(":", 1)
        rows = [r for r in rows if str(r.get(wk.strip(), "")).strip() == wv.strip()]
    if not rows:
        raise ValueError(f"CSV filter matched 0 rows: {expr}")
    agg = params.get("agg", "").strip().lower()
    if agg:
        vals = [float(str(r[col]).strip().rstrip("%")) for r in rows if r.get(col) not in (None, "")]
        if agg == "count":
            return str(len(vals))
        if not vals:
            raise ValueError(f"No numeric values for agg={agg} in col={col}")
        if agg == "sum":
            return f"{sum(vals):g}"
        if agg == "mean":
            return f"{round(sum(vals) / len(vals), 3):g}"
        if agg == "min":
            return f"{min(vals):g}"
        if agg == "max":
            return f"{max(vals):g}"
        raise ValueError(f"Unsupported CSV agg: {agg}")
    idx = max(0, int(params.get("row", "0")))
    if idx >= len(rows):
        raise ValueError(f"CSV row {idx} out of range (rows={len(rows)})")
    if col not in rows[idx]:
        raise ValueError(f"CSV column '{col}' not found")
    return str(rows[idx][col]).strip()


def _query_json(path: Path, expr: str) -> str:
    cur: Any = json.loads(path.read_text(encoding="utf-8-sig"))
    for part in (p.strip() for p in expr.strip().split(".") if p.strip()):
        if isinstance(cur, list):
            cur = cur[int(part)]
        elif isinstance(cur, Mapping) and part in cur:
            cur = cur[part]
        else:
            raise ValueError(f"JSON key path '{expr}' failed at '{part}'")
    return json.dumps(cur, ensure_ascii=False) if isinstance(cur, (dict, list)) else str(cur)


def _query_kv(path: Path, expr: str) -> str:
    key = expr.strip()
    for ln in path.read_text(encoding="utf-8-sig").splitlines():
        st = ln.strip()
        if not st or st.startswith("#") or "=" not in st:
            continue
        k, v = st.split("=", 1)
        if k.strip() == key:
            return v.strip().strip('"').strip("'")
    raise ValueError(f"KV key '{key}' not found in {path.name}")


def compile_data_bound_prose(markdown_text: str, *, base_dir: Path, strict: bool = True) -> Dict[str, Any]:
    """Resolve {{csv:...}}, {{json:...}}, {{kv:...}} placeholders against local data files with SHA-256 receipts."""
    root = Path(base_dir).resolve()
    bindings: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []
    src = markdown_text or ""

    def _sub(m: re.Match[str]) -> str:
        kind, rel, expr = m.group(1).lower(), m.group(2).strip(), m.group(3).strip()
        line_no = src.count("\n", 0, m.start()) + 1
        try:
            fp = _resolve_confined(root, rel)
            val = _query_csv(fp, expr) if kind == "csv" else (_query_json(fp, expr) if kind == "json" else _query_kv(fp, expr))
            bindings.append({
                "placeholder": m.group(0),
                "kind": kind,
                "source_rel": fp.relative_to(root).as_posix(),
                "expr": expr,
                "value": val,
                "source_sha256": _file_sha(fp),
                "line": line_no,
            })
            return val
        except Exception as exc:
            errors.append({"placeholder": m.group(0), "line": line_no, "error": str(exc)})
            if strict:
                raise
            return m.group(0)

    rendered = _BIND_RE.sub(_sub, src)
    return {
        "ok": not errors,
        "passed": not errors,
        "bindings_count": len(bindings),
        "bindings": bindings,
        "errors": errors,
        "rendered_text": rendered,
    }


def check_bound_prose_drift(
    rendered_text: str,
    bindings_manifest: Sequence[Mapping[str, Any]],
    *,
    base_dir: Path,
) -> Dict[str, Any]:
    """Detect whether underlying bound CSV/JSON/KV data changed after the prose was compiled."""
    root = Path(base_dir).resolve()
    drifts: List[Dict[str, Any]] = []
    for b in bindings_manifest:
        rel = str(b.get("source_rel") or "")
        kind = str(b.get("kind") or "")
        expr = str(b.get("expr") or "")
        old_val = str(b.get("value") or "")
        try:
            fp = _resolve_confined(root, rel)
            new_val = _query_csv(fp, expr) if kind == "csv" else (_query_json(fp, expr) if kind == "json" else _query_kv(fp, expr))
            if new_val != old_val:
                drifts.append({
                    "code": "data-binding-value-drift",
                    "severity": "blocking",
                    "source_rel": rel,
                    "expr": expr,
                    "bound_value": old_val,
                    "live_value": new_val,
                    "message": f"Bound data `{rel}#{expr}` changed from '{old_val}' to '{new_val}'.",
                })
            elif old_val and old_val not in rendered_text:
                drifts.append({
                    "code": "data-binding-missing-in-prose",
                    "severity": "review_required",
                    "source_rel": rel,
                    "expr": expr,
                    "bound_value": old_val,
                    "message": f"Compiled prose no longer contains bound value '{old_val}' from `{rel}#{expr}`.",
                })
        except Exception as exc:
            drifts.append({"code": "data-binding-source-error", "severity": "blocking", "source_rel": rel, "message": str(exc)})
    return {"ok": True, "passed": not drifts, "checked": len(bindings_manifest), "drifts": drifts}


__all__ = ["MODULE_MANIFEST", "check_bound_prose_drift", "compile_data_bound_prose"]
