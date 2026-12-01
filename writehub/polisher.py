"""Deterministic multi-mode prose polisher, byte-identical structural invariant verifier, and everyday writing workbench."""

from __future__ import annotations

import difflib
import hashlib
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .contracts import SCHEMA_VERSION
from .registry import get_domain

_TRACE_WRAPPER_RE = re.compile(
    r"<\s*(thinking|analysis|reasoning|scratchpad)\b[^>]*>.*?</\s*\1\s*>",
    re.DOTALL | re.IGNORECASE,
)
_CJK_SPAN_RE = re.compile(r"[\u4e00-\u9fff]")
_LATIN_URL_PREFIX_RE = re.compile(r"https?://")
_HTML_BLOCK_OPEN_RE = re.compile(r"^\s*<(pre|script|style)\b[^>]*>", re.IGNORECASE)
_URL_CJK_STOP_RE = re.compile(r"[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef\u00b7\u30fb“”‘’「」『』（）【】《》—…]")


def _sha8(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8", errors="replace")).hexdigest()[:8]


def _sha256(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8", errors="replace")).hexdigest()


def _next_pua_nonce(text: str) -> str:
    nonce = _sha8(text or "writehub")[:6]
    while f"\uE000WH_{nonce}_" in text:
        nonce = _sha8(nonce + ":nxt")[:6]
    return nonce


def _find_fenced_blocks(lines: List[str]) -> Tuple[List[int], List[Tuple[int, int, str]]]:
    """Identify multiline code fences with exact backtick/tilde count >=3 matching."""
    blocks: List[Tuple[int, int, str]] = []
    fenced_line_nums: List[int] = []
    i = 0
    while i < len(lines):
        m = re.match(r"^( {0,3})(`{3,}|~{3,})", lines[i])
        if m:
            fence_char = m.group(2)[0]
            fence_len = len(m.group(2))
            start = i
            j = i + 1
            while j < len(lines):
                cm = re.match(rf"^ {{0,3}}({re.escape(fence_char)}{{{fence_len},}})\s*$", lines[j])
                if cm:
                    break
                j += 1
            end = j if j < len(lines) else len(lines) - 1
            raw_block = "".join(lines[start : end + 1])
            blocks.append((start, end, raw_block))
            fenced_line_nums.extend(range(start, end + 1))
            i = end + 1
            continue
        i += 1
    return fenced_line_nums, blocks


def _extract_inline_code(line: str) -> List[Tuple[int, int, str]]:
    """Linear-time scanner matching exact n<->n backtick delimiters without backtracking bugs."""
    spans: List[Tuple[int, int, str]] = []
    i = 0
    n = len(line)
    while i < n:
        if line[i] != "`":
            i += 1
            continue
        j = i
        while j < n and line[j] == "`":
            j += 1
        tick_len = j - i
        k = j
        found = -1
        while k < n:
            if line[k] == "`":
                k2 = k
                while k2 < n and line[k2] == "`":
                    k2 += 1
                if (k2 - k) == tick_len:
                    found = k2
                    break
                k = k2
            else:
                k += 1
        if found != -1:
            spans.append((i, found, line[i:found]))
            i = found
        else:
            i = j
    return spans


def _extract_balanced_urls(line: str) -> List[Tuple[int, int, str]]:
    """Scan http(s):// URLs preserving balanced Wikipedia-style parentheses while excluding trailing prose punctuation."""
    spans: List[Tuple[int, int, str]] = []
    pos = 0
    n = len(line)
    while pos < n:
        m = _LATIN_URL_PREFIX_RE.search(line, pos)
        if not m:
            break
        start = m.start()
        i = m.end()
        paren_depth = 0
        while i < n:
            ch = line[i]
            if ch.isspace() or ch in "\"'<>[]{}`|" or _URL_CJK_STOP_RE.match(ch):
                break
            if ch == "(":
                paren_depth += 1
            elif ch == ")":
                if paren_depth == 0:
                    break
                paren_depth -= 1
            i += 1
        while i > start and line[i - 1] in ".,;:!?。，；：！？":
            i -= 1
        spans.append((start, i, line[start:i]))
        pos = i
    return spans


def _mask_and_extract(text: str) -> Tuple[str, List[str], Dict[str, List[str]], str]:
    """Mask frontmatter, fenced/indented code, HTML blocks, tables, inline code, URLs, and headings using PUA tokens."""
    nonce = _next_pua_nonce(text)
    registry: List[str] = []
    invariants: Dict[str, List[str]] = {
        "frontmatter": [],
        "fenced_code": [],
        "indented_code": [],
        "html_blocks": [],
        "tables": [],
        "inline_code": [],
        "urls": [],
        "headings": [],
    }

    def alloc(category: str, raw: str) -> str:
        idx = len(registry)
        registry.append(raw)
        invariants[category].append(raw)
        return f"\uE000WH_{nonce}_{idx}_{_sha8(raw)}\uE001"

    lines = text.splitlines(keepends=True)
    out_lines: List[str] = []

    idx = 0
    # 1. YAML frontmatter strictly at byte offset 0 (requires key: value lines so '---' dividers are not misread)
    if lines and lines[0].rstrip("\r\n") == "---":
        j = 1
        while j < len(lines) and lines[j].rstrip("\r\n") != "---":
            j += 1
        if j < len(lines) and 1 <= j <= 41:
            inner = [ln.rstrip("\r\n") for ln in lines[1:j]]
            if any(re.match(r"^[A-Za-z0-9_.-]+\s*:", item) for item in inner) and all(item.strip() for item in inner):
                fm_raw = "".join(lines[0 : j + 1])
                out_lines.append(alloc("frontmatter", fm_raw))
                idx = j + 1

    # 2. Fenced code, HTML pre/script/style blocks, 4-space indented code & markdown tables
    rest_lines = lines[idx:]
    _, fence_blocks = _find_fenced_blocks(rest_lines)
    fence_map = {start: (end, raw) for start, end, raw in fence_blocks}

    r_idx = 0
    while r_idx < len(rest_lines):
        if r_idx in fence_map:
            end, raw = fence_map[r_idx]
            out_lines.append(alloc("fenced_code", raw))
            r_idx = end + 1
            continue

        ln = rest_lines[r_idx]
        stripped = ln.rstrip("\r\n")

        # Raw HTML verbatim blocks (<pre>, <script>, <style>)
        hm = _HTML_BLOCK_OPEN_RE.match(stripped)
        if hm:
            tag = hm.group(1)
            close_pat = re.compile(rf"</\s*{re.escape(tag)}\s*>", re.IGNORECASE)
            h_end = r_idx
            if not close_pat.search(stripped):
                h_end = r_idx + 1
                while h_end < len(rest_lines) and not close_pat.search(rest_lines[h_end]):
                    h_end += 1
                if h_end >= len(rest_lines):
                    h_end = len(rest_lines) - 1
            html_raw = "".join(rest_lines[r_idx : h_end + 1])
            out_lines.append(alloc("html_blocks", html_raw))
            r_idx = h_end + 1
            continue

        # 4-space or tab indented Markdown code blocks (preceded by start-of-body or blank line, not list continuation)
        is_indented = (ln.startswith("    ") or ln.startswith("\t")) and bool(ln.strip())
        prev_blank_or_start = (r_idx == 0) or (not rest_lines[r_idx - 1].strip())
        is_list_cont = False
        if is_indented and prev_blank_or_start:
            p_idx = r_idx - 1
            while p_idx >= 0:
                if rest_lines[p_idx].strip():
                    is_list_cont = bool(re.match(r"^\s*(?:[-*+]|\d+\.)\s+", rest_lines[p_idx]))
                    break
                p_idx -= 1
        if is_indented and prev_blank_or_start and not is_list_cont:
            c_end = r_idx
            k = r_idx + 1
            while k < len(rest_lines):
                cand = rest_lines[k]
                if (cand.startswith("    ") or cand.startswith("\t")) and cand.strip():
                    c_end = k
                    k += 1
                elif not cand.strip() and k + 1 < len(rest_lines) and (rest_lines[k + 1].startswith("    ") or rest_lines[k + 1].startswith("\t")):
                    k += 1
                else:
                    break
            ind_raw = "".join(rest_lines[r_idx : c_end + 1])
            out_lines.append(alloc("indented_code", ind_raw))
            r_idx = c_end + 1
            continue
        # Markdown pipe table detection: header pipe row followed by divider row
        if (
            r_idx + 1 < len(rest_lines)
            and "|" in stripped
            and re.match(r"^\s*\|?(?:\s*:?-+:?\s*\|)+\s*:?-+:?\s*\|?\s*$", rest_lines[r_idx + 1].rstrip("\r\n"))
        ):
            t_end = r_idx + 2
            while t_end < len(rest_lines) and "|" in rest_lines[t_end] and rest_lines[t_end].strip():
                t_end += 1
            tbl_raw = "".join(rest_lines[r_idx:t_end])
            out_lines.append(alloc("tables", tbl_raw))
            r_idx = t_end
            continue

        # Preserve ATX headings verbatim as structural anchors
        if re.match(r"^\s*#{1,6}\s+\S", stripped):
            out_lines.append(alloc("headings", ln))
            r_idx += 1
            continue

        # Protect inline code spans & balanced URLs & Windows paths inside regular prose lines
        cur = ln
        code_spans = _extract_inline_code(cur)
        if code_spans:
            rebuilt: List[str] = []
            cursor = 0
            for s, e, raw in code_spans:
                rebuilt.append(cur[cursor:s])
                rebuilt.append(alloc("inline_code", raw))
                cursor = e
            rebuilt.append(cur[cursor:])
            cur = "".join(rebuilt)

        url_spans = _extract_balanced_urls(cur)
        if url_spans:
            rebuilt_u: List[str] = []
            cursor = 0
            for s, e, raw in url_spans:
                if "\uE000" in raw or "\uE001" in raw:
                    rebuilt_u.append(cur[cursor:e])
                else:
                    rebuilt_u.append(cur[cursor:s])
                    rebuilt_u.append(alloc("urls", raw))
                cursor = e
            rebuilt_u.append(cur[cursor:])
            cur = "".join(rebuilt_u)

        # Protect Windows/Unix absolute paths cleanly
        cur = re.sub(
            r"[A-Za-z]:\\[^\s\"'<>|\uE000\uE001]+",
            lambda m: alloc("urls", m.group(0)),
            cur,
        )
        out_lines.append(cur)
        r_idx += 1

    return "".join(out_lines), registry, invariants, nonce


def _restore_masked(masked_text: str, registry: Sequence[str], nonce: str) -> str:
    pua_pat = re.compile(rf"\uE000WH_{re.escape(nonce)}_(\d+)_([0-9a-f]{{8}})\uE001")

    def _repl(m: re.Match[str]) -> str:
        idx = int(m.group(1))
        expected_hash = m.group(2)
        raw = registry[idx]
        if _sha8(raw) != expected_hash:
            raise ValueError(f"Protected span checksum mismatch at #{idx}")
        return raw

    restored = pua_pat.sub(_repl, masked_text)
    if f"\uE000WH_{nonce}_" in restored:
        raise ValueError("Residual WriteHub placeholder remained after restoration")
    return restored


def extract_structural_invariants(text: str) -> Dict[str, List[str]]:
    """Extract ordered SHA-verifiable structural elements (code, HTML, URLs, frontmatter, headings, tables)."""
    _, _, inv, _ = _mask_and_extract(text)
    return inv


def verify_invariants_preserved(before: str, after: str) -> Dict[str, Any]:
    """Assert 100% exact equality of frontmatter, code blocks, HTML blocks, inline code, URLs, headings, and tables."""
    inv_a = extract_structural_invariants(before)
    inv_b = extract_structural_invariants(after)
    drifted: List[str] = []
    for cat in ("frontmatter", "fenced_code", "indented_code", "html_blocks", "tables", "inline_code", "urls", "headings"):
        seq_a = inv_a.get(cat, [])
        seq_b = inv_b.get(cat, [])
        if len(seq_a) != len(seq_b) or any(_sha256(x) != _sha256(y) for x, y in zip(seq_a, seq_b)):
            drifted.append(cat)
    return {
        "passed": len(drifted) == 0,
        "drifted_categories": drifted,
        "counts": {k: len(inv_a[k]) for k in inv_a},
    }


def normalize_cjk_typography(
    text: str,
    *,
    quote_mode: str = "keep",
    strip_dividers: bool = False,
) -> Dict[str, Any]:
    """Normalize invisible chars, reasoning traces, middle dots, ellipses, dashes, and CJK-Latin spacing."""
    try:
        masked, registry, _, nonce = _mask_and_extract(text)
    except Exception as exc:
        return {
            "text": text,
            "fixes": [f"rollback-on-mask-error:{type(exc).__name__}"],
            "invariants_verified": False,
        }
    fixes: List[str] = []
    cur = masked

    # Strip internal <thinking>/<analysis> reasoning traces accidentally left in draft prose
    stripped_traces = _TRACE_WRAPPER_RE.sub("", cur)
    if stripped_traces != cur:
        fixes.append("stripped-reasoning-traces")
        cur = stripped_traces

    # Strip zero-width evasion chars & citation artifacts
    no_zw = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", cur)
    if no_zw != cur:
        fixes.append("stripped-zero-width")
        cur = no_zw

    no_cite = re.sub(r"(?:contentReference\[oaicite:[^\]]+\]|\bturn\d+search\d+\b|【\d+†source】)", "", cur)
    if no_cite != cur:
        fixes.append("stripped-citation-artifacts")
        cur = no_cite

    # Zero U+00B7 / U+30FB middle-dot policy: convert prose middle dots cleanly
    no_mid = cur.replace("\u00b7", " - ").replace("\u30fb", " - ")
    if no_mid != cur:
        fixes.append("removed-middle-dots")
        cur = no_mid

    # Normalize Chinese ellipses and dash clusters
    if _CJK_SPAN_RE.search(cur):
        e1 = re.sub(r"([。]{3,}|[\.]{3,}|…{3,}|(?<![…])…(?![…]))", "……", cur)
        if e1 != cur:
            fixes.append("normalized-cjk-ellipses")
            cur = e1
        d1 = re.sub(r"—{3,}", "——", cur)
        d1 = re.sub(r"(?<=[\u4e00-\u9fff])—(?=[\u4e00-\u9fff])", "——", d1)
        if d1 != cur:
            fixes.append("normalized-cjk-dashes")
            cur = d1

    if strip_dividers:
        cur = re.sub(r"(?m)^\s*---\s*\n?", "", cur)

    if quote_mode == "corner":
        cur = cur.replace("“", "「").replace("”", "」")
        fixes.append("quotes-to-corner")
    elif quote_mode == "curly":
        cur = cur.replace("「", "“").replace("」", "”")
        fixes.append("quotes-to-curly")

    # Insert space between Hanzi and Latin/digits cleanly inside prose
    spaced = re.sub(r"([\u4e00-\u9fff])([A-Za-z0-9])", r"\1 \2", cur)
    spaced = re.sub(r"([A-Za-z0-9])([\u4e00-\u9fff])", r"\1 \2", spaced)
    if spaced != cur:
        fixes.append("normalized-cjk-latin-spacing")
        cur = spaced

    try:
        restored = _restore_masked(cur, registry, nonce)
    except Exception as exc:
        return {
            "text": text,
            "fixes": [f"rollback-on-restore-error:{type(exc).__name__}"],
            "invariants_verified": False,
        }
    inv_check = verify_invariants_preserved(text, restored)
    if not inv_check["passed"]:
        return {
            "text": text,
            "fixes": ["rollback-on-invariant-drift"],
            "invariants_verified": False,
        }
    return {
        "text": restored,
        "fixes": fixes,
        "invariants_verified": True,
    }


_BALANCED_SIGNPOST_STRIPS: Tuple[Tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"(?:值得注意的是|需要指出的是|不容忽视的是|总而言之|综上所述)[，,]?\s*"), "", "stripped-zh-signpost-prefix"),
    (re.compile(r"让我们一起深入探讨(?:一下)?[：:，,]?\s*"), "", "stripped-zh-intro-filler"),
    (re.compile(r"\b(?:It is worth noting that|In conclusion,|Ultimately,|Let's delve into)\s+", re.IGNORECASE), "", "stripped-en-signpost-prefix"),
    (re.compile(r"(?:\s+\bseamlessly(?=\s*[.,;:!?])|\bseamlessly\s+)", re.IGNORECASE), "", "trimmed-en-slop-adverb"),
    (re.compile(r"\brobust\s+", re.IGNORECASE), "solid ", "replaced-en-buzzword-robust"),
    (re.compile(r"\bleverage\s+", re.IGNORECASE), "use ", "replaced-en-buzzword-leverage"),
)

