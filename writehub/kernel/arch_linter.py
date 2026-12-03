"""Zero-dep AST import DAG linter, LOC/except guard, SPDX & SQLite authorizer gate."""

from __future__ import annotations

import ast
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from .fast_core import repo_root

SURFACE_EXPOSURE_MATRIX: Dict[str, Dict[str, bool]] = {
    "arch-audit": {"cli": True, "http": True, "mcp_allowed": False},
    "eval": {"cli": True, "http": True, "mcp_allowed": False},
    "profile": {"cli": True, "http": True, "mcp_allowed": False},
    "review-pack": {"cli": True, "http": True, "mcp_allowed": False},
    "upgrade-check": {"cli": True, "http": True, "mcp_allowed": False},
    "bootstrap": {"cli": True, "http": True, "mcp_allowed": False},
    "evolve": {"cli": True, "http": True, "mcp_allowed": False},
}

_FORBIDDEN_LIC_PREFIXES = ("G" + "PL", "AG" + "PL", "LG" + "PL", "SS" + "PL")
_SLOTS = ("plugins", "renderers", "adapters", "surfaces")
_KNOWN_TABLES = (
    "audit_runs", "evidence_ledgers", "learned_diff_rules", "handoff_receipts",
    "voice_profiles", "writing_memories", "writing_memories_fts", "edit_diff_events",
    "writing_projects", "otlp_spans", "calibration_specs", "research_dossiers",
    "verified_citations", "pua_checkpoints", "telemetry_events",
)


def _resolve_import_target(rel_parts: Tuple[str, ...], module: Optional[str], level: int) -> str:
    if level == 0:
        return module or ""
    pkg_parts = list(rel_parts[:-1])
    up = level - 1
    if up > len(pkg_parts):
        return ""
    base = pkg_parts[: len(pkg_parts) - up]
    return ".".join(base + ([module] if module else []))


def _classify_layer(mod_name: str) -> Tuple[str, str]:
    parts = mod_name.split(".")
    if len(parts) < 2 or parts[0] != "writehub":
        return ("external", "")
    layer = parts[1]
    if layer in ("kernel", *_SLOTS):
        unit = parts[2] if len(parts) >= 3 else ""
        return (layer, unit)
    return ("legacy_shim", layer)


def _check_import_edge(rel: str, src_layer: str, src_unit: str, target_mod: str, lineno: int, violations: List[Dict[str, Any]]) -> None:
    if not target_mod.startswith("writehub"):
        return
    dst_layer, dst_unit = _classify_layer(target_mod)
    if dst_layer == "external" or target_mod in ("writehub", "writehub.__version__", "writehub.LEGACY_MODULE_MAP"):
        return
    if src_layer == "kernel" and dst_layer != "kernel":
        violations.append({"code": "layer-dag-violation", "file": rel, "line": lineno, "detail": f"kernel imports {target_mod}"})
    elif src_layer in ("plugins", "renderers", "adapters"):
        if dst_layer == "kernel":
            return
        if dst_layer == src_layer and dst_unit == src_unit and src_unit:
            return
        violations.append({"code": "cross-slot-import", "file": rel, "line": lineno, "detail": f"{src_layer}/{src_unit} imports {target_mod}"})
    elif src_layer == "surfaces" and dst_layer == "legacy_shim":
        violations.append({"code": "legacy-shim-in-surface", "file": rel, "line": lineno, "detail": f"surface uses legacy shim {target_mod}"})


