"""SQLite WAL + FTS5/BM25 persistence store for memories, voices, rules, dossiers & OTLP spans."""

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
from .fast_core import bump_cache_epoch
_JD = lambda x: json.dumps(x, ensure_ascii=False)
def _tok(txt: str) -> List[str]:
    low = txt.lower()
    hz = re.findall(r"[\u4e00-\u9fff]", txt)
    return re.findall(r"[A-Za-z0-9_]{2,}", low) + hz + [hz[i] + hz[i + 1] for i in range(len(hz) - 1)]
def _bm25(query: str, docs: Sequence[Mapping[str, Any]], limit: int) -> List[Dict[str, Any]]:
    qts = _tok(query)
    if not docs or not qts:
        return [dict(d) for d in docs[:limit]]
    tks = [_tok(f"{d.get('title', '')} {d.get('body', '')} {d.get('slug', '')}") for d in docs]
    n_d, avgdl = len(docs), sum(len(t) for t in tks) / max(1, len(docs))
    df: Counter[str] = Counter()
    for t in tks:
        df.update(set(t))
    out = []
    for doc, tk in zip(docs, tks):
        tf, dl, sc = Counter(tk), len(tk) or 1, 0.0
        for qt in set(qts):
            fq, dfq = float(tf.get(qt, 0)), df.get(qt, 0)
            if fq == 0 and len(qt) >= 3 and qt.isascii() and (pm := [dt for dt in tf if dt.startswith(qt)]):
                fq, dfq = 0.65 * sum(tf[dt] for dt in pm[:3]), max(1, df.get(pm[0], 1))
            if fq > 0:
                sc += math.log(1.0 + max(0.0, (n_d - dfq + 0.5) / (dfq + 0.5))) * (fq * 2.4) / (fq + 1.4 * (0.25 + 0.75 * dl / max(1.0, avgdl)))
        if sc > 0.0:
            out.append((sc, {**dict(doc), "score": round(sc, 4)}))
    out.sort(key=lambda p: (-p[0], -float(p[1].get("updated_at", 0.0))))
    return [x for _, x in out[:limit]]
def resolve_db_path(db_path: Optional[Path] = None) -> Path:
    return Path(db_path) if db_path is not None else default_data_dir() / "writehub.sqlite"
