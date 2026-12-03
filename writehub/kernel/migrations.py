"""Atomic SQLite online backup, versioned v2->v4 schema migration & quarantine rollback."""

from __future__ import annotations

import contextlib
import shutil
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, Iterator, Optional


@contextlib.contextmanager
def _open_db(path: Path) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(path), timeout=10.0)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

TARGET_SCHEMA_VERSION = 4

SCHEMA_DDL_V4 = (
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
    "CREATE TABLE IF NOT EXISTS verified_citations (cite_hash TEXT PRIMARY KEY, doi TEXT DEFAULT '', title TEXT NOT NULL, verdict TEXT NOT NULL, retracted INTEGER NOT NULL DEFAULT 0, metadata_json TEXT NOT NULL, updated_at REAL NOT NULL);"
    "CREATE TABLE IF NOT EXISTS pua_checkpoints (checkpoint_id TEXT PRIMARY KEY, nonce TEXT NOT NULL, domain_id TEXT NOT NULL, operation TEXT NOT NULL, original_text TEXT NOT NULL, masked_text TEXT NOT NULL, registry_json TEXT NOT NULL, surgical_json TEXT NOT NULL, created_at REAL NOT NULL);"
    "CREATE TABLE IF NOT EXISTS telemetry_events (event_id TEXT PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL, domain_id TEXT NOT NULL, latency_ms REAL NOT NULL DEFAULT 0.0, count_val INTEGER NOT NULL DEFAULT 0, meta_json TEXT NOT NULL, created_at REAL NOT NULL);"
)


def migrate_database(
    db_path: Path, *, backup_dir: Optional[Path] = None, target_version: int = TARGET_SCHEMA_VERSION,
) -> Dict[str, Any]:
    target = Path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    pre_existing = target.is_file() and target.stat().st_size > 0
    backup_path: Optional[Path] = None
    cur_ver = 0
    if pre_existing:
        with _open_db(target) as src:
            cur_ver = int(src.execute("PRAGMA user_version;").fetchone()[0] or 0)
            if cur_ver < target_version:
                bdir = Path(backup_dir) if backup_dir is not None else (target.parent / "backups")
                bdir.mkdir(parents=True, exist_ok=True)
                backup_path = bdir / f"{target.stem}.v{cur_ver}.{int(time.time() * 1000)}.bak.sqlite"
                with _open_db(backup_path) as dst:
                    src.backup(dst)
    fts5_ok = False
    with _open_db(target) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.executescript(SCHEMA_DDL_V4)
        cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(writing_memories);").fetchall()}
        if cols and "slug" in cols and "mem_id" in cols:
            for col, ddl in (
                ("trust_tier", "TEXT NOT NULL DEFAULT 'observed'"),
                ("supersedes_slug", "TEXT NOT NULL DEFAULT ''"),
                ("superseded_by", "TEXT NOT NULL DEFAULT ''"),
            ):
                if col not in cols:
                    conn.execute(f"ALTER TABLE writing_memories ADD COLUMN {col} {ddl};")
        try:
            conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS writing_memories_fts USING fts5(slug, title, body, domain_id);")
            fts5_ok = True
        except sqlite3.OperationalError:
            fts5_ok = False
        if cur_ver < target_version:
            conn.execute(f"PRAGMA user_version = {int(target_version)};")
    return {
        "ok": True,
        "db_path": str(target),
        "from_version": cur_ver,
        "to_version": max(cur_ver, int(target_version)),
        "migrated": cur_ver < target_version,
        "backup_path": str(backup_path) if backup_path is not None else "",
        "fts5_enabled": fts5_ok,
    }


def rollback_database(db_path: Path, snapshot_path: Path) -> Dict[str, Any]:
    target, snap = Path(db_path), Path(snapshot_path)
    if not snap.is_file():
        raise FileNotFoundError(f"Snapshot does not exist: {snap}")
    with _open_db(snap) as chk:
        ic = str(chk.execute("PRAGMA integrity_check;").fetchone()[0])
        if ic.lower() != "ok":
            raise RuntimeError(f"Snapshot failed integrity_check: {ic}")
    q_ts = int(time.time() * 1000)
    for suf in ("-wal", "-shm"):
        side = Path(f"{target}{suf}")
        if side.is_file():
            q_dir = target.parent / "quarantine"
            q_dir.mkdir(parents=True, exist_ok=True)
            try:
                shutil.move(str(side), str(q_dir / f"{side.name}.{q_ts}.quarantined"))
            except OSError as exc:
                _ = exc
    target.parent.mkdir(parents=True, exist_ok=True)
    with _open_db(snap) as src, _open_db(target) as dst:
        src.backup(dst)
        restored_ver = int(dst.execute("PRAGMA user_version;").fetchone()[0] or 0)
    return {"ok": True, "db_path": str(target), "restored_from": str(snap), "user_version": restored_ver}


__all__ = ["SCHEMA_DDL_V4", "TARGET_SCHEMA_VERSION", "migrate_database", "rollback_database"]
