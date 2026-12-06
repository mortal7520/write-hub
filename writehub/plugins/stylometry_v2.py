"""Multi-register stylometry & cadence calibration."""

from __future__ import annotations
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from ..kernel._cap_handlers import module_manifest
from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.fast_core import EN_SENT_SPLIT_RE, HANZI_RE, LATIN_WORD_RE, SENTENCE_SPLIT_RE, get_clean_sentence_lengths, get_ir, mk_fnd as _fd
from ..kernel.registry import get_domain

MODULE_MANIFEST = module_manifest("stylometry_v2", "plugin", fallback="skip_in_audit")

_CLAUSE_RE = re.compile(r"[，,;；、]")
_PRE_MOD_RE = re.compile(r"([\u4e00-\u9fff，、]{15,})的([\u4e00-\u9fff]{1,8})")
_NEST_DE_RE = re.compile(r"[\u4e00-\u9fff]{5,24}的[\u4e00-\u9fff]{5,24}的[\u4e00-\u9fff]{1,8}")
_DE_ADV_RE = re.compile(r"([\u4e00-\u9fff]{1,3})地([\u4e00-\u9fff])")
_COMPOUND_DE = frozenset("雪地,原地,地面,地方,土地,工地,营地,基地,洼地,天地,当地,各地,湿地,草地,沙地,耕地,阵地,余地,境地,质地,满地,遍地,实地,就地,暗地,平地,空地,田地,墓地,极地,圣地,内地,外地,故地,旧地,此地,某地,何地,多地,异地,战地,领地,荒地,白地,绿地,黑地,红地,泥地,石地,林地,山地,盆地,高地,低地,腹地,驻地,福地,绝地,死地,产地,属地".split(","))
_DE_SFX = tuple("水地,土地,雪地,草地,沙地,泥地,石地,木地,铁地,金地,坡地,洼地,高地,低地,基地,阵地,领地,属地,驻地,墓地".split(","))
_DE_FOLLOW = frozenset("的了着呢吗吧呀啊方面区点带段图质铁表板砖毯窖沟库址界位球心壳脉震裂温势名盘摊步上下里外旁中前后边角底")
_DE_STOP = tuple("的是这那有在了着很太更都也又还")
_CONJ_RE = re.compile(r"(?:因此|所以|然而|此外|综上所述|总而言之|值得注意的是|不仅如此|与此同时|换言之|换句话说|另一方面|事实上)")
_PAD_RE = re.compile(r"(?:进行|加以|予以|做出|开展|实施|展开)[\u4e00-\u9fff]{2,4}")
_NOM_SUBJ_RE = re.compile(r"[\u4e00-\u9fff]{2,12}的(?:出现|存在|发生|产生|形成|消失|演变|建立|提升|降低|缺乏)(?:使|让|令|导致|促使|迫使|意味着|表明)")
_PART_RE = re.compile(r"([呢吧啊嘛呀罢呗咯哦哇嘞])(?=[，。！？…\n\r”\"」]|$)")
_ZH_CON_RE = re.compile(r"(?:不是[^。！？\n]{1,40}而是|并非[^。！？\n]{1,40}而是|与其说[^。！？\n]{1,40}不如说|不只是[^。！？\n]{1,40}更是)")
_HQ_RE = re.compile(r"一(?:丝|抹|缕|片|种|股|阵|团)(?=[\u4e00-\u9fff]{2,})")
_ZH_REFL_RE = re.compile(r"(?:原来[^。！？\n]{0,20}才明白|这一刻[^。！？\n]{0,16}终于懂|或许人生|命运总是|爱大概就是|时间教会了|总归会|归根结底|总而言之|让人不禁深思)")
_EN_PAS_RE = re.compile(r"\b(?:is|are|was|were|be|been|being)\s+[a-z]{3,}(?:ed|en|wn|nt|ld)\b", re.I)
_EN_NOM_RE = re.compile(r"\b[a-z]{5,}(?:tion|sion|ment|ness|ance|ence)\b", re.I)
_EN_CON_RE = re.compile(r"\b(?:not\s+just\b[^.!?\n]{1,60}\bbut(?:\s+also)?|it(?:'s|\s+is)\s+not\b[^.!?\n]{1,45}[,;—-]\s*it(?:'s|\s+is)|more\s+than\s+just\b)", re.I)
_EN_CLI_RE = re.compile(r"\b(?:delve(?:\s+into)?|tapestry|testament\s+to|game-changer|seamlessly|elevate\s+your|unlock\s+the\s+power|in\s+today's\s+fast-paced|robust\s+ecosystem|revolutionize|leverage\s+cutting-edge)\b", re.I)
_EN_REFL_RE = re.compile(r"\b(?:ultimately,|in\s+conclusion,|looking\s+back,|it\s+was\s+a\s+reminder\s+that|after\s+all,\s+life|together,\s+we\s+can\s+redefine)\b", re.I)
_STEMS = tuple("第一,第二,第三,第四,首先,其次,最后,此外,另外,同时,然后,接着,所以,因此,然而,于是".split(","))
_STEM_P2 = frozenset(x[:2] for x in _STEMS)
MODEL_PROFILES: Dict[str, Dict[str, Any]] = {r[0]: {"watch_axes": tuple(r[1].split(",")), "calibration_hint": r[2]} for ln in """
claude|contrast_cluster_count,reflection_tail_detected,en_ai_cliche_count|Trim 'not X, but Y' contrast & moral endings.
gpt|conjunction_stacking_per_1k,half_quantifier_per_1k,en_ai_cliche_count|Cut triplets, bridge glue & half-quantifiers.
gemini|outline_monotony_ratio,conjunction_stacking_per_1k|Flatten templated openers & hedging.
deepseek|modifier_stacking_count,half_quantifier_per_1k,nested_modifier_count|De-nest >14-Hanzi pre-modifiers.
qwen|disyllabic_padding_per_1k,reflection_tail_detected,de_adverb_per_1k|Swap light-verb nominalizations for active verbs.
generic|sentence_cv,uniform_length_runs,contrast_cluster_count|Vary sentence cadence & cut symmetric contrasts.
""".strip().splitlines() for r in (ln.split("|"),)}
def _mattr(seq: Sequence[Any], win: int, step: int, is_en: bool) -> float:
    if len(seq) < 6:
        return 0.0
    low = [w.lower() for w in seq] if is_en else seq
    bg = list(zip(low, low[1:]))
    n = len(bg)
    if n <= win:
        return round(len(set(bg)) / max(1, n), 3)
    counts: Dict[Any, int] = {}
    for item in bg[:win]:
        counts[item] = counts.get(item, 0) + 1
    tot, nw = len(counts), 1
    for i in range(step, n - win + 1, step):
        for old in bg[i - step : i]:
            nv = counts[old] - 1
            if nv == 0:
                del counts[old]
            else:
                counts[old] = nv
        for new in bg[i + win - step : i + win]:
            counts[new] = counts.get(new, 0) + 1
        tot += len(counts)
        nw += 1
    return round(tot / (nw * win), 3)
