"""PUA-masked deterministic prose polisher, invariant verifier & everyday blueprint composer."""

from __future__ import annotations
import difflib
import hashlib
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from .contracts import SCHEMA_VERSION
from .fast_core import FENCED_CODE_RE, LATEX_BLOCK_RE, _fast_key, memoize_call
from .registry import get_domain
_TRACE_RE = re.compile(r"<\s*(thinking|analysis|reasoning|scratchpad)\b[^>]*>.*?</\s*\1\s*>", re.DOTALL | re.I)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_URL_PFX_RE = re.compile(r"https?://")
_HTML_OPEN_RE = re.compile(r"^\s*<(pre|script|style)\b[^>]*>", re.I)
_URL_STOP_RE = re.compile(r"[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef\u00b7\u30fb“”‘’「」『』（）【】《》—…]")
_LATEX_BLK_RE = re.compile(r"^\s*(?:\$\$|\\\[|\\begin\{(equation\*?|align\*?|gather\*?|multline\*?|tikzpicture|tabular|thebibliography)\})")
_PAREN_TEX_RE = re.compile(r"\\\(.*?\\\)")
_INLINE_PROT_RE = re.compile(r"\$\$[^\n]+?\$\$|\\\[[^\n]+?\\\]|\\\(.*?\\\)|\$(?!\s)(?:[^$\n]*[\\^_{}=<>+\-*/][^$\n]*|[A-Za-z\u4e00-\u9fff][^$\n]{0,40}?)(?<!\s)\$(?!\d)|\\(?:cite[a-zA-Z]*\*?(?:\[[^\]]*\])*|ref|eqref|autoref|label|bibitem(?:\[[^\]]*\])?|texttt|url)\{[^}\n]+\}|\{\{[A-Za-z0-9_.:-]+\}\}|\{[A-Za-z_][A-Za-z0-9_.:-]*\}|[A-Za-z]:\\[^\s\"'<>|\uE000\uE001]+")
_FORMAL_REGS = frozenset({"formal_prose", "en_clinical", "academic_scholarly", "academic_zh", "scholarly_rebuttal", "legal_normative", "official_document", "clinical_health", "patent_claims", "financial_analytical"})
_SHA8 = lambda s: hashlib.sha256(s.encode("utf-8", errors="replace")).hexdigest()[:8]
def _inline_code_spans(ln: str) -> List[Tuple[int, int, str]]:
    spans, i, n = [], 0, len(ln)
    while i < n:
        if ln[i] != "`":
            i += 1
            continue
        j = i
        while j < n and ln[j] == "`":
            j += 1
        tl, k, found = j - i, j, -1
        while k < n:
            if ln[k] == "`":
                k2 = k
                while k2 < n and ln[k2] == "`":
                    k2 += 1
                if k2 - k == tl:
                    found = k2
                    break
                k = k2
            else:
                k += 1
        if found != -1:
            spans.append((i, found, ln[i:found]))
            i = found
        else:
            i = j
    return spans
def _url_spans(ln: str) -> List[Tuple[int, int, str]]:
    spans, pos, n = [], 0, len(ln)
    while pos < n and (m := _URL_PFX_RE.search(ln, pos)):
        st, i, depth = m.start(), m.end(), 0
        while i < n:
            ch = ln[i]
            if ch.isspace() or ch in "\"'<>[]{}`|" or _URL_STOP_RE.match(ch):
                break
            if ch == "(":
                depth += 1
            elif ch == ")":
                if depth == 0:
                    break
                depth -= 1
            i += 1
        while i > st and ln[i - 1] in ".,;:!?。，；：！？":
            i -= 1
        spans.append((st, i, ln[st:i]))
        pos = i
    return spans
