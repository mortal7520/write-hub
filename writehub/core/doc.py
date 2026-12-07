"""Canonical Document IR with raw-offset->source-line mapping, span masking, ignore filters & 4-layer user dictionary."""

from __future__ import annotations

import bisect
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .manifest import resolve_home_dir

_FRONTMATTER_RE = re.compile(r"\A---\n[\s\S]*?\n---(?:\n|$)")
_HANZI_RE = re.compile(r"[\u4e00-\u9fff]")
_LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_'-]*")
_SENT_SPLIT_RE = re.compile(r"(?<=[。！？!?])|(?<=\.)\s+|\n+")

# Protected span patterns matched in priority order on normalized LF text.
_SPAN_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("fenced_code", re.compile(r"(?m)^[ \t]{0,3}(`{3,}|~{3,})[^\n]*\n[\s\S]*?^[ \t]{0,3}\1[ \t]*$")),
    ("raw_html_block", re.compile(r"(?is)<(pre|code|script|style)\b[^>]*>[\s\S]*?</\1>")),
    ("indented_code", re.compile(r"(?m)(?:\A|\n[ \t]*\n)(?:(?: {4}|\t)(?![-*+] |\d+[.)] )[^\n]+(?:\n|$))+")),
    ("display_math", re.compile(r"\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]")),
    ("inline_code", re.compile(r"`[^`\n]+`")),
    ("inline_math", re.compile(
        r"\\\([^\n]+?\\\)|"
        r"(?<!\\)\$(?!\s)(?:[^$\n]*[\\^_{}=<>+*/][^$\n]*|[A-Za-z0-9_]+)(?<!\s)\$(?!\d)"
    )),
    ("latex_cmd", re.compile(r"\\(?:cite|citep|citet|ref|eqref|label|autoref|section|subsection|begin|end|bibitem)\*?(?:\[[^\]]*\])?\{[^}]+\}")),
    ("url", re.compile(r"https?://[^\s<>)\"']+")),
    ("md_link_dest", re.compile(r"\]\([^)\n]+\)")),
    ("placeholder", re.compile(r"\{\{[^{}\n]+\}\}|\{[A-Za-z0-9_.-]+\}|(?<!\d)%(?:\([A-Za-z0-9_]+\))?[#0\-+]?\d*(?:\.\d+)?[diouxXeEfFgGcrs%](?![A-Za-z0-9_])")),
    ("html_tag", re.compile(r"<[A-Za-z/!][^>\n]*>")),
)


@dataclass(frozen=True)
class ProtectedSpan:
    kind: str
    start: int
    end: int
    raw: str


@dataclass
class DocumentIR:
    raw_text: str
    body_start: int
    body_text: str
    masked_raw: str
    line_starts: Tuple[int, ...]
    spans: Tuple[ProtectedSpan, ...]
    paragraphs: Tuple[Tuple[int, int, str], ...]
    metrics: Dict[str, float | int | str]
    ignore_directives: Dict[int, Set[str]] = field(default_factory=dict)

    def offset_to_line(self, offset: int) -> int:
        """Map any character offset in raw_text to exact 1-based source line number."""
        pos = max(0, min(offset, len(self.raw_text)))
        return bisect.bisect_right(self.line_starts, pos)

    def is_protected(self, start: int, end: int) -> bool:
        """True if [start, end) overlaps YAML frontmatter or any protected code/math/URL/placeholder span."""
        if start < self.body_start:
            return True
        for sp in self.spans:
            if sp.end <= start:
                continue
            if sp.start >= end:
                break
            return True
        return False

    def should_ignore(self, start: int, end: int, rule_id: str = "") -> bool:
        """Orthogonal textlint-style ignore check (protected spans + inline writehub-disable comments)."""
        if self.is_protected(start, end):
            return True
        ln = self.offset_to_line(start)
        blocked = self.ignore_directives.get(ln)
        if not blocked:
            return False
        return "*" in blocked or (bool(rule_id) and rule_id in blocked)


_DISABLE_LINE_RE = re.compile(r"<!--\s*writehub-disable(?:-next-line)?(?:\s+([A-Za-z0-9_,.* -]+))?\s*-->", re.I)


def _line_starts(text: str) -> Tuple[int, ...]:
    starts = [0]
    idx = text.find("\n")
    while idx != -1:
        starts.append(idx + 1)
        idx = text.find("\n", idx + 1)
    return tuple(starts)