def _uruns(lengths: Sequence[int], *, min_len: int, tol: int) -> Tuple[int, int, float]:
    runs, ms, ic, stk, prev = 0, (1 if lengths else 0), 0, 1, None
    for v in lengths:
        if v < min_len or (prev is not None and abs(v - prev) > tol):
            if stk >= 3:
                runs, ic = runs + 1, ic + stk
            ms, stk, prev = max(ms, stk), 1, (None if v < min_len else v)
        else:
            stk, prev = (stk + 1 if prev is not None else 1), v
    if stk >= 3:
        runs, ic = runs + 1, ic + stk
    return runs, max(ms, stk), round(ic / max(1, len(lengths)), 3)
def _monotony(paras: Sequence[str]) -> Tuple[float, int, str]:
    nl = [p for p in paras if len(p) >= 12 and p[0] not in "#-*>|" and not (p[0].isdigit() and re.match(r"^\d+[.)、]\s*", p))]
    if len(nl) < 4:
        return 0.0, 0, ""
    ms, cs, prs, best, prev = 1, 1, 0, "", ""
    for p in nl:
        if "\u4e00" <= p[0] <= "\u9fff" or "\u4e00" <= p[1] <= "\u9fff":
            p2 = p[:2]
            st = (next((pr for pr in _STEMS if p.startswith(pr)), p2)) if p2 in _STEM_P2 else p2
        else:
            st = m.group(1).lower() if (m := re.match(r"([A-Za-z]+)", p)) else p[:3].lower()
        if st == prev and st:
            cs, prs = cs + 1, prs + 1
            if cs > ms:
                ms, best = cs, st
        else:
            cs = 1
        prev = st
    return round(prs / max(1, len(nl) - 1), 3), ms, best
