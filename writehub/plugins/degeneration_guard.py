"""Zero-width, trace leak, loop & meta-scaffolding guard."""

from __future__ import annotations
import re
from typing import Any, Dict, List, Mapping, Optional, Tuple
from ..kernel._cap_handlers import module_manifest
from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.fast_core import QUOTE_STRIP_RE, WS_RE, compile_trie_regex, get_ir, mk_fnd

MODULE_MANIFEST = module_manifest("degeneration_guard", "plugin", fallback="skip_in_audit")

_ZW_RE = re.compile(r"[\u200b\u200c\u200d\ufeff]")
_TRACE_RE = re.compile(r"(?:<\s*(?:thinking|analysis|reasoning|scratchpad)\b[^>]*>|oaicite|contentReference\[oaicite|【\d+†source】|\[citation:)", re.I)
_REF_HARD_RE = re.compile(r"(?:\ufffd|\bAs an AI(?: language model)?\b|\bI (?:cannot|can't|am unable) (?:to )?(?:continue|complete|assist with)\b)", re.I)
_REF_ZH_RE = re.compile(r"(?:作为一个?(?:AI|人工智能|大?语言模型|智能助手|聊天机器人)(?:语言模型|大?模型|助手|机器人)?|我(?:无法|不能)(?:继续(?:创作|生成|写)|生成(?:正文|内容)|完成(?:这个|本)?(?:请求|创作)))")
_STUB_RE = re.compile(r"(?:[（(](?:此处|以下|这里|后续)\s*(?:省略|略去|略过)[）)]|\b(?:T" r"ODO|TB" r"D)\s*[:：]|此处待(?:补|填)|未完待续)")
_META1_RE = re.compile(r"(?:细纲|(?<!剧)情节点|卷纲|章首钩子|章尾钩子|排纲笔记|排纲底稿|字数口径|节尾停在哪)")
_META2_RE = re.compile(r"(?:下一章|上一章|前一章|后一章|(?<![男女])主角|(?<!大)男主(?!播|持|唱|厨)|(?<!大)女主(?!播|持|唱|厨)|反派)")
_REAL_ROLE_RE = re.compile(r"(?:今晚|今夜|今天|全场|聚会|宴会|庆功宴|婚礼|热搜|舞台|电影|短剧|剧组|采访)[^，。！？\n]{0,8}(?:主角|反派|男主|女主)|(?:主角|反派)(?:光环|模板|待遇|戏份|人设)")
_BOOK_CTX_RE = re.compile(r"(?:穿书|快穿|原书|原著|剧本|系统|小说|机器人|AI 伴侣|AI助手)")
_CHAP_RE = re.compile(r"^\s*(?:#{1,6}\s*)?第\s*[零〇一二三四五六七八九十百千万两0-9]+\s*[章节回]")
_DIAG_LN_RE = re.compile(r"^\s*(?:[“\"「『]|[^：:\n]{1,12}[：:]\s*[“\"「])")
_PINYIN_RE = re.compile(r"(?:身ti|亲wen|大tui|小tui|胸kou|胸bu|屁gu|杀si|杀ren|自sha|死wang|尸ti|血xing|暴li|诈pian)(?![A-Za-z0-9_])|(?<![A-Za-z0-9_])(?:sha人|sha死|si亡|shi体|xue腥|qin吻|shen体|qiang奸)(?=[\u4e00-\u9fff，,。！？!?\s]|$)")
_PINYIN_FAST_TRIE = compile_trie_regex("身ti|亲wen|大tui|小tui|胸kou|胸bu|屁gu|杀si|杀ren|自sha|死wang|尸ti|血xing|暴li|诈pian|sha人|sha死|si亡|shi体|xue腥|qin吻|shen体|qiang奸".split("|"), flags=0)
_END_RE = re.compile(r"[。！？!?\.…\"”’'」』）】\)\}\]\`*_~—\-]$")
_SEG12_RE = re.compile(r"[^。！？!?;\n]{12,}")
def _check_loops_and_meta(ir: Any, clean: str, lines: List[str], domain_id: str, findings: List[Dict[str, Any]]) -> None:
    has_q, has_tab = any(q in clean for q in ('"', '“', '”', '「', '」', '『', '』')), "\t" in clean
    seen: Dict[str, Tuple[int, int]] = {}
    for m in _SEG12_RE.finditer(clean):
        nq = (QUOTE_STRIP_RE.sub("", m.group(0)) if has_q else m.group(0)).strip()
        k = "".join(nq.split()) if has_tab else nq.replace(" ", "")
        if len(k) >= 12:
            cnt, fp = seen.get(k, (0, m.start()))
            seen[k] = (cnt + 1, fp)
            if cnt + 1 == 3:
                findings.append(mk_fnd("degen-verbatim-loop", "blocking", ir.line_at(fp, "body"), "Verbatim sentence loop detected (>=3 occurrences).", nq[:60], "Deduplicate stuck loop and advance prose."))
                break
    prev = ""
    for idx, raw_ln in enumerate(lines, start=1):
        st = (QUOTE_STRIP_RE.sub("", raw_ln) if has_q else raw_ln).strip() if len(raw_ln) >= 8 else ""
        if not st or st[0] in "#|-*":
            prev = ""
            continue
        nm = "".join(st.split()) if has_tab else st.replace(" ", "")
        if len(nm) >= 8 and nm == prev:
            findings.append(mk_fnd("degen-adjacent-duplicate-line", "blocking", idx, "Identical consecutive non-dialogue lines detected.", st[:60], "Remove duplicate line."))
            break
        prev = nm
    if _PINYIN_FAST_TRIE is not None and _PINYIN_FAST_TRIE.search(clean) is not None and (mp := _PINYIN_RE.search(clean)):
        findings.append(mk_fnd("degen-censored-pinyin", "review_required", ir.line_at(mp.start(), "body"), "Censored Hanzi+pinyin substitution artifact detected.", mp.group(0), "Replace obscured pinyin with natural wording."))
    if domain_id in ("novel_male", "novel_female", "drama_vertical"):
        if (m1 := _META1_RE.search(clean)):
            findings.append(mk_fnd("degen-meta-tier1-leak", "blocking", ir.line_at(m1.start(), "body"), f"Outline scaffolding term '{m1.group(0)}' leaked into story.", m1.group(0), "Strip outline scaffolding labels."))
        elif not _BOOK_CTX_RE.search(clean):
            for m2 in _META2_RE.finditer(clean):
                ln_no = ir.line_at(m2.start(), "body")
                lt = lines[min(len(lines) - 1, clean.count("\n", 0, max(0, m2.start())))] if lines else ""
                if not (_CHAP_RE.match(lt) or _REAL_ROLE_RE.search(lt)):
                    findings.append(mk_fnd("degen-meta-tier2-leak", "advisory", ln_no, f"Meta-narrative term '{m2.group(0)}' may break immersion.", lt.strip()[:60], "Use concrete character names."))
                    break


