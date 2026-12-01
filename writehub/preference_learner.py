"""Self-evolving user writing preference learner (PRELUDE/CIPHER/PROSE + AnchorWheel ingestor)."""

from __future__ import annotations

import difflib
import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from .contracts import SCHEMA_VERSION
from .store import WriteHubStore

_DIGIT_RE = re.compile(r"\d+(?:\.\d+)?")
_ZH_SENT_RE = re.compile(r"[。！？!?]+")
_EN_SENT_RE = re.compile(r"(?<=[.!?])\s+")


def _candidate_anchor_wheel_paths() -> List[Path]:
    home = Path.home()
    return [
        home / ".gemini" / "antigravity" / "sidecar_data" / "agy-anchor-wheel" / "anchor_wheel" / "data" / "edit_history" / "RECENT_USER_EDITS.md",
        home / ".gemini" / "config" / "plugins" / "agy-anchor-wheel" / "data" / "edit_history" / "RECENT_USER_EDITS.md",
    ]


def _extract_rhythm_deltas(before: str, after: str) -> Dict[str, Any]:
    sents_a = [s.strip() for s in re.split(r"[。！？!?.\n]+", before) if len(s.strip()) >= 2]
    sents_b = [s.strip() for s in re.split(r"[。！？!?.\n]+", after) if len(s.strip()) >= 2]
    avg_a = sum(len(s) for s in sents_a) / max(1, len(sents_a))
    avg_b = sum(len(s) for s in sents_b) / max(1, len(sents_b))
    paras_a = len([ln for ln in before.splitlines() if ln.strip()])
    paras_b = len([ln for ln in after.splitlines() if ln.strip()])
    return {
        "avg_sentence_len_delta": round(avg_b - avg_a, 2),
        "paragraph_count_delta": paras_b - paras_a,
        "em_dash_delta": after.count("——") + after.count("—") - before.count("——") - before.count("—"),
        "exclamation_delta": after.count("!") + after.count("！") - before.count("!") - before.count("！"),
    }


def _tokenize_diff_units(text: str) -> List[str]:
    """Split bilingual text into fine-grained tokens preserving whitespace for exact phrase diffing."""
    return re.findall(r"[\u4e00-\u9fff]|[A-Za-z0-9_'-]+|[^\w\s]+|\s+", text)