def _parse_ignore_directives(text: str, starts: Tuple[int, ...]) -> Dict[int, Set[str]]:
    out: Dict[int, Set[str]] = {}
    for m in _DISABLE_LINE_RE.finditer(text):
        ln = bisect.bisect_right(starts, m.start())
        target_ln = ln + 1 if "next-line" in m.group(0).lower() else ln
        raw_rules = (m.group(1) or "").strip()
        rules = {r.strip() for r in re.split(r"[\s,]+", raw_rules) if r.strip()} if raw_rules else {"*"}
        out.setdefault(target_ln, set()).update(rules)
    return out


def _collect_spans(text: str, body_start: int) -> Tuple[ProtectedSpan, ...]:
    found: List[ProtectedSpan] = []
    occupied: List[Tuple[int, int]] = []

    def _overlaps(a: int, b: int) -> bool:
        for s, e in occupied:
            if a < e and b > s:
                return True
        return False

    for kind, pat in _SPAN_PATTERNS:
        for m in pat.finditer(text, body_start):
            s, e = m.start(), m.end()
            if e <= s or _overlaps(s, e):
                continue
            occupied.append((s, e))
            found.append(ProtectedSpan(kind=kind, start=s, end=e, raw=m.group(0)))
    found.sort(key=lambda sp: sp.start)
    return tuple(found)


def _mask_preserving_newlines(raw: str, body_start: int, spans: Sequence[ProtectedSpan]) -> str:
    """Replace frontmatter and protected spans with spaces while preserving every newline and offset."""
    chars = list(raw)
    for i in range(body_start):
        if chars[i] != "\n":
            chars[i] = " "
    for sp in spans:
        for i in range(sp.start, sp.end):
            if chars[i] != "\n":
                chars[i] = " "
    return "".join(chars)


def is_pure_english_paragraph(para: str) -> bool:
    """True when paragraph contains Latin words and zero Hanzi (skip CJK spacing/punctuation rules)."""
    if not para or _HANZI_RE.search(para):
        return False
    return bool(_LATIN_WORD_RE.search(para))


