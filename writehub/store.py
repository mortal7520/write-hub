"""Zero-dependency SQLite WAL operational store with FTS5/BM25 governed memory, voice vault, and OTLP traces."""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import re
import sqlite3
import time
import uuid
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence

from .contracts import default_data_dir

_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]")


def _tokenize_bm25(text: str) -> List[str]:
    low = text.lower()
    words = re.findall(r"[A-Za-z0-9_]{2,}", low)
    hanzi = re.findall(r"[\u4e00-\u9fff]", text)
    bigrams = [hanzi[i] + hanzi[i + 1] for i in range(len(hanzi) - 1)]
    return words + hanzi + bigrams


def _bm25_rank(query: str, docs: Sequence[Mapping[str, Any]], limit: int) -> List[Dict[str, Any]]:
    q_tokens = _tokenize_bm25(query)
    if not docs:
        return []
    if not q_tokens:
        return [dict(d) for d in docs[:limit]]

    tokenized = [_tokenize_bm25(f"{d.get('title', '')} {d.get('body', '')} {d.get('slug', '')}") for d in docs]
    n_docs = len(docs)
    avgdl = sum(len(t) for t in tokenized) / max(1, n_docs)
    df: Counter[str] = Counter()
    for toks in tokenized:
        df.update(set(toks))

    k1, b = 1.4, 0.75
    scored: List[tuple[float, Dict[str, Any]]] = []
    for doc, toks in zip(docs, tokenized):
        tf = Counter(toks)
        dl = len(toks) or 1
        score = 0.0
        for qt in set(q_tokens):
            freq = tf.get(qt, 0)
            if freq == 0:
                continue
            idf = math.log(1.0 + (n_docs - df[qt] + 0.5) / (df[qt] + 0.5))
            score += idf * (freq * (k1 + 1.0)) / (freq + k1 * (1.0 - b + b * dl / max(1.0, avgdl)))
        if score > 0.0:
            item = dict(doc)
            item["score"] = round(score, 4)
            scored.append((score, item))

    scored.sort(key=lambda pair: (-pair[0], -float(pair[1].get("updated_at", 0.0))))
    return [item for _, item in scored[:limit]]


def resolve_db_path(db_path: Optional[Path] = None) -> Path:
    if db_path is not None:
        return Path(db_path)
    return default_data_dir() / "writehub.sqlite"


