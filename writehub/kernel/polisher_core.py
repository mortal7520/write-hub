"""PUA-masked deterministic prose polisher, invariant verifier & everyday blueprint composer."""

from __future__ import annotations

import difflib
import hashlib
import re
from functools import lru_cache
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from ._polish_rules import apply_surgery_passes
from .contracts import SCHEMA_VERSION
from .fast_core import LATEX_BLOCK_RE, _fast_key, memoize_call
from .registry import get_domain

_TRACE_RE = re.compile(r"<\s*(thinking|analysis|reasoning|scratchpad)\b[^>]*>.*?</\s*\1\s*>", re.DOTALL | re.I)
_ZW_RE = re.compile(r"[\u200b\u200c\u200d\ufeff]")
_CITE_ART_RE = re.compile(r"(?:contentReference\[oaicite:[^\]]+\]|\bturn\d+search\d+\b|【\d+†source】)")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_ELLIPSIS_RE = re.compile(r"([。]{3,}|[\.]{3,}|…{3,}|(?<![…])…(?![…]))")
_DASH3_RE = re.compile(r"—{3,}")
_DASH_CJK_RE = re.compile(r"(?<=[\u4e00-\u9fff])—(?=[\u4e00-\u9fff])")
_DIV_RE = re.compile(r"(?m)^\s*---\s*\n?")
_CJK_LAT1_RE = re.compile(r"([\u4e00-\u9fff])([A-Za-z0-9])")
_CJK_LAT2_RE = re.compile(r"([A-Za-z0-9])([\u4e00-\u9fff])")
_NL3_RE = re.compile(r"\n{3,}")
_BACKTICK_RE = re.compile(r"`+")
_TABLE_CELL_RE = re.compile(r":?-+:?")
_FM_KEY_RE = re.compile(r"^[A-Za-z0-9_.-]+\s*:")
_FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_HTML_OPEN_RE = re.compile(r"^\s*<(pre|script|style)\b[^>]*>", re.I)
_PREV_OK_RE = re.compile(r"^\s*(?:#{1,6}\s|-{3,}|\*{3,}|_{3,})")
_LIST_CONT_RE = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+")
_HEADING_RE = re.compile(r"^\s*(?:#{1,6}\s+\S|>\s*\[!(?:NOTE|TIP|IMPORTANT|WARNING|CAUTION)\])")
_URL_STOP_RE = re.compile(r"[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef\u00b7\u30fb“”‘’「」『』（）【】《》—…]")
_LATEX_BLK_RE = re.compile(r"^\s*(?:\$\$|\\\[|\\begin\{(equation\*?|align\*?|gather\*?|multline\*?|tikzpicture|tabular|thebibliography|verbatim|lstlisting|minted)\})")
_PAREN_TEX_RE = re.compile(r"\\\(.*?\\\)")
_INLINE_RE = re.compile(
    r"(?P<ticks>`+)|(?P<url>(?i:https?://))|(?P<mdlink>(?<=\])\((?:[^()\s]+|\([^()\s]*\))+\))|"
    r"(?P<html>(?i:<(?P<tag>pre|script|style)\b[^>]*>.*?</\s*(?P=tag)\s*>)|<!--.*?-->|"
    r"</?(?!(?:thinking|analysis|reasoning|scratchpad)\b)[A-Za-z][A-Za-z0-9-]*(?:\s+[^<>]*)?/?>)|"
    r"\$\$[^\n]+?\$\$|\\\[[^\n]+?\\\]|\\\(.*?\\\)"
    r"|\$(?!\s)(?:(?=[^$\n]*[\\^_{}=<>+\-*/])[^$\n]*|[A-Za-z\u4e00-\u9fff][^$\n]{0,40}?|\d+(?:\.\d+)?)(?<!\s)\$(?!\d)"
    r"|\\(?:cite[a-zA-Z]*\*?(?:\[[^\]]*\])*|ref|eqref|autoref|label|bibitem(?:\[[^\]]*\])?|texttt|url)\{[^}\n]+\}"
    r"|\{\{[A-Za-z0-9_.:-]+\}\}|\{(?:[A-Za-z_][A-Za-z0-9_.:-]*|\d+(?::[^{}\n]+)?)\}"
    r"|(?<!\d)%(?:\([A-Za-z0-9_]+\))?(?:[-+#0 ]*\d+(?:\.\d+)?|\.\d+)?[sdifFeEgGxXocr]"
    r"|[A-Za-z]:\\[^\s\"'<>|\uE000\uE001]+"
)
_FORMAL_REGS = frozenset({
    "formal_prose", "en_clinical", "academic_scholarly", "academic_zh", "scholarly_rebuttal",
    "legal_normative", "official_document", "clinical_health", "patent_claims", "financial_analytical",
})
_INV_KEYS = ("frontmatter", "fenced_code", "indented_code", "html_blocks", "latex_math", "tables", "inline_code", "urls", "headings", "placeholders")
MaskedDocument = Tuple[str, List[str], Dict[str, List[str]], str]


