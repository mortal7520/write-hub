"""Multi-register stylometry, QUD/StoryScope discourse checks, and model fingerprint calibration."""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .contracts import SCHEMA_VERSION
from .registry import get_domain
from .rule_engine import compute_text_metrics, mask_protected_spans, strip_frontmatter

_HANZI_RE = re.compile(r"[\u4e00-\u9fff]")
_LATIN_WORD_RE = re.compile(r"[A-Za-z0-9_'-]+")
_ZH_SENT_SPLIT_RE = re.compile(r"[。！？!?]+")
_EN_SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n{2,}")
_CLAUSE_SEP_RE = re.compile(r"[，,;；、]")
_DIALOGUE_LINE_RE = re.compile(r"^[“\"「]")

_PRE_MODIFIER_RE = re.compile(r"([\u4e00-\u9fff，、]{15,})的([\u4e00-\u9fff]{1,8})")
_NESTED_DE_RE = re.compile(r"[\u4e00-\u9fff]{5,24}的[\u4e00-\u9fff]{5,24}的[\u4e00-\u9fff]{1,8}")
_DE_ADV_RE = re.compile(r"([\u4e00-\u9fff]{1,3})地([\u4e00-\u9fff])")

_COMPOUND_DE_NOUN_PREFIXES = frozenset({
    "雪地", "原地", "地面", "地方", "土地", "工地", "营地", "基地", "洼地", "天地",
    "当地", "各地", "湿地", "草地", "沙地", "耕地", "阵地", "余地", "境地", "质地",
    "满地", "遍地", "实地", "就地", "暗地", "平地", "空地", "田地", "墓地", "极地",
    "圣地", "内地", "外地", "故地", "旧地", "此地", "某地", "何地", "多地", "异地",
    "战地", "领地", "荒地", "白地", "绿地", "黑地", "红地", "泥地", "石地", "洼地",
    "林地", "山地", "盆地", "高地", "低地", "腹地", "驻地", "福地", "绝地", "死地",
    "余地", "境地", "产地", "属地", "耕地", "绿地", "洼地",
})
_DE_NOUN_PREFIX_ENDINGS = (
    "水地", "土地", "雪地", "草地", "沙地", "泥地", "石地", "木地", "铁地", "金地",
    "坡地", "洼地", "高地", "低地", "基地", "阵地", "领地", "属地", "驻地", "墓地",
)
_DE_FOLLOW_NOUN_OR_PARTICLE = frozenset(
    list("的了着呢吗吧呀啊方面区点带段图质铁表板砖毯窖沟库址界位球心壳脉震裂温势名盘摊步上下里外旁中前后边角底")
)
_DE_PREFIX_STOP_ENDINGS = tuple("的是这那有在了着很太更都也又还")

_ZH_CONJUNCTIONS_RE = re.compile(
    r"(?:因此|所以|然而|此外|综上所述|总而言之|值得注意的是|不仅如此|与此同时|换言之|换句话说|另一方面|事实上)"
)
_DISYLLABIC_PAD_RE = re.compile(r"(?:进行|加以|予以|做出|开展|实施|展开)[\u4e00-\u9fff]{2,4}")
_NOMINALIZATION_SUBJ_RE = re.compile(
    r"[\u4e00-\u9fff]{2,12}的(?:出现|存在|发生|产生|形成|消失|演变|建立|提升|降低|缺乏)(?:使|让|令|导致|促使|迫使|意味着|表明)"
)
_ZH_PARTICLE_RE = re.compile(r"([呢吧啊嘛呀罢呗咯哦哇嘞])(?=[，。！？…\n\r”\"」]|$)")
_ZH_CONTRAST_RE = re.compile(
    r"(?:不是[^。！？\n]{1,40}而是|并非[^。！？\n]{1,40}而是|与其说[^。！？\n]{1,40}不如说|不只是[^。！？\n]{1,40}更是)"
)
_HALF_QUANTIFIER_RE = re.compile(r"一(?:丝|抹|缕|片|种|股|阵|团)(?=[\u4e00-\u9fff]{2,})")
_ZH_REFLECTION_TAIL_RE = re.compile(
    r"(?:原来[^。！？\n]{0,20}才明白|这一刻[^。！？\n]{0,16}终于懂|或许人生|命运总是|爱大概就是|时间教会了|总归会|归根结底|总而言之|让人不禁深思)"
)

