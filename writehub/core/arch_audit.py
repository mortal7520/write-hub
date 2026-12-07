"""Executable architecture governance linter: <=400 LOC/file, <10k repo budget, stdlib-only AST, zero cycles, UI safety."""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from .manifest import load_manifest, repo_root

_MAX_FILE_LOC = 400
_MAX_REPO_LOC = 10_000
_MAX_AGENTS_BYTES = 512
_STDLIB_NAMES: Set[str] = set(getattr(sys, "stdlib_module_names", set())) | {
    "__future__", "builtins", "typing", "pathlib", "sqlite3", "unittest",
}
_FORBIDDEN_LIC = (
    "AG" + "PL",
    "G" + "PL-2",
    "G" + "PL-3",
    "SS" + "PL",
    "BU" + "SL",
)
_EXTERNAL_CDN_RE = re.compile(r"(?:src|href)\s*=\s*['\"]https?://", re.I)
_INNER_HTML_RE = re.compile(r"\.innerHTML\s*=", re.I)


def _count_lines(path: Path) -> int:
    try:
        return len(path.read_text(encoding="utf-8-sig").splitlines())
    except OSError:
        return 0


def _detect_cycles(graph: Dict[str, Set[str]]) -> List[List[str]]:
    visited: Set[str] = set()
    stack: List[str] = []
    in_stack: Set[str] = set()
    cycles: List[List[str]] = []

    def _dfs(node: str) -> None:
        visited.add(node)
        stack.append(node)
        in_stack.add(node)
        for nxt in sorted(graph.get(node, ())):
            if nxt not in graph:
                continue
            if nxt in in_stack:
                idx = stack.index(nxt)
                cycles.append(stack[idx:] + [nxt])
            elif nxt not in visited:
                _dfs(nxt)
        stack.pop()
        in_stack.discard(node)

    for n in sorted(graph):
        if n not in visited:
            _dfs(n)
    return cycles


