"""Orthogonal lint filters: inline disable directives & 4-tier plaintext vocabulary allowlist."""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Mapping, Optional, Sequence, Set, Tuple

from .contracts import RuleFinding

_DIRECTIVE_RE = re.compile(
    r"<!--\s*writehub-(disable-next-line|disable|enable)(?:\s+([A-Za-z0-9_.,:\s-]+?))?\s*-->",
    re.I,
)
_VOCAB_CACHE: Dict[Tuple[str, int, int], FrozenSet[str]] = {}
_VOCAB_TTL: Tuple[Any, float, Tuple[FrozenSet[str], Tuple[Any, ...]]] = (None, 0.0, (frozenset(), ()))


def parse_inline_ignores(text: str) -> Dict[int, Optional[FrozenSet[str]]]:
    """Return {line_no: None (all rules) or frozenset(rule_ids)} for inline-ignored lines."""
    if "writehub-" not in text:
        return {}
    ignored: Dict[int, Optional[FrozenSet[str]]] = {}
    active_all = False
    active_rules: Set[str] = set()
    next_all = False
    next_rules: Set[str] = set()
    for line_no, raw in enumerate(text.splitlines(), start=1):
        if active_all or next_all:
            ignored[line_no] = None
        elif active_rules or next_rules:
            ignored[line_no] = frozenset(active_rules | next_rules)
        next_all = False
        next_rules.clear()
        if "writehub-" not in raw:
            continue
        for m in _DIRECTIVE_RE.finditer(raw):
            cmd = m.group(1).lower()
            raw_ids = (m.group(2) or "").strip()
            ids = {x.strip() for x in re.split(r"[,\s]+", raw_ids) if x.strip()}
            if cmd == "disable":
                if ids:
                    active_rules.update(ids)
                else:
                    active_all = True
            elif cmd == "enable":
                if ids:
                    active_rules.difference_update(ids)
                else:
                    active_all = False
                    active_rules.clear()
            elif cmd == "disable-next-line":
                if ids:
                    next_rules.update(ids)
                else:
                    next_all = True
    return ignored


def _read_vocab_file(path: Path) -> FrozenSet[str]:
    try:
        st = path.stat()
    except OSError:
        return frozenset()
    key = (str(path.resolve()), int(st.st_mtime_ns), int(st.st_size))
    if (hit := _VOCAB_CACHE.get(key)) is not None:
        return hit
    try:
        terms = frozenset(
            ln.strip().lower()
            for ln in path.read_text(encoding="utf-8-sig").splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")
        )
    except OSError:
        terms = frozenset()
    if len(_VOCAB_CACHE) > 32:
        _VOCAB_CACHE.clear()
    _VOCAB_CACHE[key] = terms
    return terms


def load_accepted_vocab(overlay: Mapping[str, Any]) -> Tuple[FrozenSet[str], Tuple[Any, ...]]:
    """Collect 4-tier plaintext accepted terms: overlay + WRITEHUB_VOCAB + home + project .writehub.vocab.txt."""
    global _VOCAB_TTL
    ov_terms = tuple(sorted({str(t).strip().lower() for t in (overlay.get("accept_terms") or ()) if str(t).strip()}))
    ev = os.environ.get("WRITEHUB_VOCAB_FILE", "").strip()
    wh = os.environ.get("WRITEHUB_HOME", "").strip()
    cwd = os.getcwd()
    qk = (cwd, ev, wh, ov_terms)
    now = time.monotonic()
    if _VOCAB_TTL[0] == qk and now < _VOCAB_TTL[1]:
        return _VOCAB_TTL[2]
    terms: Set[str] = set(ov_terms)
    sig_parts: List[Any] = [ov_terms]
    cands: List[Path] = []
    if ev:
        cands.append(Path(ev))
    if wh:
        cands.append(Path(wh) / "local" / "vocab.txt")
    cands.append(Path(cwd) / ".writehub.vocab.txt")
    for p in cands:
        if p.is_file():
            try:
                st = p.stat()
                sig_parts.append((str(p.resolve()), int(st.st_mtime_ns), int(st.st_size)))
                terms.update(_read_vocab_file(p))
            except OSError as exc:
                _ = exc
    res = (frozenset(terms), tuple(sig_parts))
    _VOCAB_TTL = (qk, now + 0.25, res)
    return res


def filter_findings(
    findings: Sequence[RuleFinding],
    *,
    raw_text: str,
    accepted_vocab: FrozenSet[str],
) -> List[RuleFinding]:
    if not findings:
        return []
    ignores = parse_inline_ignores(raw_text)
    if not ignores and not accepted_vocab:
        return list(findings)
    out: List[RuleFinding] = []
    for f in findings:
        if f.pack == "core_security":
            out.append(f)
            continue
        if f.line in ignores:
            spec = ignores[f.line]
            if spec is None or f.rule_id in spec or f.pack in spec:
                continue
        if accepted_vocab and f.excerpt:
            ex_low = f.excerpt.strip().lower()
            if ex_low in accepted_vocab:
                continue
        out.append(f)
    return out


__all__ = ["filter_findings", "load_accepted_vocab", "parse_inline_ignores"]
