"""PUA checkpoint state machine (`prepare -> commit`) & local llama.cpp sidecar rewrite runner."""

from __future__ import annotations

import hashlib
import json
import os
import urllib.request
import uuid
from typing import Any, Dict, Mapping, Optional, Sequence

from ..kernel.module_bus import invoke_capability
from ..kernel.polisher_core import _mask_and_extract, _restore_masked, polish_text, verify_invariants_preserved
from ..kernel.store import WriteHubStore

MODULE_MANIFEST = {
    "id": "rewrite_runner",
    "slot": "adapter",
    "version": "4.0.0",
    "capabilities": ["rewrite:prepare_checkpoint", "rewrite:commit_checkpoint", "rewrite:local_sidecar"],
    "uses_slots": ["rewrite_llm"],
    "fallback": "deterministic_polisher",
}


def _sha8(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8", errors="replace")).hexdigest()[:8]


def prepare_rewrite_checkpoint(
    text: str,
    *,
    domain_id: str = "general_prose_biz",
    operation: str = "refactor",
    surgical_brief: Sequence[Mapping[str, Any]] = (),
    store: Optional[WriteHubStore] = None,
) -> Dict[str, Any]:
    st = store if store is not None else WriteHubStore()
    masked_text, reg_list, inv_summary, nonce = _mask_and_extract(text)
    registry = {f"\uE000WH_{nonce}_{idx}_{_sha8(raw)}\uE001": raw for idx, raw in enumerate(reg_list)}
    cid = f"cp_{uuid.uuid4().hex[:12]}"
    st.save_pua_checkpoint(
        checkpoint_id=cid,
        nonce=nonce,
        domain_id=domain_id,
        operation=operation,
        original_text=text,
        masked_text=masked_text,
        registry={str(idx): raw for idx, raw in enumerate(reg_list)},
        surgical_brief=surgical_brief,
    )
    three_pass_plan = [
        {"pass": 1, "stage": "outline_diagnostic", "instruction": "Identify low-gain recap sentences and passive nominalizations without altering locked PUA spans."},
        {"pass": 2, "stage": "syntactic_refactor", "instruction": "Apply span-anchored positive instructions while keeping every \\uE000WH_*\\uE001 placeholder byte-identical."},
        {"pass": 3, "stage": "cadence_polish", "instruction": "Balance reading-beat variance and remove residual AI-slop signposts."},
    ]
    return {
        "ok": True,
        "checkpoint_id": cid,
        "nonce": nonce,
        "domain_id": domain_id,
        "operation": operation,
        "masked_text": masked_text,
        "protected_tokens": list(registry.keys()),
        "protected_tokens_count": len(reg_list),
        "invariants_counts": {k: len(v) for k, v in inv_summary.items()},
        "three_pass_plan": three_pass_plan,
        "surgical_brief": [dict(x) for x in surgical_brief],
    }


def commit_rewrite_checkpoint(
    checkpoint_id: str,
    rewritten_masked_text: str,
    *,
    store: Optional[WriteHubStore] = None,
) -> Dict[str, Any]:
    st = store if store is not None else WriteHubStore()
    cp = st.get_pua_checkpoint(checkpoint_id)
    if cp is None:
        raise KeyError(f"Unknown checkpoint_id '{checkpoint_id}'.")
    orig = str(cp["original_text"])
    nonce = str(cp["nonce"])
    reg_map: Dict[str, str] = cp["registry"]
    reg_list = [reg_map[str(idx)] for idx in range(len(reg_map))]
    expected_tokens = [f"\uE000WH_{nonce}_{idx}_{_sha8(raw)}\uE001" for idx, raw in enumerate(reg_list)]
    for tok in expected_tokens:
        if rewritten_masked_text.count(tok) != orig.count(reg_list[int(tok.split("_")[2])]) and tok not in rewritten_masked_text:
            return {
                "ok": False,
                "checkpoint_id": checkpoint_id,
                "invariants_verified": False,
                "rolled_back": True,
                "reason": f"Missing or tampered PUA placeholder token: {tok}",
                "final_text": orig,
            }
    try:
        restored = _restore_masked(rewritten_masked_text, reg_list, nonce)
        polished = polish_text(restored, domain_id=str(cp["domain_id"]), mode="formal-safe")
        final_candidate = polished["polished_text"]
        inv_check = verify_invariants_preserved(orig, final_candidate)
        if not inv_check["passed"]:
            return {
                "ok": False,
                "checkpoint_id": checkpoint_id,
                "invariants_verified": False,
                "rolled_back": True,
                "reason": f"Invariant drift detected: {inv_check['drifted_categories']}",
                "final_text": orig,
            }
        return {
            "ok": True,
            "checkpoint_id": checkpoint_id,
            "invariants_verified": True,
            "rolled_back": False,
            "final_text": final_candidate,
            "char_delta": len(final_candidate) - len(orig),
        }
    except Exception as exc:
        return {
            "ok": False,
            "checkpoint_id": checkpoint_id,
            "invariants_verified": False,
            "rolled_back": True,
            "reason": f"Restore failure ({type(exc).__name__}): {exc}",
            "final_text": orig,
        }


def run_local_sidecar_rewrite(text: str, *, domain_id: str = "general_prose_biz") -> Dict[str, Any]:
    det = polish_text(text, domain_id=domain_id, mode="full")
    base_clean = det["polished_text"]
    sidecar_url = os.environ.get("WRITEHUB_LLAMA_URL", "http://127.0.0.1:8081/v1/chat/completions").strip()
    masked, reg_list, _, nonce = _mask_and_extract(base_clean)
    payload = {
        "messages": [
            {"role": "system", "content": "Tighten prose concisely. Preserve every \uE000WH_*\uE001 token verbatim."},
            {"role": "user", "content": masked},
        ],
        "temperature": 0.1,
        "max_tokens": min(2048, max(256, len(masked) * 2)),
    }
    try:
        req = urllib.request.Request(sidecar_url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        cand_masked = str(body["choices"][0]["message"]["content"]).strip()
        restored = _restore_masked(cand_masked, reg_list, nonce)
        if verify_invariants_preserved(text, restored)["passed"]:
            return {"ok": True, "provider": "local_llama_sidecar", "invariants_verified": True, "polished_text": restored, "applied_fixes": det["applied_fixes"] + ["local-sidecar-refactor"]}
    except Exception as exc:
        _ = exc
    wsc_call = invoke_capability("wsc:local_rewrite", {"text": base_clean, "domain_id": domain_id}, fallback_fn=lambda: None)
    if not wsc_call["used_fallback"] and isinstance(wsc_call["result"], Mapping) and wsc_call["result"].get("polished_text"):
        cand = str(wsc_call["result"]["polished_text"])
        if verify_invariants_preserved(text, cand)["passed"]:
            return {"ok": True, "provider": "wsc_bridge", "invariants_verified": True, "polished_text": cand, "applied_fixes": det["applied_fixes"] + ["wsc-sidecar-refactor"]}
    return {"ok": True, "provider": "deterministic_fallback", "invariants_verified": det["invariants_verified"], "polished_text": base_clean, "applied_fixes": det["applied_fixes"]}


__all__ = ["MODULE_MANIFEST", "commit_rewrite_checkpoint", "prepare_rewrite_checkpoint", "run_local_sidecar_rewrite"]