_EN_PASSIVE_RE = re.compile(r"\b(?:is|are|was|were|be|been|being)\s+[a-z]{3,}(?:ed|en|wn|nt|ld)\b", re.IGNORECASE)
_EN_NOMINALIZATION_RE = re.compile(r"\b[a-z]{5,}(?:tion|sion|ment|ness|ance|ence)\b", re.IGNORECASE)
_EN_CONTRAST_RE = re.compile(
    r"\b(?:not\s+just\b[^.!?\n]{1,60}\bbut(?:\s+also)?|it(?:'s|\s+is)\s+not\b[^.!?\n]{1,45}[,;—-]\s*it(?:'s|\s+is)|more\s+than\s+just\b)",
    re.IGNORECASE,
)
_EN_AI_CLICHE_RE = re.compile(
    r"\b(?:delve(?:\s+into)?|tapestry|testament\s+to|game-changer|seamlessly|elevate\s+your|unlock\s+the\s+power|in\s+today's\s+fast-paced|robust\s+ecosystem|revolutionize|leverage\s+cutting-edge)\b",
    re.IGNORECASE,
)
_EN_REFLECTION_TAIL_RE = re.compile(
    r"\b(?:ultimately,|in\s+conclusion,|looking\s+back,|it\s+was\s+a\s+reminder\s+that|after\s+all,\s+life|together,\s+we\s+can\s+redefine)\b",
    re.IGNORECASE,
)

MODEL_PROFILES: Dict[str, Dict[str, Any]] = {
    "claude": {
        "watch_axes": ("contrast_cluster_count", "reflection_tail_detected", "en_ai_cliche_count"),
        "calibration_hint": "Trim 'not X, but Y' contrast Symmetry and end-of-section reflective morals; break overly balanced clauses.",
    },
    "gpt": {
        "watch_axes": ("conjunction_stacking_per_1k", "half_quantifier_per_1k", "en_ai_cliche_count"),
        "calibration_hint": "Cut triplet parallelisms, logical bridge glue, and vague sensory half-quantifiers; anchor claims in concrete detail.",
    },
    "gemini": {
        "watch_axes": ("outline_monotony_ratio", "conjunction_stacking_per_1k"),
        "calibration_hint": "Flatten templated consecutive paragraph openers and hedging qualifiers; merge fragmented signpost bullets into flowing prose.",
    },
    "deepseek": {
        "watch_axes": ("modifier_stacking_count", "half_quantifier_per_1k", "nested_modifier_count"),
        "calibration_hint": "De-nest >14-Hanzi pre-modifiers into subject-verb actions and strip poetic filler quantifiers.",
    },
    "qwen": {
        "watch_axes": ("disyllabic_padding_per_1k", "reflection_tail_detected", "de_adverb_per_1k"),
        "calibration_hint": "Replace light-verb nominalizations (e.g. 进行/开展 + noun) with direct transitive verbs and concrete outcomes.",
    },
    "generic": {
        "watch_axes": ("sentence_cv", "uniform_length_runs", "contrast_cluster_count"),
        "calibration_hint": "Vary consecutive sentence lengths, prune formulaic contrasts, and preserve human breath and subtext.",
    },
}


def _line_at(text: str, pos: int) -> int:
    return text[: max(0, pos)].count("\n") + 1


def _strip_quotes_zh(text: str) -> str:
    return re.sub(r"[“\"「][^”\"\n」]{1,360}[”\"」]", "", text)


def _compute_bigram_mattr_zh(hanzi_seq: List[str], window: int = 100, step: int = 25) -> float:
    n = len(hanzi_seq)
    if n < 6:
        return 0.0
    bigrams = [hanzi_seq[i] + hanzi_seq[i + 1] for i in range(n - 1)]
    if len(bigrams) <= window:
        return round(len(set(bigrams)) / max(1, len(bigrams)), 3)
    scores: List[float] = []
    for start in range(0, len(bigrams) - window + 1, step):
        chunk = bigrams[start : start + window]
        scores.append(len(set(chunk)) / float(window))
    return round(sum(scores) / max(1, len(scores)), 3)


def _compute_bigram_mattr_en(words: List[str], window: int = 80, step: int = 20) -> float:
    n = len(words)
    if n < 6:
        return 0.0
    low = [w.lower() for w in words]
    bigrams = [(low[i], low[i + 1]) for i in range(n - 1)]
    if len(bigrams) <= window:
        return round(len(set(bigrams)) / max(1, len(bigrams)), 3)
    scores: List[float] = []
    for start in range(0, len(bigrams) - window + 1, step):
        chunk = bigrams[start : start + window]
        scores.append(len(set(chunk)) / float(window))
    return round(sum(scores) / max(1, len(scores)), 3)


