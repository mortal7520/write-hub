"""SQLite WAL FTS5 store compatible with both fresh v7 DBs and pre-existing live v6 writehub.db tables."""

from __future__ import annotations

import contextlib
import datetime as _dt
import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Set

from .manifest import resolve_data_dir

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS writing_memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT UNIQUE NOT NULL,
    domain_id TEXT NOT NULL DEFAULT 'general',
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    tags_json TEXT NOT NULL DEFAULT '[]',
    trust_tier TEXT NOT NULL DEFAULT 'draft',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS wh_diff_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_key TEXT UNIQUE NOT NULL,
    domain_id TEXT NOT NULL DEFAULT 'general',
    before_pat TEXT NOT NULL,
    after_pat TEXT NOT NULL,
    rationale TEXT NOT NULL DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 1,
    hits INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS kb_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rel_path TEXT UNIQUE NOT NULL,
    slug TEXT NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    source_url TEXT NOT NULL DEFAULT '',
    sha256 TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS kb_notes_fts USING fts5(
    rel_path, slug, title, content, content='kb_notes', content_rowid='id'
);
CREATE TABLE IF NOT EXISTS origin_trail (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    char_delta INTEGER NOT NULL DEFAULT 0,
    prev_hash TEXT NOT NULL,
    event_hash TEXT NOT NULL,
    meta_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS wh_audit_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain_id TEXT NOT NULL,
    passed INTEGER NOT NULL,
    blocking_count INTEGER NOT NULL DEFAULT 0,
    summary_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS wh_cite_cache (
    doi TEXT PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    year INTEGER NOT NULL DEFAULT 0,
    retracted INTEGER NOT NULL DEFAULT 0,
    pulled INTEGER NOT NULL DEFAULT 0,
    notice_doi TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'cache',
    checked_at TEXT NOT NULL
);
"""


def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class WriteHubStore:
    """Thread-safe lightweight SQLite WAL store preserving live v6 writing_memories seamlessly."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else (resolve_data_dir() / "writehub.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._mem_cols: Set[str] = set()
        self._init_schema()

    @contextlib.contextmanager
    def _connect(self, *, write: bool = True) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=15000;")
        if write:
            conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
            if write and conn.in_transaction:
                conn.execute("COMMIT")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.executescript(_SCHEMA_SQL)
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(writing_memories)").fetchall()}
            if "trust_tier" not in cols and cols:
                conn.execute("ALTER TABLE writing_memories ADD COLUMN trust_tier TEXT NOT NULL DEFAULT 'draft'")
                cols.add("trust_tier")
            conn.commit()
            self._mem_cols = cols
        finally:
            conn.close()

    def _mem_col_names(self) -> tuple[str, str, str]:
        dom = "domain_id" if "domain_id" in self._mem_cols else "domain"
        body = "body" if "body" in self._mem_cols else "content"
        tags = "tags_json" if "tags_json" in self._mem_cols else "tags"
        return dom, body, tags

    def upsert_memory(
        self,
        slug: str,
        title: str,
        content: str,
        *,
        domain: str = "general",
        tags: Sequence[str] = (),
        trust_tier: str = "verified",
    ) -> Dict[str, Any]:
        now = _now_iso()
        tags_s = json.dumps(list(tags), ensure_ascii=False)
        dom_c, body_c, tags_c = self._mem_col_names()
        with self._connect() as conn:
            row = conn.execute("SELECT 1 FROM writing_memories WHERE slug = ?", (slug,)).fetchone()
            if row:
                conn.execute(
                    f"UPDATE writing_memories SET {dom_c}=?, title=?, {body_c}=?, {tags_c}=?, trust_tier=?, updated_at=? WHERE slug=?",
                    (domain, title, content, tags_s, trust_tier, now, slug),
                )
            elif "mem_id" in self._mem_cols:
                mid = hashlib.sha256(f"{slug}|{now}".encode("utf-8")).hexdigest()[:16]
                conn.execute(
                    f"INSERT INTO writing_memories(mem_id, slug, kind, {dom_c}, title, {body_c}, {tags_c}, trust_tier, created_at, updated_at) "
                    "VALUES (?,?,'note',?,?,?,?,?,?,?)",
                    (mid, slug, domain, title, content, tags_s, trust_tier, now, now),
                )
            else:
                conn.execute(
                    f"INSERT INTO writing_memories(slug, {dom_c}, title, {body_c}, {tags_c}, trust_tier, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
                    (slug, domain, title, content, tags_s, trust_tier, now, now),
                )
        return {"ok": True, "slug": slug, "updated_at": now}

    def search_memories(self, query: str, *, limit: int = 8) -> List[Dict[str, Any]]:
        q = (query or "").strip()
        dom_c, body_c, _ = self._mem_col_names()
        with self._connect(write=False) as conn:
            if not q:
                rows = conn.execute(
                    f"SELECT slug, {dom_c} AS domain, title, substr({body_c},1,240) AS excerpt, trust_tier, updated_at "
                    "FROM writing_memories ORDER BY updated_at DESC LIMIT ?",
                    (max(1, int(limit)),),
                ).fetchall()
                return [dict(r) for r in rows]
            esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            like = f"%{esc}%"
            rows = conn.execute(
                f"SELECT slug, {dom_c} AS domain, title, substr({body_c},1,240) AS excerpt, trust_tier, updated_at "
                f"FROM writing_memories WHERE title LIKE ? ESCAPE '\\' OR {body_c} LIKE ? ESCAPE '\\' OR slug LIKE ? ESCAPE '\\' ORDER BY updated_at DESC LIMIT ?",
                (like, like, like, max(1, int(limit))),
            ).fetchall()
            return [dict(r) for r in rows]

    def upsert_kb_note(self, rel_path: str, slug: str, title: str, content: str, *, source_url: str = "", sha256: str = "", rebuild_fts: bool = True) -> None:
        now = _now_iso()
        with self._connect() as conn:
            row = conn.execute("SELECT id FROM kb_notes WHERE rel_path = ?", (rel_path,)).fetchone()
            if row:
                conn.execute(
                    "UPDATE kb_notes SET slug=?, title=?, content=?, source_url=?, sha256=?, updated_at=? WHERE rel_path=?",
                    (slug, title, content, source_url, sha256, now, rel_path),
                )
            else:
                conn.execute(
                    "INSERT INTO kb_notes(rel_path, slug, title, content, source_url, sha256, updated_at) VALUES (?,?,?,?,?,?,?)",
                    (rel_path, slug, title, content, source_url, sha256, now),
                )
            if rebuild_fts:
                conn.execute("INSERT INTO kb_notes_fts(kb_notes_fts) VALUES ('rebuild')")

    def rebuild_kb_fts(self) -> None:
        with self._connect() as conn:
            conn.execute("INSERT INTO kb_notes_fts(kb_notes_fts) VALUES ('rebuild')")

    def search_kb_fts(self, query: str, *, limit: int = 5) -> List[Dict[str, Any]]:
        q = (query or "").strip()
        if not q:
            return []
        safe_q = " ".join(f'"{tok}"' for tok in q.replace('"', " ").split() if tok)
        with self._connect(write=False) as conn:
            try:
                rows = conn.execute(
                    "SELECT n.rel_path, n.slug, n.title, substr(n.content,1,400) AS excerpt, n.source_url, n.sha256 "
                    "FROM kb_notes_fts f JOIN kb_notes n ON f.rowid = n.id "
                    "WHERE kb_notes_fts MATCH ? ORDER BY bm25(kb_notes_fts) LIMIT ?",
                    (safe_q, max(1, int(limit))),
                ).fetchall()
                return [dict(r) for r in rows]
            except sqlite3.OperationalError:
                like = f"%{q}%"
                rows = conn.execute(
                    "SELECT rel_path, slug, title, substr(content,1,400) AS excerpt, source_url, sha256 "
                    "FROM kb_notes WHERE title LIKE ? OR content LIKE ? LIMIT ?",
                    (like, like, max(1, int(limit))),
                ).fetchall()
                return [dict(r) for r in rows]

    def save_diff_rule(self, before: str, after: str, *, domain: str = "general", rationale: str = "") -> Dict[str, Any]:
        key = hashlib.sha256(f"{domain}|{before}|{after}".encode("utf-8")).hexdigest()[:16]
        now = _now_iso()
        with self._connect() as conn:
            row = conn.execute("SELECT hits FROM wh_diff_rules WHERE rule_key = ?", (key,)).fetchone()
            if row:
                conn.execute(
                    "UPDATE wh_diff_rules SET hits = hits + 1, rationale=?, enabled=1, updated_at=? WHERE rule_key=?",
                    (rationale, now, key),
                )
            else:
                conn.execute(
                    "INSERT INTO wh_diff_rules(rule_key, domain_id, before_pat, after_pat, rationale, enabled, hits, updated_at) "
                    "VALUES (?,?,?,?,?,1,1,?)",
                    (key, domain, before, after, rationale, now),
                )
        return {"ok": True, "rule_key": key, "before": before, "after": after, "domain": domain}

    def list_diff_rules(self, *, domain: str = "", include_disabled: bool = False) -> List[Dict[str, Any]]:
        with self._connect(write=False) as conn:
            sql = "SELECT rule_key, domain_id AS domain, before_pat, after_pat, rationale, enabled, hits, updated_at FROM wh_diff_rules"
            clauses: List[str] = []
            params: List[Any] = []
            if domain:
                clauses.append("(domain_id = ? OR domain_id = 'general')")
                params.append(domain)
            if not include_disabled:
                clauses.append("enabled = 1")
            if clauses:
                sql += " WHERE " + " AND ".join(clauses)
            sql += " ORDER BY hits DESC, updated_at DESC LIMIT 100"
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def toggle_diff_rule(self, rule_key: str, *, enabled: bool) -> Dict[str, Any]:
        with self._connect() as conn:
            conn.execute("UPDATE wh_diff_rules SET enabled=?, updated_at=? WHERE rule_key=?", (1 if enabled else 0, _now_iso(), rule_key))
        return {"ok": True, "rule_key": rule_key, "enabled": enabled}

    def delete_diff_rule(self, rule_key: str) -> Dict[str, Any]:
        with self._connect() as conn:
            conn.execute("DELETE FROM wh_diff_rules WHERE rule_key=?", (rule_key,))
        return {"ok": True, "rule_key": rule_key, "deleted": True}

    def append_trail_event(self, doc_id: str, event_type: str, *, char_delta: int = 0, meta: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
        now = _now_iso()
        meta_s = json.dumps(dict(meta or {}), ensure_ascii=False, sort_keys=True)
        with self._connect(write=True) as conn:
            prev = conn.execute("SELECT event_hash FROM origin_trail WHERE doc_id = ? ORDER BY id DESC LIMIT 1", (doc_id,)).fetchone()
            prev_h = str(prev["event_hash"]) if prev else "GENESIS"
            ev_h = hashlib.sha256(f"{prev_h}|{doc_id}|{event_type}|{char_delta}|{meta_s}|{now}".encode("utf-8")).hexdigest()[:24]
            conn.execute(
                "INSERT INTO origin_trail(doc_id, event_type, char_delta, prev_hash, event_hash, meta_json, created_at) VALUES (?,?,?,?,?,?,?)",
                (doc_id, event_type, int(char_delta), prev_h, ev_h, meta_s, now),
            )
        return {"ok": True, "doc_id": doc_id, "event_type": event_type, "prev_hash": prev_h, "event_hash": ev_h, "created_at": now}

    def get_trail(self, doc_id: str) -> List[Dict[str, Any]]:
        with self._connect(write=False) as conn:
            rows = conn.execute(
                "SELECT event_type, char_delta, prev_hash, event_hash, meta_json, created_at FROM origin_trail WHERE doc_id=? ORDER BY id ASC",
                (doc_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def record_audit_run(self, domain: str, passed: bool, blocking_count: int, summary: Mapping[str, Any]) -> None:
        raw_s = json.dumps(dict(summary), ensure_ascii=False)
        if len(raw_s) > 2000:
            raw_s = json.dumps({"truncated": True, "original_chars": len(raw_s), "head": raw_s[:1800]}, ensure_ascii=False)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO wh_audit_runs(domain_id, passed, blocking_count, summary_json, created_at) VALUES (?,?,?,?,?)",
                (domain, 1 if passed else 0, int(blocking_count), raw_s, _now_iso()),
            )

    def get_cached_doi(self, doi: str, *, max_age_days: int = 30) -> Optional[Dict[str, Any]]:
        norm = (doi or "").strip().lower()
        if not norm:
            return None
        with self._connect(write=False) as conn:
            row = conn.execute(
                "SELECT doi, title, year, retracted, pulled, notice_doi, source, checked_at FROM wh_cite_cache WHERE doi = ?",
                (norm,),
            ).fetchone()
            if not row:
                return None
            rec = dict(row)
            rec["retracted"] = bool(rec["retracted"])
            rec["pulled"] = bool(rec["pulled"])
            if not (rec["retracted"] or rec["pulled"]) and max_age_days > 0:
                try:
                    ts = _dt.datetime.strptime(str(rec["checked_at"]), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=_dt.timezone.utc)
                    if (_dt.datetime.now(_dt.timezone.utc) - ts).days > max_age_days:
                        return None
                except ValueError:
                    pass
            return rec

    def upsert_cached_doi(
        self,
        doi: str,
        *,
        title: str = "",
        year: int = 0,
        retracted: bool = False,
        pulled: bool = False,
        notice_doi: str = "",
        source: str = "live",
    ) -> None:
        norm = (doi or "").strip().lower()
        if not norm:
            return
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO wh_cite_cache(doi, title, year, retracted, pulled, notice_doi, source, checked_at) "
                "VALUES (?,?,?,?,?,?,?,?) "
                "ON CONFLICT(doi) DO UPDATE SET title=CASE WHEN excluded.title<>'' THEN excluded.title ELSE title END, "
                "year=CASE WHEN excluded.year>0 THEN excluded.year ELSE year END, "
                "retracted=MAX(retracted, excluded.retracted), pulled=MAX(pulled, excluded.pulled), "
                "notice_doi=CASE WHEN excluded.notice_doi<>'' THEN excluded.notice_doi ELSE notice_doi END, "
                "source=excluded.source, checked_at=excluded.checked_at",
                (norm, title, int(year or 0), 1 if retracted else 0, 1 if pulled else 0, notice_doi, source, _now_iso()),
            )


__all__ = ["WriteHubStore"]