def _mask_and_extract(text: str) -> Tuple[str, List[str], Dict[str, List[str]], str]:
    nonce = _SHA8(text or "writehub")[:6]
    while f"\uE000WH_{nonce}_" in text:
        nonce = _SHA8(nonce + ":n")[:6]
    reg: List[str] = []
    inv: Dict[str, List[str]] = {k: [] for k in ("frontmatter", "fenced_code", "indented_code", "html_blocks", "latex_math", "tables", "inline_code", "urls", "headings", "placeholders")}
    def alloc(cat: str, raw: str) -> str:
        idx = len(reg)
        reg.append(raw)
        inv[cat].append(raw)
        return f"\uE000WH_{nonce}_{idx}_{_SHA8(raw)}\uE001"
    lines, out, idx = text.splitlines(keepends=True), [], 0
    if lines and lines[0].rstrip("\r\n") == "---":
        j = 1
        while j < len(lines) and lines[j].rstrip("\r\n") != "---":
            j += 1
        if 1 <= j < len(lines) and j <= 41:
            inner = [ln.rstrip("\r\n") for ln in lines[1:j]]
            if any(re.match(r"^[A-Za-z0-9_.-]+\s*:", x) for x in inner) and all(x.strip() for x in inner):
                out.append(alloc("frontmatter", "".join(lines[: j + 1])))
                idx = j + 1
    rest, r_idx = lines[idx:], 0
    fmap: Dict[int, Tuple[int, str]] = {}
    fi = 0
    while fi < len(rest):
        if (fm := re.match(r"^( {0,3})(`{3,}|~{3,})", rest[fi])):
            fc, fl, fj = fm.group(2)[0], len(fm.group(2)), fi + 1
            while fj < len(rest) and not re.match(rf"^ {{0,3}}{re.escape(fc)}{{{fl},}}\s*$", rest[fj]):
                fj += 1
            end = fj if fj < len(rest) else len(rest) - 1
            fmap[fi] = (end, "".join(rest[fi : end + 1]))
            fi = end + 1
        else:
            fi += 1
    while r_idx < len(rest):
        if r_idx in fmap:
            end, raw = fmap[r_idx]
            out.append(alloc("fenced_code", raw))
            r_idx = end + 1
            continue
        ln = rest[r_idx]
        st = ln.rstrip("\r\n")
        if (hm := _HTML_OPEN_RE.match(st)):
            cp, he = re.compile(rf"</\s*{re.escape(hm.group(1))}\s*>", re.I), r_idx
            if not cp.search(st):
                he += 1
                while he < len(rest) and not cp.search(rest[he]):
                    he += 1
                he = min(he, len(rest) - 1)
            out.append(alloc("html_blocks", "".join(rest[r_idx : he + 1])))
            r_idx = he + 1
            continue
        if (lm := _LATEX_BLK_RE.match(st)):
            env = lm.group(1)
            tok = st.lstrip()
            ep = re.compile(rf"\\end\{{{re.escape(env)}\}}") if env else re.compile(r"\$\$" if tok.startswith("$$") else r"\\\]")
            le = r_idx
            if not bool(ep.search(st, lm.end())):
                le += 1
                while le < len(rest) and not ep.search(rest[le]):
                    le += 1
                le = min(le, len(rest) - 1)
            out.append(alloc("latex_math", "".join(rest[r_idx : le + 1])))
            r_idx = le + 1
            continue
        is_ind = (ln.startswith("    ") or ln.startswith("\t")) and bool(ln.strip())
        deep = ln.startswith(("        ", "\t\t", "    \t"))
        pr = rest[r_idx - 1].rstrip("\r\n") if r_idx > 0 else ""
        pok = r_idx == 0 or not pr.strip() or bool(re.match(r"^\s*(?:#{1,6}\s|-{3,}|\*{3,}|_{3,})", pr))
        lc = False
        if is_ind and pok and not deep:
            for pi in range(r_idx - 1, -1, -1):
                if rest[pi].strip():
                    lc = bool(re.match(r"^\s*(?:[-*+]|\d+\.)\s+", rest[pi]))
                    break
        if is_ind and pok and not lc:
            ce, k = r_idx, r_idx + 1
            while k < len(rest):
                cd = rest[k]
                if (cd.startswith("    ") or cd.startswith("\t")) and cd.strip():
                    ce, k = k, k + 1
                elif not cd.strip() and k + 1 < len(rest) and rest[k + 1].startswith(("    ", "\t")):
                    k += 1
                else:
                    break
            out.append(alloc("indented_code", "".join(rest[r_idx : ce + 1])))
            r_idx = ce + 1
            continue
        if r_idx + 1 < len(rest) and "|" in st and re.match(r"^\s*\|?(?:\s*:?-+:?\s*\|)+\s*:?-+:?\s*\|?\s*$", rest[r_idx + 1].rstrip("\r\n")):
            te = r_idx + 2
            while te < len(rest) and "|" in rest[te] and rest[te].strip():
                te += 1
            out.append(alloc("tables", "".join(rest[r_idx:te])))
            r_idx = te
            continue
        if re.match(r"^\s*(?:#{1,6}\s+\S|>\s*\[!(?:NOTE|TIP|IMPORTANT|WARNING|CAUTION)\])", st):
            out.append(alloc("headings", ln))
            r_idx += 1
            continue
        cur = ln
        for kind, finder in (("inline_code", _inline_code_spans), ("urls", _url_spans)):
            if (sps := finder(cur)):
                reb, cursor = [], 0
                for s0, e0, r0 in sps:
                    if "\uE000" in r0 or "\uE001" in r0:
                        reb.append(cur[cursor:e0])
                    else:
                        reb.extend((cur[cursor:s0], alloc(kind, r0)))
                    cursor = e0
                cur = "".join(reb) + cur[cursor:]
        cur = _INLINE_PROT_RE.sub(lambda m: m.group(0) if ("\uE000" in m.group(0) or "\uE001" in m.group(0)) else alloc("latex_math" if m.group(0)[0] in "$\\" else ("placeholders" if m.group(0)[0] == "{" else "urls"), m.group(0)), cur)
        out.append(cur)
        r_idx += 1
    return "".join(out), reg, inv, nonce