def _count_uniform_runs(lengths: Sequence[int], *, min_len: int, tol: int) -> Tuple[int, int, float]:
    runs = 0
    max_streak = 1 if lengths else 0
    in_streak_count = 0
    streak = 1
    prev: Optional[int] = None
    for val in lengths:
        if val < min_len:
            if streak >= 3:
                runs += 1
                in_streak_count += streak
            max_streak = max(max_streak, streak)
            streak = 1
            prev = None
            continue
        if prev is not None and abs(val - prev) <= tol:
            streak += 1
        else:
            if streak >= 3:
                runs += 1
                in_streak_count += streak
            max_streak = max(max_streak, streak)
            streak = 1
        prev = val
    if streak >= 3:
        runs += 1
        in_streak_count += streak
    max_streak = max(max_streak, streak)
    ratio = round(in_streak_count / max(1, len(lengths)), 3)
    return runs, max_streak, ratio


def _count_real_de_adverbs(text: str) -> Tuple[int, List[Tuple[int, str]]]:
    hits: List[Tuple[int, str]] = []
    for m in _DE_ADV_RE.finditer(text):
        prefix = m.group(1)
        follow = m.group(2)
        if follow in _DE_FOLLOW_NOUN_OR_PARTICLE:
            continue
        if prefix.endswith(_DE_PREFIX_STOP_ENDINGS):
            continue
        tail2 = (prefix + "地")[-2:]
        if (prefix + "地") in _COMPOUND_DE_NOUN_PREFIXES or tail2 in _COMPOUND_DE_NOUN_PREFIXES:
            continue
        if any((prefix + "地").endswith(suf) for suf in _DE_NOUN_PREFIX_ENDINGS):
            continue
        # Guard single-char nouns + 地 like 坡地/高地/雪地/沙地/湿地
        if len(prefix) == 1 and prefix in "雪沙草湿高洼平空林山战领荒盐泥石绿红黑":
            continue
        hits.append((_line_at(text, m.start()), m.group(0)))
    return len(hits), hits


def _detect_outline_monotony(paragraphs: Sequence[str]) -> Tuple[float, int, str]:
    non_list = [
        p.strip()
        for p in paragraphs
        if len(p.strip()) >= 12
        and not p.strip().startswith(("#", "-", "*", ">", "|"))
        and not re.match(r"^\d+[.)、]\s*", p.strip())
    ]
    if len(non_list) < 4:
        return 0.0, 0, ""

    def _stem(p: str) -> str:
        if _HANZI_RE.search(p[:4]):
            for pref in ("第一", "第二", "第三", "第四", "首先", "其次", "最后", "此外", "另外", "同时", "然后", "接着", "所以", "因此", "然而", "于是"):
                if p.startswith(pref):
                    return pref
            return p[:2]
        m = re.match(r"([A-Za-z]+)", p)
        return m.group(1).lower() if m else p[:3].lower()

    max_streak = 1
    cur_streak = 1
    repeated_pairs = 0
    best_stem = ""
    prev_stem = ""
    for p in non_list:
        st = _stem(p)
        if st and st == prev_stem:
            cur_streak += 1
            repeated_pairs += 1
            if cur_streak > max_streak:
                max_streak = cur_streak
                best_stem = st
        else:
            cur_streak = 1
        prev_stem = st

    ratio = round(repeated_pairs / max(1, len(non_list) - 1), 3)
    return ratio, max_streak, best_stem