class WriteHubStore:
    """Thread-safe local-first SQLite WAL persistence layer for WriteHub v2.0."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = resolve_db_path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.fts5_enabled = False
        self._init_schema()

    @contextlib.contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS audit_runs (
                    run_id TEXT PRIMARY KEY,
                    created_at REAL NOT NULL,
                    domain_id TEXT NOT NULL,
                    passed INTEGER NOT NULL,
                    blocking_count INTEGER NOT NULL,
                    source_label TEXT DEFAULT '',
                    payload_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS evidence_ledgers (
                    ledger_id TEXT PRIMARY KEY,
                    created_at REAL NOT NULL,
                    source_label TEXT NOT NULL,
                    facts_count INTEGER NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS learned_diff_rules (
                    rule_key TEXT PRIMARY KEY,
                    updated_at REAL NOT NULL,
                    domain_id TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS handoff_receipts (
                    handoff_id TEXT PRIMARY KEY,
                    created_at REAL NOT NULL,
                    target TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    status TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS voice_profiles (
                    profile_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    domain_id TEXT NOT NULL,
                    trust_tier TEXT NOT NULL DEFAULT 'speculative',
                    sample_count INTEGER NOT NULL DEFAULT 1,
                    supersedes_id TEXT DEFAULT '',
                    superseded_by TEXT DEFAULT '',
                    metrics_json TEXT NOT NULL,
                    negative_constraints_json TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS writing_memories (
                    mem_id TEXT PRIMARY KEY,
                    slug TEXT UNIQUE NOT NULL,
                    kind TEXT NOT NULL,
                    domain_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    body TEXT NOT NULL,
                    tags_json TEXT NOT NULL DEFAULT '[]',
                    trust_tier TEXT NOT NULL DEFAULT 'observed',
                    supersedes_slug TEXT DEFAULT '',
                    superseded_by TEXT DEFAULT '',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS edit_diff_events (
                    event_id TEXT PRIMARY KEY,
                    created_at REAL NOT NULL,
                    domain_id TEXT NOT NULL,
                    source_label TEXT NOT NULL,
                    hunk_sha256 TEXT DEFAULT '',
                    edit_distance_ratio REAL NOT NULL DEFAULT 0.0,
                    extracted_rules_json TEXT NOT NULL,
                    unified_diff TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS writing_projects (
                    project_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    domain_id TEXT NOT NULL,
                    target_words INTEGER NOT NULL DEFAULT 2500,
                    status TEXT NOT NULL DEFAULT 'active',
                    outline_json TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS otlp_spans (
                    span_id TEXT PRIMARY KEY,
                    trace_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    start_ns INTEGER NOT NULL,
                    end_ns INTEGER NOT NULL,
                    attributes_json TEXT NOT NULL
                );
                """
            )
            try:
                conn.execute(
                    "CREATE VIRTUAL TABLE IF NOT EXISTS writing_memories_fts "
                    "USING fts5(slug, title, body, domain_id);"
                )
                self.fts5_enabled = True
            except sqlite3.OperationalError:
                self.fts5_enabled = False

    def record_audit_run(
        self,
        *,
        domain_id: str,
        passed: bool,
        blocking_count: int,
        payload: Mapping[str, Any],
        source_label: str = "",
    ) -> str:
        run_id = f"run_{uuid.uuid4().hex[:12]}"
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO audit_runs(run_id, created_at, domain_id, passed, blocking_count, source_label, payload_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    run_id,
                    time.time(),
                    domain_id,
                    1 if passed else 0,
                    int(blocking_count),
                    source_label,
                    json.dumps(dict(payload), ensure_ascii=False),
                ),
            )
        return run_id

    def recent_runs(self, limit: int = 10) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT run_id, created_at, domain_id, passed, blocking_count, source_label "
                "FROM audit_runs ORDER BY created_at DESC LIMIT ?",
                (max(1, min(100, int(limit))),),
            ).fetchall()
        return [dict(r) for r in rows]

    def save_evidence_ledger(self, source_label: str, payload: Mapping[str, Any], facts_count: int) -> str:
        lid = f"ev_{uuid.uuid4().hex[:12]}"
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO evidence_ledgers(ledger_id, created_at, source_label, facts_count, payload_json) "
                "VALUES (?, ?, ?, ?, ?)",
                (lid, time.time(), source_label, int(facts_count), json.dumps(dict(payload), ensure_ascii=False)),
            )
        return lid

    def save_learned_rule(self, rule_key: str, domain_id: str, summary: str, payload: Mapping[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO learned_diff_rules(rule_key, updated_at, domain_id, summary, payload_json) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(rule_key) DO UPDATE SET updated_at=excluded.updated_at, domain_id=excluded.domain_id, "
                "summary=excluded.summary, payload_json=excluded.payload_json",
                (rule_key, time.time(), domain_id, summary, json.dumps(dict(payload), ensure_ascii=False)),
            )

    def increment_learned_rule(
        self,
        rule_key: str,
        domain_id: str,
        summary: str,
        payload: Mapping[str, Any],
    ) -> Dict[str, Any]:
        """Record or reinforce a learned edit-diff rule, promoting trust_tier at 2 and >=3 occurrences."""
        now = time.time()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM learned_diff_rules WHERE rule_key = ?",
                (rule_key,),
            ).fetchone()
            prev = json.loads(row["payload_json"]) if row is not None else {}
            count = int(prev.get("occurrences", 0)) + 1
            tier = "verified" if count >= 3 else ("observed" if count == 2 else "speculative")
            merged = dict(prev)
            merged.update(dict(payload))
            merged["occurrences"] = count
            merged["trust_tier"] = tier
            merged["last_seen"] = now
            conn.execute(
                "INSERT INTO learned_diff_rules(rule_key, updated_at, domain_id, summary, payload_json) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(rule_key) DO UPDATE SET updated_at=excluded.updated_at, domain_id=excluded.domain_id, "
                "summary=excluded.summary, payload_json=excluded.payload_json",
                (rule_key, now, domain_id, summary, json.dumps(merged, ensure_ascii=False)),
            )
        return {"rule_key": rule_key, "domain_id": domain_id, "summary": summary, **merged}

    def list_learned_rules(
        self,
        *,
        domain_id: Optional[str] = None,
        min_tier: str = "speculative",
        limit: int = 30,
    ) -> List[Dict[str, Any]]:
        order = {"speculative": 1, "observed": 2, "verified": 3}
        min_rank = order.get(min_tier, 1)
        with self._connect() as conn:
            if domain_id:
                rows = conn.execute(
                    "SELECT rule_key, updated_at, domain_id, summary, payload_json FROM learned_diff_rules "
                    "WHERE domain_id = ? OR domain_id = 'global' ORDER BY updated_at DESC LIMIT ?",
                    (domain_id, max(1, min(200, int(limit)))),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT rule_key, updated_at, domain_id, summary, payload_json FROM learned_diff_rules "
                    "ORDER BY updated_at DESC LIMIT ?",
                    (max(1, min(200, int(limit))),),
                ).fetchall()
        out: List[Dict[str, Any]] = []
        for r in rows:
            p = json.loads(r["payload_json"])
            tier = str(p.get("trust_tier", "speculative"))
            if order.get(tier, 1) >= min_rank:
                out.append(
                    {
                        "rule_key": r["rule_key"],
                        "updated_at": r["updated_at"],
                        "domain_id": r["domain_id"],
                        "summary": r["summary"],
                        **p,
                    }
                )
        return out

    def has_hunk_hash(self, hunk_sha256: str) -> bool:
        if not hunk_sha256:
            return False
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM edit_diff_events WHERE hunk_sha256 = ? LIMIT 1",
                (hunk_sha256,),
            ).fetchone()
        return row is not None

    def record_edit_diff_event(
        self,
        *,
        domain_id: str,
        source_label: str,
        edit_distance_ratio: float,
        extracted_rules: Sequence[Mapping[str, Any]],
        unified_diff: str,
        hunk_sha256: str = "",
    ) -> str:
        eid = f"ed_{uuid.uuid4().hex[:12]}"
        digest = hunk_sha256 or hashlib.sha256(unified_diff.encode("utf-8", errors="replace")).hexdigest()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO edit_diff_events(event_id, created_at, domain_id, source_label, hunk_sha256, edit_distance_ratio, extracted_rules_json, unified_diff) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    eid,
                    time.time(),
                    domain_id,
                    source_label,
                    digest,
                    float(edit_distance_ratio),
                    json.dumps(list(extracted_rules), ensure_ascii=False),
                    unified_diff[:16000],
                ),
            )
        return eid

    def upsert_memory(
        self,
        *,
        slug: str,
        kind: str,
        domain_id: str,
        title: str,
        body: str,
        tags: Sequence[str] = (),
        trust_tier: str = "observed",
        supersedes_slug: str = "",
    ) -> Dict[str, Any]:
        if trust_tier not in ("speculative", "observed", "verified"):
            raise ValueError("trust_tier must be speculative, observed, or verified")
        now = time.time()
        clean_slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", slug.strip()).strip("-")
        if not clean_slug:
            raise ValueError("slug must contain alphanumeric characters")

        with self._connect() as conn:
            if supersedes_slug and supersedes_slug != clean_slug:
                conn.execute(
                    "UPDATE writing_memories SET superseded_by = ?, updated_at = ? WHERE slug = ?",
                    (clean_slug, now, supersedes_slug),
                )
            existing = conn.execute(
                "SELECT mem_id, created_at FROM writing_memories WHERE slug = ?",
                (clean_slug,),
            ).fetchone()
            mem_id = existing["mem_id"] if existing is not None else f"mem_{uuid.uuid4().hex[:12]}"
            created = existing["created_at"] if existing is not None else now
            tags_str = json.dumps([str(t) for t in tags], ensure_ascii=False)
            conn.execute(
                "INSERT INTO writing_memories(mem_id, slug, kind, domain_id, title, body, tags_json, trust_tier, supersedes_slug, superseded_by, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?) "
                "ON CONFLICT(slug) DO UPDATE SET kind=excluded.kind, domain_id=excluded.domain_id, title=excluded.title, "
                "body=excluded.body, tags_json=excluded.tags_json, trust_tier=excluded.trust_tier, "
                "supersedes_slug=excluded.supersedes_slug, superseded_by='', updated_at=excluded.updated_at",
                (mem_id, clean_slug, kind, domain_id, title, body, tags_str, trust_tier, supersedes_slug, created, now),
            )
            if self.fts5_enabled:
                conn.execute("DELETE FROM writing_memories_fts WHERE slug = ?", (clean_slug,))
                conn.execute(
                    "INSERT INTO writing_memories_fts(slug, title, body, domain_id) VALUES (?, ?, ?, ?)",
                    (clean_slug, title, body, domain_id),
                )
        return {
            "mem_id": mem_id,
            "slug": clean_slug,
            "kind": kind,
            "domain_id": domain_id,
            "title": title,
            "trust_tier": trust_tier,
            "supersedes_slug": supersedes_slug,
        }

    def list_memories(
        self,
        *,
        domain_id: Optional[str] = None,
        kind: Optional[str] = None,
        active_only: bool = True,
        limit: int = 30,
    ) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Any] = []
        if active_only:
            clauses.append("(superseded_by IS NULL OR superseded_by = '')")
        if domain_id:
            clauses.append("(domain_id = ? OR domain_id = 'global')")
            params.append(domain_id)
        if kind:
            clauses.append("kind = ?")
            params.append(kind)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = (
            f"SELECT mem_id, slug, kind, domain_id, title, body, tags_json, trust_tier, supersedes_slug, superseded_by, updated_at "
            f"FROM writing_memories {where} ORDER BY updated_at DESC LIMIT ?"
        )
        params.append(max(1, min(2000, int(limit))))
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            item["tags"] = json.loads(item.pop("tags_json", "[]"))
            out.append(item)
        return out

    def search_memories(
        self,
        query: str,
        *,
        domain_id: Optional[str] = None,
        kind: Optional[str] = None,
        active_only: bool = True,
        limit: int = 10,
    ) -> List[Dict[str, Any]]:
        q = query.strip()
        if not q:
            return self.list_memories(domain_id=domain_id, kind=kind, active_only=active_only, limit=limit)

        merged: Dict[str, Dict[str, Any]] = {}
        with self._connect() as conn:
            if self.fts5_enabled:
                fts_terms = [t for t in re.findall(r"[A-Za-z0-9_]{2,}|[\u4e00-\u9fff]{2,}", q)]
                if fts_terms:
                    fts_query = " OR ".join('"' + t.replace('"', '""') + '"' for t in fts_terms[:8])
                    clauses: List[str] = ["writing_memories_fts MATCH ?"]
                    params: List[Any] = [fts_query]
                    if active_only:
                        clauses.append("(m.superseded_by IS NULL OR m.superseded_by = '')")
                    if domain_id:
                        clauses.append("(m.domain_id = ? OR m.domain_id = 'global')")
                        params.append(domain_id)
                    if kind:
                        clauses.append("m.kind = ?")
                        params.append(kind)
                    sql_fts = (
                        "SELECT m.mem_id, m.slug, m.kind, m.domain_id, m.title, m.body, m.tags_json, "
                        "m.trust_tier, m.supersedes_slug, m.superseded_by, m.updated_at "
                        "FROM writing_memories_fts JOIN writing_memories m ON writing_memories_fts.slug = m.slug "
                        f"WHERE {' AND '.join(clauses)} ORDER BY bm25(writing_memories_fts) LIMIT 200"
                    )
                    try:
                        for r in conn.execute(sql_fts, params).fetchall():
                            item = dict(r)
                            item["tags"] = json.loads(item.pop("tags_json", "[]"))
                            merged[item["slug"]] = item
                    except sqlite3.OperationalError:
                        # Safe fallback when FTS5 query parser rejects unusual tokens
                        merged.clear()

            # SQL LIKE union guarantees CJK unsegmented phrases & old entries > 200 rows are never missed
            like_terms = re.findall(r"[A-Za-z0-9_]{2,}|[\u4e00-\u9fff]{2,}", q)[:4] or [q[:24]]
            for lt in like_terms:
                pat = f"%{lt}%"
                clauses_l: List[str] = ["(title LIKE ? OR body LIKE ? OR slug LIKE ?)"]
                params_l: List[Any] = [pat, pat, pat]
                if active_only:
                    clauses_l.append("(superseded_by IS NULL OR superseded_by = '')")
                if domain_id:
                    clauses_l.append("(domain_id = ? OR domain_id = 'global')")
                    params_l.append(domain_id)
                if kind:
                    clauses_l.append("kind = ?")
                    params_l.append(kind)
                sql_l = (
                    "SELECT mem_id, slug, kind, domain_id, title, body, tags_json, trust_tier, supersedes_slug, superseded_by, updated_at "
                    f"FROM writing_memories WHERE {' AND '.join(clauses_l)} ORDER BY updated_at DESC LIMIT 200"
                )
                for r in conn.execute(sql_l, params_l).fetchall():
                    item = dict(r)
                    item["tags"] = json.loads(item.pop("tags_json", "[]"))
                    merged.setdefault(item["slug"], item)

        for item in self.list_memories(domain_id=domain_id, kind=kind, active_only=active_only, limit=300):
            merged.setdefault(item["slug"], item)

        return _bm25_rank(q, list(merged.values()), limit=max(1, min(50, int(limit))))

    def save_voice_profile(
        self,
        *,
        name: str,
        domain_id: str,
        metrics: Mapping[str, Any],
        negative_constraints: Sequence[str] = (),
        trust_tier: str = "observed",
        sample_count: int = 1,
        supersedes_id: str = "",
    ) -> Dict[str, Any]:
        pid = f"vp_{uuid.uuid4().hex[:12]}"
        now = time.time()
        with self._connect() as conn:
            if supersedes_id:
                conn.execute(
                    "UPDATE voice_profiles SET superseded_by = ?, updated_at = ? WHERE profile_id = ?",
                    (pid, now, supersedes_id),
                )
            conn.execute(
                "INSERT INTO voice_profiles(profile_id, name, domain_id, trust_tier, sample_count, supersedes_id, superseded_by, metrics_json, negative_constraints_json, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, '', ?, ?, ?, ?)",
                (
                    pid,
                    name,
                    domain_id,
                    trust_tier,
                    int(sample_count),
                    supersedes_id,
                    json.dumps(dict(metrics), ensure_ascii=False),
                    json.dumps([str(c) for c in negative_constraints], ensure_ascii=False),
                    now,
                    now,
                ),
            )
        return {
            "profile_id": pid,
            "name": name,
            "domain_id": domain_id,
            "trust_tier": trust_tier,
            "sample_count": int(sample_count),
            "supersedes_id": supersedes_id,
        }

    def list_voice_profiles(self, *, domain_id: Optional[str] = None, active_only: bool = True, limit: int = 20) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Any] = []
        if active_only:
            clauses.append("(superseded_by IS NULL OR superseded_by = '')")
        if domain_id:
            clauses.append("(domain_id = ? OR domain_id = 'global')")
            params.append(domain_id)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"SELECT * FROM voice_profiles {where} ORDER BY updated_at DESC LIMIT ?"
        params.append(max(1, min(100, int(limit))))
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            item["metrics"] = json.loads(item.pop("metrics_json", "{}"))
            item["negative_constraints"] = json.loads(item.pop("negative_constraints_json", "[]"))
            out.append(item)
        return out

    def save_project(
        self,
        *,
        title: str,
        domain_id: str,
        target_words: int,
        outline: Mapping[str, Any],
        status: str = "planned",
    ) -> str:
        prid = f"prj_{uuid.uuid4().hex[:12]}"
        now = time.time()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO writing_projects(project_id, title, domain_id, target_words, status, outline_json, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (prid, title, domain_id, int(target_words), status, json.dumps(dict(outline), ensure_ascii=False), now, now),
            )
        return prid

    def list_projects(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT project_id, title, domain_id, target_words, status, created_at, updated_at "
                "FROM writing_projects ORDER BY updated_at DESC LIMIT ?",
                (max(1, min(100, int(limit))),),
            ).fetchall()
        return [dict(r) for r in rows]

    def record_otlp_span(
        self,
        *,
        name: str,
        start_ns: int,
        end_ns: int,
        attributes: Mapping[str, Any],
    ) -> str:
        sid = uuid.uuid4().hex[:16]
        tid = uuid.uuid4().hex
        # Metadata-only guarantee: keep bounded short scalars only (max 24 keys, <=256 chars)
        safe_attrs: Dict[str, Any] = {}
        for k, v in attributes.items():
            if not isinstance(v, (str, int, float, bool)):
                continue
            safe_attrs[str(k)[:64]] = v[:256] if isinstance(v, str) else v
            if len(safe_attrs) >= 24:
                break
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO otlp_spans(span_id, trace_id, name, start_ns, end_ns, attributes_json) VALUES (?, ?, ?, ?, ?, ?)",
                (sid, tid, name, int(start_ns), int(end_ns), json.dumps(safe_attrs, ensure_ascii=False)),
            )
        return sid

    def export_otlp_traces(self, limit: int = 50) -> Dict[str, Any]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT span_id, trace_id, name, start_ns, end_ns, attributes_json FROM otlp_spans ORDER BY end_ns DESC LIMIT ?",
                (max(1, min(200, int(limit))),),
            ).fetchall()
        spans = []
        for r in rows:
            attrs = json.loads(r["attributes_json"])
            spans.append(
                {
                    "traceId": r["trace_id"],
                    "spanId": r["span_id"],
                    "name": r["name"],
                    "startTimeUnixNano": str(r["start_ns"]),
                    "endTimeUnixNano": str(r["end_ns"]),
                    "attributes": [{"key": k, "value": {"stringValue": str(v)}} for k, v in attrs.items()],
                }
            )
        return {
            "resourceSpans": [
                {
                    "resource": {
                        "attributes": [
                            {"key": "service.name", "value": {"stringValue": "write-hub"}},
                            {"key": "gen_ai.system", "value": {"stringValue": "writehub"}},
                        ]
                    },
                    "scopeSpans": [{"scope": {"name": "writehub.genai", "version": "2.0.0"}, "spans": spans}],
                }
            ]
        }

    def record_handoff_receipt(
        self,
        *,
        target: str,
        payload_sha256: str,
        status: str,
        payload: Mapping[str, Any],
    ) -> str:
        hid = f"ho_{uuid.uuid4().hex[:12]}"
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO handoff_receipts(handoff_id, created_at, target, payload_sha256, status, payload_json) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (hid, time.time(), target, payload_sha256, status, json.dumps(dict(payload), ensure_ascii=False)),
            )
        return hid

    def stats(self) -> Dict[str, Any]:
        with self._connect() as conn:
            runs = conn.execute("SELECT COUNT(*) FROM audit_runs").fetchone()[0]
            ledgers = conn.execute("SELECT COUNT(*) FROM evidence_ledgers").fetchone()[0]
            rules = conn.execute("SELECT COUNT(*) FROM learned_diff_rules").fetchone()[0]
            handoffs = conn.execute("SELECT COUNT(*) FROM handoff_receipts").fetchone()[0]
            memories = conn.execute("SELECT COUNT(*) FROM writing_memories WHERE superseded_by IS NULL OR superseded_by = ''").fetchone()[0]
            voices = conn.execute("SELECT COUNT(*) FROM voice_profiles WHERE superseded_by IS NULL OR superseded_by = ''").fetchone()[0]
            diffs = conn.execute("SELECT COUNT(*) FROM edit_diff_events").fetchone()[0]
            projects = conn.execute("SELECT COUNT(*) FROM writing_projects").fetchone()[0]
        return {
            "db_path": str(self.db_path),
            "fts5_enabled": self.fts5_enabled,
            "audit_runs": int(runs),
            "evidence_ledgers": int(ledgers),
            "learned_diff_rules": int(rules),
            "handoff_receipts": int(handoffs),
            "active_memories": int(memories),
            "active_voice_profiles": int(voices),
            "edit_diff_events": int(diffs),
            "writing_projects": int(projects),
        }
