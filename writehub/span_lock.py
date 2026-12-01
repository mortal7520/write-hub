"""Deterministic span-edit conflict lock preventing parallel editorial agents from stomping overlapping spans."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .contracts import SCHEMA_VERSION

_CONFLICT_MARKER_RE = re.compile(r"^(?:<<<<<<<|=======|>>>>>>>)", re.MULTILINE)

EDITOR_ALLOWED_CATEGORIES: Dict[str, frozenset[str]] = {
    "structural": frozenset({"information_hierarchy", "cta_cadence", "section_order", "hook_placement"}),
    "line_editor": frozenset({"tone_drift", "readability", "formatting_style", "banned_words", "channel_constraints"}),
    "compliance": frozenset({"ad_law", "homophone_diversion", "aigc_disclosure", "internal_leak", "blacklist"}),
    "voice": frozenset({"voice_dna", "cadence", "subtext", "dialogue_balance"}),
}


class SpanAlreadyEditedError(ValueError):
    """Raised when two edit proposals overlap or mutate a locked protected span."""

    def __init__(self, message: str, *, span_a: Tuple[int, int], span_b: Tuple[int, int]) -> None:
        super().__init__(message)
        self.span_a = span_a
        self.span_b = span_b


@dataclass(frozen=True)
class SpanEdit:
    edit_id: str
    editor: str  # structural | line_editor | compliance | voice
    start: int
    end: int
    replacement: str
    expected_old: Optional[str] = None
    category: str = "uncategorized"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def validate_editor_category(editor: str, category: Optional[str]) -> str:
    """Enforce per-specialist category ownership; cross-role or unknown categories fall back cleanly."""
    cat = (category or "").strip().lower()
    allowed = EDITOR_ALLOWED_CATEGORIES.get((editor or "").strip().lower())
    if not cat or not allowed or cat not in allowed:
        return "uncategorized"
    return cat


def resolve_matched_span(
    source_text: str,
    matched_text: str,
    *,
    occurrence: int = 1,
    strict_unique: bool = False,
) -> Tuple[int, int]:
    """Resolve an exact matched_text substring into deterministic (start, end) character offsets."""
    if not matched_text:
        raise ValueError("matched_text cannot be empty.")
    if occurrence < 1:
        raise ValueError("occurrence must be >= 1.")

    positions: List[int] = []
    start_idx = 0
    while True:
        idx = source_text.find(matched_text, start_idx)
        if idx == -1:
            break
        positions.append(idx)
        start_idx = idx + max(1, len(matched_text))

    if not positions:
        raise ValueError(f"matched_text not found verbatim in source_text: {matched_text[:40]!r}")
    if strict_unique and len(positions) > 1:
        raise ValueError(f"matched_text is ambiguous ({len(positions)} occurrences): {matched_text[:40]!r}")
    if occurrence > len(positions):
        raise ValueError(f"Requested occurrence={occurrence} exceeds {len(positions)} matches.")
    pos = positions[occurrence - 1]
    return pos, pos + len(matched_text)


def _overlaps(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    if a_start == a_end and b_start == b_end:
        return a_start == b_start
    if a_start == a_end:
        return b_start < a_start < b_end
    if b_start == b_end:
        return a_start < b_start < a_end
    return max(a_start, b_start) < min(a_end, b_end)


def reconcile_span_edits(
    source_text: str,
    edits: Sequence[SpanEdit | Mapping[str, Any]],
    *,
    protected_spans: Sequence[Mapping[str, Any] | Tuple[int, int]] = (),
    raise_on_conflict: bool = True,
) -> Dict[str, Any]:
    """Validate non-overlapping spans, guard protected ranges, and deterministically apply edits."""
    normalized: List[SpanEdit] = []
    for idx, raw in enumerate(edits):
        if isinstance(raw, SpanEdit):
            ed = SpanEdit(
                edit_id=raw.edit_id,
                editor=raw.editor,
                start=raw.start,
                end=raw.end,
                replacement=raw.replacement,
                expected_old=raw.expected_old,
                category=validate_editor_category(raw.editor, raw.category),
            )
        else:
            editor = str(raw.get("editor", "line_editor"))
            if "start" in raw and "end" in raw:
                start_i = int(raw["start"])
                end_i = int(raw["end"])
                exp_old = raw.get("expected_old")
            elif raw.get("matched_text"):
                matched = str(raw["matched_text"])
                start_i, end_i = resolve_matched_span(
                    source_text,
                    matched,
                    occurrence=int(raw.get("occurrence", 1)),
                    strict_unique=bool(raw.get("strict_unique", False)),
                )
                exp_old = matched
            else:
                raise ValueError(f"Edit #{idx} must specify either (start, end) or matched_text.")
            ed = SpanEdit(
                edit_id=str(raw.get("edit_id", f"edit-{idx}")),
                editor=editor,
                start=start_i,
                end=end_i,
                replacement=str(raw.get("replacement", "")),
                expected_old=str(exp_old) if exp_old is not None else None,
                category=validate_editor_category(editor, raw.get("category")),
            )
        if ed.start < 0 or ed.end < ed.start or ed.end > len(source_text):
            raise ValueError(f"Edit '{ed.edit_id}' out of source bounds ({ed.start}, {ed.end}) for length {len(source_text)}")
        if ed.expected_old is not None and source_text[ed.start : ed.end] != ed.expected_old:
            raise ValueError(f"Edit '{ed.edit_id}' expected_old mismatch at ({ed.start}, {ed.end})")
        normalized.append(ed)

    prot_ranges: List[Tuple[int, int, str]] = []
    for p in protected_spans:
        if isinstance(p, tuple):
            prot_ranges.append((int(p[0]), int(p[1]), "protected"))
        else:
            prot_ranges.append((int(p["start"]), int(p["end"]), str(p.get("kind", "protected"))))

    conflicts: List[Dict[str, Any]] = []
    cross_agent_overlaps: List[Dict[str, Any]] = []
    for ed in normalized:
        for ps, pe, pkind in prot_ranges:
            if _overlaps(ed.start, ed.end, ps, pe):
                msg = f"Edit '{ed.edit_id}' overlaps protected {pkind} span ({ps}, {pe})."
                if raise_on_conflict:
                    raise SpanAlreadyEditedError(msg, span_a=(ed.start, ed.end), span_b=(ps, pe))
                conflicts.append({"code": "protected-span-conflict", "edit_id": ed.edit_id, "message": msg})

    sorted_edits = sorted(normalized, key=lambda e: (e.start, e.end))
    for i in range(len(sorted_edits) - 1):
        cur = sorted_edits[i]
        nxt = sorted_edits[i + 1]
        if _overlaps(cur.start, cur.end, nxt.start, nxt.end):
            msg = f"Overlapping edits '{cur.edit_id}' ({cur.start}-{cur.end}) and '{nxt.edit_id}' ({nxt.start}-{nxt.end})."
            if raise_on_conflict:
                raise SpanAlreadyEditedError(msg, span_a=(cur.start, cur.end), span_b=(nxt.start, nxt.end))
            conflicts.append({"code": "overlap-edit-conflict", "edit_id": nxt.edit_id, "message": msg})
            if cur.editor != nxt.editor:
                cross_agent_overlaps.append(
                    {
                        "editors": [cur.editor, nxt.editor],
                        "edit_ids": [cur.edit_id, nxt.edit_id],
                        "spans": [[cur.start, cur.end], [nxt.start, nxt.end]],
                    }
                )

    if conflicts:
        return {
            "passed": False,
            "applied_count": 0,
            "conflicts": conflicts,
            "cross_agent_overlaps": cross_agent_overlaps,
            "validated_categories": [ed.category for ed in sorted_edits],
            "text": source_text,
        }

    out = source_text
    for ed in reversed(sorted_edits):
        out = out[: ed.start] + ed.replacement + out[ed.end :]

    return {
        "passed": True,
        "applied_count": len(sorted_edits),
        "conflicts": [],
        "cross_agent_overlaps": [],
        "validated_categories": [ed.category for ed in sorted_edits],
        "text": out,
    }


def reconcile_agent_proposals(
    source_text: str,
    proposals: Sequence[Mapping[str, Any]],
    *,
    protected_spans: Sequence[Mapping[str, Any] | Tuple[int, int]] = (),
    raise_on_conflict: bool = False,
) -> Dict[str, Any]:
    """Resolve text-anchored agent proposals and reconcile them across parallel specialists."""
    return reconcile_span_edits(
        source_text,
        proposals,
        protected_spans=protected_spans,
        raise_on_conflict=raise_on_conflict,
    )


def run_plugin_audit(
    text: str,
    domain_id: str,
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Audit merge/revision safety and optionally validate proposed_edits in context."""
    ctx = dict(context or {})
    findings: List[Dict[str, Any]] = []

    for m in _CONFLICT_MARKER_RE.finditer(text):
        line_no = text[: m.start()].count("\n") + 1
        findings.append(
            {
                "rule_id": "unresolved-merge-marker",
                "severity": "blocking",
                "line": line_no,
                "message": "Unresolved merge/diff conflict marker left in prose.",
                "excerpt": m.group(0),
                "suggestion": "Resolve conflict markers before publishing or linting downstream.",
            }
        )

    proposed = ctx.get("proposed_edits")
    reconcile_summary: Optional[Dict[str, Any]] = None
    if isinstance(proposed, Sequence) and not isinstance(proposed, (str, bytes)):
        prot = ctx.get("protected_spans", ())
        reconcile_summary = reconcile_span_edits(
            text,
            proposed,
            protected_spans=prot if isinstance(prot, Sequence) else (),
            raise_on_conflict=False,
        )
        for cf in reconcile_summary.get("conflicts", ()):
            findings.append(
                {
                    "rule_id": cf["code"],
                    "severity": "blocking",
                    "line": 1,
                    "message": cf["message"],
                    "excerpt": cf.get("edit_id", ""),
                    "suggestion": "Split structural and line edits onto disjoint character spans.",
                }
            )

    blocking_count = sum(1 for f in findings if f["severity"] == "blocking")
    return {
        "plugin": "span_lock",
        "schema_version": SCHEMA_VERSION,
        "domain_id": domain_id,
        "passed": blocking_count == 0,
        "findings": findings,
        "metrics": {
            "conflict_markers": len([f for f in findings if f["rule_id"] == "unresolved-merge-marker"]),
            "proposed_edits_checked": len(proposed) if isinstance(proposed, Sequence) else 0,
            "reconciled": reconcile_summary is not None and reconcile_summary.get("passed", False),
        },
    }
