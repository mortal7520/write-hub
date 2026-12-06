"""Seven-Sweeps CRO & spoken CPM stopwatch."""

from __future__ import annotations
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence
from ..kernel._cap_handlers import module_manifest
from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.fast_core import HANZI_RE, LATIN_WORD_RE, WS_RE, get_ir, mk_fnd
from ..kernel.rule_engine import strip_frontmatter

MODULE_MANIFEST = module_manifest("conversion_engine", "plugin", fallback="skip_in_audit")

_CONVERSION_DOMAINS = frozenset({"ecommerce_listing", "overseas_en_copy", "xhs_cards", "short_video_script", "wechat_article", "open_source_launch", "email_newsletter_crm", "social_microblog"})
_SWAP_TEST_PHRASES = ("专为现代团队打造", "一站式解决方案", "效率质的飞跃", "赋能千行百业", "built for modern teams", "all-in-one platform", "unlock your team's potential")
_PROOF_SIGNAL_RE = re.compile(
    r"(?:\d+(?:\.\d+)?\s*(?:%|％|元|块|美元|RMB|CNY|USD|EUR|GBP|分钟|秒|小时|ms|GB|MB|KB|tests?|files?|scripts?|items?)"
    r"|\d+\s*(?:个|份|套|条|张|页|篇|款)\s*[\u4e00-\u9fffA-Za-z0-9_-]{0,12}(?:文件|脚本|模板|工具|清单|案例|步骤|卡片)"
    r"|[¥$€£]\s*\d+|https?://)",
    re.I,
)
_RISKY_METRIC_RE = re.compile(r"(?:\b(?:ROI|CTR|conversion\s+rate|organic\s+traffic|reviews?|rating)\b|转化率|复购率|点击率|销量|好评率|提速\s*\d+)", re.I)
_RISKY_VALUE_RE = re.compile(r"(?:\d+(?:\.\d+)?\s*(?:%|倍|x|ms|s|万|千)|\btop\s+\d+\b|#\s*\d+)", re.I)
_SOURCE_MARKER_RE = re.compile(r"(?:sources?\s*:|retrieved(?:\s+at|\s+on)?\s*:|evidence\s*:|artifact\s*:|https?://|\[source[^\]]*\]|来源|实测|测试日志|截图|账单)", re.I)
_CONCRETE_PICTURE_RE = re.compile(r"(?:脚本|文件|清单|表格|截图|端口|命令行|模板|按钮|步骤|目录|测试|配置|报错|页面|\b(?:CLI|PNG|SVG|PPTX|JSON|HTML|Python|SQLite|file|script|button|folder|screenshot|terminal)\b)", re.I)
_HERO_SLOT_RE = re.compile(r"(?m)^\s*[\[【]主图\s*[1-5][\]】]\s*[：:]?\s*(.+)$")
_SLIDE_SPLIT_RE = re.compile(r"(?m)^(?:---|#{2,3}\s*卡片[^\n]*|#{2,3}\s*Slide[^\n]*|【?卡片\s*\d+】?)\s*$")
_HASHTAG_RE = re.compile(r"(?:^|\s)#[\w\u4e00-\u9fff-]{1,24}")
def classify_hook_type(opening_line: str) -> str:
    ln = (opening_line or "").strip()
    if not ln:
        return "STATEMENT"
    for lbl, pat in (("WHAT_IF", r"(?:如果|假设|假如|\bwhat\s+if\b)"), ("WHY", r"(?:为什么|凭什么|竟然|反常识|反而|\bwhy\b)"), ("HOW", r"(?:怎么|如何|一步|三步|手把手|\bhow\s+to\b)"), ("WOW", r"(?:\d+(?:\.\d+)?%|\d+\s*倍|从\s*0\s*到|降到|省下|直接砍掉)"), ("WHAT", r"(?:是什么|科普|底层原理|\bwhat\s+is\b)")):
        if re.search(pat, ln, re.I):
            return lbl
    return "STATEMENT"
def scan_material_density(text: str) -> Dict[str, Any]:
    dims = {
        "shock_number": bool(re.search(r"(?:\d+(?:\.\d+)?%|\d+\s*(?:秒|分钟|小时|个文件|个测试|倍|ms|万))", text)),
        "contrast_shift": bool(re.search(r"(?:之前|过去|以前).{1,24}(?:现在|后来|结果|降到|变成)|从.{1,12}到.{1,12}|反而|别再用", text)),
        "golden_quote": bool(re.search(r"(?:本质上|唯一标准|核心在于|记住这句|关键不是)", text)),
        "authority_or_source": bool(_SOURCE_MARKER_RE.search(text)),
        "visceral_pain": bool(re.search(r"(?:报错|返工|封号|限流|卡死|丢单|超时|踩坑|乱码|漏发)", text)),
    }
    hit_dims = [k for k, v in dims.items() if v]
    return {"dimensions": dims, "hit_count": len(hit_dims), "hit_dimensions": hit_dims}
