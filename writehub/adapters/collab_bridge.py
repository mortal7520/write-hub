"""Sibling CollabHub handoff contract builder & offline-safe probe adapter."""

from __future__ import annotations
import hashlib
import json
import urllib.request
from typing import Any, Dict, Mapping, Optional, Sequence
from ..kernel.contracts import DEFAULT_COLLABHUB_URL

MODULE_MANIFEST = {
    "id": "collab_bridge",
    "slot": "adapter",
    "version": "4.0.0",
    "capabilities": ['collab_bridge:probe', 'collab_bridge:handoff', 'collab_bridge:push', 'collab_bridge:consensus'],
    "uses_slots": ['council_orchestrator'],
    "fallback": "standalone_offline",
}

def _http_json(url: str, *, method: str = "GET", payload: Optional[Mapping[str, Any]] = None, timeout: float = 1.5) -> Dict[str, Any]:
    data = json.dumps(dict(payload), ensure_ascii=False).encode("utf-8") if payload is not None else None
    headers = {"Accept": "application/json", **({"Content-Type": "application/json"} if data is not None else {})}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
        except Exception as exc:
            body = {"raw": raw[:400], "parse_error": str(exc)[:60]}
        return {"ok": 200 <= resp.status < 300, "status": resp.status, "body": body}
def probe_collabhub(base_url: str = DEFAULT_COLLABHUB_URL, timeout: float = 1.5) -> Dict[str, Any]:
    clean, last_err = base_url.rstrip("/"), ""
    for ep in ("/health", "/api/health"):
        try:
            res = _http_json(f"{clean}{ep}", timeout=timeout)
            return {"available": bool(res["ok"]), "url": clean, "status": res["status"], "info": res["body"]}
        except Exception as exc:
            last_err = str(exc)[:180]
    return {"available": False, "url": clean, "status": 0, "reason": last_err}
def build_handoff_contract(audit_report: Mapping[str, Any], *, modified_files: Sequence[str] = (), open_risks: Sequence[str] = (), source_agent: str = "writehub") -> Dict[str, Any]:
    passed, blk = bool(audit_report.get("passed", False)), list(audit_report.get("blocking_reasons", ()))
    risks = list(open_risks) or ([] if passed else (blk or ["Audit reported blocking findings"]))
    body = {"source": source_agent, "domain_id": str(audit_report.get("domain_id", "general_prose_biz")), "test_exit_code": 0 if passed else 1, "modified_files": list(modified_files), "open_risks": risks, "summary": {"passed": passed, "need_unlocks": list(audit_report.get("need_unlocks", ())), "blocking_count": len(blk)}}
    body["payload_sha256"] = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    return body
def push_handoff_validation(handoff_payload: Mapping[str, Any], *, base_url: str = DEFAULT_COLLABHUB_URL, timeout: float = 2.0) -> Dict[str, Any]:
    clean = base_url.rstrip("/")
    try:
        return {"submitted": True, "url": clean, **_http_json(f"{clean}/api/v4/handoffs/validate", method="POST", payload=handoff_payload, timeout=timeout)}
    except Exception as exc:
        return {"submitted": False, "url": clean, "offline_fallback": True, "reason": str(exc)[:180], "payload_sha256": handoff_payload.get("payload_sha256", "")}
def format_cross_family_blind_review_prompt(draft_text: str, domain_id: str) -> str:
    return f"[WriteHub Cross-Family Cold Review | Domain={domain_id}]\nJudge strictly from the draft (zero vanity score):\n1. Top momentum drops, unclear claims, or register mismatches.\n2. Concrete cuts quoting exact substrings.\n3. Any ungrounded numbers or superlatives.\n\n--- DRAFT START ---\n{draft_text.strip()[:4500]}\n--- DRAFT END ---\n"


def dispatch_consensus_round(
    variants: Sequence[str],
    *,
    topic: str = "",
    domain_id: str = "general_prose_biz",
    base_url: str = DEFAULT_COLLABHUB_URL,
    timeout: float = 1.2,
) -> Dict[str, Any]:
    clean = base_url.rstrip("/")
    try:
        res = _http_json(
            f"{clean}/api/consensus",
            method="POST",
            payload={"source": "writehub", "domain_id": domain_id, "topic": topic or f"arena:{domain_id}", "candidates": list(variants)[:8]},
            timeout=timeout,
        )
        return {"dispatched": bool(res["ok"]), "status": res["status"], "response": res["body"]}
    except Exception as exc:
        return {"dispatched": False, "status": "standalone_offline", "reason": str(exc)[:160]}


__all__ = ["MODULE_MANIFEST", "build_handoff_contract", "dispatch_consensus_round", "format_cross_family_blind_review_prompt", "probe_collabhub", "push_handoff_validation"]