def classify_diagnosis(findings: Sequence[Mapping[str, Any]], metrics: Mapping[str, Any], register: str) -> Dict[str, Any]:
    blk, rev, adv = sum(1 for f in findings if f.get("severity") == "blocking"), sum(1 for f in findings if f.get("severity") == "review_required"), sum(1 for f in findings if f.get("severity") == "advisory")
    coll = int(metrics.get("sentence_count", 0)) >= 8 and ((float(metrics.get("sentence_cv", 1.0)) < 0.22 and int(metrics.get("uniform_length_runs", 0)) >= 2) or (int(metrics.get("uniform_length_runs", 0)) >= 3 and bool(metrics.get("reflection_tail_detected", False))))
    t, a = ("A_REBUILD", "Pacing collapse or AI cadence cluster; rebuild rhythm.") if (blk >= 2 or (blk >= 1 and (coll or rev >= 2)) or (rev >= 3 and coll)) else (("B_PROTECT_VOICE_TRIM", "Voice holds; trim syntactic bloat.") if (blk >= 1 or rev >= 1) else (("C_MICRO_EDIT", "Minor friction; isolated line edits.") if adv >= 1 else ("PASS", "Cadence passes calibration.")))
    return {"diagnosis": t, "recommended_action": a, "register": register, "counts": {"blocking": blk, "review_required": rev, "advisory": adv}}
def _is_de_compound(p: str, nxt: str) -> bool:
    cand = p + "地"
    return bool(
        nxt in _DE_FOLLOW or p.endswith(_DE_STOP) or cand in _COMPOUND_DE or cand[-2:] in _COMPOUND_DE
        or any(cand.endswith(s) for s in _DE_SFX) or (len(p) == 1 and p in "雪沙草湿高洼平空林山战领荒盐泥石绿红黑")
    )


