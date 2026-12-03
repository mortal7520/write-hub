"""Parallel span-edit conflict lock & reconciler."""

from __future__ import annotations
import re
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.fast_core import mk_fnd

MODULE_MANIFEST = {
    "id": "span_lock",
    "slot": "plugin",
    "version": "4.0.0",
    "capabilities": ['span_lock:reconcile', 'span_lock:audit'],
    "uses_slots": [],
    "fallback": "skip_in_audit",
}

_CONFLICT_RE = re.compile(r"^(?:<<<<<<<|=======|>>>>>>>)", re.M)
EDITOR_ALLOWED_CATEGORIES: Dict[str, frozenset[str]] = {
    "structural": frozenset({"information_hierarchy", "cta_cadence", "section_order", "hook_placement"}),
    "line_editor": frozenset({"tone_drift", "readability", "formatting_style", "banned_words", "channel_constraints"}),
    "compliance": frozenset({"ad_law", "homophone_diversion", "aigc_disclosure", "internal_leak", "blacklist"}),
    "voice": frozenset({"voice_dna", "cadence", "subtext", "dialogue_balance"}),
}
class SpanAlreadyEditedError(ValueError):
    def __init__(self, message: str, *, span_a: Tuple[int, int], span_b: Tuple[int, int]) -> None:
        super().__init__(message)
        self.span_a, self.span_b = span_a, span_b
@dataclass(frozen=True)
class SpanEdit:
    edit_id: str; editor: str; start: int; end: int; replacement: str; expected_old: Optional[str] = None; category: str = "uncategorized"
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
def validate_editor_category(editor: str, category: Optional[str]) -> str:
    cat, ok = (category or "").strip().lower(), EDITOR_ALLOWED_CATEGORIES.get((editor or "").strip().lower())
    return cat if (cat and ok and cat in ok) else "uncategorized"
def resolve_matched_span(source_text: str, matched_text: str, *, occurrence: int = 1, strict_unique: bool = False) -> Tuple[int, int]:
    if not matched_text or occurrence < 1:
        raise ValueError("matched_text non-empty and occurrence >= 1 required.")
    pos, i = [], 0
    while (idx := source_text.find(matched_text, i)) != -1:
        pos.append(idx)
        i = idx + max(1, len(matched_text))
    if not pos or (strict_unique and len(pos) > 1) or occurrence > len(pos):
        raise ValueError(f"Invalid matched_text '{matched_text[:32]}' (matches={len(pos)}, occ={occurrence}).")
    return pos[occurrence - 1], pos[occurrence - 1] + len(matched_text)
def _overlaps(a0: int, a1: int, b0: int, b1: int) -> bool:
    return (a0 == b0) if (a0 == a1 == b0 or a0 == a1 and b0 == b1) else ((b0 < a0 < b1) if a0 == a1 else ((a0 < b0 < a1) if b0 == b1 else max(a0, b0) < min(a1, b1)))
