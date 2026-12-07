"""Core domain contracts: WritingTask, Diagnostic, StageResult & ArtifactBundle."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple


@dataclass(frozen=True)
class WritingTask:
    """Canonical writing task physically separating assignment goals, grounded evidence, and reference exemplars."""

    task_id: str = "task-default"
    domain_id: str = "everyday_bilingual"
    title: str = ""
    assignment_prompt: str = ""
    evidence_items: Tuple[str, ...] = ()
    exemplars: Tuple[str, ...] = ()
    audience: str = ""
    constraints: Dict[str, Any] = field(default_factory=dict)

    @property
    def evidence_text(self) -> str:
        return "\n\n".join(x.strip() for x in self.evidence_items if str(x).strip())

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Diagnostic:
    """Unified diagnostic emitted across all stages, linters, verifiers, and OSS connectors."""

    engine: str
    rule: str
    message: str
    severity: str = "advisory"  # blocking | advisory | info (review_required normalized to advisory unless blocking)
    stage: str = ""
    line: int = 1
    column: int = 1
    span: Optional[Tuple[int, int]] = None
    match: str = ""
    suggestion: str = ""
    fact_only: bool = True
    in_dialogue: bool = False

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "engine": self.engine,
            "stage": self.stage,
            "rule": self.rule,
            "severity": self.severity,
            "line": self.line,
            "column": self.column,
            "match": self.match,
            "message": self.message,
            "fact_only": self.fact_only,
            "in_dialogue": self.in_dialogue,
        }
        if self.span is not None:
            out["span"] = list(self.span)
        if self.suggestion:
            out["suggestion"] = self.suggestion
        return out


@dataclass
class StageResult:
    """Standard return contract for every lifecycle stage."""

    stage: str
    ok: bool = True
    status: str = "ok"  # ok | detached | degraded | unavailable | error
    diagnostics: List[Diagnostic] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    reader_check: Optional[Dict[str, Any]] = None
    data: Dict[str, Any] = field(default_factory=dict)

    @property
    def blocking_count(self) -> int:
        return sum(1 for d in self.diagnostics if d.severity == "blocking")

    @property
    def advisory_count(self) -> int:
        return sum(1 for d in self.diagnostics if d.severity in ("advisory", "review_required"))

    @property
    def passed(self) -> bool:
        return self.ok and self.blocking_count == 0

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "ok": self.ok,
            "stage": self.stage,
            "status": self.status,
            "passed": self.passed,
            "blocking_count": self.blocking_count,
            "advisory_count": self.advisory_count,
            "diagnostics": [d.to_dict() for d in self.diagnostics],
            "metrics": dict(self.metrics),
        }
        if self.reader_check is not None:
            out["reader_check"] = dict(self.reader_check)
        if self.data:
            out["data"] = dict(self.data)
        return out


@dataclass(frozen=True)
class ArtifactBundle:
    """Standard delivery bundle emitted by stages.publish."""

    format: str
    engine_used: str
    files: Dict[str, str] = field(default_factory=dict)
    sha256: str = ""
    human_review_required: bool = True
    loss_report: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "ok": True,
            "format": self.format,
            "engine_used": self.engine_used,
            "files": dict(self.files),
            "sha256": self.sha256,
            "human_review_required": self.human_review_required,
        }
        if self.loss_report is not None:
            out["loss_report"] = dict(self.loss_report)
        return out


def normalize_diagnostic(raw: Mapping[str, Any] | Diagnostic, *, default_stage: str = "") -> Diagnostic:
    """Coerce any legacy finding dict into a canonical Diagnostic."""
    if isinstance(raw, Diagnostic):
        return raw
    sp = raw.get("span")
    span_t: Optional[Tuple[int, int]] = None
    if isinstance(sp, Sequence) and len(sp) == 2:
        try:
            span_t = (int(sp[0]), int(sp[1]))
        except (TypeError, ValueError):
            span_t = None
    sev = str(raw.get("severity") or "advisory").lower()
    if sev not in ("blocking", "review_required", "advisory", "info"):
        sev = "advisory"
    sugg = raw.get("suggestion") or ""
    if not sugg and isinstance(raw.get("suggestions"), Sequence) and not isinstance(raw.get("suggestions"), str):
        sugg = ", ".join(str(x) for x in raw["suggestions"][:3])
    return Diagnostic(
        engine=str(raw.get("engine") or "writehub"),
        stage=str(raw.get("stage") or default_stage),
        rule=str(raw.get("rule") or raw.get("code") or "rule"),
        severity=sev,
        line=max(1, int(raw.get("line") or 1)) if str(raw.get("line") or "1").isdigit() else 1,
        column=max(1, int(raw.get("column") or 1)) if str(raw.get("column") or "1").isdigit() else 1,
        span=span_t,
        match=str(raw.get("match") or ""),
        message=str(raw.get("message") or ""),
        suggestion=str(sugg),
        fact_only=bool(raw.get("fact_only", True)),
        in_dialogue=bool(raw.get("in_dialogue", False)),
    )


def coerce_bool(val: Any, default: bool = False) -> bool:
    """Strictly coerce booleans without falling into Python's bool('false') == True trap."""
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    if isinstance(val, int) and val in (0, 1):
        return bool(val)
    if isinstance(val, str):
        s = val.strip().lower()
        if s in ("true", "1", "yes", "on"):
            return True
        if s in ("false", "0", "no", "off", ""):
            return False
    raise ValueError(f"Invalid boolean value: {val!r}")


__all__ = [
    "ArtifactBundle",
    "Diagnostic",
    "StageResult",
    "WritingTask",
    "coerce_bool",
    "normalize_diagnostic",
]