def _analyze_zh_cadence(
    ir: Any, reg: str, strict: bool, fa: bool, is_fic: bool, is_spk: bool, is_frm: bool,
    last_p: str, out_r: float, out_s: int, out_st: str, metrics: Dict[str, Any], findings: List[Dict[str, Any]],
) -> None:
    sl = get_clean_sentence_lengths(ir, is_en=False)
    ur, ms, ur_r = _uruns(sl, min_len=10 if (is_fic or is_spk or reg == "social_cards") else 6, tol=2)
    cb, nd = ir.clean_body, ir.non_dialogue_body
    cd = round((sum(cb.count(c) for c in "，,;；、") + max(len(sl), 1)) / max(1, len(sl)), 2)
    mat = 0.0 if fa else _mattr(ir.hanzi, 100, 25, False)
    s1k = max(1.0, len(ir.hanzi) / 1000.0)
    pre = [(ir.line_at(m.start(), "nondiag"), m) for m in _PRE_MOD_RE.finditer(nd)] if ((not fa or is_fic) and "的" in nd) else []
    nest = [] if fa else ([m for ln in nd.splitlines() if len(ln) >= 13 and ln.count("的") >= 2 for m in _NEST_DE_RE.finditer(ln)] if nd.count("的") >= 2 else [])
    de_h = [(ir.line_at(m.start(), "nondiag"), m.group(0)) for m in _DE_ADV_RE.finditer(nd) if not _is_de_compound(m.group(1), m.group(2))] if ((not fa or is_fic) and "地" in nd) else []
    conj = list(_CONJ_RE.finditer(nd)) if ((not fa or not is_frm) and any(w in nd for w in ("因此", "所以", "然而", "此外", "综上所述", "总而言之", "值得注意", "不仅如此", "与此同时", "换言之", "换句话说", "另一方面", "事实上"))) else []
    pad = list(_PAD_RE.finditer(nd)) if ((not fa or not is_frm) and any(w in nd for w in ("进行", "加以", "予以", "做出", "开展", "实施", "展开"))) else []
    nom = [] if fa else (list(_NOM_SUBJ_RE.finditer(nd)) if ("的" in nd and any(w in nd for w in ("使", "让", "令", "导致", "促使", "迫使", "意味着", "表明"))) else [])
    hq = list(_HQ_RE.finditer(nd)) if ((not fa or is_fic) and "一" in nd and any(c in nd for c in "丝抹缕片种股阵团")) else []
    con = list(_ZH_CON_RE.finditer(cb)) if ("而是" in cb or "不如说" in cb or "更是" in cb) else []
    part_n = len(_PART_RE.findall(cb)) if (not fa or reg in ("nonfiction_column", "social_cards")) else 0
    refl = False if is_frm else bool(_ZH_REFL_RE.search(last_p))
    de_1k, c_1k, p_1k, hq_1k, pt_1k = round(len(de_h) / s1k, 2), round(len(conj) / s1k, 2), round(len(pad) / s1k, 2), round(len(hq) / s1k, 2), round(part_n / s1k, 2)
    metrics.update({"uniform_length_runs": ur, "max_uniform_streak": ms, "uniform_sentence_ratio": ur_r, "clause_density": cd, "bigram_mattr": mat, "modifier_stacking_count": len(pre), "nested_modifier_count": len(nest), "de_adverb_count": len(de_h), "de_adverb_per_1k": de_1k, "conjunction_stacking_per_1k": c_1k, "disyllabic_padding_per_1k": p_1k, "nominalization_subject_count": len(nom), "discourse_particle_per_1k": pt_1k, "contrast_cluster_count": len(con), "half_quantifier_per_1k": hq_1k, "reflection_tail_detected": refl, "outline_monotony_ratio": out_r})
    _append_zh_findings(ir, reg, strict, is_fic, is_spk, is_frm, sl, ur, ms, ur_r, mat, pre, de_h, de_1k, conj, c_1k, pad, p_1k, hq, hq_1k, pt_1k, out_s, out_st, con, refl, last_p, metrics, findings)