def _restore_masked(masked: str, reg: Sequence[str], nonce: str) -> str:
    def _repl(m: re.Match[str]) -> str:
        raw = reg[int(m.group(1))]
        if _SHA8(raw) != m.group(2):
            raise ValueError(f"Span checksum mismatch at #{m.group(1)}")
        return raw
    out = re.compile(rf"\uE000WH_{re.escape(nonce)}_(\d+)_([0-9a-f]{{8}})\uE001").sub(_repl, masked)
    if f"\uE000WH_{nonce}_" in out:
        raise ValueError("Residual WriteHub placeholder after restoration")
    return out
def extract_structural_invariants(text: str) -> Dict[str, List[str]]:
    return _mask_and_extract(text)[2]
def verify_invariants_preserved(before: str, after: str) -> Dict[str, Any]:
    ia, ib = extract_structural_invariants(before), extract_structural_invariants(after)
    dr = [c for c in ia if len(ia[c]) != len(ib.get(c, [])) or any(hashlib.sha256(x.encode()).digest() != hashlib.sha256(y.encode()).digest() for x, y in zip(ia[c], ib.get(c, [])))]
    rb, ra = [hashlib.sha256(m.group(0).encode()).digest() for rx in (LATEX_BLOCK_RE, _PAREN_TEX_RE) for m in rx.finditer(before)], [hashlib.sha256(m.group(0).encode()).digest() for rx in (LATEX_BLOCK_RE, _PAREN_TEX_RE) for m in rx.finditer(after)]
    if rb != ra and "latex_math" not in dr:
        dr.append("latex_math")
    return {"passed": not dr, "drifted_categories": dr, "counts": {k: len(ia[k]) for k in ia}}
def normalize_cjk_typography(text: str, *, quote_mode: str = "keep", strip_dividers: bool = False) -> Dict[str, Any]:
    try:
        cur, reg, _, nonce = _mask_and_extract(text)
    except Exception as exc:
        return {"text": text, "fixes": [f"rollback-on-mask-error:{type(exc).__name__}"], "invariants_verified": False}
    fixes: List[str] = []
    for pat, repl, tag in ((_TRACE_RE, "", "stripped-reasoning-traces"), (re.compile(r"[\u200b\u200c\u200d\ufeff]"), "", "stripped-zero-width"), (re.compile(r"(?:contentReference\[oaicite:[^\]]+\]|\bturn\d+search\d+\b|【\d+†source】)"), "", "stripped-citation-artifacts")):
        if (nxt := pat.sub(repl, cur)) != cur:
            fixes.append(tag)
            cur = nxt
    if (nm := cur.replace("\u00b7", " - ").replace("\u30fb", " - ")) != cur:
        fixes.append("removed-middle-dots")
        cur = nm
    if _CJK_RE.search(cur):
        if (e1 := re.sub(r"([。]{3,}|[\.]{3,}|…{3,}|(?<![…])…(?![…]))", "……", cur)) != cur:
            fixes.append("normalized-cjk-ellipses")
            cur = e1
        if (d1 := re.sub(r"(?<=[\u4e00-\u9fff])—(?=[\u4e00-\u9fff])", "——", re.sub(r"—{3,}", "——", cur))) != cur:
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
    if (sp := re.sub(r"([A-Za-z0-9])([\u4e00-\u9fff])", r"\1 \2", re.sub(r"([\u4e00-\u9fff])([A-Za-z0-9])", r"\1 \2", cur))) != cur:
        fixes.append("normalized-cjk-latin-spacing")
        cur = sp
    try:
        restored = _restore_masked(cur, reg, nonce)
    except Exception as exc:
        return {"text": text, "fixes": [f"rollback-on-restore-error:{type(exc).__name__}"], "invariants_verified": False}
    if not verify_invariants_preserved(text, restored)["passed"]:
        return {"text": text, "fixes": ["rollback-on-invariant-drift"], "invariants_verified": False}
    return {"text": restored, "fixes": fixes, "invariants_verified": True}
