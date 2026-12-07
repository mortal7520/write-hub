"""AnchorWheel & CIPHER preference self-evolution (ingests real user sidebar edits into deduplicated SQLite rules)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from ...connectors.ecosystem import read_anchor_wheel_edits
from ...kernel.manifest import is_module_enabled
from ...kernel.store import WriteHubStore


def sync_anchor_wheel_to_cipher(
    store: Optional[WriteHubStore],
    *,
    extra_paths: Sequence[Path] = (),
    domain_id: str = "general",
    max_pattern_len: int = 160,
) -> Dict[str, Any]:
    """Ingest user-authored AnchorWheel unified diffs into CIPHER SQLite diff rules (SHA-256 deduplicated)."""
    if not is_module_enabled("stages.knowledge"):
        return {"ok": True, "status": "detached", "rules_synced": 0, "rules": []}
    aw = read_anchor_wheel_edits(extra_paths=extra_paths)
    if aw.get("status") == "detached":
        return {"ok": True, "status": "detached", "rules_synced": 0, "rules": []}

    saved: List[Dict[str, Any]] = []
    for pair in (aw.get("edit_pairs") or ()):
        before = str(pair.get("before") or "").strip()
        after = str(pair.get("after") or "").strip()
        if not before or not after or before == after:
            continue
        if len(before) > max_pattern_len or len(after) > max_pattern_len:
            continue
        rec: Dict[str, Any] = {
            "before": before,
            "after": after,
            "file": str(pair.get("file") or ""),
            "domain": domain_id,
        }
        if store is not None:
            res = store.save_diff_rule(before, after, domain=domain_id, rationale=f"anchor-wheel:{rec['file']}")
            rec["rule_key"] = res["rule_key"]
        saved.append(rec)

    return {
        "ok": True,
        "status": "ok" if aw.get("files") else "empty",
        "files_scanned": len(aw.get("files") or ()),
        "rules_synced": len(saved),
        "rules": saved,
    }


__all__ = ["sync_anchor_wheel_to_cipher"]
