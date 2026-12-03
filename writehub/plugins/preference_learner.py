"""PRELUDE/CIPHER edit-diff preference learner."""

from __future__ import annotations
import difflib
import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence
from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.fast_core import mk_fnd
from ..kernel.registry import route_task
from ..kernel.store import WriteHubStore

MODULE_MANIFEST = {
    "id": "preference_learner",
    "slot": "plugin",
    "version": "4.0.0",
    "capabilities": ['preference_learner:learn_diff', 'preference_learner:ingest_anchor_wheel', 'preference_learner:retrieve', 'preference_learner:audit'],
    "uses_slots": [],
    "fallback": "skip_in_audit",
}

_DIGIT_RE = re.compile(r"\d+(?:\.\d+)?")
def _candidate_anchor_wheel_paths() -> List[Path]:
    h = Path.home()
    return [h / ".gemini" / r / "agy-anchor-wheel" / p / "data" / "edit_history" / "RECENT_USER_EDITS.md" for r, p in (("antigravity/sidecar_data", "anchor_wheel"), ("config/plugins", "."))]
def _extract_rhythm_deltas(before: str, after: str) -> Dict[str, Any]:
    sa = [s.strip() for s in re.split(r"[。！？!?.\n]+", before) if len(s.strip()) >= 2]
    sb = [s.strip() for s in re.split(r"[。！？!?.\n]+", after) if len(s.strip()) >= 2]
    aa = sum(len(s) for s in sa) / max(1, len(sa))
    ab = sum(len(s) for s in sb) / max(1, len(sb))
    return {
        "avg_sentence_len_delta": round(ab - aa, 2),
        "paragraph_count_delta": len([l for l in after.splitlines() if l.strip()]) - len([l for l in before.splitlines() if l.strip()]),
        "em_dash_delta": after.count("——") + after.count("—") - before.count("——") - before.count("—"),
        "exclamation_delta": after.count("!") + after.count("！") - before.count("!") - before.count("！"),
    }
def _tokenize_diff_units(text: str) -> List[str]:
    return re.findall(r"[\u4e00-\u9fff]|[A-Za-z0-9_'-]+|[^\w\s]+|\s+", text)
def learn_from_edit_diff(before_text: str, after_text: str, *, domain_id: str = "everyday_writing", store: Optional[WriteHubStore] = None, source_label: str = "manual_diff", hunk_sha256: str = "") -> Dict[str, Any]:
    before, after = before_text.strip(), after_text.strip()
    sm_ratio = round(1.0 - difflib.SequenceMatcher(None, before, after).ratio(), 4) if (before or after) else 0.0
    rhythm = _extract_rhythm_deltas(before, after)
    extracted: List[Dict[str, Any]] = []
    if before and after and before != after:
        ta, tb = _tokenize_diff_units(before), _tokenize_diff_units(after)
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ta, tb).get_opcodes():
            if tag not in ("replace", "delete"):
                continue
            old_s, new_s = "".join(ta[i1:i2]).strip(), ("".join(tb[j1:j2]).strip() if tag == "replace" else "")
            if len(old_s) < 2 or _DIGIT_RE.search(old_s) or _DIGIT_RE.search(new_s):
                continue
            if len(old_s) <= 28 and len(new_s) <= 28:
                rk = "delete_slop" if tag == "delete" else "lexical_replace"
                h10 = hashlib.sha256(f"{old_s}=>{new_s}".encode("utf-8")).hexdigest()[:10]
                extracted.append({"rule_key": f"{domain_id}:{rk}:{h10}", "kind": rk, "replace_from": old_s, "replace_to": new_s, "summary": f"{domain_id}: prefer '{new_s}' over '{old_s}'" if new_s else f"{domain_id}: strip '{old_s}'"})
            else:
                rk = "clause_split" if ("，" in new_s or "。" in new_s) and len(new_s) < len(old_s) else "rhythm_tighten"
                h10 = hashlib.sha256(f"{old_s[:40]}=>{new_s[:40]}".encode("utf-8")).hexdigest()[:10]
                extracted.append({"rule_key": f"{domain_id}:{rk}:{h10}", "kind": rk, "replace_from": old_s[:60], "replace_to": new_s[:60], "context_preview": before[:120], "summary": f"{domain_id}: {rk} ({len(old_s)}->{len(new_s)} chars)"})
    if rhythm["avg_sentence_len_delta"] <= -4.0:
        extracted.append({"rule_key": f"{domain_id}:rhythm:shorter-sentences", "kind": "rhythm_tighten", "replace_from": "", "replace_to": "", "summary": f"{domain_id}: tighten overly long sentences (delta={rhythm['avg_sentence_len_delta']})"})
    if rhythm["em_dash_delta"] < 0:
        extracted.append({"rule_key": f"{domain_id}:punct:trim-em-dash", "kind": "punct_trim", "replace_from": "", "replace_to": "", "summary": f"{domain_id}: reduce em-dash overuse (delta={rhythm['em_dash_delta']})"})
    udiff = "".join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True), fromfile="before.txt", tofile="after.txt"))
    persisted: List[Dict[str, Any]] = []
    if store is not None:
        digest = hunk_sha256 or hashlib.sha256(f"{domain_id}:{before}->{after}".encode("utf-8")).hexdigest()
        if store.has_hunk_hash(digest):
            return {"schema_version": SCHEMA_VERSION, "domain_id": domain_id, "duplicate_skipped": True, "edit_distance_ratio": sm_ratio, "rhythm_deltas": rhythm, "extracted_rules": extracted, "persisted_rules": []}
        store.record_edit_diff_event(domain_id=domain_id, source_label=source_label, edit_distance_ratio=sm_ratio, extracted_rules=extracted[:20], unified_diff=udiff, hunk_sha256=digest)
        persisted = [store.increment_learned_rule(r["rule_key"], domain_id, r["summary"], r) for r in extracted[:20]]
    return {"schema_version": SCHEMA_VERSION, "domain_id": domain_id, "duplicate_skipped": False, "edit_distance_ratio": sm_ratio, "rhythm_deltas": rhythm, "extracted_rules": extracted, "persisted_rules": persisted, "unified_diff": udiff}