_FULL_MODE_PASSES: Tuple[Tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"(?m)^[-*]\s+\*\*([^*\n]{2,18})[:：]\*\*\s*"), r"\1：", "collapsed-bold-bullet-lead"),
    (re.compile(r"(?m)^(?:这何尝不是一种[^。！？\n]{2,30}[？?]|Read that again\.)\s*$"), "", "trimmed-theatrical-closer"),
)


def polish_text(
    text: str,
    *,
    domain_id: str = "everyday_writing",
    mode: str = "balanced",
    voice_profile: Optional[Mapping[str, Any]] = None,
    learned_rules: Sequence[Mapping[str, Any]] = (),
    quote_mode: str = "keep",
) -> Dict[str, Any]:
    """Deterministically clean and polish prose across 5 modes while guaranteeing structural invariants."""
    prof = get_domain(domain_id)
    sel_mode = mode.strip().lower()
    if sel_mode not in ("subtle", "balanced", "full", "voice-match", "formal-safe"):
        sel_mode = "balanced"

    # Protect formal/legal registers unless user explicitly requested full mode
    if prof.register in ("formal_prose", "en_clinical") and sel_mode == "balanced":
        sel_mode = "formal-safe"

    try:
        typo = normalize_cjk_typography(text, quote_mode=quote_mode)
        base_text = typo["text"]
        fixes: List[str] = list(typo["fixes"])

        if sel_mode in ("subtle", "formal-safe"):
            final_text = base_text
        else:
            masked, registry, _, nonce = _mask_and_extract(base_text)
            cur = masked
            for pat, repl, tag in _BALANCED_SIGNPOST_STRIPS:
                nxt = pat.sub(repl, cur)
                if nxt != cur:
                    fixes.append(tag)
                    cur = nxt

            if sel_mode == "full":
                for pat, repl, tag in _FULL_MODE_PASSES:
                    nxt = pat.sub(repl, cur)
                    if nxt != cur:
                        fixes.append(tag)
                        cur = nxt

            # Apply learned user edit-diff lexical replacements in balanced/full/voice-match
            for lr in learned_rules:
                if not isinstance(lr, Mapping):
                    continue
                tier = str(lr.get("trust_tier", "speculative"))
                if sel_mode != "voice-match" and tier != "verified":
                    continue
                old_p = str(lr.get("replace_from", "")).strip()
                new_p = str(lr.get("replace_to", ""))
                if old_p and len(old_p) >= 2 and old_p != new_p and old_p in cur:
                    cur = cur.replace(old_p, new_p)
                    fixes.append(f"learned-pref:{old_p}->{new_p or 'DEL'}")

            # Apply optional Voice Profile hard negative bans if any replacement hints exist
            if sel_mode == "voice-match" and voice_profile:
                for ban in voice_profile.get("negative_constraints", ()):
                    b_str = str(ban).strip()
                    if b_str and b_str in cur:
                        fixes.append(f"voice-ban-flagged:{b_str}")

            # Collapse double blank lines introduced by removals
            cur = re.sub(r"\n{3,}", "\n\n", cur)
            final_text = _restore_masked(cur, registry, nonce)
    except Exception as exc:
        final_text = text
        fixes = [f"rollback-on-error:{type(exc).__name__}"]

    inv_res = verify_invariants_preserved(text, final_text)
    if not inv_res["passed"]:
        final_text = text
        fixes = ["rollback-on-invariant-drift"]
        inv_res = verify_invariants_preserved(text, final_text)
    inv_ok = bool(inv_res["passed"]) and not any(str(fx).startswith("rollback-") for fx in fixes)

    diff_lines = list(
        difflib.unified_diff(
            text.splitlines(keepends=True),
            final_text.splitlines(keepends=True),
            fromfile="before.txt",
            tofile="polished.txt",
        )
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "domain_id": prof.domain_id,
        "mode": sel_mode,
        "polished_text": final_text,
        "unified_diff": "".join(diff_lines),
        "applied_fixes": fixes,
        "invariants_verified": inv_ok,
        "invariants_summary": inv_res,
        "char_delta": len(final_text) - len(text),
    }


