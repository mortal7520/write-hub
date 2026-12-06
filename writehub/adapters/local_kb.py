"""Local living Markdown knowledge base (LLM-Wiki), partials transclusion, closed bundles & docs-drift."""

from __future__ import annotations

import datetime as _dt
import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from ..kernel._cap_handlers import module_manifest

MODULE_MANIFEST = module_manifest("local_kb", "adapter", fallback="offline_empty_kb")

_WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
_INCLUDE_RE = re.compile(r"\{\{include:([^\}\r\n]+)\}\}")
_PATH_TOKEN_RE = re.compile(r"`([A-Za-z0-9_./-]+\.(?:py|js|ts|mjs|json|md|yml|yaml|toml|sh|ps1))`")
_NUM_ENTITY_RE = re.compile(r"([A-Za-z\u4e00-\u9fff]{2,16})\s*(?:为|是|=|:|：)\s*(\d+(?:\.\d+)?\s*(?:%|％|ms|s|GB|MB|元|美元|万|亿))")


def _slug(title: str) -> str:
    s = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", (title or "note").strip().lower()).strip("-")
    return s[:64] or "note"


def ingest_source(
    kb_dir: Path,
    *,
    title: str,
    content: str,
    source_url: str = "",
    timestamp: str = "",
    tags: Sequence[str] = (),
    subdir: str = "sources",
) -> Dict[str, Any]:
    """Ingest raw note/clipping/transcript into plain Obsidian-compatible Markdown + update index.md."""
    root = Path(kb_dir).resolve()
    target_dir = (root / subdir).resolve()
    if root not in target_dir.parents and target_dir != root:
        raise ValueError("subdir escapes kb_dir")
    target_dir.mkdir(parents=True, exist_ok=True)
    slug = _slug(title)
    note_path = target_dir / f"{slug}.md"
    now_iso = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sha = hashlib.sha256((content or "").encode("utf-8")).hexdigest()[:16]
    tag_list = ", ".join(str(t).strip() for t in tags if str(t).strip())
    fm = [
        "---",
        f"title: {title}",
        f"source_url: {source_url}",
        f"source_timestamp: {timestamp}",
        f"ingested_at: {now_iso}",
        f"content_sha256: {sha}",
        f"tags: [{tag_list}]",
        "---",
        "",
        f"# {title}",
        "",
        (content or "").strip(),
        "",
    ]
    note_path.write_text("\n".join(fm), encoding="utf-8", newline="\n")
    idx_path = root / "index.md"
    rel = note_path.relative_to(root).as_posix()
    entry_line = f"- [[{slug}]] ({rel}) — {source_url or 'local'}"
    if idx_path.is_file():
        existing = idx_path.read_text(encoding="utf-8")
        if f"[[{slug}]]" not in existing:
            idx_path.write_text(existing.rstrip() + "\n" + entry_line + "\n", encoding="utf-8", newline="\n")
    else:
        idx_path.write_text(f"# Knowledge Base Index\n\n{entry_line}\n", encoding="utf-8", newline="\n")
    return {"ok": True, "slug": slug, "path": str(note_path), "rel_path": rel, "content_sha256": sha}