def reconcile_span_edits(source_text: str, edits: Sequence[SpanEdit | Mapping[str, Any]], *, protected_spans: Sequence[Mapping[str, Any] | Tuple[int, int]] = (), raise_on_conflict: bool = True) -> Dict[str, Any]:
    norm: List[SpanEdit] = []
    for idx, raw in enumerate(edits):
        if isinstance(raw, SpanEdit):
            ed = SpanEdit(raw.edit_id, raw.editor, raw.start, raw.end, raw.replacement, raw.expected_old, validate_editor_category(raw.editor, raw.category))
        else:
            edtr = str(raw.get("editor", "line_editor"))
            if "start" in raw and "end" in raw:
                si, ei, eo = int(raw["start"]), int(raw["end"]), raw.get("expected_old")
            elif raw.get("matched_text"):
                eo = str(raw["matched_text"])
                si, ei = resolve_matched_span(source_text, eo, occurrence=int(raw.get("occurrence", 1)), strict_unique=bool(raw.get("strict_unique", False)))
            else:
                raise ValueError(f"Edit #{idx} requires (start, end) or matched_text.")
            ed = SpanEdit(str(raw.get("edit_id", f"edit-{idx}")), edtr, si, ei, str(raw.get("replacement", "")), str(eo) if eo is not None else None, validate_editor_category(edtr, raw.get("category")))
        if ed.start < 0 or ed.end < ed.start or ed.end > len(source_text):
            raise ValueError(f"Edit '{ed.edit_id}' out of bounds.")
        if ed.expected_old is not None and source_text[ed.start : ed.end] != ed.expected_old:
            raise ValueError(f"Edit '{ed.edit_id}' expected_old mismatch.")
        norm.append(ed)
    prot = [(int(p[0]), int(p[1]), "protected") if isinstance(p, tuple) else (int(p["start"]), int(p["end"]), str(p.get("kind", "protected"))) for p in protected_spans]
    confs, xov = [], []
    for ed in norm:
        for ps, pe, pk in prot:
            if _overlaps(ed.start, ed.end, ps, pe):
                msg = f"Edit '{ed.edit_id}' overlaps protected {pk} ({ps}, {pe})."
                if raise_on_conflict:
                    raise SpanAlreadyEditedError(msg, span_a=(ed.start, ed.end), span_b=(ps, pe))
                confs.append({"code": "protected-span-conflict", "edit_id": ed.edit_id, "message": msg})
    se = sorted(norm, key=lambda e: (e.start, e.end))
    for i in range(len(se) - 1):
        c, nx = se[i], se[i + 1]
        if _overlaps(c.start, c.end, nx.start, nx.end):
            msg = f"Overlapping edits '{c.edit_id}' and '{nx.edit_id}'."
            if raise_on_conflict:
                raise SpanAlreadyEditedError(msg, span_a=(c.start, c.end), span_b=(nx.start, nx.end))
            confs.append({"code": "overlap-edit-conflict", "edit_id": nx.edit_id, "message": msg})
            if c.editor != nx.editor:
                xov.append({"editors": [c.editor, nx.editor], "edit_ids": [c.edit_id, nx.edit_id], "spans": [[c.start, c.end], [nx.start, nx.end]]})
    if confs:
        return {"passed": False, "applied_count": 0, "conflicts": confs, "cross_agent_overlaps": xov, "validated_categories": [e.category for e in se], "text": source_text}
    out = source_text
    for ed in reversed(se):
        out = out[: ed.start] + ed.replacement + out[ed.end :]
    return {"passed": True, "applied_count": len(se), "conflicts": [], "cross_agent_overlaps": [], "validated_categories": [e.category for e in se], "text": out}
def reconcile_agent_proposals(source_text: str, proposals: Sequence[Mapping[str, Any]], *, protected_spans: Sequence[Mapping[str, Any] | Tuple[int, int]] = (), raise_on_conflict: bool = False) -> Dict[str, Any]:
    return reconcile_span_edits(source_text, proposals, protected_spans=protected_spans, raise_on_conflict=raise_on_conflict)
def run_plugin_audit(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    ctx = context or {}
    pr = ctx.get("proposed_edits")
    has_mk = "<<<<<<<" in text or "=======" in text or ">>>>>>>" in text
    if not has_mk and not (isinstance(pr, Sequence) and not isinstance(pr, (str, bytes))):
        return {"plugin": "span_lock", "schema_version": SCHEMA_VERSION, "domain_id": domain_id, "passed": True, "findings": [], "metrics": {"conflict_markers": 0, "proposed_edits_checked": 0, "reconciled": False}}
    fnds = [mk_fnd("unresolved-merge-marker", "blocking", text[:m.start()].count("\n") + 1, "Unresolved merge marker.", m.group(0), "Resolve markers.") for m in _CONFLICT_RE.finditer(text)] if has_mk else []
    rec = None
    if isinstance(pr, Sequence) and not isinstance(pr, (str, bytes)):
        prot = ctx.get("protected_spans", ())
        rec = reconcile_span_edits(text, pr, protected_spans=prot if isinstance(prot, Sequence) else (), raise_on_conflict=False)
        fnds.extend(mk_fnd(cf["code"], "blocking", 1, cf["message"], cf.get("edit_id", ""), "Use disjoint spans.") for cf in rec.get("conflicts", ()))
    return {"plugin": "span_lock", "schema_version": SCHEMA_VERSION, "domain_id": domain_id, "passed": not any(f["severity"] == "blocking" for f in fnds), "findings": fnds, "metrics": {"conflict_markers": sum(1 for f in fnds if f["rule_id"] == "unresolved-merge-marker"), "proposed_edits_checked": len(pr) if isinstance(pr, Sequence) else 0, "reconciled": bool(rec and rec.get("passed"))}}