_EVERYDAY_MATRIX: Dict[str, Dict[str, Any]] = {
    "align_schedule": {
        "label_zh": "对齐时间 / 推进联调",
        "beats": [
            "1. Directly name the concrete time slot / deliverable scope in sentence one.",
            "2. State what you already prepared before the sync.",
            "3. Offer one low-friction fallback option without excessive apologies.",
        ],
        "openers": ["明早 10:00 我这边空着，可直接对一下...", "先把测试参数整理好放附件了，周五 14:30 按约定先走第一轮："],
        "taboos": ["谨祝安康", "万分打扰", "在当今快节奏协作中"],
    },
    "say_no_gracefully": {
        "label_zh": "克制拒绝 / 守住边界",
        "beats": [
            "1. Acknowledge the concrete request cleanly in half a sentence.",
            "2. State clear boundary / capacity constraint without defensive essays.",
            "3. Give either a narrowed alternative or clean exit.",
        ],
        "openers": ["这周排期已经锁死在两个交付上，完整接过来会耽误你时间。", "方向可以配合，但这块不建议按当前口径加字段，原因是："],
        "taboos": ["不要误会", "非常抱歉给您造成巨大困扰", "我们深感遗憾"],
    },
    "status_update": {
        "label_zh": "进度同步 / 周报 / 站会",
        "beats": [
            "1. Conclusion first: Done / Blocked / Next in 3 plain bullets.",
            "2. Exact numbers/commits/files verified (no vague adjectives).",
            "3. Explicit blocker + owner if waiting on someone.",
        ],
        "openers": ["今天把接口超时修好了，本地 24 组用例全部跑通，还差线上灰度观察。", "当前卡点只有一个："],
        "taboos": ["全面赋能", "圆满闭环", "取得阶段性重大突破"],
    },
    "apologize_fix": {
        "label_zh": "致歉修正 / 失误挽回",
        "beats": [
            "1. Own the concrete miss in 1 direct sentence (skip theatrical guilt).",
            "2. State exact fix applied + verification proof.",
            "3. Give clear time when recipient can re-check.",
        ],
        "openers": ["刚刚那版表格少算了周三退款那列，已经重导出核对过，新版发你。", "是我发错了配置路径，现已回退并重启生效："],
        "taboos": ["深感愧疚与自责", "痛定思痛", "这不仅是一次失误"],
    },
    "ask_favor": {
        "label_zh": "请求协助 / 借调确认",
        "beats": [
            "1. Context in 1 line + exact ask + estimated effort (<5 min?).",
            "2. Explain why you came to them specifically.",
            "3. Confirm zero urgency if optional, or clear deadline if blocking.",
        ],
        "openers": ["方便帮忙看一眼第 3 页那个报错日志吗？大约占用 3 分钟。", "想请教一下你之前踩过的那个坑："],
        "taboos": ["在百忙之中打扰您实在是万分惶恐", "期待您的高见与指正"],
    },
    "notes_to_prose": {
        "label_zh": "零散笔记整合成整洁文本",
        "beats": [
            "1. Keep 100% of raw facts, numbers, and caveats intact.",
            "2. Group related bullets into 2-4 crisp natural paragraphs.",
            "3. Strip bullet labels (- **要点：**) and signpost glue.",
        ],
        "openers": ["先把结论放前面："],
        "taboos": ["综上所述", "让我们从以下几个维度拆解", "此外值得注意的是"],
    },
    "de_translationese": {
        "label_zh": "中英去翻译腔写字精修",
        "beats": [
            "1. Break nested '的' pre-modifiers into chronological subject-verb clauses.",
            "2. Replace '进行/予以 + 名词' with bare active verbs.",
            "3. Preserve exact technical nouns, URLs, and uncertainty scope.",
        ],
        "openers": ["改写原则：保留原事实精度，去掉冗余介词与名词化外壳。"],
        "taboos": ["进行深入的探讨", "被广泛地认为", "It should be noted that"],
    },
}


