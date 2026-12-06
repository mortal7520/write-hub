"""Detachable WebSearchCrawl (agent-reach / crawl / Vulkan llama.cpp) loopback adapter."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Sequence

DEFAULT_LLAMA_SIDECAR = "http://127.0.0.1:8081"
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

from ..kernel._cap_handlers import module_manifest
MODULE_MANIFEST = module_manifest(
    "wsc_bridge", "adapter", fallback="offline_deterministic_fallback",
    uses_slots=["search_crawl", "nli_verifier"],
)


def _find_cli(name: str) -> Optional[str]:
    direct = shutil.which(name)
    if direct:
        return direct
    env_bin = os.environ.get("WSC_BIN_DIR", "").strip()
    if env_bin:
        cand = shutil.which(name, path=env_bin)
        if cand:
            return cand
    return None


def _is_loopback(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    return parsed.scheme in ("http", "https") and (parsed.hostname or "").lower() in _LOOPBACK_HOSTS


def probe_wsc_stack(*, sidecar_url: str = "") -> Dict[str, Any]:
    target = (sidecar_url or os.environ.get("WRITEHUB_LLAMA_URL") or DEFAULT_LLAMA_SIDECAR).rstrip("/")
    if target.endswith("/v1/chat/completions"):
        target = target[:-20]
    clis = {k: bool(_find_cli(k)) for k in ("agent-reach", "crawl", "defuddle")}
    sidecar_live = False
    if _is_loopback(target):
        for ep in ("/health", "/v1/models"):
            try:
                req = urllib.request.Request(f"{target}{ep}", headers={"Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=0.35) as resp:
                    if 200 <= resp.status < 300:
                        sidecar_live = True
                        break
            except Exception as exc:
                _ = exc
    return {
        "ok": True,
        "clis": clis,
        "any_cli_available": any(clis.values()),
        "sidecar_url": target,
        "sidecar_live": sidecar_live,
    }


def fetch_claim_packs(urls_or_queries: Sequence[str], *, max_docs: int = 4) -> List[Dict[str, Any]]:
    items = [str(x).strip() for x in (urls_or_queries or ()) if str(x).strip()][: max(0, int(max_docs))]
    if not items:
        return []
    native_bin = _find_cli("wsc")
    crawl_bin = native_bin or _find_cli("crawl")
    packs: List[Dict[str, Any]] = []
    for idx, target in enumerate(items, start=1):
        if not crawl_bin:
            continue
        try:
            address = urllib.parse.urlsplit(target)
            if address.scheme not in ("http", "https") or not address.hostname or address.username is not None:
                continue
            # Windows batch wrappers interpret shell metacharacters even with an argv list.
            if crawl_bin.lower().endswith((".cmd", ".bat")) and any(c in target for c in '"%!&|<>^()\r\n\t '):
                continue
            cmd = [crawl_bin, "fetch", target, "--engine", "http"]
            if not native_bin:
                cmd.extend(["--format", "json", "--timeout", "6"])
            proc = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=8.0, check=False,
            )
            if proc.returncode:
                continue
            result = json.loads(proc.stdout)
            if native_bin:
                result = result.get("result") or {}
            signals = (result.get("meta") or {}).get("content_signals") or {}
            if signals.get("ai_input_allowed") is False or signals.get("allow_persistent_storage") is False:
                continue
            body = (result.get("markdown") or "").strip()
            if (result.get("status") == 200 and not result.get("error") and body
                    and body != result.get("title") and result.get("engine") == "http"):
                excerpt = body[:1600]
                packs.append({
                    "source_id": f"WSC{idx}",
                    "url": target,
                    "excerpt": excerpt,
                    "quote_sha256": hashlib.sha256(excerpt.encode("utf-8")).hexdigest(),
                    "extractor": os.path.basename(crawl_bin),
                })
        except Exception as exc:
            _ = exc
    return packs


def evaluate_nli_entailment(
    claim: str,
    evidence: str,
    *,
    sidecar_url: str = "",
    timeout: float = 0.8,
) -> Dict[str, Any]:
    target = (sidecar_url or os.environ.get("WRITEHUB_LLAMA_URL") or DEFAULT_LLAMA_SIDECAR).rstrip("/")
    if target.endswith("/v1/chat/completions"):
        target = target[:-20]
    if not _is_loopback(target):
        return {"status": "rejected_non_loopback", "verdict": "neutral"}
    payload = {
        "messages": [
            {"role": "system", "content": "Classify whether EVIDENCE entails, contradicts, or is neutral to CLAIM. Reply JSON {\"verdict\":\"entailed|contradicted|neutral\"}."},
            {"role": "user", "content": f"EVIDENCE: {evidence[:600]}\nCLAIM: {claim[:300]}"},
        ],
        "temperature": 0.0,
        "max_tokens": 32,
        "response_format": {"type": "json_object"},
    }
    try:
        req = urllib.request.Request(
            f"{target}/v1/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = json.loads(resp.read().decode("utf-8", errors="replace"))
        content = str((((raw.get("choices") or [{}])[0].get("message") or {}).get("content")) or "{}")
        parsed = json.loads(content)
        verdict = str(parsed.get("verdict") or "neutral").lower()
        return {"status": "ok", "verdict": verdict if verdict in ("entailed", "contradicted", "neutral") else "neutral"}
    except Exception as exc:
        return {"status": "unavailable", "verdict": "neutral", "reason": type(exc).__name__}


__all__ = ["DEFAULT_LLAMA_SIDECAR", "MODULE_MANIFEST", "evaluate_nli_entailment", "fetch_claim_packs", "probe_wsc_stack"]