def evaluate_three_question_gate(text: str, *, swap_hits: int = 0, has_proof: bool = False) -> Dict[str, Any]:
    pic = bool(_CONCRETE_PICTURE_RE.search(text))
    fal = bool(has_proof)
    swp = (len(swap_hits) == 0) if isinstance(swap_hits, Sequence) and not isinstance(swap_hits, (str, bytes)) else (swap_hits == 0)
    return {"picturable": pic, "falsifiable": fal, "passes_swap_test": swp, "score_out_of_3": int(pic) + int(fal) + int(swp)}
def extract_need_unlocks(text: str) -> List[Dict[str, Any]]:
    lines, unlocks, in_fence = strip_frontmatter(text).splitlines(), [], False
    for idx, raw in enumerate(lines):
        s = raw.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence and s and _RISKY_METRIC_RE.search(s) and _RISKY_VALUE_RE.search(s):
            if not _SOURCE_MARKER_RE.search("\n".join(lines[max(0, idx - 2) : min(len(lines), idx + 3)])):
                unlocks.append({"line": idx + 1, "excerpt": s[:64], "need_tag": f"[NEED: 为商业成效声明 '{s[:36]}' 补充可核验来源与日期]"})
    return unlocks
def _strip_script_cues(text: str) -> str:
    cleaned: List[str] = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s:
            continue
        if (m := re.match(r"^\[[^|\]]+\|\s*\d+(?:\.\d+)?s?\s*\|\s*([^\]]+)\]$", s)):
            cleaned.append(m.group(1).strip())
        elif not re.match(r"^(?:\[(?:Visual|画面|镜头|Scene)[^\]]*\]|【[^】]*】)$", s, re.I):
            cleaned.append(re.sub(r"^(?:△[^：:\n]*[：:]?|\[(?:VO|OS|旁白)\]\s*)", "", s).strip())
    return "\n".join(cleaned)
def _estimate_spoken_pacing(text: str, cpm_target: float = 200.0) -> Dict[str, Any]:
    spoken = _strip_script_cues(strip_frontmatter(text))
    hz = len(HANZI_RE.findall(spoken))
    en_w = len(LATIN_WORD_RE.findall(HANZI_RE.sub(" ", spoken)))
    eff = hz + int(en_w * 1.4)
    rate = max(60.0, cpm_target)
    beats, max_bs = [], 0.0
    for idx, raw in enumerate(spoken.splitlines(), start=1):
        cl = raw.strip()
        if not cl:
            continue
        lu = len(HANZI_RE.findall(cl)) + int(len(LATIN_WORD_RE.findall(HANZI_RE.sub(" ", cl))) * 1.4)
        bs = round((lu / rate) * 60.0, 2)
        max_bs = max(max_bs, bs)
        beats.append({"beat_index": idx, "units": lu, "est_sec": bs, "preview": cl[:28]})
    fl = next((ln.strip() for ln in spoken.splitlines() if ln.strip()), "")
    return {
        "effective_spoken_units": eff, "target_cpm": cpm_target, "estimated_duration_sec": round((eff / rate) * 60.0, 2),
        "max_beat_duration_sec": max_bs, "beats": beats, "opening_beat_len": len(WS_RE.sub("", fl)),
        "first_3s_char_budget": max(8, int(cpm_target / 20.0)), "hook_type": classify_hook_type(fl),
        "hook_has_concrete_anchor": bool(_PROOF_SIGNAL_RE.search(fl) or "?" in fl or "？" in fl or "别再" in fl or "stop" in fl.lower()),
    }
