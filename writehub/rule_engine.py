"""Declarative Vale-style rule-pack compiler, protected-span masker, and CJK hygiene engine."""

from __future__ import annotations

import json
import math
import re
import statistics
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .contracts import LintReport, RuleFinding, SCHEMA_VERSION, default_packs_dir, load_local_overlay
from .registry import get_domain

_HANZI_RE = re.compile(r"[\u4e00-\u9fff]")
_WORD_RE = re.compile(r"[A-Za-z0-9_'-]+|[\u4e00-\u9fff]")
_DIALOGUE_SPAN_RE = re.compile(r"[“\"]([^”\"\n]{1,300})[”\"]|「([^」\n]{1,300})」")
_SENTENCE_SPLIT_RE = re.compile(r"[。！？!?]+")

_FRONTMATTER_RE = re.compile(r"\A---\s*\n.*?\n---\s*(?:\n|\Z)", re.DOTALL)
_FENCED_CODE_RE = re.compile(r"```[^\n]*\n.*?```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_URL_RE = re.compile(r"https?://[^\s)>\]\"']+")
_BLOCKQUOTE_RE = re.compile(r"(?m)^>\s.*$")
_WIN_PATH_PROTECT_RE = re.compile(r"[A-Za-z]:\\[^\s\"'<>|]+")

_SECRET_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("api-key-literal", re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("private-key-pem", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("cookie-session-token", re.compile(r"(?:Cookie\s*:\s*[^\n]*(?:session|sid_tt|auth_token)|(?:sessionid|sid_tt)\s*=\s*[A-Za-z0-9%_.-]{12,})", re.IGNORECASE)),
)
_RESIDUAL_ARTIFACT_RE = re.compile(r"(?:oaicite|contentReference\[oaicite|【\d+†source】|\bTODO:\s*补)", re.IGNORECASE)


def _blank_preserving_newlines(match: re.Match[str]) -> str:
    txt = match.group(0)
    return "".join("\n" if ch == "\n" else " " for ch in txt)


def mask_protected_spans(text: str) -> str:
    """Mask frontmatter, code blocks, inline code, URLs, blockquotes, and file paths while preserving line numbers."""
    masked = _FRONTMATTER_RE.sub(_blank_preserving_newlines, text)
    masked = _FENCED_CODE_RE.sub(_blank_preserving_newlines, masked)
    masked = _BLOCKQUOTE_RE.sub(_blank_preserving_newlines, masked)
    masked = _INLINE_CODE_RE.sub(_blank_preserving_newlines, masked)
    masked = _URL_RE.sub(_blank_preserving_newlines, masked)
    masked = _WIN_PATH_PROTECT_RE.sub(_blank_preserving_newlines, masked)
    return masked


def strip_frontmatter(text: str) -> str:
    return _FRONTMATTER_RE.sub("", text, count=1)


def compute_text_metrics(text: str) -> Dict[str, Any]:
    """Compute core deterministic structural metrics for both Chinese and English prose."""
    body = strip_frontmatter(text).strip()
    non_heading_lines = [ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    clean_body = "\n".join(non_heading_lines)
    hanzi_count = len(_HANZI_RE.findall(clean_body))
    word_count = len(_WORD_RE.findall(clean_body))
    char_count = len(re.sub(r"\s+", "", clean_body))

    dialogue_chars = 0
    for m in _DIALOGUE_SPAN_RE.finditer(clean_body):
        span = m.group(1) or m.group(2) or ""
        dialogue_chars += len(re.sub(r"\s+", "", span))
    dialogue_ratio = round(dialogue_chars / max(1, char_count), 3)

    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(clean_body) if len(re.sub(r"\s+", "", s)) >= 2]
    if hanzi_count >= word_count * 0.4:
        sent_lens = [len(_HANZI_RE.findall(s)) for s in sentences if len(_HANZI_RE.findall(s)) >= 2]
    else:
        sent_lens = [len(_WORD_RE.findall(s)) for s in sentences if len(_WORD_RE.findall(s)) >= 2]

    if len(sent_lens) >= 2:
        mean_l = statistics.mean(sent_lens)
        stdev_l = statistics.stdev(sent_lens)
        cv_l = round(stdev_l / mean_l, 3) if mean_l > 0 else 0.0
        adj_delta = round(statistics.mean(abs(b - a) for a, b in zip(sent_lens, sent_lens[1:])), 2)
    else:
        mean_l = float(sent_lens[0]) if sent_lens else 0.0
        stdev_l = 0.0
        cv_l = 0.0
        adj_delta = 0.0

    # Couplet / parallel consecutive line ratio
    para_lens = [len(re.sub(r"\s+", "", p)) for p in non_heading_lines]
    long_mobile_paras = sum(1 for ln in non_heading_lines if len(ln) > 130)
    couplet_pairs = 0
    for a, b in zip(sent_lens, sent_lens[1:]):
        if a >= 6 and abs(a - b) <= 2:
            couplet_pairs += 1
    couplet_ratio = round(couplet_pairs / max(1, len(sent_lens) - 1), 3)

    return {
        "char_count": char_count,
        "hanzi_count": hanzi_count,
        "word_count": word_count,
        "dialogue_ratio": dialogue_ratio,
        "sentence_count": len(sent_lens),
        "sentence_mean": round(mean_l, 2),
        "sentence_stdev": round(stdev_l, 2),
        "sentence_cv": cv_l,
        "adj_delta": adj_delta,
        "max_sentence_len": max(sent_lens) if sent_lens else 0,
        "paragraph_count": len(non_heading_lines),
        "long_mobile_paras": long_mobile_paras,
        "max_para_chars": max(para_lens) if para_lens else 0,
        "couplet_ratio": couplet_ratio,
    }


def _line_number_at(text: str, pos: int) -> int:
    return text[: max(0, pos)].count("\n") + 1


def _resolve_pack_files(
    pack_names: Sequence[str],
    packs_dir: Optional[Path] = None,
    overlay: Optional[Mapping[str, Any]] = None,
) -> List[Path]:
    search_dirs: List[Path] = [packs_dir if packs_dir is not None else default_packs_dir()]
    ov = overlay if overlay is not None else load_local_overlay()
    for extra in ov.get("extra_packs_dirs", ()):
        ep = Path(str(extra))
        if ep.is_dir():
            search_dirs.append(ep)

    found: List[Path] = []
    seen_names: set[str] = set()
    for name in pack_names:
        if name in seen_names:
            continue
        for sdir in reversed(search_dirs):
            cand = sdir / f"{name}.json"
            if cand.is_file():
                found.append(cand)
                seen_names.add(name)
                break
    return found


def _run_rule_pack(
    pack_data: Mapping[str, Any],
    *,
    raw_text: str,
    masked_text: str,
    register: str,
    metrics: Mapping[str, Any],
) -> List[RuleFinding]:
    pack_id = str(pack_data.get("pack_id", "custom"))
    findings: List[RuleFinding] = []
    exempt_regs = {str(r) for r in pack_data.get("exempt_registers", ())}
    if register in exempt_regs:
        return findings

    unit_scale = max(1.0, (metrics["hanzi_count"] if metrics["hanzi_count"] >= 40 else metrics["word_count"]) / 1000.0)

    for rule in pack_data.get("rules", ()):
        if not isinstance(rule, Mapping):
            continue
        rid = str(rule.get("id", "unnamed-rule"))
        kind = str(rule.get("kind", "existence")).lower()
        sev = str(rule.get("severity", "advisory")).lower()
        if sev not in ("blocking", "review_required", "advisory"):
            sev = "advisory"
        rule_exempt = {str(r) for r in rule.get("exempt_registers", ())}
        if register in rule_exempt:
            continue
        scan_scope = masked_text if bool(rule.get("mask_code", True)) else raw_text
        flags = 0 if bool(rule.get("case_sensitive", False)) else re.IGNORECASE
        msg = str(rule.get("message", rid))
        suggestion = str(rule.get("suggestion", ""))
        prot_note = str(rule.get("protected_note", ""))

        if kind in ("existence", "substitution"):
            patterns = list(rule.get("patterns", ()))
            if rule.get("pattern"):
                patterns.append(str(rule["pattern"]))
            max_report = int(rule.get("max_hits_reported", 3))
            reported = 0
            for pat in patterns:
                if reported >= max_report:
                    break
                for m in re.finditer(str(pat), scan_scope, flags=flags):
                    findings.append(
                        RuleFinding(
                            rule_id=rid,
                            pack=pack_id,
                            severity=sev,
                            line=_line_number_at(scan_scope, m.start()),
                            message=msg.format(match=m.group(0), replacement=rule.get("replacement", "")),
                            excerpt=m.group(0)[:80],
                            suggestion=suggestion or (f"Prefer: {rule['replacement']}" if rule.get("replacement") else ""),
                            protected_note=prot_note,
                        )
                    )
                    reported += 1
                    if reported >= max_report:
                        break

        elif kind == "occurrence":
            patterns = list(rule.get("patterns", ()))
            if rule.get("pattern"):
                patterns.append(str(rule["pattern"]))
            matches: List[re.Match[str]] = []
            for pat in patterns:
                matches.extend(re.finditer(str(pat), scan_scope, flags=flags))
            total_hits = len(matches)
            per_1k = round(total_hits / unit_scale, 2)
            max_count = rule.get("max_count")
            max_per_1k = rule.get("max_per_1k")
            triggered = False
            if max_count is not None and total_hits > int(max_count):
                triggered = True
            if max_per_1k is not None and per_1k > float(max_per_1k):
                triggered = True
            if triggered:
                first_pos = matches[0].start() if matches else 0
                sample = ", ".join(dict.fromkeys(m.group(0) for m in matches[:4]))
                findings.append(
                    RuleFinding(
                        rule_id=rid,
                        pack=pack_id,
                        severity=sev,
                        line=_line_number_at(scan_scope, first_pos),
                        message=f"{msg} (count={total_hits}, per_1k={per_1k})",
                        excerpt=sample[:80],
                        suggestion=suggestion,
                        protected_note=prot_note,
                    )
                )

        elif kind == "conditional":
            trig = str(rule.get("trigger_pattern", ""))
            req = str(rule.get("requires_pattern", ""))
            if trig and req:
                m_trig = re.search(trig, scan_scope, flags=flags)
                if m_trig and not re.search(req, raw_text, flags=flags):
                    findings.append(
                        RuleFinding(
                            rule_id=rid,
                            pack=pack_id,
                            severity=sev,
                            line=_line_number_at(scan_scope, m_trig.start()),
                            message=msg,
                            excerpt=m_trig.group(0)[:80],
                            suggestion=suggestion,
                            protected_note=prot_note,
                        )
                    )

        elif kind == "repetition":
            # Detect identical non-trivial opening clauses across consecutive paragraphs
            lines = [ln.strip() for ln in strip_frontmatter(scan_scope).splitlines() if len(ln.strip()) >= 8 and not ln.strip().startswith("#")]
            prefix_len = int(rule.get("prefix_chars", 6))
            max_run = int(rule.get("max_consecutive_openers", 2))
            run = 1
            prev = ""
            for idx, ln in enumerate(lines):
                pref = re.sub(r"[\s“\"「]", "", ln)[:prefix_len]
                if pref and pref == prev:
                    run += 1
                    if run > max_run:
                        findings.append(
                            RuleFinding(
                                rule_id=rid,
                                pack=pack_id,
                                severity=sev,
                                line=idx + 1,
                                message=f"{msg} (repeated opener prefix '{pref}' x{run})",
                                excerpt=ln[:60],
                                suggestion=suggestion,
                            )
                        )
                        break
                else:
                    run = 1
                    prev = pref

        elif kind == "metric":
            metric_name = str(rule.get("metric", ""))
            if metric_name in metrics:
                val = float(metrics[metric_name])
                min_char_gate = int(rule.get("min_chars_before_check", 0))
                if metrics["char_count"] < min_char_gate:
                    continue
                min_v = rule.get("min_value")
                max_v = rule.get("max_value")
                if min_v is not None and val < float(min_v):
                    findings.append(
                        RuleFinding(
                            rule_id=rid,
                            pack=pack_id,
                            severity=sev,
                            line=1,
                            message=f"{msg} ({metric_name}={val} < {min_v})",
                            suggestion=suggestion,
                        )
                    )
                if max_v is not None and val > float(max_v):
                    findings.append(
                        RuleFinding(
                            rule_id=rid,
                            pack=pack_id,
                            severity=sev,
                            line=1,
                            message=f"{msg} ({metric_name}={val} > {max_v})",
                            suggestion=suggestion,
                        )
                    )

    return findings


def lint_text(
    text: str,
    domain_id: str,
    *,
    packs_dir: Optional[Path] = None,
    extra_packs: Sequence[str] = (),
    overlay: Optional[Mapping[str, Any]] = None,
    ban_middle_dot: bool = True,
) -> LintReport:
    """Run protected-span masking, universal hygiene checks, and declarative domain rule packs."""
    prof = get_domain(domain_id)
    ov = overlay if overlay is not None else load_local_overlay()
    metrics = compute_text_metrics(text)
    masked = mask_protected_spans(text)

    findings: List[RuleFinding] = []

    # 1. Credential leak protection (always runs on raw text before any AI/editorial action)
    for sec_id, sec_pat in _SECRET_PATTERNS:
        m = sec_pat.search(text)
        if m:
            findings.append(
                RuleFinding(
                    rule_id=f"credential-leak:{sec_id}",
                    pack="core_security",
                    severity="blocking",
                    line=_line_number_at(text, m.start()),
                    message="Detected potential secret, token, private key, or session cookie in copy. Scrub before editing or publishing.",
                    excerpt="[REDACTED]",
                )
            )

    # 2. Universal formatting hygiene
    if ban_middle_dot and "\u00b7" in text:
        pos = text.index("\u00b7")
        findings.append(
            RuleFinding(
                rule_id="forbidden-middle-dot",
                pack="core_hygiene",
                severity="blocking",
                line=_line_number_at(text, pos),
                message="Forbidden middle dot (U+00B7) found; replace with hyphen, space, or standard separator.",
                excerpt="U+00B7",
            )
        )

    m_art = _RESIDUAL_ARTIFACT_RE.search(masked)
    if m_art:
        findings.append(
            RuleFinding(
                rule_id="residual-ai-artifact",
                pack="core_hygiene",
                severity="blocking",
                line=_line_number_at(masked, m_art.start()),
                message=f"Residual AI citation/draft marker '{m_art.group(0)}' detected.",
                excerpt=m_art.group(0)[:60],
            )
        )

    # 3. Declarative JSON rule packs
    pack_names = list(dict.fromkeys(list(prof.default_packs) + [str(p) for p in extra_packs]))
    pack_files = _resolve_pack_files(pack_names, packs_dir=packs_dir, overlay=ov)
    loaded_pack_ids: List[str] = []
    for pf in pack_files:
        try:
            pdata = json.loads(pf.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            findings.append(
                RuleFinding(
                    rule_id="invalid-rule-pack",
                    pack=pf.stem,
                    severity="review_required",
                    line=1,
                    message=f"Failed parsing rule pack {pf.name}: {exc}",
                )
            )
            continue
        loaded_pack_ids.append(str(pdata.get("pack_id", pf.stem)))
        findings.extend(
            _run_rule_pack(
                pdata,
                raw_text=text,
                masked_text=masked,
                register=prof.register,
                metrics=metrics,
            )
        )

    blocking = sum(1 for f in findings if f.severity == "blocking")
    rev = sum(1 for f in findings if f.severity == "review_required")
    adv = sum(1 for f in findings if f.severity == "advisory")

    return LintReport(
        schema_version=SCHEMA_VERSION,
        domain_id=prof.domain_id,
        register=prof.register,
        passed=(blocking == 0),
        char_count=int(metrics["char_count"]),
        hanzi_count=int(metrics["hanzi_count"]),
        word_count=int(metrics["word_count"]),
        blocking_count=blocking,
        review_required_count=rev,
        advisory_count=adv,
        packs_loaded=loaded_pack_ids,
        findings=findings,
        metrics=metrics,
    )
