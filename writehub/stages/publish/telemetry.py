"""Post-publish telemetry & reader-comment feedback loop (closes the real-world publishing flywheel)."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List, Mapping, Optional, Sequence

from ...kernel.manifest import is_module_enabled
from ...kernel.store import WriteHubStore

_FRICTION_PATTERNS: Sequence[tuple[str, re.Pattern[str]]] = (
    ("missing_evidence", re.compile(r"(?:数据来源|证据呢|有数据吗|胡说|没测过|source\?|citation|proof\?)", re.I)),
    ("too_long_or_slow", re.compile(r"(?:太长|铺垫太久|划走|啰嗦|废话多|too long|tl;?dr|get to the point)", re.I)),
    ("unclear_steps", re.compile(r"(?:怎么用|没看懂|步骤|跑不通|报错|how do i|unclear|doesn't work)", re.I)),
    ("ai_tone_complaint", re.compile(r"(?:AI味|机翻|套话|营销号|像机器人|sounds like ai|slop)", re.I)),
)


def record_publish_telemetry(
    store: Optional[WriteHubStore],
    doc_id: str,
    platform: str,
    metrics: Mapping[str, Any],
    *,
    comments: Sequence[str] = (),
) -> Dict[str, Any]:
    """Persist real post-publish engagement metrics & reader comments into local SQLite."""
    if not is_module_enabled("stages.publish"):
        return {"ok": True, "status": "detached"}
    if store is None:
        return {"ok": False, "status": "store_disabled", "error": "Store is disabled."}
    return store.record_telemetry(doc_id, platform, metrics, comments)


def analyze_publish_telemetry(
    store: Optional[WriteHubStore],
    *,
    doc_id: str = "",
    platform: str = "",
    limit: int = 50,
) -> Dict[str, Any]:
    """Aggregate real post-publish metrics and extract recurring reader friction signals for future prewrite."""
    if not is_module_enabled("stages.publish"):
        return {"ok": True, "status": "detached", "records_count": 0}
    if store is None:
        return {"ok": False, "status": "store_disabled", "records_count": 0}
    rows = store.list_telemetry(doc_id=doc_id, platform=platform, limit=limit)
    friction_counts: Counter[str] = Counter()
    completion_rates: List[float] = []
    ctr_rates: List[float] = []
    for r in rows:
        m = r.get("metrics") or {}
        if m.get("completion_rate") is not None:
            completion_rates.append(float(m["completion_rate"]))
        if m.get("ctr") is not None:
            ctr_rates.append(float(m["ctr"]))
        for c in (r.get("comments") or ()):
            s = str(c or "")
            for tag, rx in _FRICTION_PATTERNS:
                if rx.search(s):
                    friction_counts[tag] += 1
    return {
        "ok": True,
        "records_count": len(rows),
        "avg_completion_rate": round(sum(completion_rates) / len(completion_rates), 4) if completion_rates else None,
        "avg_ctr": round(sum(ctr_rates) / len(ctr_rates), 4) if ctr_rates else None,
        "top_reader_frictions": [{"signal": k, "count": v} for k, v in friction_counts.most_common()],
        "recent_records": rows[:10],
    }


__all__ = ["analyze_publish_telemetry", "record_publish_telemetry"]