def _append_zh_findings(
    ir: Any, reg: str, strict: bool, is_fic: bool, is_spk: bool, is_frm: bool,
    sl: Sequence[int], ur: int, ms: int, ur_r: float, mat: float, pre: List[Any], de_h: List[Any], de_1k: float,
    conj: List[Any], c_1k: float, pad: List[Any], p_1k: float, hq: List[Any], hq_1k: float, pt_1k: float,
    out_s: int, out_st: str, con: List[Any], refl: bool, last_p: str, metrics: Mapping[str, Any], findings: List[Dict[str, Any]],
) -> None:
    if len(ir.hanzi) >= 180 and len(sl) >= 6 and not is_spk:
        if (float(metrics.get("sentence_cv", 1.0)) < 0.24 and ur >= 2) or ms >= 6 or (ur_r >= 0.48 and ur >= 1):
            findings.append(_fd("stylometry-flat-sentence-rhythm", "blocking" if strict and (ur >= 3 or ms >= 8) else "review_required", 1, f"Uniform cadence (cv={metrics['sentence_cv']}, runs={ur}, streak={ms}).", sug="Vary beat length."))
        if 0.0 < mat < 0.78 and len(ir.hanzi) >= 400:
            findings.append(_fd("stylometry-low-bigram-mattr", "advisory", 1, f"Repetitive Chinese phrasing (mattr={mat}).", sug="Vary transitional stems."))
        if is_fic and len(pre) >= 4:
            findings.append(_fd("stylometry-modifier-stacking", "blocking" if (strict or (len(ir.hanzi) >= 1200 and len(pre) >= 8)) else "review_required", pre[0][0], f"Stacked modifiers ({len(pre)} hits).", pre[0][1].group(0), "Split into clauses."))
        if is_fic and de_1k > 7.5 and len(de_h) >= 3:
            findings.append(_fd("stylometry-de-adverb-bloat", "advisory", de_h[0][0], f"Heavy '地' adverbs ({len(de_h)}, {de_1k}/1k).", de_h[0][1], "Use direct body verbs."))
        if not is_frm and c_1k > 9.0 and len(conj) >= 4:
            findings.append(_fd("stylometry-conjunction-stacking", "review_required" if c_1k > 13.0 else "advisory", ir.line_at(conj[0].start(), "nondiag"), f"Connector stacking ({c_1k}/1k).", conj[0].group(0), "Drop logical glue."))
        if not is_frm and p_1k > 5.0 and len(pad) >= 3:
            findings.append(_fd("stylometry-disyllabic-padding", "advisory", ir.line_at(pad[0].start(), "nondiag"), f"Disyllabic padding ({p_1k}/1k).", pad[0].group(0), "Use direct active verbs."))
        if is_fic and hq_1k > 4.5 and len(hq) >= 3:
            findings.append(_fd("stylometry-half-quantifier-cliche", "advisory", ir.line_at(hq[0].start(), "nondiag"), f"Half-quantifier cluster ({hq_1k}/1k).", hq[0].group(0), "Show concrete sensory detail."))
        if reg in ("nonfiction_column", "social_cards") and len(ir.hanzi) >= 300 and pt_1k == 0.0:
            findings.append(_fd("stylometry-flat-particle-deficit", "advisory", 1, "No spoken particles across >=300 Hanzi.", sug="Add natural cadence at turns."))
        if out_s >= 4 and not is_frm:
            findings.append(_fd("qud-outline-monotony", "review_required", 1, f"Repeated opener '{out_st}' x{out_s}.", out_st, "Vary paragraph entries."))
    if len(con) >= 2 and not is_spk:
        con_s1k = len(con) / max(1.0, len(ir.hanzi) / 1000.0)
        is_blk_con = (not is_frm) and ((len(con) >= 4 and con_s1k >= 3.0) or (strict and len(con) >= 3))
        findings.append(_fd("stylometry-contrast-symmetry-cluster", "blocking" if is_blk_con else "review_required", ir.line_at(con[0].start(), "clean"), f"Contrast templates clustered ({len(con)}).", con[0].group(0), "Assert directly."))
    if refl and len(ir.hanzi) >= 180:
        findings.append(_fd("qud-unearned-reflection-tail", "review_required" if is_fic else "advisory", ir.line_at(max(0, ir.clean_body.rfind(last_p)), "clean"), "Closing falls into moral reflection.", last_p[:80], "End on concrete object."))


