"""Optional bidirectional bridge to sibling CollabHub control plane (100% standalone-safe)."""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from typing import Any, Dict, List, Mapping, Optional, Sequence

from .contracts import DEFAULT_COLLABHUB_URL


def _http_json(
    url: str,
    *,
    method: str = "GET",
    payload: Optional[Mapping[str, Any]] = None,
    timeout: float = 1.5,
) -> Dict[str, Any]:
    data: Optional[bytes] = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(dict(payload), ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
        except Exception:
            body = {"raw": raw[:400]}
        return {"ok": 200 <= resp.status < 300, "status": resp.status, "body": body}


def probe_collabhub(base_url: str = DEFAULT_COLLABHUB_URL, timeout: float = 1.5) -> Dict[str, Any]:
    """Check whether sibling CollabHub is reachable without failing standalone WriteHub."""
    clean = base_url.rstrip("/")
    try:
        res = _http_json(f"{clean}/health", method="GET", timeout=timeout)
        return {"available": bool(res["ok"]), "url": clean, "status": res["status"], "info": res["body"]}
    except Exception:
        try:
            res = _http_json(f"{clean}/api/health", method="GET", timeout=timeout)
            return {"available": bool(res["ok"]), "url": clean, "status": res["status"], "info": res["body"]}
        except Exception as exc:
            return {"available": False, "url": clean, "status": 0, "reason": str(exc)[:180]}


def build_handoff_contract(
    audit_report: Mapping[str, Any],
    *,
    modified_files: Sequence[str] = (),
    open_risks: Sequence[str] = (),
    source_agent: str = "writehub",
) -> Dict[str, Any]:
    """Build a CollabHub v4 /api/v4/handoffs/validate-compatible typed handoff payload."""
    passed = bool(audit_report.get("passed", False))
    blockers = list(audit_report.get("blocking_reasons", ()))
    risks = list(open_risks)
    if not passed and not risks:
        risks = blockers or ["Audit reported blocking findings"]

    body = {
        "source": source_agent,
        "domain_id": str(audit_report.get("domain_id", "general_prose_biz")),
        "test_exit_code": 0 if passed else 1,
        "modified_files": list(modified_files),
        "open_risks": risks,
        "summary": {
            "passed": passed,
            "need_unlocks": list(audit_report.get("need_unlocks", ())),
            "blocking_count": len(blockers),
        },
    }
    digest = hashlib.sha256(
        json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    body["payload_sha256"] = digest
    return body


def push_handoff_validation(
    handoff_payload: Mapping[str, Any],
    *,
    base_url: str = DEFAULT_COLLABHUB_URL,
    timeout: float = 2.0,
) -> Dict[str, Any]:
    """Optionally submit handoff contract to CollabHub if running."""
    clean = base_url.rstrip("/")
    try:
        res = _http_json(f"{clean}/api/v4/handoffs/validate", method="POST", payload=handoff_payload, timeout=timeout)
        return {"submitted": True, "url": clean, **res}
    except Exception as exc:
        return {
            "submitted": False,
            "url": clean,
            "offline_fallback": True,
            "reason": str(exc)[:180],
            "payload_sha256": handoff_payload.get("payload_sha256", ""),
        }


def format_cross_family_blind_review_prompt(draft_text: str, domain_id: str) -> str:
    """Create a spoiler-free cross-family adversarial review prompt suitable for CollabHub dispatch."""
    excerpt = draft_text.strip()[:4500]
    return (
        f"[WriteHub Cross-Family Cold Review | Domain={domain_id}]\n"
        "You are an independent cold reviewer from a different model family.\n"
        "Judge strictly from the draft text below (zero invented praise, zero vanity score):\n"
        "1. Identify top momentum drops, unclear claims, or register mismatches.\n"
        "2. Propose concrete deletions/cuts citing exact verbatim quotes.\n"
        "3. Flag any ungrounded numbers or unsupported superlatives.\n\n"
        f"--- DRAFT START ---\n{excerpt}\n--- DRAFT END ---\n"
    )