def query_kb(kb_dir: Path, query: str, *, limit: int = 5) -> Dict[str, Any]:
    """Local CJK+Latin keyword search across a Markdown KB with file+line provenance."""
    root = Path(kb_dir).resolve()
    if not root.is_dir():
        return {"ok": True, "query": query, "hits": []}
    tokens = [t.lower() for t in re.findall(r"[A-Za-z0-9_'-]{2,}|[\u4e00-\u9fff]{2,}", query or "")]
    if not tokens:
        tokens = [query.strip().lower()] if (query or "").strip() else []
    hits: List[Dict[str, Any]] = []
    for fp in sorted(root.rglob("*.md")):
        if fp.name.lower() == "index.md" or any(p.startswith(".") for p in fp.parts):
            continue
        raw = fp.read_text(encoding="utf-8", errors="replace")
        low = raw.lower()
        score = sum(low.count(tok) for tok in tokens)
        if score <= 0:
            continue
        m_url = re.search(r"(?m)^source_url:\s*(.*)$", raw)
        m_ts = re.search(r"(?m)^source_timestamp:\s*(.*)$", raw)
        best_line, best_snip = 1, ""
        for ln_no, ln in enumerate(raw.splitlines(), start=1):
            if any(tok in ln.lower() for tok in tokens):
                best_line, best_snip = ln_no, ln.strip()[:140]
                break
        hits.append({
            "rel_path": fp.relative_to(root).as_posix(),
            "slug": fp.stem,
            "score": score,
            "line": best_line,
            "excerpt": best_snip,
            "source_url": m_url.group(1).strip() if m_url else "",
            "source_timestamp": m_ts.group(1).strip() if m_ts else "",
        })
    hits.sort(key=lambda x: (-x["score"], x["rel_path"]))
    return {"ok": True, "query": query, "hits": hits[: max(1, int(limit))]}


def lint_kb(kb_dir: Path) -> Dict[str, Any]:
    """Karpathy LLM-Wiki lint pass: broken [[wikilinks]], orphan notes & cross-note numeric conflicts."""
    root = Path(kb_dir).resolve()
    if not root.is_dir():
        return {"ok": True, "passed": True, "notes_count": 0, "issues": []}
    files = [fp for fp in sorted(root.rglob("*.md")) if not any(p.startswith(".") for p in fp.parts)]
    slugs = {fp.stem.lower(): fp.relative_to(root).as_posix() for fp in files}
    inbound: Dict[str, int] = {k: 0 for k in slugs}
    issues: List[Dict[str, Any]] = []
    entity_nums: Dict[str, Dict[str, str]] = {}
    for fp in files:
        rel = fp.relative_to(root).as_posix()
        txt = fp.read_text(encoding="utf-8", errors="replace")
        for m in _WIKILINK_RE.finditer(txt):
            tgt = m.group(1).strip().lower()
            if tgt not in slugs:
                issues.append({"code": "kb-broken-wikilink", "severity": "review_required", "file": rel, "target": m.group(1).strip(), "message": f"Broken wikilink [[{m.group(1).strip()}]] in {rel}."})
            else:
                inbound[tgt] = inbound.get(tgt, 0) + 1
        for m in _NUM_ENTITY_RE.finditer(txt):
            ent, val = m.group(1).strip().lower(), m.group(2).strip().lower()
            prev = entity_nums.setdefault(ent, {})
            prev[rel] = val
    for slug, cnt in inbound.items():
        if cnt == 0 and slug != "index":
            issues.append({"code": "kb-orphan-note", "severity": "advisory", "file": slugs[slug], "message": f"Orphan note with zero inbound wikilinks: {slugs[slug]}."})
    for ent, file_vals in entity_nums.items():
        uniq = sorted(set(file_vals.values()))
        if len(uniq) >= 2:
            issues.append({"code": "kb-numeric-contradiction", "severity": "review_required", "entity": ent, "values": file_vals, "message": f"Numeric contradiction on '{ent}': {file_vals}"})
    return {"ok": True, "passed": not any(i["severity"] == "blocking" for i in issues), "notes_count": len(files), "issues": issues}


def expand_partials(text: str, kb_dir: Path, *, _seen: Optional[Set[Path]] = None) -> Dict[str, Any]:
    """Antora-style single-source transclusion: expand {{include:partials/foo.md}} safely."""
    root = Path(kb_dir).resolve()
    seen = set(_seen or ())
    included: List[str] = []
    missing: List[str] = []

    def _sub(m: re.Match[str]) -> str:
        rel = m.group(1).strip()
        cand = (root / rel).resolve()
        if root not in cand.parents or not cand.is_file():
            missing.append(rel)
            return m.group(0)
        if cand in seen:
            return m.group(0)
        seen.add(cand)
        included.append(cand.relative_to(root).as_posix())
        body = cand.read_text(encoding="utf-8", errors="replace").strip()
        return expand_partials(body, root, _seen=seen)["text"]

    expanded = _INCLUDE_RE.sub(_sub, text or "")
    return {"ok": not missing, "text": expanded, "included": included, "missing": missing}