def verify_table_ownership(
    *, owned_tables: Sequence[str], read_grants: Sequence[str], sql_statements: Sequence[str],
) -> Dict[str, Any]:
    owned: Set[str] = {str(t) for t in owned_tables}
    readable: Set[str] = owned | {str(t) for t in read_grants}
    violations: List[Dict[str, Any]] = []
    conn = sqlite3.connect(":memory:")
    try:
        for tbl in set(_KNOWN_TABLES) | readable:
            if not tbl.endswith("_fts"):
                conn.execute(f"CREATE TABLE IF NOT EXISTS {tbl} (id TEXT PRIMARY KEY, v TEXT);")

        def _auth(action: int, arg1: Optional[str], arg2: Optional[str], dbname: Optional[str], source: Optional[str]) -> int:
            _ = (dbname, source)
            tbl = arg1 if action in (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE, sqlite3.SQLITE_READ) else arg2
            if not tbl or tbl.startswith("sqlite_"):
                return sqlite3.SQLITE_OK
            if action in (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE) and tbl not in owned:
                violations.append({"code": "unauthorized-table-write", "table": tbl, "action": action})
                return sqlite3.SQLITE_DENY
            if action == sqlite3.SQLITE_READ and tbl not in readable:
                violations.append({"code": "unauthorized-table-read", "table": tbl, "action": action})
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        conn.set_authorizer(_auth)
        for sql in sql_statements:
            try:
                conn.execute(f"EXPLAIN {sql}")
            except sqlite3.DatabaseError as exc:
                if not violations:
                    violations.append({"code": "sql-authorizer-denied", "detail": str(exc)})
    finally:
        conn.close()
    return {"passed": not violations, "violations": violations}


def _audit_manifest(root: Path, violations: List[Dict[str, Any]]) -> None:
    mpath = root / "modules.json"
    if not mpath.is_file():
        return
    try:
        data = json.loads(mpath.read_text(encoding="utf-8"))
    except Exception as exc:
        violations.append({"code": "invalid-modules-json", "file": "modules.json", "line": 1, "detail": str(exc)})
        return
    for tb in data.get("tombstones") or ():
        if not isinstance(tb, Mapping):
            continue
        if tb.get("kind") == "forbidden_path" and (rel := str(tb.get("path", ""))) and (root / rel).exists():
            violations.append({"code": "tombstone-violation", "file": rel, "line": 1, "detail": f"Tombstoned path exists: {rel}"})
        elif tb.get("kind") == "forbidden_symbol" and (sym := str(tb.get("symbol", ""))) and (wh := root / "writehub").is_dir():
            for fp in sorted(wh.rglob("*.py")):
                if "__pycache__" not in fp.parts and fp.name != "arch_linter.py" and sym in fp.read_text(encoding="utf-8"):
                    violations.append({"code": "tombstone-violation", "file": fp.relative_to(root).as_posix(), "line": 1, "detail": f"Tombstoned symbol: {sym}"})
    declared_ids: Set[str] = set()
    for m in data.get("modules") or ():
        if not isinstance(m, Mapping):
            continue
        mid = str(m.get("id", ""))
        declared_ids.add(mid)
        lic = str((m.get("upstream") or {}).get("license", "")).upper()
        if any(lic.startswith(pfx) or f"-{pfx}" in lic for pfx in _FORBIDDEN_LIC_PREFIXES):
            violations.append({"code": "forbidden-license", "file": "modules.json", "line": 1, "detail": f"{mid}: {lic}"})
    for subdir in _SLOTS:
        sdir = root / "writehub" / subdir
        if not sdir.is_dir():
            continue
        for entry in sorted(sdir.iterdir(), key=lambda p: p.name):
            if entry.name.startswith("_") or entry.name == "__pycache__":
                continue
            eid = entry.stem if (entry.is_file() and entry.suffix == ".py") else (entry.name if (entry / "__init__.py").is_file() else "")
            if eid and eid not in declared_ids:
                violations.append({"code": "undeclared-slot-module", "file": f"writehub/{subdir}/{entry.name}", "line": 1, "detail": f"{eid} missing from modules.json"})