_FORMAL_PASSES = ((re.compile(r"(?:让我们一起深入探讨(?:一下)?)[：:，,]?[ \t]*"), "", "stripped-zh-meta-opener"), (re.compile(r"\bLet's delve into[ \t]+", re.I), "", "stripped-en-meta-opener"))
_BAL_PASSES = (
    (re.compile(r"(?:值得注意的是|需要指出的是|不容忽视的是|总而言之|综上所述)[，,]?[ \t]*"), "", "stripped-zh-signpost-prefix"),
    (re.compile(r"让我们一起深入探讨(?:一下)?[：:，,]?[ \t]*"), "", "stripped-zh-intro-filler"),
    (re.compile(r"\b(?:It is worth noting that|In conclusion,|Ultimately,|Let's delve into)[ \t]+", re.I), "", "stripped-en-signpost-prefix"),
    (re.compile(r"(?:[ \t]+\bseamlessly(?=[ \t]*[.,;:!?])|\bseamlessly[ \t]+)", re.I), "", "trimmed-en-slop-adverb"),
    (re.compile(r"\brobust[ \t]+", re.I), "solid ", "replaced-en-buzzword-robust"),
    (re.compile(r"\bleverage[ \t]+", re.I), "use ", "replaced-en-buzzword-leverage"),
)
_FULL_PASSES = ((re.compile(r"(?m)^[-*][ \t]+\*\*([^*\n]{2,18})[:：]\*\*[ \t]*"), r"\1：", "collapsed-bold-bullet-lead"), (re.compile(r"(?m)^(?:这何尝不是一种[^。！？\n]{2,30}[？?]|Read that again\.)[ \t]*$"), "", "trimmed-theatrical-closer"))
def polish_text(text: str, *, domain_id: str = "everyday_writing", mode: str = "balanced", voice_profile: Optional[Mapping[str, Any]] = None, learned_rules: Sequence[Mapping[str, Any]] = (), glossary_rules: Sequence[Mapping[str, Any]] = (), quote_mode: str = "keep") -> Dict[str, Any]:
    prof = get_domain(domain_id)
    sm = mode.strip().lower()
    sm = sm if sm in ("subtle", "balanced", "full", "voice-match", "formal-safe") else "balanced"
    if prof.register in _FORMAL_REGS and sm == "balanced":
        sm = "formal-safe"
    def _run() -> Dict[str, Any]:
        try:
            typo = normalize_cjk_typography(text, quote_mode=quote_mode)
            fixes, base = list(typo["fixes"]), typo["text"]
            if sm == "subtle":
                final = base
            else:
                cur, reg, _, nonce = _mask_and_extract(base)
                for pat, repl, tag in (_FORMAL_PASSES if sm == "formal-safe" else _BAL_PASSES) + (_FULL_PASSES if sm == "full" else ()):
                    if (nxt := pat.sub(repl, cur)) != cur:
                        fixes.append(tag)
                        cur = nxt
                for gr in glossary_rules:
                    if isinstance(gr, Mapping) and (wt := str(gr.get("wrong") or gr.get("replace_from") or "").strip()) and (rt := str(gr.get("right") or gr.get("replace_to") or "").strip()) and wt != rt and wt in cur:
                        cur = cur.replace(wt, rt)
                        fixes.append(f"glossary-enforced:{wt}->{rt}")
                if sm != "formal-safe":
                    for lr in learned_rules:
                        if isinstance(lr, Mapping) and (sm == "voice-match" or str(lr.get("trust_tier", "speculative")) == "verified") and len(op := str(lr.get("replace_from", "")).strip()) >= 2 and op != (np := str(lr.get("replace_to", ""))) and op in cur:
                            cur = cur.replace(op, np)
                            fixes.append(f"learned-pref:{op}->{np or 'DEL'}")
                    if sm == "voice-match" and voice_profile:
                        fixes.extend(f"voice-ban-flagged:{bs}" for ban in voice_profile.get("negative_constraints", ()) if (bs := str(ban).strip()) and bs in cur)
                final = _restore_masked(re.sub(r"\n{3,}", "\n\n", cur), reg, nonce)
        except Exception as exc:
            final, fixes = text, [f"rollback-on-error:{type(exc).__name__}"]
        inv = verify_invariants_preserved(text, final)
        if not inv["passed"]:
            final, fixes, inv = text, ["rollback-on-invariant-drift"], verify_invariants_preserved(text, text)
        return {"schema_version": SCHEMA_VERSION, "domain_id": prof.domain_id, "mode": sm, "polished_text": final, "unified_diff": "".join(difflib.unified_diff(text.splitlines(keepends=True), final.splitlines(keepends=True), fromfile="before.txt", tofile="polished.txt")), "applied_fixes": fixes, "invariants_verified": bool(inv["passed"]) and not any(str(f).startswith("rollback-") for f in fixes), "invariants_summary": inv, "char_delta": len(final) - len(text)}
    return memoize_call("polish", (*_fast_key(text), prof.domain_id, sm, quote_mode), _run) if (voice_profile is None and not learned_rules and not glossary_rules) else _run()
