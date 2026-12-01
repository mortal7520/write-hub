"""Zero-dependency SQLite WAL operational store for WriteHub runs, ledgers, voice profiles, and receipts."""

from __future__ import annotations

import contextlib
import json
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, Optional

from .contracts import default_data_dir


def resolve_db_path(db_path: Optional[Path] = None) -> Path:
    if db_path is not None:
        return Path(db_path)
    return default_data_dir() / "writehub.sqlite"


class WriteHubStore:
    """Thread-safe local-first SQLite WAL persistence layer."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = resolve_db_path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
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
                """
            )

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
        return {
            "db_path": str(self.db_path),
            "audit_runs": int(runs),
            "evidence_ledgers": int(ledgers),
            "learned_diff_rules": int(rules),
            "handoff_receipts": int(handoffs),
        }