def _analyze_en_cadence(
    text: str, ir: Any, fa: bool, is_frm: bool, last_p: str, out_r: float, out_s: int, out_st: str,
    metrics: Dict[str, Any], findings: List[Dict[str, Any]],
) -> None:
    sl = get_clean_sentence_lengths(ir, is_en=True)
    ur, _, _ = _uruns(sl, min_len=5, tol=3)
    mat = 0.0 if fa else _mattr(ir.latin_words, 80, 20, True)
    s1k = max(1.0, len(ir.latin_words) / 1000.0)
    cb_low = ir.masked_low or ir.clean_body.lower()
    pas = [] if (fa and is_frm) else (list(_EN_PAS_RE.finditer(ir.clean_body)) if any(k in cb_low for k in ("is ", "is\n", "are ", "are\n", "was ", "was\n", "were ", "were\n", "be ", "been ", "being ")) else [])
    nom_c = 0 if (fa and is_frm) else sum(1 for w in ir.latin_words if len(w) >= 9 and w.isalpha() and w.lower().endswith(("tion", "sion", "ment", "ness", "ance", "ence")))
    con = list(_EN_CON_RE.finditer(ir.clean_body)) if ("not " in cb_low or "not\n" in cb_low or "more than" in cb_low or "it's" in cb_low or "it is" in cb_low) else []
    cli = [] if (fa and is_frm) else (list(_EN_CLI_RE.finditer(ir.clean_body)) if any(k in cb_low for k in ("delve", "tapestry", "testament", "game-changer", "seamlessly", "elevate", "unlock", "fast-paced", "robust", "revolutionize", "leverage")) else [])
    pr, n1k = round(len(pas) / max(1, len(sl)), 3), round(nom_c / s1k, 2)
    refl = False if (fa or is_frm) else bool(_EN_REFL_RE.search(last_p))
    metrics.update({"uniform_length_runs": ur, "bigram_mattr": mat, "passive_ratio": pr, "nominalization_per_1k": n1k, "contrast_cluster_count": len(con), "en_ai_cliche_count": len(cli), "reflection_tail_detected": refl, "outline_monotony_ratio": out_r})
    if len(ir.latin_words) >= 120 and len(sl) >= 6:
        if float(metrics["sentence_cv"]) < 0.24 and ur >= 2:
            findings.append(_fd("stylometry-en-flat-rhythm", "review_required", 1, f"Uniform English cadence (cv={metrics['sentence_cv']}).", sug="Mix short verdicts & proof lines."))
        if pr > 0.38 and not is_frm:
            findings.append(_fd("stylometry-en-passive-overload", "advisory", ir.line_at(pas[0].start(), "clean"), f"High passive ratio ({pr}).", pas[0].group(0), "Use active verbs."))
        if n1k > 35.0 and nom_c >= 5 and not is_frm:
            m_nom = _EN_NOM_RE.search(ir.clean_body)
            findings.append(_fd("stylometry-en-nominalization-heavy", "advisory", ir.line_at(m_nom.start(), "clean") if m_nom else 1, f"Heavy nominalizations ({n1k}/1k).", m_nom.group(0) if m_nom else "", "Use concrete verbs."))
        if out_s >= 4 and not is_frm:
            findings.append(_fd("qud-en-outline-monotony", "review_required", 1, f"Repeated opener '{out_st}' x{out_s}.", out_st, "Vary entry points."))
    if len(con) >= 2:
        con_e1k = len(con) / s1k
        findings.append(_fd("stylometry-en-contrast-cluster", "blocking" if (not is_frm and len(con) >= 4 and con_e1k >= 3.0) else "review_required", ir.line_at(con[0].start(), "clean"), f"Contrast frames clustered ({len(con)}).", con[0].group(0), "State direct claims."))
    if cli and not is_frm:
        findings.append(_fd("stylometry-en-ai-cliche", "review_required" if len(cli) >= 2 else "advisory", ir.line_at(cli[0].start(), "clean"), f"English AI cliche ({len(cli)} hits).", cli[0].group(0), "Use observable facts."))
    if refl and len(ir.latin_words) >= 120:
        findings.append(_fd("qud-en-reflection-tail", "advisory", len(text.splitlines()), "Generic wrap-up moral.", last_p[:80], "Close on concrete metric."))