_EV_MATRIX = {r[0]: {"label_zh": r[1], "beats": r[2].split(";"), "openers": [r[3]], "taboos": r[4].split(";")} for ln in """
align_schedule|对齐时间 / 推进联调|1. Name slot & scope;2. State preparation;3. Offer fallback|明早 10:00 我这边空着，可直接对一下……|谨祝安康;万分打扰
say_no_gracefully|克制拒绝 / 守住边界|1. Acknowledge cleanly;2. State capacity cap;3. Narrower option|这周排期已锁在两个交付上，完整接过来会耽误进度。|不要误会;我们深感遗憾
status_update|进度同步 / 周报|1. Done/Blocked/Next upfront;2. Verified numbers;3. Blockers owner|今天修完接口超时，24 组用例全通，待灰度验证。|全面赋能;圆满闭环
apologize_fix|致歉修正 / 失误挽回|1. Own miss in 1 line;2. Shipped fix & proof;3. Re-check ETA|刚才那版少算了周三退款列，已重导核对发你。|痛定思痛;这不仅是一次失误
ask_favor|请求协助 / 借调确认|1. Context + time cost;2. Why them;3. Urgency|方便看一眼第 3 页报错吗？约 3 分钟。|万分惶恐;期待高见
notes_to_prose|零散笔记整合成文本|1. Keep all numbers;2. Group 2-4 paragraphs;3. Cut glue|先把结论放前面：|综上所述;让我们从以下几个维度
de_translationese|中英去翻译腔精修|1. Break '的' chains;2. Swap light verbs;3. Lock specs/URLs|保留原事实精度，去掉冗余介词外壳。|进行深入的探讨;It should be noted that
""".strip().splitlines() for r in (ln.split("|"),)}
def compose_everyday_blueprint(prompt: str, *, recipient: str = "peer", intent: str = "reply", tone: str = "natural", key_points: str = "", language: str = "zh") -> Dict[str, Any]:
    ik, lp = intent.strip().lower(), prompt.lower()
    if ik == "reply" or ik not in _EV_MATRIX:
        ik = next((k for k, kws in (("say_no_gracefully", ("拒绝", "推掉", "decline", "say no", "排期满")), ("apologize_fix", ("道歉", "搞错", "漏了", "apolog", "sorry", "失误")), ("status_update", ("周报", "进度", "汇报", "status", "sync update")), ("ask_favor", ("帮忙", "请教", "麻烦", "favor", "review please")), ("notes_to_prose", ("笔记", "草稿", "碎念", "整理成", "notes")), ("de_translationese", ("翻译腔", "欧化", "translate", "translationese"))) if any(w in lp for w in kws)), "align_schedule")
    sp, rec = _EV_MATRIX[ik], recipient.strip().lower()
    rules = {"superior": "Conclusion + numbers in top 2 lines.", "peer": "Direct spoken cadence; confirm exact timing.", "direct_report": "Clear deliverable, deadline & autonomy.", "client": "Factual transparency: deliverables & ETA.", "seller_buyer": "Warm practical list, compatibility & shipping.", "friend": "Short spoken cadence; zero corporate nouns.", "public_community": "Verified first-hand value; strip hype."}
    rec = rec if rec in rules else "peer"
    return {"schema_version": SCHEMA_VERSION, "domain_id": "everyday_writing", "recipient": rec, "intent": ik, "intent_label": sp["label_zh"], "tone": tone, "language": language, "recommended_max_chars": 180 if rec in ("friend", "seller_buyer", "peer") else 320, "social_calibration": rules[rec], "beats": list(sp["beats"]), "natural_openers": list(sp["openers"]), "avoid_cliches": list(sp["taboos"]), "key_points_locked": [p.strip() for p in re.split(r"[;\n；]+", key_points) if p.strip()]}
__all__ = ["compose_everyday_blueprint", "extract_structural_invariants", "normalize_cjk_typography", "polish_text", "verify_invariants_preserved"]