def learn_from_edit_diff(
    before_text: str,
    after_text: str,
    *,
    domain_id: str = "everyday_writing",
    store: Optional[WriteHubStore] = None,
    source_label: str = "manual_diff",
    hunk_sha256: str = "",
) -> Dict[str, Any]:
    """Infer interpretable lexical & rhythm user preferences from a single before->after edit pair."""
    before = before_text.strip()
    after = after_text.strip()
    sm_ratio = round(1.0 - difflib.SequenceMatcher(None, before, after).ratio(), 4) if (before or after) else 0.0
    rhythm = _extract_rhythm_deltas(before, after)

    extracted: List[Dict[str, Any]] = []
    if before and after and before != after:
        # Compare line-by-line first, then token-by-token within replaced blocks
        toks_a = _tokenize_diff_units(before)
        toks_b = _tokenize_diff_units(after)
        matcher = difflib.SequenceMatcher(None, toks_a, toks_b)
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag not in ("replace", "delete"):
                continue
            old_seg = "".join(toks_a[i1:i2]).strip()
            new_seg = "".join(toks_b[j1:j2]).strip() if tag == "replace" else ""
            if len(old_seg) < 2 or len(old_seg) > 28 or len(new_seg) > 28:
                continue
            # Ignore pure numeric/date edits (factual updates, not style preference)
            if _DIGIT_RE.search(old_seg) or _DIGIT_RE.search(new_seg):
                continue
            rule_kind = "delete_slop" if tag == "delete" else "lexical_replace"
            rule_key = f"{domain_id}:{rule_kind}:{hashlib.sha256(f'{old_seg}=>{new_seg}'.encode('utf-8')).hexdigest()[:10]}"
            summary = f"{domain_id}: prefer '{new_seg}' over '{old_seg}'" if new_seg else f"{domain_id}: strip '{old_seg}'"
            extracted.append(
                {
                    "rule_key": rule_key,
                    "kind": rule_kind,
                    "replace_from": old_seg,
                    "replace_to": new_p if (new_p := new_seg) else "",
                    "summary": summary,
                }
            )

    if rhythm["avg_sentence_len_delta"] <= -4.0:
        extracted.append(
            {
                "rule_key": f"{domain_id}:rhythm:shorter-sentences",
                "kind": "rhythm_preference",
                "replace_from": "",
                "replace_to": "",
                "summary": f"{domain_id}: tighten overly long sentences (delta={rhythm['avg_sentence_len_delta']})",
            }
        )
    if rhythm["em_dash_delta"] < 0:
        extracted.append(
            {
                "rule_key": f"{domain_id}:punct:trim-em-dash",
                "kind": "punctuation_preference",
                "replace_from": "",
                "replace_to": "",
                "summary": f"{domain_id}: reduce em-dash overuse (delta={rhythm['em_dash_delta']})",
            }
        )

    persisted_rules: List[Dict[str, Any]] = []
    unified_diff = "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile="before.txt",
            tofile="after.txt",
        )
    )
    if store is not None:
        digest = hunk_sha256 or hashlib.sha256(f"{domain_id}:{before}->{after}".encode("utf-8")).hexdigest()
        if not store.has_hunk_hash(digest):
            store.record_edit_diff_event(
                domain_id=domain_id,
                source_label=source_label,
                edit_distance_ratio=sm_ratio,
                extracted_rules=extracted[:20],
                unified_diff=unified_diff,
                hunk_sha256=digest,
            )
            for r in extracted[:20]:
                persisted_rules.append(
                    store.increment_learned_rule(
                        r["rule_key"],
                        domain_id,
                        r["summary"],
                        r,
                    )
                )
        else:
            return {
                "schema_version": SCHEMA_VERSION,
                "domain_id": domain_id,
                "duplicate_skipped": True,
                "edit_distance_ratio": sm_ratio,
                "rhythm_deltas": rhythm,
                "extracted_rules": extracted,
                "persisted_rules": [],
            }

    return {
        "schema_version": SCHEMA_VERSION,
        "domain_id": domain_id,
        "duplicate_skipped": False,
        "edit_distance_ratio": sm_ratio,
        "rhythm_deltas": rhythm,
        "extracted_rules": extracted,
        "persisted_rules": persisted_rules,
        "unified_diff": unified_diff,
    }