def analyze_stylometry_v2(text: str, domain_id: str = "general_prose_biz", context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    prof, ctx = get_domain(domain_id), context or {}
    ir = get_ir(text, ctx)
    reg, strict, amod, fa = str(ctx.get("register") or prof.register), bool(ctx.get("strict_stylometry", False)), str(ctx.get("author_model", "")).strip().lower(), bool(ctx.get("_fast_audit"))
    bm = ctx.get("metrics") if isinstance(ctx.get("metrics"), Mapping) else ir.metrics
    is_en = prof.language == "en" or (len(ir.hanzi) < 20 and len(ir.latin_words) > len(ir.hanzi) * 2)
    is_fic, is_spk = reg in ("fiction_angst", "fiction_cold"), reg in ("script_av", "spoken_video", "live_conversational")
    is_frm = reg in ("en_clinical", "formal_prose", "academic_scholarly", "academic_zh", "legal_normative", "official_document", "clinical_health", "patent_claims", "pedagogical_clear", "dev_docs", "financial_analytical")
    findings: List[Dict[str, Any]] = []
    metrics: Dict[str, Any] = {
        "domain_id": prof.domain_id, "register": reg, "language": "en" if is_en else "zh",
        "hanzi_count": int(bm.get("hanzi_count", len(ir.hanzi))), "word_count": int(bm.get("word_count", len(ir.latin_words) + len(ir.hanzi))),
        "sentence_count": int(bm.get("sentence_count", 0)), "sentence_mean": float(bm.get("sentence_mean", 0.0)),
        "sentence_cv": float(bm.get("sentence_cv", 1.0)) if "sentence_cv" in bm else float(ir.metrics.get("sentence_cv", 0.0)), "adj_delta": float(bm.get("adj_delta", 0.0)),
        "dialogue_ratio": float(bm.get("dialogue_ratio", 0.0)), "couplet_ratio": float(bm.get("couplet_ratio", 0.0)),
    }
    last_p = ir.paragraphs[-1] if ir.paragraphs else ""
    out_r, out_s, out_st = (0.0, 0, "") if (fa and is_frm) else _monotony(ir.paragraphs)
    if not is_en:
        _analyze_zh_cadence(ir, reg, strict, fa, is_fic, is_spk, is_frm, last_p, out_r, out_s, out_st, metrics, findings)
    else:
        _analyze_en_cadence(text, ir, fa, is_frm, last_p, out_r, out_s, out_st, metrics, findings)
    if amod:
        mp = MODEL_PROFILES.get(amod, MODEL_PROFILES["generic"])
        metrics["model_calibration"] = {"author_model": amod if amod in MODEL_PROFILES else "generic", "watch_axes": list(mp["watch_axes"]), "elevated_signals": {ax: metrics.get(ax) for ax in mp["watch_axes"] if metrics.get(ax) not in (None, 0, 0.0, False)}, "calibration_hint": mp["calibration_hint"]}
    src = str(ctx.get("source_text", "") or "")
    em = bool(ctx.get("edit_mode", False) or src.strip())
    if fa and not em:
        return {"schema_version": SCHEMA_VERSION, "plugin": "stylometry_v2", "passed": not any(f["severity"] == "blocking" for f in findings), "findings": findings, "metrics": metrics}
    metrics.update({"lexical_density": ir.lexical_density, "char_entropy": ir.char_entropy, "footprinting_mode": "edit" if em else "generate"})
    if em and src.strip():
        sir = get_ir(src)
        ld, ed = round(ir.lexical_density - sir.lexical_density, 3), round(ir.char_entropy - sir.char_entropy, 3)
        metrics.update({"lexical_density_delta": ld, "char_entropy_delta": ed})
        if ld > 0.08 and ed < -0.15 and not is_frm:
            findings.append(_fd("stylometry-ai-editor-density-spike", "review_required", 1, f"AI-edit footprint: density +{ld}, entropy {ed}.", sug="Restore natural rhythm."))
    return {"schema_version": SCHEMA_VERSION, "plugin": "stylometry_v2", "passed": not any(f["severity"] == "blocking" for f in findings), "domain_id": prof.domain_id, "register": reg, "diagnosis": classify_diagnosis(findings, metrics, reg), "metrics": metrics, "findings": findings}
def run_plugin_audit(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    return analyze_stylometry_v2(text, domain_id=domain_id, context=context)
__all__ = ["MODEL_PROFILES", "analyze_stylometry_v2", "classify_diagnosis", "run_plugin_audit"]