def _sha8(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()[:8]


@lru_cache(maxsize=64)
def _close_re(kind: str, token: str) -> re.Pattern[str]:
    if kind == "fenced_code":
        return re.compile(rf"^ {{0,3}}{token[0]}{{{len(token)},}}\s*$")
    if kind == "html_blocks":
        return re.compile(rf"</\s*{token}\s*>", re.I)
    return re.compile(re.escape(token))


def _backtick_pairs(line: str) -> Dict[int, int]:
    previous, pairs = {}, {}
    for match in _BACKTICK_RE.finditer(line):
        length = match.end() - match.start()
        if length in previous:
            pairs[previous[length]] = match.end()
        previous[length] = match.start()
    return pairs


def _url_end(line: str, start: int) -> int:
    end, depth, n = start, 0, len(line)
    while end < n:
        ch = line[end]
        if ch.isspace() or ch in "\"'<>[]{}`|" or _URL_STOP_RE.match(ch):
            break
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                break
            depth -= 1
        end += 1
    while end > start and line[end - 1] in ".,;:!?。，；：！？":
        end -= 1
    return end

def _mask_line_inlines(line: str, alloc: Callable[[str, str], str]) -> str:
    if not any(ch in line for ch in ("`", "$", "\\", "{", "%", ":", "<", "]")):
        return line
    pieces, cursor, pos, pairs = [], 0, 0, None
    while match := _INLINE_RE.search(line, pos):
        start, pos, lg = match.start(), match.end(), match.lastgroup
        if lg == "ticks":
            pairs = _backtick_pairs(line) if pairs is None else pairs
            if start not in pairs:
                continue
            pos, kind = pairs[start], "inline_code"
        elif lg == "url":
            pos, kind = _url_end(line, pos), "urls"
        elif lg == "mdlink":
            kind = "urls"
        elif lg == "html":
            kind = "html_blocks"
        else:
            kind = "latex_math" if line[start] in "$\\" else ("placeholders" if line[start] in "{%" else "urls")
        pieces.extend((line[cursor:start], alloc(kind, line[start:pos])))
        cursor = pos
    return line if not pieces else "".join(pieces + [line[cursor:]])


def _is_table_divider(line: str) -> bool:
    return "|" in line and all(_TABLE_CELL_RE.fullmatch(cell.strip()) for cell in line.strip().removeprefix("|").removesuffix("|").split("|"))

def _match_block_opener(st: str) -> Optional[Tuple[str, re.Pattern[str], int]]:
    if (m := _FENCE_OPEN_RE.match(st)):
        return "fenced_code", _close_re("fenced_code", m.group(1)), m.end()
    if "<" in st and (m := _HTML_OPEN_RE.match(st)):
        return "html_blocks", _close_re("html_blocks", m.group(1)), m.end()
    if ("$" in st or "\\" in st) and (m := _LATEX_BLK_RE.match(st)):
        env = m.group(1)
        return "latex_math", _close_re("latex_math", rf"\end{{{env}}}" if env else ("$$" if st.lstrip().startswith("$$") else r"\]")), m.end()
    return None

def _is_indented_code_start(rest: Sequence[str], r_idx: int) -> bool:
    ln = rest[r_idx]
    if not ((ln.startswith("    ") or ln.startswith("\t")) and ln.strip()):
        return False
    pr = rest[r_idx - 1].rstrip("\r\n") if r_idx > 0 else ""
    if r_idx > 0 and pr.strip() and not _PREV_OK_RE.match(pr):
        return False
    if ln.startswith(("        ", "\t\t", "    \t")):
        return True
    return not next((bool(_LIST_CONT_RE.match(rest[pi])) for pi in range(r_idx - 1, -1, -1) if rest[pi].strip()), False)


def _mask_and_extract(text: str, *, hash_spans: bool = True) -> MaskedDocument:
    nonce = _sha8(text or "writehub")[:6] if hash_spans else "verify"
    if hash_spans:
        while f"\uE000WH_{nonce}_" in text:
            nonce = _sha8(nonce + ":n")[:6]
    reg: List[str] = []
    inv: Dict[str, List[str]] = {k: [] for k in _INV_KEYS}

    def alloc(cat: str, raw: str) -> str:
        idx = len(reg)
        reg.append(raw)
        inv[cat].append(raw)
        return f"\uE000WH_{nonce}_{idx}_{_sha8(raw)}\uE001" if hash_spans else ""

    lines, out, idx = text.splitlines(keepends=True), [], 0
    if lines and lines[0].rstrip("\r\n") == "---":
        j = 1
        while j < min(42, len(lines)) and lines[j].rstrip("\r\n") != "---":
            j += 1
        if 1 <= j < len(lines) and j <= 41:
            inner = [ln.rstrip("\r\n") for ln in lines[1:j]]
            if any(_FM_KEY_RE.match(x) for x in inner) and all(x.strip() for x in inner):
                out.append(alloc("frontmatter", "".join(lines[: j + 1])))
                idx = j + 1
    rest, r_idx, n = lines[idx:], 0, len(lines) - idx
    while r_idx < n:
        ln = rest[r_idx]
        st = ln.rstrip("\r\n")
        if (blk := _match_block_opener(st)) is not None:
            kind, closing, oend = blk
            end = r_idx
            if not closing.search(st, oend):
                end += 1
                while end < n and not closing.search(rest[end]):
                    end += 1
            end = min(end + 1, n)
            out.append(alloc(kind, "".join(rest[r_idx:end])))
            r_idx = end
            continue
        if _is_indented_code_start(rest, r_idx):
            ce, k = r_idx, r_idx + 1
            while k < n:
                cd = rest[k]
                if (cd.startswith("    ") or cd.startswith("\t")) and cd.strip():
                    ce, k = k, k + 1
                elif not cd.strip() and k + 1 < n and rest[k + 1].startswith(("    ", "\t")):
                    k += 1
                else:
                    break
            out.append(alloc("indented_code", "".join(rest[r_idx : ce + 1])))
            r_idx = ce + 1
            continue
        if r_idx + 1 < n and "|" in st and _is_table_divider(rest[r_idx + 1]):
            te = r_idx + 2
            while te < n and "|" in rest[te] and rest[te].strip():
                te += 1
            out.append(alloc("tables", "".join(rest[r_idx:te])))
            r_idx = te
            continue
        if ("#" in st or ">" in st) and _HEADING_RE.match(st):
            out.append(alloc("headings", ln))
            r_idx += 1
            continue
        out.append(_mask_line_inlines(ln, alloc))
        r_idx += 1
    return "".join(out), reg, inv, nonce


def _restore_masked(masked: str, reg: Sequence[str], nonce: str, *, original_masked: Optional[str] = None) -> str:
    if not reg and f"\uE000WH_{nonce}_" not in masked:
        return masked
    pattern = re.compile(rf"\uE000WH_{re.escape(nonce)}_(\d+)_([0-9a-f]{{8}})\uE001")
    order = (int(m[1]) for m in pattern.finditer(original_masked)) if original_masked is not None else iter(range(len(reg)))

    def restore(match: re.Match[str]) -> str:
        index = next(order, None)
        if index is None or index >= len(reg) or match[1] != str(index):
            raise ValueError("Unexpected or reordered WriteHub placeholder")
        raw = reg[index]
        if _sha8(raw) != match[2]:
            raise ValueError(f"Span checksum mismatch at #{index}")
        return raw

    out = pattern.sub(restore, masked)
    if next(order, None) is not None or f"\uE000WH_{nonce}_" in out:
        raise ValueError("Missing or malformed WriteHub placeholder")
    return out


def extract_structural_invariants(text: str) -> Dict[str, List[str]]: return _mask_and_extract(text)[2]
def verify_invariants_preserved(before: str, after: str) -> Dict[str, Any]: return _verify_mask(before, after, _mask_and_extract(before))


def _verify_mask(before: str, after: str, prepared: MaskedDocument) -> Dict[str, Any]:
    _, original, ia, _ = prepared
    drift: List[str] = []
    if before != after:
        _, rewritten, ib, _ = _mask_and_extract(after, hash_spans=False)
        drift = [cat for cat in ia if ia[cat] != ib[cat]]
        if original != rewritten and not drift:
            drift.append("span_order")
        if "latex_math" not in drift and ("$" in before or "\\" in before or "$" in after or "\\" in after):
            if any(
                [m.group() for m in pat.finditer(before)] != [m.group() for m in pat.finditer(after)]
                for pat in (LATEX_BLOCK_RE, _PAREN_TEX_RE)
            ):
                drift.append("latex_math")
    return {"passed": not drift, "drifted_categories": drift, "counts": {k: len(v) for k, v in ia.items()}}


def _apply_typography_masked(cur: str, quote_mode: str, strip_dividers: bool) -> Tuple[str, List[str]]:
    fixes: List[str] = []
    if "<" in cur and (nxt := _TRACE_RE.sub("", cur)) != cur:
        fixes.append("stripped-reasoning-traces")
        cur = nxt
    if any(c in cur for c in ("\u200b", "\u200c", "\u200d", "\ufeff")) and (nxt := _ZW_RE.sub("", cur)) != cur:
        fixes.append("stripped-zero-width")
        cur = nxt
    if ("oaicite" in cur or "turn" in cur or "†source】" in cur) and (nxt := _CITE_ART_RE.sub("", cur)) != cur:
        fixes.append("stripped-citation-artifacts")
        cur = nxt
    if ("\u00b7" in cur or "\u30fb" in cur):
        cur = cur.replace("\u00b7", " - ").replace("\u30fb", " - ")
        fixes.append("removed-middle-dots")
    if _CJK_RE.search(cur):
        if ("。" in cur or "." in cur or "…" in cur) and (e1 := _ELLIPSIS_RE.sub("……", cur)) != cur:
            fixes.append("normalized-cjk-ellipses")
            cur = e1
        if "—" in cur and (d1 := _DASH_CJK_RE.sub("——", _DASH3_RE.sub("——", cur))) != cur:
            fixes.append("normalized-cjk-dashes")
            cur = d1
    if strip_dividers and "---" in cur:
        cur = _DIV_RE.sub("", cur)
    if quote_mode == "corner":
        cur = cur.replace("“", "「").replace("”", "」")
        fixes.append("quotes-to-corner")
    elif quote_mode == "curly":
        cur = cur.replace("「", "“").replace("」", "”")
        fixes.append("quotes-to-curly")
    if (sp := _CJK_LAT2_RE.sub(r"\1 \2", _CJK_LAT1_RE.sub(r"\1 \2", cur))) != cur:
        fixes.append("normalized-cjk-latin-spacing")
        cur = sp
    return cur, fixes


def normalize_cjk_typography(text: str, *, quote_mode: str = "keep", strip_dividers: bool = False) -> Dict[str, Any]:
    try:
        prepared = _mask_and_extract(text)
    except Exception as exc:
        return {"text": text, "fixes": [f"rollback-on-mask-error:{type(exc).__name__}"], "invariants_verified": False}
    cur, reg, _, nonce = prepared
    cur, fixes = _apply_typography_masked(cur, quote_mode, strip_dividers)
    try:
        restored = _restore_masked(cur, reg, nonce)
    except Exception as exc:
        return {"text": text, "fixes": [f"rollback-on-restore-error:{type(exc).__name__}"], "invariants_verified": False}
    if restored != text and not _verify_mask(text, restored, prepared)["passed"]:
        return {"text": text, "fixes": ["rollback-on-invariant-drift"], "invariants_verified": False}
    return {"text": restored, "fixes": fixes, "invariants_verified": True}


def _fast_unified_diff(before: str, after: str) -> str:
    if before == after:
        return ""
    a, b = before.splitlines(keepends=True), after.splitlines(keepends=True)
    if len(a) != len(b):
        return "".join(difflib.unified_diff(a, b, fromfile="before.txt", tofile="polished.txt"))
    changed = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    if not changed:
        return ""
    out, n, idx = ["--- before.txt\n", "+++ polished.txt\n"], len(a), 0
    while idx < len(changed):
        start, end = max(0, changed[idx] - 3), min(n, changed[idx] + 4)
        idx += 1
        while idx < len(changed) and changed[idx] - 3 <= end:
            end, idx = min(n, changed[idx] + 4), idx + 1
        out.append(f"@@ -{start + 1},{end - start} +{start + 1},{end - start} @@\n")
        k = start
        while k < end:
            if a[k] == b[k]:
                out.append(" " + a[k]); k += 1
            else:
                re_k = k + 1
                while re_k < end and a[re_k] != b[re_k]:
                    re_k += 1
                out.extend("-" + a[j] for j in range(k, re_k))
                out.extend("+" + b[j] for j in range(k, re_k))
                k = re_k
    return "".join(out)

def polish_text(
    text: str, *, domain_id: str = "everyday_writing", mode: str = "balanced",
    voice_profile: Optional[Mapping[str, Any]] = None, learned_rules: Sequence[Mapping[str, Any]] = (),
    glossary_rules: Sequence[Mapping[str, Any]] = (), quote_mode: str = "keep",
) -> Dict[str, Any]:
    prof = get_domain(domain_id)
    sm = mode.strip().lower()
    sm = sm if sm in ("subtle", "balanced", "full", "voice-match", "formal-safe") else "balanced"
    if prof.register in _FORMAL_REGS and sm == "balanced":
        sm = "formal-safe"

    def _run() -> Dict[str, Any]:
        prepared = _mask_and_extract(text)
        cur, reg, _, nonce = prepared
        try:
            cur, fixes = _apply_typography_masked(cur, quote_mode, False)
            if sm != "subtle":
                cur, s_fixes = apply_surgery_passes(cur, sm)
                fixes.extend(s_fixes)
                for gr in glossary_rules:
                    if isinstance(gr, Mapping) and (wt := str(gr.get("wrong") or gr.get("replace_from") or "").strip()) and (rt := str(gr.get("right") or gr.get("replace_to") or "").strip()) and wt != rt and wt in cur:
                        cur = cur.replace(wt, rt); fixes.append(f"glossary-enforced:{wt}->{rt}")
                if sm != "formal-safe":
                    for lr in learned_rules:
                        if isinstance(lr, Mapping) and (sm == "voice-match" or str(lr.get("trust_tier", "speculative")) == "verified") and len(op := str(lr.get("replace_from", "")).strip()) >= 2 and op != (np := str(lr.get("replace_to", ""))) and op in cur:
                            cur = cur.replace(op, np); fixes.append(f"learned-pref:{op}->{np or 'DEL'}")
                    if sm == "voice-match" and voice_profile:
                        fixes.extend(f"voice-ban-flagged:{bs}" for ban in voice_profile.get("negative_constraints", ()) if (bs := str(ban).strip()) and bs in cur)
                if "\n\n\n" in cur:
                    cur = _NL3_RE.sub("\n\n", cur)
            final = _restore_masked(cur, reg, nonce)
        except Exception as exc:
            final, fixes = text, [f"rollback-on-error:{type(exc).__name__}"]
        inv = _verify_mask(text, final, prepared)
        if not inv["passed"]:
            final, fixes, inv = text, ["rollback-on-invariant-drift"], _verify_mask(text, text, prepared)
        return {"schema_version": SCHEMA_VERSION, "domain_id": prof.domain_id, "mode": sm, "polished_text": final, "unified_diff": _fast_unified_diff(text, final), "applied_fixes": fixes, "invariants_verified": bool(inv["passed"]) and not any(str(f).startswith("rollback-") for f in fixes), "invariants_summary": inv, "char_delta": len(final) - len(text)}

    return memoize_call("polish", (*_fast_key(text), prof.domain_id, sm, quote_mode), _run) if (voice_profile is None and not learned_rules and not glossary_rules) else _run()


_EV_MATRIX = {r[0]: {"label_zh": r[1], "beats": r[2].split(";"), "openers": [r[3]] if r[3] else [], "taboos": r[4].split(";")} for ln in """
reply|日常回复|先说对方需要知道的事;有事情要对方做时再说清楚||谨祝安康;特此告知
align_schedule|对齐时间 / 推进联调|1. Name slot & scope;2. State preparation;3. Offer fallback|想跟你对一下时间。|谨祝安康;万分打扰
say_no_gracefully|克制拒绝 / 守住边界|1. Acknowledge cleanly;2. State capacity cap;3. Narrower option|这次我接不了。|不要误会;我们深感遗憾
status_update|进度同步 / 周报|1. Done/Blocked/Next upfront;2. Verified numbers;3. Blockers owner||全面赋能;圆满闭环
apologize_fix|致歉修正 / 失误挽回|1. Own miss in 1 line;2. Shipped fix & proof;3. Re-check ETA||痛定思痛;这不仅是一次失误
ask_favor|请求协助 / 借调确认|1. Context + time cost;2. Why them;3. Urgency|想请你帮个忙。|万分惶恐;期待高见
notes_to_prose|零散笔记整合成文本|1. Keep all numbers;2. Group 2-4 paragraphs;3. Cut glue|先把结论放前面：|综上所述;让我们从以下几个维度
de_translationese|中英去翻译腔精修|1. Break '的' chains;2. Swap light verbs;3. Lock specs/URLs|保留原事实精度，去掉冗余介词外壳。|进行深入的探讨;It should be noted that
""".strip().splitlines() for r in (ln.split("|"),)}


def compose_everyday_blueprint(prompt: str, *, recipient: str = "peer", intent: str = "reply", tone: str = "natural", key_points: str = "", language: str = "zh") -> Dict[str, Any]:
    ik, lp = intent.strip().lower(), prompt.lower()
    if ik == "reply" or ik not in _EV_MATRIX:
        ik = next((k for k, kws in (("say_no_gracefully", ("拒绝", "推掉", "decline", "say no", "排期满")), ("apologize_fix", ("道歉", "搞错", "漏了", "apolog", "sorry", "失误")), ("status_update", ("周报", "进度", "汇报", "status", "sync update")), ("ask_favor", ("帮忙", "请教", "麻烦", "favor", "review please")), ("notes_to_prose", ("笔记", "草稿", "碎念", "整理成", "notes")), ("de_translationese", ("翻译腔", "欧化", "translate", "translationese")), ("align_schedule", ("约时间", "对一下时间", "确认时间", "联调时间", "schedule", "meeting time"))) if any(w in lp for w in kws)), "reply")
    sp, rec = _EV_MATRIX[ik], recipient.strip().lower()
    rules = {"superior": "Conclusion + numbers in top 2 lines.", "peer": "Use the words you normally use with this person.", "direct_report": "Clear deliverable, deadline & autonomy.", "client": "Factual transparency: deliverables & ETA.", "seller_buyer": "Warm practical list, compatibility & shipping.", "friend": "Short spoken cadence; zero corporate nouns.", "public_community": "Verified first-hand value; strip hype."}
    rec = rec if rec in rules else "peer"
    return {"schema_version": SCHEMA_VERSION, "domain_id": "everyday_writing", "author_request": prompt, "recipient": rec, "intent": ik, "intent_label": sp["label_zh"], "tone": tone, "language": language, "recommended_max_chars": 180 if rec in ("friend", "seller_buyer", "peer") else 320, "social_calibration": rules[rec], "beats": list(sp["beats"]), "natural_openers": list(sp["openers"]), "avoid_cliches": list(sp["taboos"]), "key_points_locked": [p.strip() for p in re.split(r"[;\n；]+", key_points) if p.strip()]}


__all__ = ["_mask_and_extract", "_restore_masked", "compose_everyday_blueprint", "extract_structural_invariants", "normalize_cjk_typography", "polish_text", "verify_invariants_preserved"]
