"""Deterministic model-degeneration, trace leakage, censored-pinyin, and meta-word guard."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Tuple

from .contracts import SCHEMA_VERSION
from .rule_engine import mask_protected_spans, strip_frontmatter

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff]")
_TRACE_TAG_RE = re.compile(
    r"(?:<\s*(?:thinking|analysis|reasoning|scratchpad)\b[^>]*>|oaicite|contentReference\[oaicite|【\d+†source】|\[citation:)",
    re.IGNORECASE,
)
_REFUSAL_HARD_RE = re.compile(
    r"(?:\ufffd|\bAs an AI(?: language model)?\b|\bI (?:cannot|can't|am unable) (?:to )?(?:continue|complete|assist with)\b)",
    re.IGNORECASE,
)
_REFUSAL_ZH_RE = re.compile(
    r"(?:作为一个?(?:AI|人工智能|大?语言模型|智能助手|聊天机器人)(?:语言模型|大?模型|助手|机器人)?|我(?:无法|不能)(?:继续(?:创作|生成|写)|生成(?:正文|内容)|完成(?:这个|本)?(?:请求|创作)))"
)
_PLACEHOLDER_STUB_RE = re.compile(
    r"(?:[（(](?:此处|以下|这里|后续)\s*(?:省略|略去|略过)[）)]|\b(?:TODO|TBD)\s*[:：]|此处待(?:补|填)|未完待续)"
)
_META_TIER1_RE = re.compile(
    r"(?:细纲|(?<!剧)情节点|卷纲|章首钩子|章尾钩子|排纲笔记|排纲底稿|字数口径|节尾停在哪)"
)
_META_TIER2_RE = re.compile(
    r"(?:下一章|上一章|前一章|后一章|(?<![男女])主角|(?<!大)男主(?!播|持|唱|厨)|(?<!大)女主(?!播|持|唱|厨)|反派)"
)
_REAL_WORLD_ROLE_RE = re.compile(
    r"(?:今晚|今夜|今天|全场|聚会|宴会|庆功宴|婚礼|热搜|舞台|电影|短剧|剧组|采访)[^，。！？\n]{0,8}(?:主角|反派|男主|女主)|"
    r"(?:主角|反派)(?:光环|模板|待遇|戏份|人设)"
)
_BOOK_WORLD_CTX_RE = re.compile(r"(?:穿书|快穿|原书|原著|剧本|系统|小说|机器人|AI 伴侣|AI助手)")
_CHAPTER_HEADING_RE = re.compile(r"^\s*(?:#{1,6}\s*)?第\s*[零〇一二三四五六七八九十百千万两0-9]+\s*[章节回]")
_DIALOGUE_LINE_RE = re.compile(r"^\s*(?:[“\"「『]|[^：:\n]{1,12}[：:]\s*[“\"「])")
_CENSORED_PINYIN_RE = re.compile(
    r"(?:身ti|亲wen|大tui|小tui|胸kou|胸bu|屁gu|杀si|杀ren|自sha|死wang|尸ti|血xing|暴li|诈pian)(?![A-Za-z0-9_])"
    r"|(?<![A-Za-z0-9_])(?:sha人|sha死|si亡|shi体|xue腥|qin吻|shen体|qiang奸)(?=[\u4e00-\u9fff，,。！？!?\s]|$)"
)
_TERMINAL_END_RE = re.compile(r"[。！？!?\.…\"”’'」』）】\)\]`*_~—\-]$")
_SENT_SPLIT_RE = re.compile(r"[。！？!?;\n]+")


def _line_at(text: str, pos: int) -> int:
    return text[: max(0, pos)].count("\n") + 1


def _strip_quotes(line: str) -> str:
    return re.sub(r"[“\"「『][^”\"」』\n]{0,240}[”\"」』]", "", line)


def _visible_len(s: str) -> int:
    return len(re.sub(r"\s+", "", s))


def audit_degeneration(
    text: str,
    domain_id: str = "general_prose_biz",
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Scan generated or edited text for repetition loops, truncation, trace leaks, and meta-words."""
    _ = context
    findings: List[Dict[str, Any]] = []

    # 1. Zero-width obfuscation characters (strip BOM at byte offset 0 before scanning)
    scan_zw = text[1:] if text.startswith("\ufeff") else text
    for m in _ZERO_WIDTH_RE.finditer(scan_zw):
        findings.append(
            {
                "rule_id": "degen-zero-width-char",
                "severity": "blocking",
                "line": _line_at(scan_zw, m.start()),
                "message": "Hidden zero-width Unicode character detected inside prose.",
                "excerpt": repr(m.group(0)),
                "suggestion": "Strip invisible zero-width characters before linting or publishing.",
            }
        )
        break

    # 2. Check masked body so code blocks, URLs, and frontmatter never false-positive
    clean = strip_frontmatter(mask_protected_spans(text))

    m_trace = _TRACE_TAG_RE.search(text)
    if m_trace:
        # Ignore <thinking> if literally inside a fenced code block
        masked_trace = _TRACE_TAG_RE.search(clean)
        if masked_trace:
            findings.append(
                {
                    "rule_id": "degen-reasoning-trace-leak",
                    "severity": "blocking",
                    "line": _line_at(clean, masked_trace.start()),
                    "message": "Internal reasoning tag or residual search citation leaked into output.",
                    "excerpt": masked_trace.group(0)[:60],
                    "suggestion": "Remove scratchpad tags and search-engine citation artifacts.",
                }
            )

    m_hard = _REFUSAL_HARD_RE.search(clean)
    if m_hard:
        findings.append(
            {
                "rule_id": "degen-refusal-or-corruption",
                "severity": "blocking",
                "line": _line_at(clean, m_hard.start()),
                "message": "Corrupted glyph or raw assistant refusal leaked into text.",
                "excerpt": m_hard.group(0)[:60],
                "suggestion": "Regenerate cleanly without meta-refusal or encoding corruption.",
            }
        )

    m_zh_ref = _REFUSAL_ZH_RE.search(clean)
    if m_zh_ref:
        line_no = _line_at(clean, m_zh_ref.start())
        line_txt = clean.splitlines()[line_no - 1] if line_no <= len(clean.splitlines()) else ""
        is_dialogue_world = _DIALOGUE_LINE_RE.match(line_txt) and _BOOK_WORLD_CTX_RE.search(clean)
        if not is_dialogue_world:
            findings.append(
                {
                    "rule_id": "degen-zh-ai-self-reference",
                    "severity": "blocking",
                    "line": line_no,
                    "message": "Chinese AI self-reference or generation refusal leaked outside in-world dialogue.",
                    "excerpt": m_zh_ref.group(0)[:60],
                    "suggestion": "Delete meta-assistant commentary or rewrite inside genuine character voice.",
                }
            )

    m_stub = _PLACEHOLDER_STUB_RE.search(clean)
    if m_stub:
        findings.append(
            {
                "rule_id": "degen-placeholder-stub",
                "severity": "blocking",
                "line": _line_at(clean, m_stub.start()),
                "message": "Unfinished placeholder or omission stub found in draft.",
                "excerpt": m_stub.group(0)[:60],
                "suggestion": "Fill in concrete prose or emit explicit [NEED: ...] unlock outside final copy.",
            }
        )

    # 3. Verbatim long-sentence repetition loop & adjacent line repetition
    seen_counts: Dict[str, Tuple[int, int]] = {}
    for seg in _SENT_SPLIT_RE.split(clean):
        non_q = _strip_quotes(seg).strip()
        if _visible_len(non_q) < 12:
            continue
        key = re.sub(r"\s+", "", non_q)
        cnt, first_pos = seen_counts.get(key, (0, -1))
        pos = clean.find(seg.strip()) if first_pos == -1 else first_pos
        seen_counts[key] = (cnt + 1, pos)
        if cnt + 1 == 3:
            findings.append(
                {
                    "rule_id": "degen-verbatim-loop",
                    "severity": "blocking",
                    "line": _line_at(clean, max(0, pos)),
                    "message": "Verbatim long-sentence repetition loop detected (>=3 occurrences).",
                    "excerpt": non_q[:60],
                    "suggestion": "Deduplicate stuck generation loop and advance the narrative or argument.",
                }
            )
            break

    lines = clean.splitlines()
    prev_norm = ""
    for idx, raw_ln in enumerate(lines, start=1):
        stripped = _strip_quotes(raw_ln).strip()
        norm = re.sub(r"\s+", "", stripped)
        if len(norm) >= 8 and norm == prev_norm and not stripped.startswith(("#", "|", "-", "*")):
            findings.append(
                {
                    "rule_id": "degen-adjacent-duplicate-line",
                    "severity": "blocking",
                    "line": idx,
                    "message": "Identical consecutive non-dialogue lines detected.",
                    "excerpt": stripped[:60],
                    "suggestion": "Remove duplicate line and verify no accidental loop occurred.",
                }
            )
            break
        prev_norm = norm

    # 4. Censored pinyin evasion fragments
    m_py = _CENSORED_PINYIN_RE.search(clean)
    if m_py:
        findings.append(
            {
                "rule_id": "degen-censored-pinyin",
                "severity": "review_required",
                "line": _line_at(clean, m_py.start()),
                "message": "Censored Hanzi+pinyin substitution artifact detected.",
                "excerpt": m_py.group(0),
                "suggestion": "Replace obscured pinyin hybrid with natural compliant wording.",
            }
        )

    # 5. Fiction / script pipeline meta-word leakage
    if domain_id in ("novel_male", "novel_female", "drama_vertical"):
        m_t1 = _META_TIER1_RE.search(clean)
        if m_t1:
            findings.append(
                {
                    "rule_id": "degen-meta-tier1-leak",
                    "severity": "blocking",
                    "line": _line_at(clean, m_t1.start()),
                    "message": f"Writing-pipeline engineering term '{m_t1.group(0)}' leaked into story prose.",
                    "excerpt": m_t1.group(0),
                    "suggestion": "Strip outline/hook scaffolding labels from published narrative text.",
                }
            )
        elif not _BOOK_WORLD_CTX_RE.search(clean):
            for m_t2 in _META_TIER2_RE.finditer(clean):
                line_no = _line_at(clean, m_t2.start())
                ln_txt = lines[line_no - 1] if line_no <= len(lines) else ""
                if _CHAPTER_HEADING_RE.match(ln_txt) or _REAL_WORLD_ROLE_RE.search(ln_txt):
                    continue
                findings.append(
                    {
                        "rule_id": "degen-meta-tier2-leak",
                        "severity": "advisory",
                        "line": line_no,
                        "message": f"Meta-narrative term '{m_t2.group(0)}' may break immersion.",
                        "excerpt": ln_txt.strip()[:60],
                        "suggestion": "Refer to concrete character names or in-world events instead.",
                    }
                )
                break

    # 6. Mid-sentence EOF truncation check on substantial prose (>80 visible chars)
    raw_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    last_raw = raw_lines[-1] if raw_lines else ""
    visible_total = _visible_len(clean)
    if (
        visible_total >= 80
        and last_raw
        and not last_raw.startswith(("#", "|", "-", "*", ">", "[", "`"))
        and not _TERMINAL_END_RE.search(last_raw)
        and domain_id not in ("xhs_cards", "short_video_script", "drama_vertical", "everyday_writing")
    ):
        findings.append(
            {
                "rule_id": "degen-eof-truncation",
                "severity": "review_required",
                "line": max(1, len(text.splitlines())),
                "message": "Document ends mid-sentence without terminal punctuation.",
                "excerpt": last_raw[-60:],
                "suggestion": "Complete the trailing clause cleanly or add proper terminal punctuation.",
            }
        )

    passed = not any(f["severity"] == "blocking" for f in findings)
    return {
        "schema_version": SCHEMA_VERSION,
        "plugin": "degeneration_guard",
        "passed": passed,
        "findings": findings,
        "metrics": {
            "degeneration_findings": len(findings),
            "blocking_degeneration": sum(1 for f in findings if f["severity"] == "blocking"),
        },
    }


def run_plugin_audit(
    text: str,
    domain_id: str,
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    return audit_degeneration(text, domain_id=domain_id, context=context)


__all__ = ["audit_degeneration", "run_plugin_audit"]
