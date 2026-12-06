"""Obsidian-compatible Living KB: ingest + SQLite FTS5 indexing, Karpathy LLM-Wiki lint, transclusion & Granola anchor expansion."""

from __future__ import annotations

import datetime as _dt
import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from ..core.manifest import load_local_resources, resolve_home_dir
from ..core.store import WriteHubStore

_WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
_INCLUDE_RE = re.compile(r"\{\{include:([^\}\r\n]+)\}\}")
_PATH_TOK_RE = re.compile(r"`([A-Za-z0-9_./-]+\.(?:py|js|ts|mjs|json|md|yml|yaml|toml|sh|ps1))`")
_NUM_ENT_RE = re.compile(r"([A-Za-z\u4e00-\u9fff]{2,16})\s*(?:为|是|=|:|：)\s*(\d+(?:\.\d+)?\s*(?:%|％|ms|s|GB|MB|元|美元|万|亿))")


def default_kb_dir() -> Path:
    hints = load_local_resources()
    if hints.get("default_kb_dir"):
        return Path(str(hints["default_kb_dir"]))
    return resolve_home_dir() / "local" / "kb"


def _slug(title: str) -> str:
    s = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff_-]+", "-", (title or "note").strip().lower()).strip("-")
    return s[:64] or "note"


def ingest_note(
    kb_dir: Path,
    *,
    title: str,
    content: str,
    source_url: str = "",
    tags: Sequence[str] = (),
    subdir: str = "sources",
    extractor: str = "inline",
    store: Optional[WriteHubStore] = None,
) -> Dict[str, Any]:
    """Write a plain Obsidian-compatible Markdown note, update index.md & index into SQLite FTS5."""
    root = Path(kb_dir).resolve()
    target_dir = (root / subdir).resolve()
    if root not in target_dir.parents and target_dir != root:
        raise ValueError("subdir escapes kb_dir")
    target_dir.mkdir(parents=True, exist_ok=True)
    slug = _slug(title)
    note_path = target_dir / f"{slug}.md"
    now_iso = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sha = hashlib.sha256((content or "").encode("utf-8")).hexdigest()[:16]
    clean_title = re.sub(r"[\r\n]+", " ", title or "Note").strip()
    clean_url = re.sub(r"[\r\n]+", " ", source_url or "").strip()
    tag_s = ", ".join(dict.fromkeys(re.sub(r"[\r\n]+", " ", str(t)).strip() for t in tags if str(t).strip()))
    fm = [
        "---",
        f'title: "{clean_title.replace(chr(34), chr(39))}"',
        f"source_url: {clean_url}",
        f"extractor: {extractor}",
        f"updated_at: {now_iso}",
        f"sha256: {sha}",
        f"tags: [{tag_s}]",
        "---",
        "",
        f"# {clean_title}",
        "",
        (content or "").strip(),
        "",
    ]
    body = "\n".join(fm)
    note_path.write_text(body, encoding="utf-8", newline="\n")
    rel = note_path.relative_to(root).as_posix()
    idx_path = root / "index.md"
    line = f"- [[{slug}]] (`{rel}`) - {title}"
    existing = idx_path.read_text(encoding="utf-8") if idx_path.is_file() else "# Knowledge Base Index\n\n"
    if f"[[{slug}]]" not in existing:
        idx_path.write_text(existing.rstrip() + "\n" + line + "\n", encoding="utf-8", newline="\n")
    if store is not None:
        store.upsert_kb_note(rel, slug, title, content or "", source_url=source_url, sha256=sha)
    return {"ok": True, "slug": slug, "path": str(note_path), "rel_path": rel, "sha256": sha}


def reindex_kb(kb_dir: Path, store: WriteHubStore) -> Dict[str, Any]:
    """Index all Markdown files under kb_dir into SQLite FTS5 for O(1) claim/query retrieval."""
    root = Path(kb_dir).resolve()
    if not root.is_dir():
        return {"ok": True, "indexed": 0}
    count = 0
    for fp in sorted(root.rglob("*.md")):
        rel_parts = fp.relative_to(root).parts
        if fp.name.lower() == "index.md" or any(p.startswith(".") for p in rel_parts):
            continue
        raw = fp.read_text(encoding="utf-8", errors="replace")
        rel = fp.relative_to(root).as_posix()
        title = next((ln.lstrip("# ").strip() for ln in raw.splitlines() if ln.strip().startswith("# ")), fp.stem)
        m_url = re.search(r"(?m)^source_url:\s*(.*)$", raw)
        sha = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
        store.upsert_kb_note(rel, fp.stem, title, raw, source_url=m_url.group(1).strip() if m_url else "", sha256=sha)
        count += 1
    return {"ok": True, "kb_dir": str(root), "indexed": count}