def build_closed_evidence_bundle(kb_dir: Path, rel_paths: Sequence[str]) -> Dict[str, Any]:
    """Seal a zero-web-retrieval evidence bundle with exact file+line provenance anchors."""
    root = Path(kb_dir).resolve()
    sources: List[Dict[str, Any]] = []
    combined_parts: List[str] = []
    for rp in rel_paths:
        cand = (root / str(rp)).resolve()
        if root not in cand.parents or not cand.is_file():
            continue
        raw = cand.read_text(encoding="utf-8", errors="replace")
        rel = cand.relative_to(root).as_posix()
        sha = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        sources.append({"rel_path": rel, "sha256": sha, "lines": len(raw.splitlines()), "chars": len(raw)})
        combined_parts.append(f"[SOURCE: {rel}]\n{raw.strip()}")
    bundle_text = "\n\n".join(combined_parts)
    bundle_sha = hashlib.sha256(bundle_text.encode("utf-8")).hexdigest()
    return {
        "ok": True,
        "closed_system": True,
        "sources_count": len(sources),
        "sources": sources,
        "bundle_sha256": bundle_sha,
        "evidence_text": bundle_text,
    }


def check_docs_drift(repo_dir: Path, *, docs_paths: Optional[Sequence[Path]] = None, glossary_pairs: Sequence[Tuple[str, str]] = ()) -> Dict[str, Any]:
    """Detect stale code file references and cross-doc terminology drift without LLM calls."""
    root = Path(repo_dir).resolve()
    files = list(docs_paths) if docs_paths is not None else [
        fp for fp in sorted(root.rglob("*.md"))
        if not any(p.startswith(".") or p in ("node_modules", "__pycache__", "dist", "build") for p in fp.parts)
    ]
    issues: List[Dict[str, Any]] = []
    term_hits: Dict[str, Set[str]] = {}
    for fp in files:
        if not fp.is_file():
            continue
        fp_res = fp.resolve()
        rel = fp_res.relative_to(root).as_posix() if root in fp_res.parents else fp_res.name
        txt = fp.read_text(encoding="utf-8", errors="replace")
        for ln_no, ln in enumerate(txt.splitlines(), start=1):
            for m in _PATH_TOKEN_RE.finditer(ln):
                tok = m.group(1)
                if "/" not in tok or tok.startswith(("http", "example/", "path/to/")):
                    continue
                if not (root / tok).exists():
                    issues.append({"code": "docs-stale-path", "severity": "review_required", "file": rel, "line": ln_no, "path": tok, "message": f"{rel}:L{ln_no} references missing path `{tok}`."})
        low = txt.lower()
        for a, b in glossary_pairs:
            if a.lower() in low:
                term_hits.setdefault(a, set()).add(rel)
            if b.lower() in low:
                term_hits.setdefault(b, set()).add(rel)
    for a, b in glossary_pairs:
        if term_hits.get(a) and term_hits.get(b):
            issues.append({"code": "docs-terminology-drift", "severity": "advisory", "terms": [a, b], "message": f"Terminology drift across docs: '{a}' ({sorted(term_hits[a])[:3]}) vs '{b}' ({sorted(term_hits[b])[:3]})."})
    return {"ok": True, "passed": not any(i["severity"] == "blocking" for i in issues), "docs_checked": len(files), "issues": issues}


__all__ = [
    "MODULE_MANIFEST",
    "build_closed_evidence_bundle",
    "check_docs_drift",
    "expand_partials",
    "ingest_source",
    "lint_kb",
    "query_kb",
]