def audit_architecture(repo_root_dir: Optional[Path] = None, *, strict: bool = True, max_loc: int = 400) -> Dict[str, Any]:
    root = (Path(repo_root_dir) if repo_root_dir is not None else repo_root()).resolve()
    wh = root / "writehub"
    violations: List[Dict[str, Any]] = []
    files_checked, max_lines = 0, 0
    if wh.is_dir():
        for fp in sorted(wh.rglob("*.py")):
            if "__pycache__" in fp.parts:
                continue
            files_checked += 1
            rel_parts = fp.relative_to(root).parts
            rel = "/".join(rel_parts)
            src = fp.read_text(encoding="utf-8")
            nlines = len(src.splitlines())
            max_lines = max(max_lines, nlines)
            if nlines > max_loc:
                violations.append({"code": "file-exceeds-loc-cap", "file": rel, "line": max_loc + 1, "detail": f"{nlines} > {max_loc}"})
            try:
                tree = ast.parse(src, filename=rel)
            except SyntaxError as exc:
                violations.append({"code": "syntax-error", "file": rel, "line": exc.lineno or 1, "detail": str(exc)})
                continue
            if strict and ast.get_docstring(tree) is None:
                violations.append({"code": "missing-docstring", "file": rel, "line": 1, "detail": "Module docstring required"})
            src_layer = rel_parts[1] if len(rel_parts) >= 3 else "root"
            src_unit = (fp.stem if len(rel_parts) == 3 else rel_parts[2]) if src_layer in ("kernel", *_SLOTS) else ""
            for node in ast.walk(tree):
                if isinstance(node, ast.ExceptHandler):
                    if node.type is None or (len(node.body) == 1 and isinstance(node.body[0], ast.Pass)):
                        violations.append({"code": "silent-bare-except", "file": rel, "line": node.lineno, "detail": "Bare except or silent pass"})
                elif isinstance(node, ast.FormattedValue) and sys.version_info >= (3, 12):
                    seg = ast.get_source_segment(src, node) or ""
                    if "\\" in seg:
                        violations.append({"code": "py310-fstring-backslash", "file": rel, "line": node.lineno, "detail": seg[:60]})
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        _check_import_edge(rel, src_layer, src_unit, alias.name, node.lineno, violations)
                elif isinstance(node, ast.ImportFrom):
                    tgt = _resolve_import_target(rel_parts, node.module, node.level or 0)
                    _check_import_edge(rel, src_layer, src_unit, tgt, node.lineno, violations)
                    if tgt in ("writehub", *(f"writehub.{s}" for s in ("kernel", *_SLOTS))):
                        for alias in node.names:
                            if alias.name != "*":
                                _check_import_edge(rel, src_layer, src_unit, f"{tgt}.{alias.name}", node.lineno, violations)
                elif isinstance(node, ast.Call):
                    fn_name = node.func.id if isinstance(node.func, ast.Name) else (node.func.attr if isinstance(node.func, ast.Attribute) else "")
                    if fn_name in ("import_module", "__import__") and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                        _check_import_edge(rel, src_layer, src_unit, node.args[0].value, node.lineno, violations)
    _audit_manifest(root, violations)
    if root == repo_root().resolve() and (root / "writehub" / "surfaces" / "_mcp_schemas.py").is_file():
        mcp_txt = (root / "writehub" / "surfaces" / "_mcp_schemas.py").read_text(encoding="utf-8")
        for cmd, policy in SURFACE_EXPOSURE_MATRIX.items():
            if not policy["mcp_allowed"] and f"writehub_{cmd.replace('-', '_')}" in mcp_txt:
                violations.append({"code": "surface-exposure-violation", "file": "writehub/surfaces/_mcp_schemas.py", "line": 1, "detail": f"CLI-only governance command {cmd} exposed in MCP"})
    return {"ok": not violations, "passed": not violations, "strict": strict, "files_checked": files_checked, "max_file_lines": max_lines, "violations_count": len(violations), "violations": violations}


__all__ = ["SURFACE_EXPOSURE_MATRIX", "audit_architecture", "verify_table_ownership"]