def query_kb(kb_dir: Path, query: str, *, limit: int = 6, store: Optional[WriteHubStore] = None) -> Dict[str, Any]:
    """Search KB via SQLite FTS5 first, falling back cleanly to bounded CJK+Latin scan."""
    if store is not None:
        fts_hits = store.search_kb_fts(query, limit=limit)
        if fts_hits:
            return {"ok": True, "backend": "sqlite_fts5", "query": query, "hits": fts_hits}
    root = Path(kb_dir).resolve()
    if not root.is_dir():
        return {"ok": True, "backend": "empty", "query": query, "hits": []}
    tokens = [t.lower() for t in re.findall(r"[A-Za-z0-9_'-]{2,}|[\u4e00-\u9fff]{2,}", query or "")]
    if not tokens and (query or "").strip():
        tokens = [query.strip().lower()]
    hits: List[Dict[str, Any]] = []
    for fp in sorted(root.rglob("*.md")):
        rel_parts = fp.relative_to(root).parts
        if fp.name.lower() == "index.md" or any(p.startswith(".") for p in rel_parts):
            continue
        raw = fp.read_text(encoding="utf-8", errors="replace")
        low = raw.lower()
        score = sum(low.count(tok) for tok in tokens)
        if score <= 0:
            continue
        best_ln, best_snip = 1, ""
        for idx, ln in enumerate(raw.splitlines(), start=1):
            if any(tok in ln.lower() for tok in tokens):
                best_ln, best_snip = idx, ln.strip()[:180]
                break
        hits.append({"rel_path": fp.relative_to(root).as_posix(), "slug": fp.stem, "score": score, "line": best_ln, "excerpt": best_snip})
    hits.sort(key=lambda h: (-h["score"], h["rel_path"]))
    return {"ok": True, "backend": "filesystem_scan", "query": query, "hits": hits[: max(1, int(limit))]}


def lint_kb(kb_dir: Path) -> Dict[str, Any]:
    """Karpathy LLM-Wiki lint: broken [[wikilinks]], orphan notes & cross-note numeric contradictions."""
    root = Path(kb_dir).resolve()
    if not root.is_dir():
        return {"ok": True, "passed": True, "notes_count": 0, "issues": []}
    files = [fp for fp in sorted(root.rglob("*.md")) if not any(p.startswith(".") for p in fp.relative_to(root).parts)]
    slugs = {fp.stem.lower(): fp.relative_to(root).as_posix() for fp in files}
    inbound: Dict[str, int] = {k: 0 for k in slugs}
    issues: List[Dict[str, Any]] = []
    ent_nums: Dict[str, Dict[str, str]] = {}
    for fp in files:
        rel = fp.relative_to(root).as_posix()
        txt = fp.read_text(encoding="utf-8", errors="replace")
        for m in _WIKILINK_RE.finditer(txt):
            tgt = m.group(1).strip().lower()
            if tgt not in slugs:
                issues.append({"code": "kb-broken-wikilink", "severity": "review_required", "file": rel, "target": m.group(1).strip()})
            else:
                inbound[tgt] = inbound.get(tgt, 0) + 1
        for m in _NUM_ENT_RE.finditer(txt):
            ent_nums.setdefault(m.group(1).strip().lower(), {})[rel] = m.group(2).strip().lower()
    for sl, cnt in inbound.items():
        if cnt == 0 and sl != "index":
            issues.append({"code": "kb-orphan-note", "severity": "advisory", "file": slugs[sl]})
    for ent, vals in ent_nums.items():
        if len(set(vals.values())) >= 2:
            issues.append({"code": "kb-numeric-contradiction", "severity": "review_required", "entity": ent, "values": vals})
    return {"ok": True, "passed": not any(i["severity"] == "blocking" for i in issues), "notes_count": len(files), "issues": issues}


def expand_partials(text: str, kb_dir: Path, *, _seen: Optional[Set[Path]] = None) -> Dict[str, Any]:
    """Antora-style single-source transclusion: expand {{include:partials/foo.md}} safely inside kb_dir."""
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
        included.append(cand.relative_to(root).as_posix())
        return expand_partials(cand.read_text(encoding="utf-8", errors="replace").strip(), root, _seen=seen | {cand})["text"]

    expanded = _INCLUDE_RE.sub(_sub, text or "")
    return {"ok": not missing, "text": expanded, "included": included, "missing": missing}