def classify_diagnosis(
    findings: Sequence[Mapping[str, Any]],
    metrics: Mapping[str, Any],
    register: str,
) -> Dict[str, Any]:
    """Classify editorial triage tier matching Diagnose A/B/C workflow."""
    blocking = sum(1 for f in findings if f.get("severity") == "blocking")
    review_req = sum(1 for f in findings if f.get("severity") == "review_required")
    advisory = sum(1 for f in findings if f.get("severity") == "advisory")

    cv = float(metrics.get("sentence_cv", 1.0))
    uniform_runs = int(metrics.get("uniform_length_runs", 0))
    reflection_tail = bool(metrics.get("reflection_tail_detected", False))
    rhythm_collapsed = (
        int(metrics.get("sentence_count", 0)) >= 8
        and ((cv < 0.22 and uniform_runs >= 2) or (uniform_runs >= 3 and reflection_tail))
    )

    if blocking >= 2 or (blocking >= 1 and (rhythm_collapsed or review_req >= 2)) or (review_req >= 3 and rhythm_collapsed):
        tier = "A_REBUILD"
        action = "Structural pacing/opening collapse or severe AI cadence cluster; rewrite scene structure and sentence rhythm."
    elif blocking >= 1 or review_req >= 1:
        tier = "B_PROTECT_VOICE_TRIM"
        action = "Voice and intent hold; apply protected-span trimming (Voice-Dissolver) to strip syntactic bloat and contrast tells."
    elif advisory >= 1:
        tier = "C_MICRO_EDIT"
        action = "Minor stylistic friction only; perform targeted surgical line edits."
    else:
        tier = "PASS"
        action = "Stylometric cadence and phrasing pass domain calibration."

    return {
        "diagnosis": tier,
        "recommended_action": action,
        "register": register,
        "counts": {"blocking": blocking, "review_required": review_req, "advisory": advisory},
    }


def _finding(
    rule_id: str,
    severity: str,
    line: int,
    message: str,
    excerpt: str = "",
    suggestion: str = "",
) -> Dict[str, Any]:
    return {
        "rule_id": rule_id,
        "severity": severity,
        "line": max(1, int(line)),
        "message": message,
        "excerpt": excerpt[:120],
        "suggestion": suggestion,
    }


def _char_entropy(text: str) -> float:
    cleaned = re.sub(r"\s+", "", text)
    if not cleaned:
        return 0.0
    freq: Dict[str, int] = {}
    for ch in cleaned:
        freq[ch] = freq.get(ch, 0) + 1
    total = float(len(cleaned))
    return round(-sum((c / total) * math.log2(c / total) for c in freq.values()), 3)


def _lexical_density(text: str) -> float:
    hanzi = _HANZI_RE.findall(text)
    if len(hanzi) >= 20:
        func_chars = set("的了着是在有和与及或而被把对将就也都很太更")
        content = sum(1 for c in hanzi if c not in func_chars)
        return round(content / max(1, len(hanzi)), 3)
    words = [w.lower() for w in _LATIN_WORD_RE.findall(text)]
    if not words:
        return 0.0
    stop_en = {"the", "a", "an", "is", "are", "was", "were", "in", "on", "at", "to", "of", "and", "or", "for", "with", "that", "this", "it"}
    content_w = sum(1 for w in words if w not in stop_en)
    return round(content_w / max(1, len(words)), 3)