def clean_xml_text(raw: str) -> str:
    """Strip XML 1.0 illegal control characters while preserving tab/LF/CR."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", raw or "")


def strip_frontmatter(text: str) -> str:
    norm = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    m = _FRONTMATTER_RE.match(norm)
    return norm[m.end():] if m else norm


def parse_document(text: str) -> DocumentIR:
    """Single-pass canonical document parser preserving exact 1-based source line coordinates."""
    norm = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    starts = _line_starts(norm)
    fm = _FRONTMATTER_RE.match(norm)
    body_start = fm.end() if fm else 0
    spans = _collect_spans(norm, body_start)
    masked = _mask_preserving_newlines(norm, body_start, spans)
    ignores = _parse_ignore_directives(norm, starts)

    paras: List[Tuple[int, int, str]] = []
    for pm in re.finditer(r"(?:[^\n]+(?:\n(?!\s*\n)[^\n]+)*)", norm[body_start:]):
        ps, pe = body_start + pm.start(), body_start + pm.end()
        ptxt = pm.group(0).strip()
        if ptxt:
            paras.append((ps, pe, ptxt))

    body_masked = masked[body_start:]
    hanzi_n = len(_HANZI_RE.findall(body_masked))
    latin_n = len(_LATIN_WORD_RE.findall(body_masked))
    sents = [s.strip() for s in _SENT_SPLIT_RE.split(body_masked) if len(s.strip()) >= 4]
    sent_lens = [len(s) for s in sents]
    sc = len(sent_lens)
    mean_sl = round(sum(sent_lens) / sc, 2) if sc else 0.0
    cv = 0.0
    if sc >= 2 and mean_sl > 0:
        var = sum((x - mean_sl) ** 2 for x in sent_lens) / (sc - 1)
        cv = round(math.sqrt(var) / mean_sl, 3)

    if hanzi_n > 0 and latin_n > 0:
        lang = "zh" if hanzi_n >= latin_n * 0.6 else "mixed"
    elif hanzi_n > 0:
        lang = "zh"
    elif latin_n > 0:
        lang = "en"
    else:
        lang = "other"

    metrics: Dict[str, float | int | str] = {
        "chars": len(norm),
        "hanzi_count": hanzi_n,
        "word_count": latin_n,
        "paragraph_count": len(paras),
        "sentence_count": sc,
        "sentence_mean": mean_sl,
        "sentence_cv": cv,
        "language": lang,
        "protected_spans": len(spans),
    }
    return DocumentIR(
        raw_text=norm,
        body_start=body_start,
        body_text=norm[body_start:],
        masked_raw=masked,
        line_starts=starts,
        spans=spans,
        paragraphs=tuple(paras),
        metrics=metrics,
        ignore_directives=ignores,
    )


def load_user_dictionary(
    *,
    project_dir: Optional[Path] = None,
    extra_terms: Sequence[str] = (),
) -> Set[str]:
    """4-layer plain-text user dictionary: global -> local -> project (.writehub-dict.txt / .harper-dictionary.txt) -> inline."""
    terms: Set[str] = {str(t).strip() for t in extra_terms if str(t).strip()}
    candidates: List[Path] = [
        resolve_home_dir() / "local" / "dictionary.txt",
        resolve_home_dir() / "local" / ".harper-dictionary.txt",
    ]
    if project_dir is not None:
        pd = Path(project_dir)
        candidates.extend([pd / ".writehub-dict.txt", pd / ".harper-dictionary.txt"])
    for fp in candidates:
        if not fp.is_file():
            continue
        try:
            for ln in fp.read_text(encoding="utf-8-sig").splitlines():
                s = ln.strip()
                if s and not s.startswith("#"):
                    terms.add(s)
        except OSError:
            continue
    return terms


def format_diagnostics_sarif(
    findings: Sequence[Dict[str, object]],
    *,
    uri: str = "draft.md",
    tool_version: str = "8.0.0",
) -> Dict[str, object]:
    """Export unified WriteHub findings as OASIS SARIF 2.1.0 for GitHub Code Scanning & IDE panels."""
    sev_map = {"blocking": "error", "review_required": "warning", "advisory": "note"}
    results: List[Dict[str, object]] = []
    rules_seen: Dict[str, Dict[str, object]] = {}
    for f in findings:
        rid = str(f.get("rule") or f.get("code") or "writehub.rule")
        eng = str(f.get("engine") or "writehub")
        full_id = f"{eng}/{rid}" if "/" not in rid else rid
        lvl = sev_map.get(str(f.get("severity") or "advisory").lower(), "note")
        ln = max(1, int(f.get("line") or 1))
        col = max(1, int(f.get("column") or 1))
        if full_id not in rules_seen:
            rules_seen[full_id] = {"id": full_id, "shortDescription": {"text": f"{eng}: {rid}"}}
        results.append({
            "ruleId": full_id,
            "level": lvl,
            "message": {"text": str(f.get("message") or rid)},
            "locations": [{
                "physicalLocation": {
                    "artifactLocation": {"uri": uri},
                    "region": {"startLine": ln, "startColumn": col},
                }
            }],
        })
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {"name": "WriteHub", "version": tool_version, "rules": list(rules_seen.values())}},
            "results": results,
        }],
    }


def format_diagnostics_rdjsonl(findings: Sequence[Dict[str, object]], *, path: str = "draft.md") -> str:
    """Export unified findings as Reviewdog JSON Lines (rdjsonl) for inline PR prose review."""
    import json

    sev_map = {"blocking": "ERROR", "review_required": "WARNING", "advisory": "INFO"}
    lines: List[str] = []
    for f in findings:
        ln = max(1, int(f.get("line") or 1))
        col = max(1, int(f.get("column") or 1))
        rec = {
            "message": f"[{f.get('engine') or 'writehub'}/{f.get('rule') or f.get('code') or 'rule'}] {f.get('message') or ''}".strip(),
            "location": {"path": path, "range": {"start": {"line": ln, "column": col}}},
            "severity": sev_map.get(str(f.get("severity") or "advisory").lower(), "INFO"),
        }
        lines.append(json.dumps(rec, ensure_ascii=False))
    return "\n".join(lines) + ("\n" if lines else "")


__all__ = [
    "DocumentIR",
    "ProtectedSpan",
    "clean_xml_text",
    "format_diagnostics_rdjsonl",
    "format_diagnostics_sarif",
    "is_pure_english_paragraph",
    "load_user_dictionary",
    "parse_document",
    "strip_frontmatter",
]