def _parse_anchor_wheel_hunks(markdown_text: str) -> List[Dict[str, str]]:
    """Extract clean (before, after, target_file, hunk_sha256) tuples from RECENT_USER_EDITS.md unified diffs."""
    hunks: List[Dict[str, str]] = []
    # Split on ### / --- headers or diff blocks
    diff_blocks = re.findall(r"```diff\s*\n(.*?)```", markdown_text, flags=re.DOTALL)
    if not diff_blocks:
        diff_blocks = [markdown_text]

    for block in diff_blocks:
        target_file = ""
        m_file = re.search(r"^(?:---|\+\+\+)\s+(?:[ab]/)?(.+)$", block, flags=re.MULTILINE)
        if m_file:
            target_file = m_file.group(1).strip()

        sub_hunks = re.split(r"(?m)^@@[^@]+@@.*$", block)
        for sub in sub_hunks:
            minus_lines = [ln[1:] for ln in sub.splitlines() if ln.startswith("-") and not ln.startswith("---")]
            plus_lines = [ln[1:] for ln in sub.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
            before = "\n".join(minus_lines).strip()
            after = "\n".join(plus_lines).strip()
            if before and after and before != after:
                # Skip JSON/code syntax hunks unless prose text
                if before.lstrip().startswith(("{", "[", "def ", "class ", "import ")):
                    continue
                digest = hashlib.sha256(f"{target_file}:{before}->{after}".encode("utf-8")).hexdigest()
                hunks.append(
                    {
                        "target_file": target_file,
                        "before": before,
                        "after": after,
                        "hunk_sha256": digest,
                    }
                )
    return hunks


def ingest_anchor_wheel_edits(
    *,
    edit_history_path: Optional[Path] = None,
    domain_id: str = "everyday_writing",
    store: Optional[WriteHubStore] = None,
) -> Dict[str, Any]:
    """Ingest user manual right-sidebar prose edits from AnchorWheel RECENT_USER_EDITS.md idempotently."""
    target_path: Optional[Path] = Path(edit_history_path) if edit_history_path is not None else None
    if target_path is None:
        for cand in _candidate_anchor_wheel_paths():
            if cand.is_file():
                target_path = cand
                break

    if target_path is None or not target_path.is_file():
        return {
            "found": False,
            "path": str(target_path) if target_path else "",
            "hunks_processed": 0,
            "new_events": 0,
            "skipped_duplicates": 0,
        }

    raw = target_path.read_text(encoding="utf-8-sig", errors="replace")
    hunks = _parse_anchor_wheel_hunks(raw)
    new_events = 0
    skipped = 0
    for hk in hunks:
        res = learn_from_edit_diff(
            hk["before"],
            hk["after"],
            domain_id=domain_id,
            store=store,
            source_label="anchor_wheel",
            hunk_sha256=hk["hunk_sha256"],
        )
        if res.get("duplicate_skipped"):
            skipped += 1
        elif res.get("extracted_rules"):
            new_events += 1

    return {
        "found": True,
        "path": str(target_path),
        "hunks_processed": len(hunks),
        "new_events": new_events,
        "skipped_duplicates": skipped,
    }


def retrieve_cipher_preferences(
    domain_id: str,
    *,
    store: Optional[WriteHubStore] = None,
    limit: int = 8,
) -> Dict[str, Any]:
    """Retrieve active verified and observed preferences + voice profiles for a given domain."""
    st = store if store is not None else WriteHubStore()
    rules = st.list_learned_rules(domain_id=domain_id, min_tier="observed", limit=limit)
    if not rules:
        rules = st.list_learned_rules(domain_id=domain_id, min_tier="speculative", limit=limit)
    voices = st.list_voice_profiles(domain_id=domain_id, active_only=True, limit=4)
    return {
        "domain_id": domain_id,
        "learned_rules_count": len(rules),
        "learned_rules": rules[:limit],
        "voice_profiles": voices,
    }


def audit_learned_preferences(
    text: str,
    domain_id: str = "general_prose_biz",
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Advisory plugin entrypoint checking whether draft violates verified user learned replacements."""
    ctx = dict(context or {})
    explicit_rules = ctx.get("learned_rules")
    rules: Sequence[Mapping[str, Any]]
    if isinstance(explicit_rules, Sequence):
        rules = [r for r in explicit_rules if isinstance(r, Mapping)]
    else:
        rules = []

    findings: List[Dict[str, Any]] = []
    for r in rules:
        if str(r.get("trust_tier", "speculative")) != "verified":
            continue
        old_p = str(r.get("replace_from", "")).strip()
        new_p = str(r.get("replace_to", ""))
        if old_p and len(old_p) >= 2 and old_p in text:
            line_no = text[: text.find(old_p)].count("\n") + 1
            findings.append(
                {
                    "rule_id": "preference-habit-drift",
                    "severity": "advisory",
                    "line": line_no,
                    "message": f"Used phrasing '{old_p}' that you repeatedly replaced with '{new_p or '[remove]'}'.",
                    "excerpt": old_p,
                    "suggestion": f"Prefer '{new_p}'." if new_p else f"Delete '{old_p}'.",
                }
            )

    return {
        "schema_version": SCHEMA_VERSION,
        "plugin": "preference_learner",
        "passed": True,
        "findings": findings,
        "metrics": {
            "verified_rules_checked": sum(1 for r in rules if str(r.get("trust_tier")) == "verified"),
            "habit_drift_hits": len(findings),
        },
    }


def run_plugin_audit(
    text: str,
    domain_id: str,
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    return audit_learned_preferences(text, domain_id=domain_id, context=context)


__all__ = [
    "audit_learned_preferences",
    "ingest_anchor_wheel_edits",
    "learn_from_edit_diff",
    "retrieve_cipher_preferences",
    "run_plugin_audit",
]