def _parse_anchor_wheel_hunks(markdown_text: str) -> List[Dict[str, str]]:
    hunks: List[Dict[str, str]] = []
    blocks = re.findall(r"```diff\s*\n(.*?)```", markdown_text, flags=re.DOTALL) or [markdown_text]
    for blk in blocks:
        mf = re.search(r"^(?:---|\+\+\+)\s+(?:[ab]/)?(.+)$", blk, flags=re.MULTILINE)
        tf = mf.group(1).strip() if mf else ""
        for sub in re.split(r"(?m)^@@[^@]+@@.*$", blk):
            bf = "\n".join(l[1:] for l in sub.splitlines() if l.startswith("-") and not l.startswith("---")).strip()
            af = "\n".join(l[1:] for l in sub.splitlines() if l.startswith("+") and not l.startswith("+++")).strip()
            if bf and af and bf != af and not bf.lstrip().startswith(("{", "[", "def ", "class ", "import ")):
                hunks.append({"target_file": tf, "before": bf, "after": af, "hunk_sha256": hashlib.sha256(f"{tf}:{bf}->{af}".encode("utf-8")).hexdigest()})
    return hunks
def ingest_anchor_wheel_edits(*, edit_history_path: Optional[Path] = None, domain_id: Optional[str] = None, store: Optional[WriteHubStore] = None) -> Dict[str, Any]:
    tp = Path(edit_history_path) if edit_history_path is not None else next((c for c in _candidate_anchor_wheel_paths() if c.is_file()), None)
    if tp is None or not tp.is_file():
        return {"found": False, "path": str(tp) if tp else "", "hunks_processed": 0, "new_events": 0, "skipped_duplicates": 0}
    hunks = _parse_anchor_wheel_hunks(tp.read_text(encoding="utf-8-sig", errors="replace"))
    new_ev = skip = 0
    for hk in hunks:
        hdom = domain_id if (domain_id and domain_id != "auto") else str(route_task(f"{hk['target_file']}\n{hk['after'][:400]}")["domain_id"])
        res = learn_from_edit_diff(hk["before"], hk["after"], domain_id=hdom, store=store, source_label="anchor_wheel", hunk_sha256=hk["hunk_sha256"])
        if res.get("duplicate_skipped"):
            skip += 1
        elif res.get("extracted_rules"):
            new_ev += 1
    return {"found": True, "path": str(tp), "hunks_processed": len(hunks), "new_events": new_ev, "skipped_duplicates": skip}


def _ctx_tokens(s: str) -> set[str]:
    return {t.lower() for t in re.findall(r"[A-Za-z0-9_]{3,}|[\u4e00-\u9fff]{2,}", s or "")}


def retrieve_cipher_preferences(
    domain_id: str,
    context_text: str = "",
    *,
    store: Optional[WriteHubStore] = None,
    limit: int = 8,
    k: int = 0,
) -> Dict[str, Any]:
    cap = max(1, int(k or limit))
    st = store if store is not None else WriteHubStore()
    rules = st.list_learned_rules(domain_id=domain_id, min_tier="observed", limit=cap * 3) or st.list_learned_rules(domain_id=domain_id, min_tier="speculative", limit=cap * 3)
    if context_text.strip() and rules:
        qtoks = _ctx_tokens(context_text)
        rules = sorted(
            rules,
            key=lambda r: (
                len(qtoks & _ctx_tokens(f"{r.get('summary', '')} {r.get('replace_from', '')} {r.get('replace_to', '')}")),
                int(r.get("occurrences", 1) or 1),
            ),
            reverse=True,
        )
    voices = st.list_voice_profiles(domain_id=domain_id, active_only=True, limit=4)
    return {"domain_id": domain_id, "learned_rules_count": len(rules[:cap]), "learned_rules": rules[:cap], "voice_profiles": voices}
def audit_learned_preferences(text: str, domain_id: str = "general_prose_biz", context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    ctx = dict(context or {})
    ex = ctx.get("learned_rules")
    rules = [r for r in ex if isinstance(r, Mapping)] if isinstance(ex, Sequence) else []
    findings: List[Dict[str, Any]] = []
    for r in rules:
        if str(r.get("trust_tier", "speculative")) != "verified":
            continue
        old_p, new_p = str(r.get("replace_from", "")).strip(), str(r.get("replace_to", ""))
        if len(old_p) >= 2 and old_p in text:
            findings.append(mk_fnd("preference-habit-drift", "advisory", text[:text.find(old_p)].count("\n") + 1, f"Used '{old_p}' you previously replaced with '{new_p or '[remove]'}'.", old_p, f"Prefer '{new_p}'." if new_p else f"Delete '{old_p}'."))
    return {"schema_version": SCHEMA_VERSION, "plugin": "preference_learner", "passed": True, "findings": findings, "metrics": {"verified_rules_checked": sum(1 for r in rules if str(r.get("trust_tier")) == "verified"), "habit_drift_hits": len(findings)}}
def run_plugin_audit(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    return audit_learned_preferences(text, domain_id=domain_id, context=context)
__all__ = ["audit_learned_preferences", "ingest_anchor_wheel_edits", "learn_from_edit_diff", "retrieve_cipher_preferences", "run_plugin_audit"]