def analyze_stylometry_v2(
    text: str,
    domain_id: str = "general_prose_biz",
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Run multi-register Chinese/English stylometry, QUD/StoryScope heuristics, and model fingerprint calibration."""
    prof = get_domain(domain_id)
    ctx = dict(context or {})
    register = str(ctx.get("register") or prof.register)
    strict_mode = bool(ctx.get("strict_stylometry", False))
    author_model = str(ctx.get("author_model", "")).strip().lower()

    base_metrics = dict(ctx.get("metrics")) if isinstance(ctx.get("metrics"), Mapping) else compute_text_metrics(text)
    masked = mask_protected_spans(text)
    body = strip_frontmatter(masked)
    paragraphs = [ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    clean_body = "\n".join(paragraphs)

    hanzi_list = _HANZI_RE.findall(clean_body)
    latin_words = _LATIN_WORD_RE.findall(clean_body)
    is_english = prof.language == "en" or (len(hanzi_list) < 20 and len(latin_words) > len(hanzi_list) * 2)

    findings: List[Dict[str, Any]] = []
    metrics: Dict[str, Any] = {
        "domain_id": prof.domain_id,
        "register": register,
        "language": "en" if is_english else "zh",
        "hanzi_count": int(base_metrics.get("hanzi_count", len(hanzi_list))),
        "word_count": int(base_metrics.get("word_count", len(latin_words) + len(hanzi_list))),
        "sentence_count": int(base_metrics.get("sentence_count", 0)),
        "sentence_mean": float(base_metrics.get("sentence_mean", 0.0)),
        "sentence_cv": float(base_metrics.get("sentence_cv", 0.0)),
        "adj_delta": float(base_metrics.get("adj_delta", 0.0)),
        "dialogue_ratio": float(base_metrics.get("dialogue_ratio", 0.0)),
        "couplet_ratio": float(base_metrics.get("couplet_ratio", 0.0)),
    }

    is_literary_fiction = register in ("fiction_angst", "fiction_cold")
    is_script_or_spoken = register in ("script_av", "spoken_video")
    is_clinical_or_formal = register in ("en_clinical", "formal_prose")

    if not is_english:
        sentences = [s.strip() for s in _ZH_SENT_SPLIT_RE.split(clean_body) if len(_HANZI_RE.findall(s)) >= 2]
        sent_lens = [len(_HANZI_RE.findall(s)) for s in sentences]
        uniform_runs, max_uniform_streak, uniform_sentence_ratio = _count_uniform_runs(sent_lens, min_len=6, tol=2)
        clause_counts = [len(_CLAUSE_SEP_RE.findall(s)) + 1 for s in sentences]
        clause_density = round(sum(clause_counts) / max(1, len(sentences)), 2)
        bigram_mattr = _compute_bigram_mattr_zh(hanzi_list)

        non_dialogue_body = "\n".join(
            _strip_quotes_zh(ln) for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("#")
        )
        scale_1k = max(1.0, len(hanzi_list) / 1000.0)

        pre_mod_hits = list(_PRE_MODIFIER_RE.finditer(non_dialogue_body))
        nested_mod_hits = list(_NESTED_DE_RE.finditer(non_dialogue_body))
        de_count, de_hits = _count_real_de_adverbs(non_dialogue_body)
        de_per_1k = round(de_count / scale_1k, 2)

        conj_hits = list(_ZH_CONJUNCTIONS_RE.finditer(non_dialogue_body))
        conj_per_1k = round(len(conj_hits) / scale_1k, 2)

        pad_hits = list(_DISYLLABIC_PAD_RE.finditer(non_dialogue_body))
        pad_per_1k = round(len(pad_hits) / scale_1k, 2)

        nom_hits = list(_NOMINALIZATION_SUBJ_RE.finditer(non_dialogue_body))
        particle_hits = list(_ZH_PARTICLE_RE.finditer(clean_body))
        particle_per_1k = round(len(particle_hits) / scale_1k, 2)
        contrast_hits = list(_ZH_CONTRAST_RE.finditer(clean_body))
        half_quant_hits = list(_HALF_QUANTIFIER_RE.finditer(non_dialogue_body))
        half_quant_per_1k = round(len(half_quant_hits) / scale_1k, 2)

        last_para = paragraphs[-1] if paragraphs else ""
        reflection_hit = bool(_ZH_REFLECTION_TAIL_RE.search(last_para)) and not is_clinical_or_formal
        outline_ratio, outline_streak, outline_stem = _detect_outline_monotony(paragraphs)

        metrics.update(
            {
                "uniform_length_runs": uniform_runs,
                "max_uniform_streak": max_uniform_streak,
                "uniform_sentence_ratio": uniform_sentence_ratio,
                "clause_density": clause_density,
                "bigram_mattr": bigram_mattr,
                "modifier_stacking_count": len(pre_mod_hits),
                "nested_modifier_count": len(nested_mod_hits),
                "de_adverb_count": de_count,
                "de_adverb_per_1k": de_per_1k,
                "conjunction_stacking_per_1k": conj_per_1k,
                "disyllabic_padding_per_1k": pad_per_1k,
                "nominalization_subject_count": len(nom_hits),
                "discourse_particle_per_1k": particle_per_1k,
                "contrast_cluster_count": len(contrast_hits),
                "half_quantifier_per_1k": half_quant_per_1k,
                "reflection_tail_detected": reflection_hit,
                "outline_monotony_ratio": outline_ratio,
            }
        )

        # Statistical rhythm & discourse findings require enough text mass so short samples stay false-positive-free.
        if len(hanzi_list) >= 180 and len(sent_lens) >= 6 and not is_script_or_spoken:
            flat_cadence = (
                (float(metrics["sentence_cv"]) < 0.24 and uniform_runs >= 2)
                or max_uniform_streak >= 6
                or (uniform_sentence_ratio >= 0.48 and uniform_runs >= 1)
            )
            if flat_cadence:
                findings.append(
                    _finding(
                        "stylometry-flat-sentence-rhythm",
                        "blocking" if strict_mode and (uniform_runs >= 3 or max_uniform_streak >= 8) else "review_required",
                        1,
                        f"Uniform sentence cadence detected (sentence_cv={metrics['sentence_cv']}, uniform_runs={uniform_runs}, max_streak={max_uniform_streak}).",
                        suggestion="Vary sentence length: alternate short physical beats with fuller sensory clauses.",
                    )
                )
            if bigram_mattr > 0.0 and bigram_mattr < 0.78 and len(hanzi_list) >= 400:
                findings.append(
                    _finding(
                        "stylometry-low-bigram-mattr",
                        "advisory",
                        1,
                        f"Repetitive Chinese phrasing patterns detected (bigram_mattr={bigram_mattr} < 0.78).",
                        suggestion="Replace repeated transitional stems and recurring phrasal habits.",
                    )
                )
            if is_literary_fiction and len(pre_mod_hits) >= 4:
                sev = "blocking" if (strict_mode or (len(hanzi_list) >= 1200 and len(pre_mod_hits) >= 8)) else "review_required"
                first = pre_mod_hits[0]
                findings.append(
                    _finding(
                        "stylometry-modifier-stacking",
                        sev,
                        _line_at(non_dialogue_body, first.start()),
                        f"Over-long pre-noun modifiers stacked before '的' ({len(pre_mod_hits)} hits, >14 Hanzi).",
                        first.group(0)[:80],
                        "Split pre-modifiers into sequential subject-verb observations.",
                    )
                )
            if is_literary_fiction and de_per_1k > 7.5 and de_count >= 3:
                first_ln, first_ex = de_hits[0]
                findings.append(
                    _finding(
                        "stylometry-de-adverb-bloat",
                        "advisory",
                        first_ln,
                        f"Heavy adverbial '地' phrasing ({de_count} hits, {de_per_1k}/1k).",
                        first_ex,
                        "Replace abstract 'X地做' adverbs with bare concrete body verbs.",
                    )
                )
            if not is_clinical_or_formal and conj_per_1k > 9.0 and len(conj_hits) >= 4:
                first = conj_hits[0]
                findings.append(
                    _finding(
                        "stylometry-conjunction-stacking",
                        "review_required" if conj_per_1k > 13.0 else "advisory",
                        _line_at(non_dialogue_body, first.start()),
                        f"Explicit logical connector stacking ({len(conj_hits)} hits, {conj_per_1k}/1k).",
                        first.group(0),
                        "Let juxtaposed facts and cause-effect scenes carry logic without glue words.",
                    )
                )
            if not is_clinical_or_formal and pad_per_1k > 5.0 and len(pad_hits) >= 3:
                first = pad_hits[0]
                findings.append(
                    _finding(
                        "stylometry-disyllabic-padding",
                        "advisory",
                        _line_at(non_dialogue_body, first.start()),
                        f"Light-verb disyllabic padding detected ({len(pad_hits)} hits, {pad_per_1k}/1k).",
                        first.group(0),
                        "Replace '进行/开展 + noun' with direct active verbs.",
                    )
                )
            if is_literary_fiction and half_quant_per_1k > 4.5 and len(half_quant_hits) >= 3:
                first = half_quant_hits[0]
                findings.append(
                    _finding(
                        "stylometry-half-quantifier-cliche",
                        "advisory",
                        _line_at(non_dialogue_body, first.start()),
                        f"Vague emotional half-quantifiers clustered ({len(half_quant_hits)} hits, {half_quant_per_1k}/1k).",
                        first.group(0),
                        "Show tangible physical signs instead of 一丝/一抹/一缕 emotion labels.",
                    )
                )
            if register in ("nonfiction_column", "social_cards") and len(hanzi_list) >= 300 and particle_per_1k == 0.0:
                findings.append(
                    _finding(
                        "stylometry-flat-particle-deficit",
                        "advisory",
                        1,
                        "Column/social Chinese prose has zero conversational particles across >=300 Hanzi; reads overly stiff.",
                        suggestion="Add natural spoken cadence at judgment turns instead of uniform textbook statements.",
                    )
                )
            if outline_streak >= 4 and not is_clinical_or_formal:
                findings.append(
                    _finding(
                        "qud-outline-monotony",
                        "review_required",
                        1,
                        f"Consecutive paragraph opener monotony ({outline_streak} paragraphs opening with '{outline_stem}').",
                        outline_stem,
                        "Vary paragraph entry points across scene action, concrete evidence, and subtext.",
                    )
                )

        if len(contrast_hits) >= 2 and not is_script_or_spoken:
            sev = "blocking" if (len(contrast_hits) >= 4 or (strict_mode and len(contrast_hits) >= 3)) else "review_required"
            first = contrast_hits[0]
            findings.append(
                _finding(
                    "stylometry-contrast-symmetry-cluster",
                    sev,
                    _line_at(clean_body, first.start()),
                    f"Formulaic contrast templates clustered ({len(contrast_hits)} '不是…而是… / 并非…而是…' hits).",
                    first.group(0)[:80],
                    "Keep at most one sharp contrast turn; state assertions directly elsewhere.",
                )
            )
        if reflection_hit and len(hanzi_list) >= 180:
            findings.append(
                _finding(
                    "qud-unearned-reflection-tail",
                    "review_required" if is_literary_fiction else "advisory",
                    _line_at(clean_body, clean_body.rfind(last_para)) if last_para in clean_body else len(text.splitlines()),
                    "Closing paragraph falls into explanatory reflection or moral takeaway.",
                    last_para[:80],
                    "End on a concrete physical object, unresolved micro-action, or quiet cut.",
                )
            )
    else:
        sentences = [s.strip() for s in _EN_SENT_SPLIT_RE.split(clean_body) if len(_LATIN_WORD_RE.findall(s)) >= 3]
        sent_lens = [len(_LATIN_WORD_RE.findall(s)) for s in sentences]
        uniform_runs, en_max_streak, en_uniform_ratio = _count_uniform_runs(sent_lens, min_len=5, tol=3)
        bigram_mattr = _compute_bigram_mattr_en(latin_words)
        scale_1k = max(1.0, len(latin_words) / 1000.0)

        passive_hits = list(_EN_PASSIVE_RE.finditer(clean_body))
        passive_ratio = round(len(passive_hits) / max(1, len(sentences)), 3)
        nom_hits = list(_EN_NOMINALIZATION_RE.finditer(clean_body))
        nom_per_1k = round(len(nom_hits) / scale_1k, 2)
        contrast_hits = list(_EN_CONTRAST_RE.finditer(clean_body))
        cliche_hits = list(_EN_AI_CLICHE_RE.finditer(clean_body))
        last_para = paragraphs[-1] if paragraphs else ""
        reflection_hit = bool(_EN_REFLECTION_TAIL_RE.search(last_para)) and not is_clinical_or_formal
        outline_ratio, outline_streak, outline_stem = _detect_outline_monotony(paragraphs)

        metrics.update(
            {
                "uniform_length_runs": uniform_runs,
                "bigram_mattr": bigram_mattr,
                "passive_ratio": passive_ratio,
                "nominalization_per_1k": nom_per_1k,
                "contrast_cluster_count": len(contrast_hits),
                "en_ai_cliche_count": len(cliche_hits),
                "reflection_tail_detected": reflection_hit,
                "outline_monotony_ratio": outline_ratio,
            }
        )

        if len(latin_words) >= 120 and len(sent_lens) >= 6:
            if float(metrics["sentence_cv"]) < 0.24 and uniform_runs >= 2:
                findings.append(
                    _finding(
                        "stylometry-en-flat-rhythm",
                        "review_required",
                        1,
                        f"English sentence cadence is overly uniform (sentence_cv={metrics['sentence_cv']}, runs={uniform_runs}).",
                        suggestion="Mix short punchy verdicts with longer evidentiary sentences.",
                    )
                )
            if passive_ratio > 0.38 and not is_clinical_or_formal:
                findings.append(
                    _finding(
                        "stylometry-en-passive-overload",
                        "advisory",
                        _line_at(clean_body, passive_hits[0].start()),
                        f"High passive voice ratio ({passive_ratio}) dilutes agency.",
                        passive_hits[0].group(0),
                        "Convert passive clauses to named actors with active verbs.",
                    )
                )
            if nom_per_1k > 35.0 and len(nom_hits) >= 5 and not is_clinical_or_formal:
                findings.append(
                    _finding(
                        "stylometry-en-nominalization-heavy",
                        "advisory",
                        _line_at(clean_body, nom_hits[0].start()),
                        f"Heavy abstract nominalization density ({nom_per_1k}/1k words).",
                        nom_hits[0].group(0),
                        "Replace abstract '-tion/-ment' nouns with concrete verbs.",
                    )
                )
            if outline_streak >= 4 and not is_clinical_or_formal:
                findings.append(
                    _finding(
                        "qud-en-outline-monotony",
                        "review_required",
                        1,
                        f"Consecutive English paragraphs share identical opener '{outline_stem}' (x{outline_streak}).",
                        outline_stem,
                        "Vary openings between evidence, mechanism, and user consequence.",
                    )
                )

        if len(contrast_hits) >= 2:
            sev = "blocking" if len(contrast_hits) >= 4 else "review_required"
            findings.append(
                _finding(
                    "stylometry-en-contrast-cluster",
                    sev,
                    _line_at(clean_body, contrast_hits[0].start()),
                    f"Formulaic English contrast frames clustered ({len(contrast_hits)} hits).",
                    contrast_hits[0].group(0)[:80],
                    "State the direct claim without repetitive 'not just X, but Y' framing.",
                )
            )
        if cliche_hits and not is_clinical_or_formal:
            sev = "review_required" if len(cliche_hits) >= 2 else "advisory"
            findings.append(
                _finding(
                    "stylometry-en-ai-cliche",
                    sev,
                    _line_at(clean_body, cliche_hits[0].start()),
                    f"High-signal English AI phrasing cliché detected ({len(cliche_hits)} hits).",
                    cliche_hits[0].group(0),
                    "Replace generic hype buzzwords with domain-specific observable facts.",
                )
            )
        if reflection_hit and len(latin_words) >= 120:
            findings.append(
                _finding(
                    "qud-en-reflection-tail",
                    "advisory",
                    len(text.splitlines()),
                    "Closing paragraph uses generic wrap-up moral phrasing.",
                    last_para[:80],
                    "Close on the next concrete step or verified metric.",
                )
            )

    if author_model:
        profile = MODEL_PROFILES.get(author_model, MODEL_PROFILES["generic"])
        elevated = {
            ax: metrics.get(ax)
            for ax in profile["watch_axes"]
            if metrics.get(ax) not in (None, 0, 0.0, False)
        }
        metrics["model_calibration"] = {
            "author_model": author_model if author_model in MODEL_PROFILES else "generic",
            "watch_axes": list(profile["watch_axes"]),
            "elevated_signals": elevated,
            "calibration_hint": profile["calibration_hint"],
        }

    # arXiv:2608.27855 Generation-vs-Edit Stylometric Footprint Separation
    source_text = str(ctx.get("source_text", "") or "")
    edit_mode = bool(ctx.get("edit_mode", False) or source_text.strip())
    lex_density = _lexical_density(clean_body)
    char_ent = _char_entropy(clean_body)
    metrics["lexical_density"] = lex_density
    metrics["char_entropy"] = char_ent
    metrics["footprinting_mode"] = "edit" if edit_mode else "generate"
    if edit_mode and source_text.strip():
        src_clean = strip_frontmatter(mask_protected_spans(source_text))
        lex_delta = round(lex_density - _lexical_density(src_clean), 3)
        ent_delta = round(char_ent - _char_entropy(src_clean), 3)
        metrics["lexical_density_delta"] = lex_delta
        metrics["char_entropy_delta"] = ent_delta
        if lex_delta > 0.08 and ent_delta < -0.15 and not is_clinical_or_formal:
            findings.append(
                _finding(
                    "stylometry-ai-editor-density-spike",
                    "review_required",
                    1,
                    f"AI-edit footprint detected: lexical density rose (+{lex_delta}) while entropy dropped ({ent_delta}).",
                    suggestion="Restore natural functional connectives and author rhythm stripped during editing.",
                )
            )

    diagnosis = classify_diagnosis(findings, metrics, register)
    passed = not any(f["severity"] == "blocking" for f in findings)
    return {
        "schema_version": SCHEMA_VERSION,
        "plugin": "stylometry_v2",
        "passed": passed,
        "domain_id": prof.domain_id,
        "register": register,
        "diagnosis": diagnosis,
        "metrics": metrics,
        "findings": findings,
    }


def run_plugin_audit(
    text: str,
    domain_id: str,
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified WriteHub plugin entrypoint discovered automatically by contracts.discover_plugins()."""
    return analyze_stylometry_v2(text, domain_id=domain_id, context=context)


__all__ = [
    "MODEL_PROFILES",
    "analyze_stylometry_v2",
    "classify_diagnosis",
    "run_plugin_audit",
]
