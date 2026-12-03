"""Opt-in local telemetry ledger for stage latency P95, dead-rule radar & override hotspots."""

from __future__ import annotations

import json
import sqlite3
import sys
import time
import uuid
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from .contracts import default_data_dir
from .migrations import _open_db, migrate_database


class TelemetryLedger:
    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.explicit_db = db_path is not None
        self.enabled = self.explicit_db or ("unittest" not in sys.modules)
        self.db_path = Path(db_path) if db_path is not None else (default_data_dir() / "writehub.sqlite")
        if self.enabled:
            migrate_database(self.db_path)

    def _insert(self, kind: str, name: str, domain_id: str, latency_ms: float, count_val: int, meta: Mapping[str, Any]) -> str:
        if not self.enabled:
            return ""
        eid = f"tel_{uuid.uuid4().hex[:12]}"
        with _open_db(self.db_path) as conn:
            conn.execute(
                "INSERT INTO telemetry_events VALUES (?,?,?,?,?,?,?,?)",
                (eid, kind, name, domain_id, float(latency_ms), int(count_val), json.dumps(dict(meta), ensure_ascii=False), time.time()),
            )
        return eid

    def record_event(
        self, stage_name: str, domain_id: str = "general_prose_biz", *, latency_ms: float = 0.0, findings_count: int = 0, meta: Optional[Mapping[str, Any]] = None,
    ) -> str:
        return self._insert("stage", stage_name, domain_id, latency_ms, findings_count, meta or {})

    def record_rule_override(self, rule_id: str, *, domain_id: str = "general_prose_biz", reason: str = "user_override") -> str:
        return self._insert("rule_override", rule_id, domain_id, 0.0, 1, {"reason": reason[:200]})

    def summarize_hotspots(self, limit: int = 500) -> Dict[str, Any]:
        if not self.db_path.is_file():
            return {"ok": True, "events_count": 0, "stage_p95_ms": {}, "override_counts": {}, "false_positive_hotspots": []}
        migrate_database(self.db_path)
        with _open_db(self.db_path) as conn:
            rows = conn.execute(
                "SELECT kind, name, domain_id, latency_ms, count_val FROM telemetry_events ORDER BY created_at DESC LIMIT ?",
                (max(1, min(5000, int(limit))),),
            ).fetchall()
        lat_by_stage: Dict[str, List[float]] = defaultdict(list)
        overrides: Counter[str] = Counter()
        stage_events = 0
        for kind, name, _dom, lat, cnt in rows:
            if kind == "stage":
                stage_events += 1
                lat_by_stage[str(name)].append(float(lat))
            elif kind == "rule_override":
                overrides[str(name)] += max(1, int(cnt or 1))
        p95: Dict[str, float] = {}
        for st_name, vals in lat_by_stage.items():
            svals = sorted(vals)
            idx = min(len(svals) - 1, max(0, int(len(svals) * 0.95)))
            p95[st_name] = round(svals[idx], 4)
        hotspots = [{"rule_id": rid, "overrides": cnt} for rid, cnt in overrides.most_common(10) if cnt >= 2]
        return {
            "ok": True,
            "events_count": stage_events,
            "total_records": len(rows),
            "stage_p95_ms": p95,
            "override_counts": dict(overrides),
            "false_positive_hotspots": hotspots,
        }


__all__ = ["TelemetryLedger"]