def audit_degeneration(text: str, domain_id: str = "general_prose_biz", context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    ir = get_ir(text, context)
    findings: List[Dict[str, Any]] = []
    scan_zw = text[1:] if text.startswith("\ufeff") else text
    if ("\u200b" in scan_zw or "\u200c" in scan_zw or "\u200d" in scan_zw or "\ufeff" in scan_zw) and (m_zw := _ZW_RE.search(scan_zw)):
        findings.append(mk_fnd("degen-zero-width-char", "blocking", scan_zw[:m_zw.start()].count("\n") + 1, "Hidden zero-width character detected.", repr(m_zw.group(0)), "Strip invisible zero-width characters."))
    clean = ir.masked_body
    cl_low = ir.masked_low or clean.lower()
    if ("<" in clean or "oaicite" in cl_low or "†source】" in clean or "[citation:" in cl_low) and _TRACE_RE.search(text) and (mt := _TRACE_RE.search(clean)):
        findings.append(mk_fnd("degen-reasoning-trace-leak", "blocking", ir.line_at(mt.start(), "body"), "Internal reasoning tag or residual citation leaked.", mt.group(0)[:60], "Remove scratchpad tags and search-engine artifacts."))
    if ("\ufffd" in clean or "as an ai" in cl_low or "cannot" in cl_low or "can't" in cl_low or "unable" in cl_low) and (mh := _REF_HARD_RE.search(clean)):
        hit_s = mh.group(0)
        is_quoted_story = (
            domain_id in ("novel_male", "novel_female", "screenplay_stage", "drama_vertical", "news_journalism")
            and "\ufffd" not in hit_s
            and "as an ai" not in hit_s.lower()
            and any(q in clean[max(0, mh.start() - 24):mh.start()] for q in ('"', "“", "「", "『"))
        )
        if not is_quoted_story:
            findings.append(mk_fnd("degen-refusal-or-corruption", "blocking", ir.line_at(mh.start(), "body"), "Corrupted glyph or raw assistant refusal leaked.", hit_s[:60], "Regenerate cleanly without meta-refusal."))
    lines = clean.splitlines()
    if ("模型" in clean or "助手" in clean or "机器人" in clean or "无法" in clean or "不能" in clean) and (mz := _REF_ZH_RE.search(clean)):
        ln_no = ir.line_at(mz.start(), "body")
        ln_txt = lines[min(len(lines) - 1, clean.count("\n", 0, max(0, mz.start())))] if lines else ""
        if not (_DIAG_LN_RE.match(ln_txt) and _BOOK_CTX_RE.search(clean)):
            findings.append(mk_fnd("degen-zh-ai-self-reference", "blocking", ln_no, "Chinese AI self-reference or refusal leaked.", mz.group(0)[:60], "Delete meta-assistant commentary."))
    if ("省略" in clean or "略去" in clean or "略过" in clean or "待" in clean or "未完待续" in clean or "to" + "do" in cl_low or "tb" + "d" in cl_low) and (ms := _STUB_RE.search(clean)):
        findings.append(mk_fnd("degen-placeholder-stub", "blocking", ir.line_at(ms.start(), "body"), "Unfinished placeholder or omission stub found.", ms.group(0)[:60], "Fill prose or move [NEED: ...] out of copy."))
    _check_loops_and_meta(ir, clean, lines, domain_id, findings)
    tail = text.rstrip()
    last_r = tail[tail.rfind("\n") + 1:].strip() if tail else ""
    if (len(clean) - clean.count(" ") - clean.count("\n")) >= 80 and last_r and not last_r.startswith(("#", "|", "-", "*", ">", "[", "`")) and not _END_RE.search(last_r) and domain_id not in ("xhs_cards", "short_video_script", "drama_vertical", "everyday_writing"):
        findings.append(mk_fnd("degen-eof-truncation", "review_required", max(1, tail.count("\n") + 1), "Document ends mid-sentence without terminal punctuation.", last_r[-60:], "Complete trailing clause cleanly."))
    blk = sum(1 for f in findings if f["severity"] == "blocking")
    return {"schema_version": SCHEMA_VERSION, "plugin": "degeneration_guard", "passed": blk == 0, "findings": findings, "metrics": {"degeneration_findings": len(findings), "blocking_degeneration": blk}}
def run_plugin_audit(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    return audit_degeneration(text, domain_id=domain_id, context=context)
__all__ = ["audit_degeneration", "run_plugin_audit"]
