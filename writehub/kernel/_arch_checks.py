"""Executable enforcement checks converted from agent-facing prose (stdlib, cycles, UI, hygiene)."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Set

_FORBIDDEN_LIC_RE = re.compile(r"\b(?:" + "|".join(("AG" + "PL", "LG" + "PL", "G" + "PL", "SS" + "PL", "BU" + "SL")) + r")\b", re.I)
_EXT_CDN_HTML_RE = re.compile(r"<(?:script|link)\b[^>]+(?:src|href)\s*=\s*[\"'](?:https?:)?//", re.I)
_EXT_CDN_CSS_RE = re.compile(r"@import\s+(?:url\s*\(\s*)?[\"']?(?:https?:)?//|url\s*\(\s*[\"']?(?:https?:)?//", re.I)
_INLINE_STYLE_RE = re.compile(r"<[a-zA-Z][^>]*\sstyle\s*=", re.I)
_PURPLE_GRAD_RE = re.compile(
    r"(?:linear|radial|conic)-gradient\s*\([^)]*(?:purple|violet|indigo|magenta|fuchsia|#[6-9a-f][0-4][0-9a-f]{2}[8-9a-f][0-9a-f]|rgb\(\s*(?:1[0-9]{2}|[6-9]\d)\s*,\s*[0-6]\d\s*,\s*(?:1[5-9]\d|2[0-5]\d))",
    re.I,
)
_STDLIB_NAMES: Set[str] = set(getattr(sys, "stdlib_module_names", ())) | set(sys.builtin_module_names) | {"__future__"}
_WORKSPACES = ("ws-studio", "ws-polish", "ws-audit", "ws-derive", "ws-voice", "ws-recipes")
_BROADSHEET_TOKENS = ("--c0", "--c1", "--c4", "--c9", "--ok", "--wn", "--bd")


def check_stdlib_only(rel: str, root_mod: str, lineno: int, violations: List[Dict[str, Any]]) -> None:
    top = root_mod.split(".", 1)[0]
    if not top or top in ("writehub", "evals") or top in _STDLIB_NAMES:
        return
    violations.append({"code": "third-party-import", "file": rel, "line": lineno, "detail": f"Non-stdlib import '{top}'"})


def audit_pyproject_and_license(root: Path, violations: List[Dict[str, Any]]) -> None:
    pp = root / "pyproject.toml"
    if pp.is_file():
        txt = pp.read_text(encoding="utf-8")
        m_dep = re.search(r"(?m)^dependencies\s*=\s*\[(.*?)\]", txt, re.DOTALL)
        if m_dep is not None and m_dep.group(1).strip():
            violations.append({"code": "non-empty-runtime-deps", "file": "pyproject.toml", "line": 1, "detail": m_dep.group(1).strip()[:80]})
        if _FORBIDDEN_LIC_RE.search(txt):
            violations.append({"code": "forbidden-license", "file": "pyproject.toml", "line": 1, "detail": "Forbidden copyleft license in pyproject.toml"})
    lic = root / "LICENSE"
    if lic.is_file() and _FORBIDDEN_LIC_RE.search(lic.read_text(encoding="utf-8", errors="replace")):
        violations.append({"code": "forbidden-license", "file": "LICENSE", "line": 1, "detail": "Forbidden copyleft license in LICENSE"})


def audit_import_cycles(graph: Mapping[str, Set[str]], violations: List[Dict[str, Any]]) -> None:
    state: Dict[str, int] = {}
    stack: List[str] = []
    reported: Set[str] = set()

    def _dfs(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for nxt in sorted(graph.get(node, ())):
            if nxt not in graph:
                continue
            st = state.get(nxt, 0)
            if st == 1:
                idx = stack.index(nxt)
                cyc = " -> ".join(stack[idx:] + [nxt])
                sig = "|".join(sorted(stack[idx:]))
                if sig not in reported:
                    reported.add(sig)
                    violations.append({"code": "circular-import", "file": node.replace(".", "/") + ".py", "line": 1, "detail": cyc})
            elif st == 0:
                _dfs(nxt)
        stack.pop()
        state[node] = 2

    for mod in sorted(graph):
        if state.get(mod, 0) == 0:
            _dfs(mod)


def audit_public_and_hygiene(root: Path, violations: List[Dict[str, Any]]) -> None:
    for sub in ("writehub", "packs", "public"):
        base = root / sub
        if not base.is_dir():
            continue
        for fp in sorted(base.rglob("*")):
            if not fp.is_file() or "__pycache__" in fp.parts or fp.suffix.lower() not in (".py", ".json", ".js", ".css", ".html", ".txt"):
                continue
            txt = fp.read_text(encoding="utf-8", errors="replace")
            if "\u00b7" in txt or "\u30fb" in txt:
                violations.append({"code": "forbidden-middle-dot", "file": fp.relative_to(root).as_posix(), "line": 1, "detail": "Raw U+00B7/U+30FB found"})
    mpath = root / "modules.json"
    if mpath.is_file():
        mtxt = mpath.read_text(encoding="utf-8", errors="replace")
        if "\u00b7" in mtxt or "\u30fb" in mtxt:
            violations.append({"code": "forbidden-middle-dot", "file": "modules.json", "line": 1, "detail": "Raw U+00B7/U+30FB found"})
    pub = root / "public"
    if not pub.is_dir():
        return
    idx = pub / "index.html"
    if idx.is_file():
        htxt = idx.read_text(encoding="utf-8", errors="replace")
        if _EXT_CDN_HTML_RE.search(htxt):
            violations.append({"code": "public-external-cdn", "file": "public/index.html", "line": 1, "detail": "External CDN script/link forbidden"})
        if _INLINE_STYLE_RE.search(htxt):
            violations.append({"code": "public-inline-style", "file": "public/index.html", "line": 1, "detail": "Inline style= attribute forbidden"})
        if _PURPLE_GRAD_RE.search(htxt):
            violations.append({"code": "public-purple-gradient", "file": "public/index.html", "line": 1, "detail": "Purple gradient forbidden"})
        for tag in ("<header", "<nav", "<main"):
            if tag not in htxt:
                violations.append({"code": "public-missing-landmark", "file": "public/index.html", "line": 1, "detail": f"Missing semantic landmark {tag}>"})
        for ws in _WORKSPACES:
            if f'id="{ws}"' not in htxt:
                violations.append({"code": "public-missing-workspace", "file": "public/index.html", "line": 1, "detail": f"Missing workspace #{ws}"})
    css = pub / "styles.css"
    if css.is_file():
        ctxt = css.read_text(encoding="utf-8", errors="replace")
        if _EXT_CDN_CSS_RE.search(ctxt):
            violations.append({"code": "public-external-cdn", "file": "public/styles.css", "line": 1, "detail": "External CDN @import/url forbidden"})
        if _PURPLE_GRAD_RE.search(ctxt):
            violations.append({"code": "public-purple-gradient", "file": "public/styles.css", "line": 1, "detail": "Purple gradient forbidden"})
        if ":focus-visible" not in ctxt:
            violations.append({"code": "public-missing-focus-visible", "file": "public/styles.css", "line": 1, "detail": ":focus-visible rule required"})
        if '[data-theme="dark"]' not in ctxt:
            violations.append({"code": "public-missing-dark-theme", "file": "public/styles.css", "line": 1, "detail": '[data-theme="dark"] required'})
        for tok in _BROADSHEET_TOKENS:
            if tok not in ctxt:
                violations.append({"code": "public-missing-broadsheet-token", "file": "public/styles.css", "line": 1, "detail": f"Missing token {tok}"})
    for js in sorted(pub.glob("*.js")):
        jtxt = js.read_text(encoding="utf-8", errors="replace")
        if _PURPLE_GRAD_RE.search(jtxt):
            violations.append({"code": "public-purple-gradient", "file": f"public/{js.name}", "line": 1, "detail": "Purple gradient forbidden"})


_ALLOWED_KERNEL_PRIVATES: Set[str] = {
    "_cap_handlers", "_quant", "_file_io", "_load_overlay_ref", "_fast_key", "_bench",
    "_mask_and_extract", "_restore_masked", "_bnl", "_open_db",
}


def check_private_kernel_import(rel: str, src_layer: str, target_mod: str, imported_name: str, lineno: int, violations: List[Dict[str, Any]]) -> None:
    if src_layer == "kernel" or not target_mod.startswith("writehub.kernel"):
        return
    if imported_name.startswith("_") and not imported_name.startswith("__") and imported_name not in _ALLOWED_KERNEL_PRIVATES:
        violations.append({"code": "private-cross-layer-import", "file": rel, "line": lineno, "detail": f"{src_layer} imports private {target_mod}.{imported_name}"})


__all__ = ["audit_import_cycles", "audit_public_and_hygiene", "audit_pyproject_and_license", "check_private_kernel_import", "check_stdlib_only"]