def compose_everyday_blueprint(
    prompt: str,
    *,
    recipient: str = "peer",
    intent: str = "reply",
    tone: str = "natural",
    key_points: str = "",
    language: str = "zh",
) -> Dict[str, Any]:
    """Build an actionable Everyday Writing ('写字') structural frame calibrated by social distance & intent."""
    intent_key = intent.strip().lower()
    low_p = prompt.lower()
    if intent_key == "reply" or intent_key not in _EVERYDAY_MATRIX:
        if any(k in low_p for k in ("拒绝", "推掉", "decline", "say no", "排期满")):
            intent_key = "say_no_gracefully"
        elif any(k in low_p for k in ("道歉", "搞错", "漏了", "apolog", "sorry", "失误")):
            intent_key = "apologize_fix"
        elif any(k in low_p for k in ("周报", "进度", "汇报", "status", "sync update")):
            intent_key = "status_update"
        elif any(k in low_p for k in ("帮忙", "请教", "麻烦", "favor", "review please")):
            intent_key = "ask_favor"
        elif any(k in low_p for k in ("笔记", "草稿", "碎念", "整理成", "notes")):
            intent_key = "notes_to_prose"
        elif any(k in low_p for k in ("翻译腔", "欧化", "translate", "translationese")):
            intent_key = "de_translationese"
        else:
            intent_key = "align_schedule"

    spec = _EVERYDAY_MATRIX[intent_key]
    rec = recipient.strip().lower()
    if rec not in ("superior", "peer", "direct_report", "client", "seller_buyer", "friend", "public_community"):
        rec = "peer"

    max_chars = 180 if rec in ("friend", "seller_buyer", "peer") else 320
    social_rule = {
        "superior": "Lead with conclusion + numbers in first 2 lines; state risk/option directly.",
        "peer": "Keep natural spoken cadence; no stiff honorifics or defensive disclaimers.",
        "direct_report": "Be specific on deliverable expectation, deadline, and non-blocking autonomy.",
        "client": "Plain factual transparency; state deliverables, boundaries, and exact ETA.",
        "seller_buyer": "Warm practical tone; specify item list, fit/non-fit, and shipping rule.",
        "friend": "Short spoken voice; drop all formatting headers and corporate nouns.",
        "public_community": "Grounded first-hand experience; strip self-promotion and hype.",
    }[rec]

    pts = [p.strip() for p in re.split(r"[;\n；]+", key_points) if p.strip()]
    return {
        "schema_version": SCHEMA_VERSION,
        "domain_id": "everyday_writing",
        "recipient": rec,
        "intent": intent_key,
        "intent_label": spec["label_zh"],
        "tone": tone,
        "language": language,
        "recommended_max_chars": max_chars,
        "social_calibration": social_rule,
        "beats": list(spec["beats"]),
        "natural_openers": list(spec["openers"]),
        "avoid_cliches": list(spec["taboos"]),
        "key_points_locked": pts,
    }


__all__ = [
    "compose_everyday_blueprint",
    "extract_structural_invariants",
    "normalize_cjk_typography",
    "polish_text",
    "verify_invariants_preserved",
]