class WriteHubStore:
    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = resolve_db_path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.fts5_enabled = False
        with self._connect() as c:
            c.executescript(
                "CREATE TABLE IF NOT EXISTS audit_runs (run_id TEXT PRIMARY KEY, created_at REAL NOT NULL, domain_id TEXT NOT NULL, passed INTEGER NOT NULL, blocking_count INTEGER NOT NULL, source_label TEXT DEFAULT '', payload_json TEXT NOT NULL);"
                "CREATE TABLE IF NOT EXISTS evidence_ledgers (ledger_id TEXT PRIMARY KEY, created_at REAL NOT NULL, source_label TEXT NOT NULL, facts_count INTEGER NOT NULL, payload_json TEXT NOT NULL);"
                "CREATE TABLE IF NOT EXISTS learned_diff_rules (rule_key TEXT PRIMARY KEY, updated_at REAL NOT NULL, domain_id TEXT NOT NULL, summary TEXT NOT NULL, payload_json TEXT NOT NULL);"
                "CREATE TABLE IF NOT EXISTS handoff_receipts (handoff_id TEXT PRIMARY KEY, created_at REAL NOT NULL, target TEXT NOT NULL, payload_sha256 TEXT NOT NULL, status TEXT NOT NULL, payload_json TEXT NOT NULL);"
                "CREATE TABLE IF NOT EXISTS voice_profiles (profile_id TEXT PRIMARY KEY, name TEXT NOT NULL, domain_id TEXT NOT NULL, trust_tier TEXT NOT NULL DEFAULT 'speculative', sample_count INTEGER NOT NULL DEFAULT 1, supersedes_id TEXT DEFAULT '', superseded_by TEXT DEFAULT '', metrics_json TEXT NOT NULL, negative_constraints_json TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL);"
                "CREATE TABLE IF NOT EXISTS writing_memories (mem_id TEXT PRIMARY KEY, slug TEXT UNIQUE NOT NULL, kind TEXT NOT NULL, domain_id TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, tags_json TEXT NOT NULL DEFAULT '[]', trust_tier TEXT NOT NULL DEFAULT 'observed', supersedes_slug TEXT DEFAULT '', superseded_by TEXT DEFAULT '', created_at REAL NOT NULL, updated_at REAL NOT NULL);"
                "CREATE TABLE IF NOT EXISTS edit_diff_events (event_id TEXT PRIMARY KEY, created_at REAL NOT NULL, domain_id TEXT NOT NULL, source_label TEXT NOT NULL, hunk_sha256 TEXT DEFAULT '', edit_distance_ratio REAL NOT NULL DEFAULT 0.0, extracted_rules_json TEXT NOT NULL, unified_diff TEXT NOT NULL);"
                "CREATE TABLE IF NOT EXISTS writing_projects (project_id TEXT PRIMARY KEY, title TEXT NOT NULL, domain_id TEXT NOT NULL, target_words INTEGER NOT NULL DEFAULT 2500, status TEXT NOT NULL DEFAULT 'active', outline_json TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL);"
                "CREATE TABLE IF NOT EXISTS otlp_spans (span_id TEXT PRIMARY KEY, trace_id TEXT NOT NULL, name TEXT NOT NULL, start_ns INTEGER NOT NULL, end_ns INTEGER NOT NULL, attributes_json TEXT NOT NULL);"
                "CREATE TABLE IF NOT EXISTS calibration_specs (spec_id TEXT PRIMARY KEY, domain_id TEXT NOT NULL, source_mode TEXT NOT NULL, exemplar_count INTEGER NOT NULL DEFAULT 0, spec_json TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL);"
                "CREATE TABLE IF NOT EXISTS research_dossiers (dossier_id TEXT PRIMARY KEY, topic TEXT NOT NULL, domain_id TEXT NOT NULL, sources_count INTEGER NOT NULL DEFAULT 0, coverage_ratio REAL NOT NULL DEFAULT 0.0, dossier_json TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL);"
            )
            cols = {str(r["name"]) for r in c.execute("PRAGMA table_info(writing_memories)").fetchall()}
            for col, ddl in (("trust_tier", "TEXT NOT NULL DEFAULT 'observed'"), ("supersedes_slug", "TEXT NOT NULL DEFAULT ''"), ("superseded_by", "TEXT NOT NULL DEFAULT ''")):
                if col not in cols:
                    c.execute(f"ALTER TABLE writing_memories ADD COLUMN {col} {ddl}")
            c.execute("PRAGMA user_version = 2;")
            try:
                c.execute("CREATE VIRTUAL TABLE IF NOT EXISTS writing_memories_fts USING fts5(slug, title, body, domain_id);")
                self.fts5_enabled = True
            except sqlite3.OperationalError:
                self.fts5_enabled = False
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
    def _put(self, sql: str, params: Tuple[Any, ...]) -> None:
        with self._connect() as c:
            c.execute(sql, params)
    def _all(self, sql: str, params: Sequence[Any] = ()) -> List[sqlite3.Row]:
        with self._connect() as c:
            return c.execute(sql, params).fetchall()
    def record_audit_run(self, *, domain_id: str, passed: bool, blocking_count: int, payload: Mapping[str, Any], source_label: str = "") -> str:
        rid = f"run_{uuid.uuid4().hex[:12]}"
        self._put("INSERT INTO audit_runs VALUES (?,?,?,?,?,?,?)", (rid, time.time(), domain_id, int(passed), int(blocking_count), source_label, _JD(dict(payload))))
        return rid
    def recent_runs(self, limit: int = 10) -> List[Dict[str, Any]]:
        return [dict(r) for r in self._all("SELECT run_id,created_at,domain_id,passed,blocking_count,source_label FROM audit_runs ORDER BY created_at DESC LIMIT ?", (max(1, min(100, int(limit))),))]
    def save_evidence_ledger(self, source_label: str, payload: Mapping[str, Any], facts_count: int) -> str:
        lid = f"ev_{uuid.uuid4().hex[:12]}"
        self._put("INSERT INTO evidence_ledgers VALUES (?,?,?,?,?)", (lid, time.time(), source_label, int(facts_count), _JD(dict(payload))))
        return lid
    def save_learned_rule(self, rule_key: str, domain_id: str, summary: str, payload: Mapping[str, Any]) -> None:
        self._put("INSERT INTO learned_diff_rules VALUES (?,?,?,?,?) ON CONFLICT(rule_key) DO UPDATE SET updated_at=excluded.updated_at,domain_id=excluded.domain_id,summary=excluded.summary,payload_json=excluded.payload_json", (rule_key, time.time(), domain_id, summary, _JD(dict(payload))))
        bump_cache_epoch()
    def increment_learned_rule(self, rule_key: str, domain_id: str, summary: str, payload: Mapping[str, Any]) -> Dict[str, Any]:
        now = time.time()
        with self._connect() as c:
            row = c.execute("SELECT payload_json FROM learned_diff_rules WHERE rule_key=?", (rule_key,)).fetchone()
            prev = json.loads(row["payload_json"]) if row is not None else {}
            cnt = int(prev.get("occurrences", 0)) + 1
            merged = {**prev, **dict(payload), "occurrences": cnt, "trust_tier": "verified" if cnt >= 3 else ("observed" if cnt == 2 else "speculative"), "last_seen": now}
            c.execute("INSERT INTO learned_diff_rules VALUES (?,?,?,?,?) ON CONFLICT(rule_key) DO UPDATE SET updated_at=excluded.updated_at,domain_id=excluded.domain_id,summary=excluded.summary,payload_json=excluded.payload_json", (rule_key, now, domain_id, summary, _JD(merged)))
        bump_cache_epoch()
        return {"rule_key": rule_key, "domain_id": domain_id, "summary": summary, **merged}
    def list_learned_rules(self, *, domain_id: Optional[str] = None, min_tier: str = "speculative", limit: int = 30) -> List[Dict[str, Any]]:
        ord_m, lim = {"speculative": 1, "observed": 2, "verified": 3}, max(1, min(200, int(limit)))
        min_r = ord_m.get(min_tier, 1)
        rows = self._all("SELECT rule_key,updated_at,domain_id,summary,payload_json FROM learned_diff_rules WHERE domain_id=? OR domain_id='global' ORDER BY updated_at DESC LIMIT ?", (domain_id, lim)) if domain_id else self._all("SELECT rule_key,updated_at,domain_id,summary,payload_json FROM learned_diff_rules ORDER BY updated_at DESC LIMIT ?", (lim,))
        return [{"rule_key": r["rule_key"], "updated_at": r["updated_at"], "domain_id": r["domain_id"], "summary": r["summary"], **p} for r in rows if ord_m.get(str((p := json.loads(r["payload_json"])).get("trust_tier", "speculative")), 1) >= min_r]
    def has_hunk_hash(self, hunk_sha256: str) -> bool:
        return bool(hunk_sha256 and self._all("SELECT 1 FROM edit_diff_events WHERE hunk_sha256=? LIMIT 1", (hunk_sha256,)))
    def record_edit_diff_event(self, *, domain_id: str, source_label: str, edit_distance_ratio: float, extracted_rules: Sequence[Mapping[str, Any]], unified_diff: str, hunk_sha256: str = "") -> str:
        eid, dig = f"ed_{uuid.uuid4().hex[:12]}", hunk_sha256 or hashlib.sha256(unified_diff.encode("utf-8", errors="replace")).hexdigest()
        self._put("INSERT INTO edit_diff_events VALUES (?,?,?,?,?,?,?,?)", (eid, time.time(), domain_id, source_label, dig, float(edit_distance_ratio), _JD(list(extracted_rules)), unified_diff[:16000]))
        return eid
    def upsert_memory(self, *, slug: str, kind: str, domain_id: str, title: str, body: str, tags: Sequence[str] = (), trust_tier: str = "observed", supersedes_slug: str = "") -> Dict[str, Any]:
        if trust_tier not in ("speculative", "observed", "verified"):
            raise ValueError("trust_tier must be speculative, observed, or verified")
        if not (cs := re.sub(r"[^a-zA-Z0-9._-]+", "-", slug.strip()).strip("-")):
            raise ValueError("slug must contain alphanumeric characters")
        now = time.time()
        with self._connect() as c:
            if supersedes_slug and supersedes_slug != cs:
                c.execute("UPDATE writing_memories SET superseded_by=?,updated_at=? WHERE slug=?", (cs, now, supersedes_slug))
            ex = c.execute("SELECT mem_id,created_at FROM writing_memories WHERE slug=?", (cs,)).fetchone()
            mid, cr = (ex["mem_id"], ex["created_at"]) if ex is not None else (f"mem_{uuid.uuid4().hex[:12]}", now)
            c.execute("INSERT INTO writing_memories VALUES (?,?,?,?,?,?,?,?,?,'',?,?) ON CONFLICT(slug) DO UPDATE SET kind=excluded.kind,domain_id=excluded.domain_id,title=excluded.title,body=excluded.body,tags_json=excluded.tags_json,trust_tier=excluded.trust_tier,supersedes_slug=excluded.supersedes_slug,superseded_by='',updated_at=excluded.updated_at", (mid, cs, kind, domain_id, title, body, _JD([str(t) for t in tags]), trust_tier, supersedes_slug, cr, now))
            if self.fts5_enabled:
                c.execute("DELETE FROM writing_memories_fts WHERE slug=?", (cs,))
                c.execute("INSERT INTO writing_memories_fts(slug,title,body,domain_id) VALUES (?,?,?,?)", (cs, title, body, domain_id))
        bump_cache_epoch()
        return {"mem_id": mid, "slug": cs, "kind": kind, "domain_id": domain_id, "title": title, "trust_tier": trust_tier, "supersedes_slug": supersedes_slug}
    def _mem_clauses(self, *, domain_id: Optional[str], kind: Optional[str], active_only: bool, pfx: str = "") -> Tuple[List[str], List[Any]]:
        cl, ps = [], []
        if active_only:
            cl.append(f"({pfx}superseded_by IS NULL OR {pfx}superseded_by='')")
        if domain_id:
            cl.append(f"({pfx}domain_id=? OR {pfx}domain_id='global')")
            ps.append(domain_id)
        if kind:
            cl.append(f"{pfx}kind=?")
            ps.append(kind)
        return cl, ps
    def list_memories(self, *, domain_id: Optional[str] = None, kind: Optional[str] = None, active_only: bool = True, limit: int = 30) -> List[Dict[str, Any]]:
        cl, ps = self._mem_clauses(domain_id=domain_id, kind=kind, active_only=active_only)
        w = ("WHERE " + " AND ".join(cl)) if cl else ""
        ps.append(max(1, min(2000, int(limit))))
        return [{**dict(r), "tags": json.loads(r["tags_json"] or "[]")} for r in self._all(f"SELECT mem_id,slug,kind,domain_id,title,body,tags_json,trust_tier,supersedes_slug,superseded_by,updated_at FROM writing_memories {w} ORDER BY updated_at DESC LIMIT ?", ps)]
    def search_memories(self, query: str, *, domain_id: Optional[str] = None, kind: Optional[str] = None, active_only: bool = True, limit: int = 10) -> List[Dict[str, Any]]:
        if not (q := query.strip()):
            return self.list_memories(domain_id=domain_id, kind=kind, active_only=active_only, limit=limit)
        merged: Dict[str, Dict[str, Any]] = {}
        terms = re.findall(r"[A-Za-z0-9_]{2,}|[\u4e00-\u9fff]{2,}", q)
        with self._connect() as c:
            if self.fts5_enabled and terms:
                fq = " OR ".join(f'"{t.replace(chr(34), chr(34)*2)}"*' if t.isascii() and len(t) >= 3 else f'"{t.replace(chr(34), chr(34)*2)}"' for t in terms[:8])
                cl, ps = self._mem_clauses(domain_id=domain_id, kind=kind, active_only=active_only, pfx="m.")
                try:
                    for r in c.execute("SELECT m.mem_id,m.slug,m.kind,m.domain_id,m.title,m.body,m.tags_json,m.trust_tier,m.supersedes_slug,m.superseded_by,m.updated_at FROM writing_memories_fts JOIN writing_memories m ON writing_memories_fts.slug=m.slug WHERE " + " AND ".join(["writing_memories_fts MATCH ?"] + cl) + " ORDER BY bm25(writing_memories_fts) LIMIT 200", [fq] + ps).fetchall():
                        merged[r["slug"]] = {**dict(r), "tags": json.loads(r["tags_json"] or "[]")}
                except sqlite3.OperationalError:
                    merged.clear()
            cl_b, ps_b = self._mem_clauses(domain_id=domain_id, kind=kind, active_only=active_only)
            for lt in (terms[:4] or [q[:24]]):
                pat = f"%{lt}%"
                for r in c.execute("SELECT mem_id,slug,kind,domain_id,title,body,tags_json,trust_tier,supersedes_slug,superseded_by,updated_at FROM writing_memories WHERE " + " AND ".join(["(title LIKE ? OR body LIKE ? OR slug LIKE ?)"] + cl_b) + " ORDER BY updated_at DESC LIMIT 200", [pat, pat, pat] + ps_b).fetchall():
                    merged.setdefault(r["slug"], {**dict(r), "tags": json.loads(r["tags_json"] or "[]")})
        for it in self.list_memories(domain_id=domain_id, kind=kind, active_only=active_only, limit=300):
            merged.setdefault(it["slug"], it)
        for v in merged.values():
            v.pop("tags_json", None)
        return _bm25(q, list(merged.values()), limit=max(1, min(50, int(limit))))
    def save_voice_profile(self, *, name: str, domain_id: str, metrics: Mapping[str, Any], negative_constraints: Sequence[str] = (), trust_tier: str = "observed", sample_count: int = 1, supersedes_id: str = "") -> Dict[str, Any]:
        pid, now = f"vp_{uuid.uuid4().hex[:12]}", time.time()
        with self._connect() as c:
            if supersedes_id:
                c.execute("UPDATE voice_profiles SET superseded_by=?,updated_at=? WHERE profile_id=?", (pid, now, supersedes_id))
            c.execute("INSERT INTO voice_profiles VALUES (?,?,?,?,?,?,'',?,?,?,?)", (pid, name, domain_id, trust_tier, int(sample_count), supersedes_id, _JD(dict(metrics)), _JD([str(x) for x in negative_constraints]), now, now))
        bump_cache_epoch()
        return {"profile_id": pid, "name": name, "domain_id": domain_id, "trust_tier": trust_tier, "sample_count": int(sample_count), "supersedes_id": supersedes_id}
    def list_voice_profiles(self, *, domain_id: Optional[str] = None, active_only: bool = True, limit: int = 20) -> List[Dict[str, Any]]:
        cl, ps = self._mem_clauses(domain_id=domain_id, kind=None, active_only=active_only)
        ps.append(max(1, min(100, int(limit))))
        w = ("WHERE " + " AND ".join(cl)) if cl else ""
        return [{**{k: v for k, v in dict(r).items() if k not in ("metrics_json", "negative_constraints_json")}, "metrics": json.loads(r["metrics_json"] or "{}"), "negative_constraints": json.loads(r["negative_constraints_json"] or "[]")} for r in self._all(f"SELECT * FROM voice_profiles {w} ORDER BY updated_at DESC LIMIT ?", ps)]
    def save_project(self, *, title: str, domain_id: str, target_words: int, outline: Mapping[str, Any], status: str = "planned") -> str:
        prid, now = f"prj_{uuid.uuid4().hex[:12]}", time.time()
        self._put("INSERT INTO writing_projects VALUES (?,?,?,?,?,?,?,?)", (prid, title, domain_id, int(target_words), status, _JD(dict(outline)), now, now))
        return prid
    def list_projects(self, limit: int = 20) -> List[Dict[str, Any]]:
        return [dict(r) for r in self._all("SELECT project_id,title,domain_id,target_words,status,created_at,updated_at FROM writing_projects ORDER BY updated_at DESC LIMIT ?", (max(1, min(100, int(limit))),))]
    def record_otlp_span(self, *, name: str, start_ns: int, end_ns: int, attributes: Mapping[str, Any]) -> str:
        sid = uuid.uuid4().hex[:16]
        safe = {str(k)[:64]: (v[:256] if isinstance(v, str) else v) for k, v in attributes.items() if isinstance(v, (str, int, float, bool))}
        self._put("INSERT INTO otlp_spans VALUES (?,?,?,?,?,?)", (sid, uuid.uuid4().hex, name, int(start_ns), int(end_ns), _JD(dict(list(safe.items())[:24]))))
        return sid
    def export_otlp_traces(self, limit: int = 50) -> Dict[str, Any]:
        spans = [{"traceId": r["trace_id"], "spanId": r["span_id"], "name": r["name"], "startTimeUnixNano": str(r["start_ns"]), "endTimeUnixNano": str(r["end_ns"]), "attributes": [{"key": k, "value": {"stringValue": str(v)}} for k, v in json.loads(r["attributes_json"]).items()]} for r in self._all("SELECT span_id,trace_id,name,start_ns,end_ns,attributes_json FROM otlp_spans ORDER BY end_ns DESC LIMIT ?", (max(1, min(200, int(limit))),))]
        return {"resourceSpans": [{"resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "write-hub"}}, {"key": "gen_ai.system", "value": {"stringValue": "writehub"}}]}, "scopeSpans": [{"scope": {"name": "writehub.genai", "version": "4.0.0"}, "spans": spans}]}]}
    def record_handoff_receipt(self, *, target: str, payload_sha256: str, status: str, payload: Mapping[str, Any]) -> str:
        hid = f"ho_{uuid.uuid4().hex[:12]}"
        self._put("INSERT INTO handoff_receipts VALUES (?,?,?,?,?,?)", (hid, time.time(), target, payload_sha256, status, _JD(dict(payload))))
        return hid
    def save_calibration_spec(self, spec: Mapping[str, Any]) -> str:
        sid, now = str(spec.get("spec_id") or f"rub_{uuid.uuid4().hex[:12]}"), time.time()
        self._put(
            "INSERT INTO calibration_specs VALUES (?,?,?,?,?,?,?) ON CONFLICT(spec_id) DO UPDATE SET source_mode=excluded.source_mode,exemplar_count=excluded.exemplar_count,spec_json=excluded.spec_json,updated_at=excluded.updated_at",
            (sid, str(spec.get("domain_id") or "general_prose_biz"), str(spec.get("source_mode") or "exemplar_induced"), int(spec.get("exemplar_count") or 0), _JD(dict(spec)), now, now),
        )
        return sid
    def list_calibration_specs(self, domain_id: Optional[str] = None, limit: int = 20) -> List[Dict[str, Any]]:
        w, ps = ("WHERE domain_id=?", [domain_id]) if domain_id else ("", [])
        ps.append(max(1, min(100, int(limit))))
        return [{**json.loads(r["spec_json"]), "updated_at": r["updated_at"]} for r in self._all(f"SELECT spec_json,updated_at FROM calibration_specs {w} ORDER BY updated_at DESC LIMIT ?", ps)]
    def save_research_dossier(self, dossier: Mapping[str, Any]) -> str:
        did, now = str(dossier.get("dossier_id") or f"dos_{uuid.uuid4().hex[:12]}"), time.time()
        self._put(
            "INSERT INTO research_dossiers VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(dossier_id) DO UPDATE SET sources_count=excluded.sources_count,coverage_ratio=excluded.coverage_ratio,dossier_json=excluded.dossier_json,updated_at=excluded.updated_at",
            (did, str(dossier.get("topic") or "")[:240], str(dossier.get("domain_id") or "general_prose_biz"), int(dossier.get("sources_count") or 0), float(dossier.get("coverage_ratio") or 0.0), _JD(dict(dossier)), now, now),
        )
        return did
    def list_research_dossiers(self, domain_id: Optional[str] = None, limit: int = 20) -> List[Dict[str, Any]]:
        w, ps = ("WHERE domain_id=?", [domain_id]) if domain_id else ("", [])
        ps.append(max(1, min(100, int(limit))))
        return [{**json.loads(r["dossier_json"]), "updated_at": r["updated_at"]} for r in self._all(f"SELECT dossier_json,updated_at FROM research_dossiers {w} ORDER BY updated_at DESC LIMIT ?", ps)]
    def stats(self) -> Dict[str, Any]:
        with self._connect() as c:
            cnt = {t: int(c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]) for t in ("audit_runs", "evidence_ledgers", "learned_diff_rules", "handoff_receipts", "edit_diff_events", "writing_projects", "otlp_spans", "calibration_specs", "research_dossiers")}
            am = int(c.execute("SELECT COUNT(*) FROM writing_memories WHERE superseded_by IS NULL OR superseded_by=''").fetchone()[0])
            av = int(c.execute("SELECT COUNT(*) FROM voice_profiles WHERE superseded_by IS NULL OR superseded_by=''").fetchone()[0])
        return {"db_path": str(self.db_path), "fts5_enabled": self.fts5_enabled, "active_memories": am, "active_voice_profiles": av, **cnt}