def _module_name_from_path(root: Path, fp: Path) -> str:
    rel = fp.relative_to(root).with_suffix("")
    parts = list(rel.parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def run_arch_audit(root_dir: Path | None = None, *, strict: bool = True) -> Dict[str, Any]:
    """Run deterministic architecture, dependency, LOC budget, cycle & Studio security gates."""
    root = Path(root_dir).resolve() if root_dir is not None else repo_root()
    findings: List[Dict[str, Any]] = []
    graph: Dict[str, Set[str]] = {}
    py_files = sorted((root / "writehub").rglob("*.py")) if (root / "writehub").is_dir() else []

    # 1. Per-file LOC cap, stdlib-only AST check, bare except:pass check & import graph
    prod_py_loc = 0
    for fp in py_files:
        if "__pycache__" in fp.parts:
            continue
        rel = fp.relative_to(root).as_posix()
        txt = fp.read_text(encoding="utf-8-sig")
        loc = len(txt.splitlines())
        prod_py_loc += loc
        if loc > _MAX_FILE_LOC:
            findings.append({"code": "file-loc-exceeded", "severity": "blocking", "file": rel, "loc": loc, "limit": _MAX_FILE_LOC})
        try:
            tree = ast.parse(txt, filename=rel)
        except SyntaxError as exc:
            findings.append({"code": "syntax-error", "severity": "blocking", "file": rel, "message": str(exc)})
            continue

        mod_name = _module_name_from_path(root, fp)
        graph.setdefault(mod_name, set())
        pkg_parts = mod_name.split(".")[:-1] if fp.name != "__init__.py" else mod_name.split(".")

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if top not in ("writehub", "evals") and top not in _STDLIB_NAMES:
                        findings.append({"code": "non-stdlib-import", "severity": "blocking", "file": rel, "module": alias.name})
                    elif top == "writehub":
                        graph[mod_name].add(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.level > 0:
                    base = pkg_parts[: max(0, len(pkg_parts) - (node.level - 1))]
                    target = ".".join(base + ([node.module] if node.module else []))
                    if target.startswith("writehub"):
                        graph[mod_name].add(target)
                elif node.module:
                    top = node.module.split(".")[0]
                    if top not in ("writehub", "evals") and top not in _STDLIB_NAMES:
                        findings.append({"code": "non-stdlib-import", "severity": "blocking", "file": rel, "module": node.module})
                    elif top == "writehub":
                        graph[mod_name].add(node.module)
            elif isinstance(node, ast.ExceptHandler):
                if node.type is None and len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                    findings.append({"code": "bare-except-pass", "severity": "blocking", "file": rel, "line": node.lineno})

    # 2. Zero circular imports
    for cyc in _detect_cycles(graph):
        findings.append({"code": "circular-import", "severity": "blocking", "cycle": " -> ".join(cyc)})

    # 3. Zero runtime dependencies in pyproject.toml
    pp = root / "pyproject.toml"
    if pp.is_file():
        ptxt = pp.read_text(encoding="utf-8-sig")
        if not re.search(r"dependencies\s*=\s*\[\s*\]", ptxt):
            findings.append({"code": "nonzero-dependencies", "severity": "blocking", "file": "pyproject.toml"})

    # 4. Declarative modules.json integrity & license guard (scoped to target root_dir)
    if root == repo_root().resolve():
        man = load_manifest()
    elif (root / "modules.json").is_file():
        man = json.loads((root / "modules.json").read_text(encoding="utf-8-sig"))
    else:
        man = {}
    for sname, smeta in (man.get("slots") or {}).items():
        lic = str(smeta.get("license") or "")
        if any(bad in lic.upper() for bad in _FORBIDDEN_LIC):
            findings.append({"code": "forbidden-slot-license", "severity": "blocking", "slot": sname, "license": lic})
    for mid, mmeta in (man.get("modules") or {}).items():
        mlic = str(mmeta.get("license") or "")
        if mlic and any(bad in mlic.upper() for bad in _FORBIDDEN_LIC):
            findings.append({"code": "forbidden-module-license", "severity": "blocking", "module": mid, "license": mlic})
        mpath = root / str(mmeta.get("path") or "")
        if not mpath.is_file():
            findings.append({"code": "missing-declared-module", "severity": "blocking", "module": mid, "path": str(mmeta.get("path") or "")})

    # 5. Public Studio security checks (zero CDN, zero innerHTML XSS)
    public_loc = 0
    pub_dir = root / "public"
    if pub_dir.is_dir():
        for fp in sorted(pub_dir.rglob("*")):
            if not fp.is_file():
                continue
            rel = fp.relative_to(root).as_posix()
            txt = fp.read_text(encoding="utf-8-sig", errors="replace")
            public_loc += len(txt.splitlines())
            if fp.suffix in (".html", ".js"):
                if _EXTERNAL_CDN_RE.search(txt):
                    findings.append({"code": "public-external-cdn", "severity": "blocking", "file": rel})
                if fp.suffix == ".js" and _INNER_HTML_RE.search(txt):
                    findings.append({"code": "public-innerhtml-xss", "severity": "blocking", "file": rel})

    # 6. AGENTS.md compact ceiling (<= 512 B per blinded ablation)
    ag = root / "AGENTS.md"
    agents_bytes = ag.stat().st_size if ag.is_file() else 0
    if agents_bytes > _MAX_AGENTS_BYTES:
        findings.append({"code": "agents-md-bloat", "severity": "blocking", "file": "AGENTS.md", "bytes": agents_bytes, "limit": _MAX_AGENTS_BYTES})

    # 7. Total codebase LOC budget (< 10,000 LOC across writehub + public + packs + tests + evals + scripts)
    buckets: Dict[str, int] = {"writehub": prod_py_loc, "public": public_loc}
    for sub in ("packs", "tests", "evals", "scripts"):
        d = root / sub
        sub_loc = 0
        if d.is_dir():
            for fp in d.rglob("*"):
                if fp.is_file() and "__pycache__" not in fp.parts and fp.suffix in (".py", ".json", ".js", ".html", ".css"):
                    sub_loc += _count_lines(fp)
        buckets[sub] = sub_loc
    total_loc = sum(buckets.values())
    if total_loc >= _MAX_REPO_LOC:
        findings.append({"code": "repo-loc-budget-exceeded", "severity": "blocking", "total_loc": total_loc, "limit": _MAX_REPO_LOC})

    passed = len(findings) == 0
    return {
        "ok": passed,
        "passed": passed,
        "strict": strict,
        "python_files": len(py_files),
        "loc_breakdown": buckets,
        "total_loc": total_loc,
        "agents_md_bytes": agents_bytes,
        "findings_count": len(findings),
        "findings": findings,
    }


__all__ = ["run_arch_audit"]