def expand_human_anchors(anchors_markdown: str, kb_dir: Path, *, store: Optional[WriteHubStore] = None) -> Dict[str, Any]:
    """Granola-style expansion: ground each sparse human bullet strictly against matching local KB excerpts."""
    bullets = [re.sub(r"^(?:[-*]|\d+[.)])\s+", "", ln.strip()) for ln in (anchors_markdown or "").splitlines() if re.match(r"^(?:[-*]|\d+[.)])\s+", ln.strip())]
    sections: List[Dict[str, Any]] = []
    unbacked = 0
    for b in bullets:
        q = query_kb(kb_dir, b, limit=2, store=store)
        hits = q.get("hits") or []
        if not hits:
            unbacked += 1
        sections.append({
            "human_anchor": b,
            "grounded": bool(hits),
            "evidence": [{"rel_path": h["rel_path"], "excerpt": h.get("excerpt", "")} for h in hits],
            "draft_block": f"- **{b}**: {hits[0].get('excerpt', '')} (`{hits[0]['rel_path']}`)" if hits else f"- **{b}**: [NEED: source evidence in local KB]",
        })
    return {
        "ok": True,
        "anchors_count": len(sections),
        "unbacked_count": unbacked,
        "sections": sections,
        "compiled_markdown": "\n".join(s["draft_block"] for s in sections),
    }


def build_closed_bundle(kb_dir: Path, rel_paths: Sequence[str]) -> Dict[str, Any]:
    """Seal a zero-web-retrieval evidence bundle with SHA-256 provenance anchors."""
    root = Path(kb_dir).resolve()
    sources: List[Dict[str, Any]] = []
    parts: List[str] = []
    for rp in rel_paths:
        cand = (root / str(rp)).resolve()
        if root not in cand.parents or not cand.is_file():
            continue
        raw = cand.read_text(encoding="utf-8", errors="replace")
        rel = cand.relative_to(root).as_posix()
        sources.append({"rel_path": rel, "sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16], "chars": len(raw)})
        parts.append(f"[SOURCE: {rel}]\n{raw.strip()}")
    combined = "\n\n".join(parts)
    return {"ok": True, "closed_system": True, "sources_count": len(sources), "sources": sources, "bundle_sha256": hashlib.sha256(combined.encode("utf-8")).hexdigest()[:16], "evidence_text": combined}


def check_docs_drift(repo_dir: Path, *, glossary_pairs: Sequence[Tuple[str, str]] = ()) -> Dict[str, Any]:
    """Detect stale backticked file paths and terminology drift across repo Markdown docs."""
    root = Path(repo_dir).resolve()
    files = [fp for fp in sorted(root.rglob("*.md")) if not any(p.startswith(".") or p in ("node_modules", "__pycache__", "dist", "build") for p in fp.relative_to(root).parts)]
    issues: List[Dict[str, Any]] = []
    hits: Dict[str, Set[str]] = {}
    for fp in files:
        rel = fp.relative_to(root).as_posix()
        txt = fp.read_text(encoding="utf-8", errors="replace")
        for idx, ln in enumerate(txt.splitlines(), start=1):
            for m in _PATH_TOK_RE.finditer(ln):
                tok = m.group(1)
                if "/" not in tok or tok.startswith(("http", "example/", "path/to/")):
                    continue
                if not (root / tok).exists():
                    issues.append({"code": "docs-stale-path", "severity": "review_required", "file": rel, "line": idx, "path": tok})
        low = txt.lower()
        for a, b in glossary_pairs:
            if a.lower() in low:
                hits.setdefault(a, set()).add(rel)
            if b.lower() in low:
                hits.setdefault(b, set()).add(rel)
    for a, b in glossary_pairs:
        if hits.get(a) and hits.get(b):
            issues.append({"code": "docs-terminology-drift", "severity": "advisory", "terms": [a, b]})
    return {"ok": True, "passed": not any(i["severity"] == "blocking" for i in issues), "docs_checked": len(files), "issues": issues}


__all__ = [
    "build_closed_bundle",
    "check_docs_drift",
    "default_kb_dir",
    "expand_human_anchors",
    "expand_partials",
    "ingest_note",
    "lint_kb",
    "query_kb",
    "reindex_kb",
]
