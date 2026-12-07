"""Unbounded heavyweight multi-file manuscript engineering: .md/.tex/.typ/.qmd cross-refs, include DAG & acronym RTM."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from ...kernel.manifest import is_module_enabled

_SKIP_DIRS = frozenset({
    ".git", "__pycache__", "node_modules", ".venv", "venv", "build", "dist",
    "build_wheel_check", ".superpowers", ".pytest_cache", ".mypy_cache",
})
_MANUSCRIPT_EXTS = frozenset({".md", ".mdx", ".tex", ".typ", ".qmd", ".rst"})
_FENCE_RE = re.compile(r"(?m)^[ \t]{0,3}(`{3,}|~{3,})[^\n]*\n[\s\S]*?^[ \t]{0,3}\1[ \t]*$")
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)\)")
_INCLUDE_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"\\(?:subfile|input|include)\{([^}]+)\}"),
    re.compile(r"\{\{include:([^\}\r\n]+)\}\}"),
    re.compile(r'#include\s+"([^"]+)"'),
)
_ACRONYM_DEF_RE = re.compile(r"([A-Za-z][A-Za-z0-9 -]{4,60})\s*\(\s*`?([A-Z]{2,8})`?\s*\)")
_ACRONYM_USE_RE = re.compile(r"\b([A-Z]{3,8})\b")
_COMMON_ACRONYMS = frozenset({
    "API", "AST", "CLI", "CPU", "CSS", "CSV", "DNS", "DOI", "DOM", "ENV", "FPR", "FTS", "GPU", "HTML",
    "HTTP", "HTTPS", "IDE", "JSON", "LSP", "LOC", "MCP", "MIT", "NLI", "OOM", "OSS", "PDF", "PNG", "POV",
    "PRD", "PUA", "QPS", "RAM", "RFC", "RSS", "SAPI", "SDK", "SHA", "SLA", "SQL", "SRT", "SSRF", "SVG",
    "TSV", "TTS", "TUI", "URI", "URL", "UTF", "WAL", "WAV", "WSL", "XML", "XSS", "YAML", "ZIP", "CJK",
})


def _strip_code(text: str) -> str:
    return _INLINE_CODE_RE.sub(" ", _FENCE_RE.sub("\n", text or ""))


def _resolve_target(root: Path, src_file: Path, raw_target: str) -> Optional[Path]:
    t = raw_target.strip().split("#", 1)[0].split("?", 1)[0].strip()
    if not t or re.match(r"^(?:https?:|mailto:|file:|data:|#)", t, re.I):
        return None
    root_res = root.resolve()

    def _in_root(p: Path) -> bool:
        try:
            rp = p.resolve()
            return rp == root_res or root_res in rp.parents
        except OSError:
            return False

    cand = (src_file.parent / t).resolve()
    if _in_root(cand) and cand.exists():
        return cand
    for ext in (".tex", ".md", ".typ", ".qmd"):
        c2 = (src_file.parent / f"{t}{ext}").resolve()
        if _in_root(c2) and c2.exists():
            return c2
    cand_root = (root_res / t.lstrip("/")).resolve()
    if _in_root(cand_root) and cand_root.exists():
        return cand_root
    return None


def audit_manuscript(
    root_dir: Path,
    *,
    domain_id: str = "technical_doc",
    lint_fn: Optional[Callable[[str, str], Dict[str, Any]]] = None,
    max_files: Optional[int] = None,
) -> Dict[str, Any]:
    """Audit a multi-file manuscript repo (NO 80-file hard cap): cross-file links, include graph, acronym RTM & per-file lint."""
    if not is_module_enabled("stages.longform"):
        return {"ok": True, "status": "detached", "passed": True, "files_checked": 0, "files": []}
    root = Path(root_dir).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Manuscript directory does not exist: {root}")

    files = [
        fp for fp in sorted(root.rglob("*"))
        if fp.is_file() and not fp.is_symlink() and fp.suffix.lower() in _MANUSCRIPT_EXTS
        and not (set(fp.relative_to(root).parts[:-1]) & _SKIP_DIRS)
    ]
    if max_files is not None and int(max_files) > 0:
        files = files[: int(max_files)]

    per_file: List[Dict[str, Any]] = []
    broken_links: List[Dict[str, Any]] = []
    include_edges: List[Dict[str, str]] = []
    acronym_defs: Dict[str, Set[str]] = {}
    acronym_uses: Dict[str, Set[str]] = {}
    blocking_total = 0

    for fp in files:
        rel = fp.relative_to(root).as_posix()
        raw = fp.read_text(encoding="utf-8", errors="replace")
        clean = _strip_code(raw)

        # Cross-file Markdown links & local assets
        for m in _MD_LINK_RE.finditer(clean):
            raw_t = m.group(1).strip()
            if not raw_t or raw_t.startswith("#") or re.match(r"^(?:https?:|mailto:|data:|javascript:)", raw_t, re.I):
                continue
            if _resolve_target(root, fp, raw_t) is None:
                broken_links.append({"file": rel, "target": raw_t, "kind": "link"})

        # Multi-file includes (\subfile, \input, {{include:...}}, #include)
        for rx in _INCLUDE_PATTERNS:
            for m in rx.finditer(clean):
                inc = m.group(1).strip()
                resolved = _resolve_target(root, fp, inc)
                if resolved is None:
                    broken_links.append({"file": rel, "target": inc, "kind": "include"})
                else:
                    try:
                        dst_rel = resolved.relative_to(root).as_posix()
                    except ValueError:
                        dst_rel = resolved.name
                    include_edges.append({"from": rel, "to": dst_rel})

        # Acronym / RTM tracking across files
        for m in _ACRONYM_DEF_RE.finditer(raw):
            expansion = re.sub(r"\s+", " ", m.group(1).strip()).lower()
            acro = m.group(2).strip()
            acronym_defs.setdefault(acro, set()).add(expansion)
        for m in _ACRONYM_USE_RE.finditer(clean):
            acro = m.group(1)
            if acro not in _COMMON_ACRONYMS:
                acronym_uses.setdefault(acro, set()).add(rel)

        f_blocking = 0
        f_findings = 0
        f_passed = True
        if lint_fn is not None and fp.suffix.lower() in (".md", ".mdx", ".qmd"):
            lrep = lint_fn(raw, domain_id)
            f_blocking = int(lrep.get("blocking_count") or 0)
            f_findings = len(lrep.get("findings") or ())
            f_passed = bool(lrep.get("passed", f_blocking == 0))
            blocking_total += f_blocking
        per_file.append({"file": rel, "ext": fp.suffix.lower(), "passed": f_passed, "blocking": f_blocking, "findings": f_findings})

    inconsistent_acronyms = [
        {"acronym": k, "expansions": sorted(v)}
        for k, v in sorted(acronym_defs.items())
        if len(v) > 1
    ]
    undefined_acronyms = [
        {"acronym": k, "files": sorted(v)}
        for k, v in sorted(acronym_uses.items())
        if k not in acronym_defs and len(v) >= 2
    ]
    passed = blocking_total == 0 and len(broken_links) == 0 and len(inconsistent_acronyms) == 0
    return {
        "ok": True,
        "passed": passed,
        "unbounded_scan": max_files is None,
        "files_checked": len(per_file),
        "blocking_total": blocking_total,
        "broken_links_count": len(broken_links),
        "broken_links": broken_links,
        "include_edges": include_edges,
        "rtm": {
            "defined_acronyms": {k: sorted(v) for k, v in sorted(acronym_defs.items())},
            "inconsistent_acronyms": inconsistent_acronyms,
            "undefined_recurring_acronyms": undefined_acronyms,
        },
        "files": per_file,
    }


__all__ = ["audit_manuscript"]