def score_conversion(text: str, domain_id: str = "ecommerce_listing", context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    ctx = dict(context or {})
    if domain_id not in _CONVERSION_DOMAINS:
        return {"plugin": "conversion_engine", "schema_version": SCHEMA_VERSION, "domain_id": domain_id, "skipped": True, "passed": True, "findings": [], "metrics": {"skipped_for_domain": True}}
    ir = get_ir(text, ctx)
    tm = dict(ctx.get("metrics")) if isinstance(ctx.get("metrics"), Mapping) else ir.metrics
    clean = strip_frontmatter(text).strip()
    compact = re.sub(r"\s+", " ", clean)
    fold = compact[:125]
    findings: List[Dict[str, Any]] = []
    lowered, swap_hits = clean.lower(), 0
    for ph in _SWAP_TEST_PHRASES:
        if ph in lowered:
            swap_hits += 1
            findings.append(mk_fnd("cro-swap-test-generic", "review_required", 1, f"Generic Swap-Test phrasing '{ph}' could apply to any product.", ph, "Name exact mechanism, artifact counts, or verified constraint."))
    has_proof = bool(_PROOF_SIGNAL_RE.search(clean))
    if not has_proof and domain_id in ("ecommerce_listing", "overseas_en_copy", "open_source_launch") and (len(compact) >= 20 or swap_hits > 0):
        findings.append(mk_fnd("cro-missing-concrete-proof", "review_required", 1, "Copy contains zero concrete measurements, counts, prices, or verifiable links.", fold[:48], "Add verified numbers/specs or emit [NEED: verified metric/file count]."))
    need_items = extract_need_unlocks(text)
    for it in need_items[:3]:
        findings.append(mk_fnd("cro-unsourced-metric-claim", "review_required", it["line"], "Commercial metric claim lacks nearby source marker within 2 lines.", it["excerpt"], it["need_tag"]))
    three_q, mat = evaluate_three_question_gate(clean, swap_hits=swap_hits, has_proof=has_proof), scan_material_density(clean)
    pacing: Dict[str, Any] = {}
    if domain_id == "short_video_script":
        pacing = _estimate_spoken_pacing(text, cpm_target=float(ctx.get("cpm_target", 200.0)))
        if pacing["estimated_duration_sec"] > 120.0:
            findings.append(mk_fnd("spoken-duration-over-120s", "review_required", 1, f"Spoken runtime {pacing['estimated_duration_sec']}s > 120s ceiling.", sug="Trim clauses to 30s-75s."))
        if pacing["opening_beat_len"] > 38:
            findings.append(mk_fnd("spoken-hook-overlong", "review_required", 1, "Opening beat exceeds 3s cold hook.", sug="Lead with <=20-char hook."))
        if pacing["max_beat_duration_sec"] > 12.0:
            findings.append(mk_fnd("spoken-beat-over-12s", "review_required", 1, f"Spoken beat takes {pacing['max_beat_duration_sec']}s (> 12s ceiling).", sug="Split across 2 visual cuts."))
        if len(compact) >= 120 and mat["hit_count"] == 0:
            findings.append(mk_fnd("spoken-thin-material", "review_required", 1, "Short-video lacks concrete material anchor.", fold[:48], "Supply verifiable test number, contrast, or pain."))
    if domain_id == "xhs_cards":
        ne = [ln.strip() for ln in clean.splitlines() if ln.strip()]
        if ne and len(fh := re.sub(r"^[#>\-\s]+", "", ne[0])) > 20:
            findings.append(mk_fnd("xhs-cover-title-overlong", "review_required", 1, f"Cover headline {len(fh)} chars (>14 best).", fh[:24], "Tighten cover title <=12-14 chars."))
        slides = [s.strip() for s in _SLIDE_SPLIT_RE.split(clean) if s.strip()]
        if len(slides) >= 2:
            for si, sl in enumerate(slides, start=1):
                if (bc := len(WS_RE.sub("", sl))) > 55:
                    findings.append(mk_fnd("xhs-slide-over-55-chars", "review_required", 1, f"Card slide #{si} has {bc} chars (>55).", sl[:32], "Keep slide <=45-55 chars."))
                    break
        if (hc := len(_HASHTAG_RE.findall(clean))) > 8:
            findings.append(mk_fnd("xhs-hashtag-overload", "review_required", 1, f"Found {hc} hashtags (>8 cap).", sug="Keep 3-6 targeted hashtags."))
    if domain_id == "ecommerce_listing":
        for sm in _HERO_SLOT_RE.finditer(clean):
            st = WS_RE.sub("", sm.group(1))
            if (hz := len(HANZI_RE.findall(st))) > 14:
                findings.append(mk_fnd("ecom-hero-image-text-overlong", "review_required", clean[:sm.start()].count("\n") + 1, f"Hero copy has {hz} Hanzi (>14 limit).", st[:24], "Keep hero <=10-12 Hanzi."))
                break
        if len(compact) >= 120 and not re.search(r"(?:适合|适用|包含|包里有|内含|清单|格式|注意|边界|实测|未测|还没做|系统|Win1[01]|macOS|Linux|includes|format|requires)", clean, re.I):
            findings.append(mk_fnd("ecom-missing-suitability-boundary", "review_required", 1, "Listing lacks inventory/suitability boundary.", fold[:48], "State files & who should skip."))
    sc = max(35, min(100, 100 - len(findings) * 12 - (10 if tm.get("long_mobile_paras", 0) > 2 else 0)))
    return {
        "plugin": "conversion_engine", "schema_version": SCHEMA_VERSION, "domain_id": domain_id,
        "passed": not any(f["severity"] == "blocking" for f in findings), "seven_sweeps_score": sc,
        "fold_125_preview": fold, "three_question_gate": three_q, "material_density": mat, "pacing": pacing,
        "need_unlocks": [i["need_tag"] for i in need_items], "findings": findings,
        "metrics": {"seven_sweeps_score": sc, "has_concrete_proof": has_proof, "fold_preview_len": len(fold), "three_question_score": three_q["score_out_of_3"], "material_dims_hit": mat["hit_count"], "need_unlocks_count": len(need_items), **({"estimated_duration_sec": pacing["estimated_duration_sec"], "hook_type": pacing["hook_type"]} if pacing else {})},
    }
analyze_conversion = score_conversion
def run_plugin_audit(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    return score_conversion(text, domain_id=domain_id, context=context)
