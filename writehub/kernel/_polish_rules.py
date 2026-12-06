"""160+ reversible EN/ZH syntactic anti-slop & scholarly calibration passes for polisher_core."""

from __future__ import annotations

import re
from typing import Callable, List, Optional, Tuple, Union

ReplType = Union[str, Callable[[re.Match[str]], str]]
PassEntry = Tuple[str, str, Optional[re.Pattern[str]], Optional[str], ReplType, str]


def _cap_after(m: re.Match[str]) -> str:
    return m.group(1).upper() if m.group(1) else ""


def _case_to(word_lower: str, word_cap: str) -> Callable[[re.Match[str]], str]:
    def _fn(m: re.Match[str]) -> str:
        s = m.group(0)
        return word_cap if s[0].isupper() else word_lower
    return _fn


_LITERAL_SWAPS: Tuple[Tuple[str, str, str, str], ...] = (
    ("formal", "让我们一起深入探讨一下：", "", "stripped-zh-meta-opener-1"),
    ("formal", "让我们一起深入探讨：", "", "stripped-zh-meta-opener-2"),
    ("formal", "让我们一起深入探讨，", "", "stripped-zh-meta-opener-3"),
    ("balanced", "在这个瞬息万变的技术浪潮中，", "", "stripped-zh-wave-era-1"),
    ("balanced", "在这个瞬息万变的技术浪潮中,", "", "stripped-zh-wave-era-2"),
    ("balanced", "在波澜壮阔的时代浪潮下，", "", "stripped-zh-wave-era-3"),
    ("balanced", "站在数字文明的十字路口，", "", "stripped-zh-crossroad"),
    ("balanced", "在当今数字化时代，", "", "stripped-zh-digital-era"),
    ("balanced", "随着人工智能的飞速发展，", "", "stripped-zh-ai-boom"),
    ("balanced", "在快速变化的时代背景下，", "", "stripped-zh-fast-era"),
    ("balanced", "放眼整个行业来看，", "", "stripped-zh-industry-gaze"),
    ("balanced", "正如我们所熟知的那样，", "", "stripped-zh-as-known"),
    ("balanced", "大家有目共睹的是，", "", "stripped-zh-obvious-open"),
    ("balanced", "毋庸置疑的是，", "", "stripped-zh-undeniable"),
    ("balanced", "显而易见的是，", "", "stripped-zh-evident"),
    ("balanced", "不言而喻的是，", "", "stripped-zh-self-evident"),
    ("balanced", "毫无疑问的是，", "", "stripped-zh-no-doubt"),
    ("balanced", "需要指出的是，", "", "stripped-zh-point-out"),
    ("balanced", "不容忽视的是，", "", "stripped-zh-not-ignore"),
    ("balanced", "不可否认的是，", "", "stripped-zh-undeniable-2"),
    ("balanced", "归根结底一句话，", "", "stripped-zh-bottom-line"),
    ("balanced", "说白了核心就是，", "", "stripped-zh-plainly"),
    ("balanced", "剥离表象看本质，", "", "stripped-zh-peel-surface"),
    ("balanced", "不仅如此更重要的是，", "此外，", "tightened-zh-not-only"),
    ("balanced", "换句话说也就是意味着，", "即", "tightened-zh-in-other-words"),
    ("balanced", "从某种意义上来讲，", "", "stripped-zh-some-sense"),
    ("balanced", "总而言之言而总之，", "", "stripped-zh-double-sum"),
    ("balanced", "展望未来我们有理由相信，", "", "stripped-zh-future-believe"),
    ("balanced", "让我们拭目以待未来的表现。", "", "stripped-zh-wait-and-see"),
    ("full", "以其卓越的架构设计，", "", "stripped-zh-praise-arch"),
    ("full", "以其卓越的性能表现，", "", "stripped-zh-praise-perf"),
    ("full", "实现了性能的跨越式升级", "显著提升了性能", "calmed-zh-leapfrog-perf"),
    ("full", "实现了跨越式的升级", "显著升级", "calmed-zh-leapfrog"),
    ("full", "迎来了质的飞跃", "显著改善", "calmed-zh-qualitative-leap"),
    ("full", "带来了颠覆性的变革", "改进了现有流程", "calmed-zh-disruptive"),
    ("full", "更为创作者构筑了坚实的护城河", "进一步巩固了核心优势", "replaced-zh-moat-creator"),
    ("full", "构筑了坚实的护城河", "建立了可靠优势", "replaced-zh-moat-1"),
    ("full", "打造了不可逾越的护城河", "形成了技术壁垒", "replaced-zh-moat-2"),
    ("full", "筑牢核心竞争壁垒", "强化核心能力", "replaced-zh-moat-3"),
    ("full", "推向了一个全新的高度", "进一步提升", "calmed-zh-new-height"),
    ("full", "迈上了全新的台阶", "稳步提升", "calmed-zh-new-step"),
    ("full", "开启了崭新的篇章", "进入新阶段", "calmed-zh-new-chapter"),
    ("full", "注入了源源不断的活力", "提供了持续支持", "calmed-zh-vitality"),
    ("full", "形成多维联动矩阵", "协同配合", "de-jargoned-zh-matrix"),
    ("full", "打通全链路生态闭环", "贯通完整流程", "de-jargoned-zh-closed-loop"),
    ("full", "实现全场景深度赋能", "支持多场景应用", "de-jargoned-zh-empower-all"),
    ("full", "构建全方位协同体系", "建立协作机制", "de-jargoned-zh-synergy"),
    ("full", "颗粒度对齐", "细节核对", "de-jargoned-zh-granularity"),
    ("full", "拉齐认知水位", "统一信息", "de-jargoned-zh-align-cogn"),
    ("full", "沉淀方法论资产", "总结实践经验", "de-jargoned-zh-methodology"),
    ("full", "输出组合拳打法", "采取多项措施", "de-jargoned-zh-combo"),
    ("full", "占领用户心智高地", "赢得用户认可", "de-jargoned-zh-mindshare"),
    ("full", "为其提供强有力的支撑", "提供支持", "tightened-zh-strong-support"),
    ("full", "发挥着举足轻重的作用", "起关键作用", "tightened-zh-pivotal-role"),
    ("full", "扮演着不可或缺的角色", "不可或缺", "tightened-zh-indispensable"),
    ("full", "全面赋能团队", "支持团队", "de-jargoned-zh-empower-team"),
    ("full", "赋能团队", "支持团队", "de-jargoned-zh-empower-short"),
    ("full", "随着技术应用的不断深入，", "", "stripped-zh-deepening-tech"),
    ("full", "伴随着产业升级的持续推进，", "", "stripped-zh-upgrading-ind"),
    ("full", "作为一名人工智能语言模型，", "", "stripped-zh-ai-persona-1"),
    ("full", "作为一个AI助手，", "", "stripped-zh-ai-persona-2"),
    ("full", "用匠心打磨每一处细节", "细致优化细节", "calmed-zh-craftsmanship"),
    ("full", "极致丝滑的操作体验", "流畅的操作体验", "calmed-zh-silky"),
    ("full", "无与伦比的性能表现", "稳定的性能表现", "calmed-zh-unmatched"),
    ("full", "一站式全能神器", "集成工具", "calmed-zh-all-in-one"),
    ("full", "保姆级喂饭教程", "分步指南", "calmed-zh-nanny-guide"),
    ("full", "进行了全面而深入的", "深入", "tightened-zh-comp-deep"),
    ("full", "进行了系统性的阐述", "系统阐述", "tightened-zh-sys-explain"),
    ("full", "展开了深度的探讨", "深入探讨", "tightened-zh-deep-discuss"),
    ("full", "能够有效地帮助我们", "有助于", "tightened-zh-help-us"),
    ("full", "在很大程度上取决于", "主要取决于", "tightened-zh-largely-depend"),
    ("full", "具有十分重要的现实意义", "具有实用价值", "tightened-zh-practical-sig"),
    ("full", "提供了全新的解题思路", "提供了新思路", "tightened-zh-new-idea"),
    ("full", "实现了从0到1的突破", "完成了首版落地", "calmed-zh-0-to-1"),
    ("full", "打通最后一公里", "完成末端衔接", "calmed-zh-last-mile"),
)

_REGEX_PASSES: Tuple[Tuple[str, str, re.Pattern[str], ReplType, str], ...] = (
    ("formal", "delve into", re.compile(r"\bLet's delve into\b", re.I), _case_to("we examine", "We examine"), "stripped-en-meta-opener"),
    ("balanced", "值得注意", re.compile(r"(?<![最更尤特很但而却且并])值得注意的是[，,]?[ \t]*"), "", "stripped-zh-worth-noting"),
    ("balanced", "总而言之", re.compile(r"(?<![最更尤特很但而却且并])总而言之[，,]?[ \t]*"), "", "stripped-zh-in-short"),
    ("balanced", "综上所述", re.compile(r"(?<![最更尤特很但而却且并])综上所述[，,]?[ \t]*"), "", "stripped-zh-summary"),
    ("balanced", "深入探讨", re.compile(r"(?<![最更尤特很但而却且并])(?:接下来)?让我们(?:一起)?深入探讨(?:一下)?[：:，,]?[ \t]*"), "", "stripped-zh-let-us-delve"),
    ("balanced", "It is ", re.compile(r"(?:^|(?<=[.!?]\s))It is (?:worth noting|important to note) that[ \t]+([A-Za-z])", re.I), _cap_after, "stripped-en-worth-noting"),
    ("balanced", "", re.compile(r"(?:^|(?<=[.!?]\s))(?:In conclusion,|Ultimately,|To summarize,)[ \t]+([A-Za-z])", re.I), _cap_after, "stripped-en-conclusion-prefix"),
    ("balanced", "", re.compile(r"\b(?:In conclusion,|To summarize,)[ \t]+", re.I), "", "stripped-en-mid-summary-prefix"),
    ("balanced", "delve into", re.compile(r"\bLet's delve into\b", re.I), _case_to("we examine", "We examine"), "stripped-en-lets-delve"),
    ("balanced", "seamlessly", re.compile(r"(?:[ \t]+\bseamlessly(?=[ \t]*[.,;:!?])|\bseamlessly[ \t]+)", re.I), "", "trimmed-en-slop-adverb"),
    ("balanced", "effortlessly", re.compile(r"(?:[ \t]+\beffortlessly(?=[ \t]*[.,;:!?])|\beffortlessly[ \t]+)", re.I), "", "trimmed-en-effortlessly"),
    ("balanced", "meticulously", re.compile(r"\bmeticulously[ \t]+", re.I), "", "trimmed-en-meticulously"),
    ("balanced", "robust", re.compile(r"\brobust[ \t]+(?!(?:regression|estimator|optimization|control|statistics|standard|inference|loss)\b)", re.I), _case_to("solid ", "Solid "), "replaced-en-buzzword-robust"),
    ("balanced", "leverage", re.compile(r"(?<!\bfinancial\s)(?<!\boperating\s)(?<!\bhigh\s)(?<!\blow\s)\bleverage(?=[ \t]+(?:the|our|this|these|a|an|existing|modern)\b)", re.I), _case_to("use", "Use"), "replaced-en-buzzword-leverage"),
    ("balanced", "leverages", re.compile(r"\bleverages[ \t]+", re.I), _case_to("uses ", "Uses "), "replaced-en-buzzword-leverages"),
    ("balanced", "utilize", re.compile(r"\butilize\b", re.I), _case_to("use", "Use"), "replaced-en-utilize"),
    ("balanced", "utilizing", re.compile(r"\butilizing\b", re.I), _case_to("using", "Using"), "replaced-en-utilizing"),
    ("balanced", "facilitate", re.compile(r"\bfacilitate\b", re.I), _case_to("help", "Help"), "replaced-en-facilitate"),
    ("full", "进行了", re.compile(r"对([\u4e00-\u9fffA-Za-z0-9_-]{2,16})进行了(深入|全面|系统|细致|详细|充分|严格)的([\u4e00-\u9fff]{2})"), r"\2\3了\1", "reversed-zh-light-verb-nominalization"),
    ("full", "进行了", re.compile(r"对([\u4e00-\u9fffA-Za-z0-9_-]{2,14})进行了([\u4e00-\u9fff]{2})"), r"\2了\1", "reversed-zh-bare-jingxing"),
    ("full", "开展了", re.compile(r"对([\u4e00-\u9fffA-Za-z0-9_-]{2,14})开展了(深入|全面|专项)的([\u4e00-\u9fff]{2})"), r"\2\3了\1", "reversed-zh-kaizhan-nominalization"),
    ("full", "予以了", re.compile(r"对([\u4e00-\u9fffA-Za-z0-9_-]{2,14})予以了([\u4e00-\u9fff]{2})"), r"\2了\1", "reversed-zh-yuyi-nominalization"),
    ("full", "加以", re.compile(r"对此加以([\u4e00-\u9fff]{2})"), r"\1此事", "reversed-zh-jiayi"),
    ("full", "被", re.compile(r"被([\u4e00-\u9fffA-Za-z0-9]{2,12})所([\u4e00-\u9fff]{2,4})"), r"由\1\2", "cleaned-zh-bei-suo-passive"),
    ("full", "**", re.compile(r"(?m)^[-*][ \t]+\*\*([^*\n]{2,18})[:：]\*\*[ \t]*"), r"\1：", "collapsed-bold-bullet-lead"),
    ("full", "何尝不是", re.compile(r"(?m)^这何尝不是一种[^。！？\n]{2,30}[？?][ \t]*$"), "", "trimmed-zh-theatrical-closer"),
    ("full", "read that again", re.compile(r"(?m)^Read that again\.[ \t]*$", re.I), "", "trimmed-en-read-again"),
    ("full", "changes everything", re.compile(r"(?m)^And that changes everything\.[ \t]*$", re.I), "", "trimmed-en-changes-all"),
    ("full", "in order to", re.compile(r"\bin order to\b", re.I), _case_to("to", "To"), "tightened-en-in-order-to"),
    ("full", "for the purpose of", re.compile(r"\bfor the purpose of\b", re.I), _case_to("for", "For"), "tightened-en-for-purpose"),
    ("full", "due to the fact that", re.compile(r"\bdue to the fact that\b", re.I), _case_to("because", "Because"), "tightened-en-due-to-fact"),
    ("full", "owing to the fact that", re.compile(r"\bowing to the fact that\b", re.I), _case_to("because", "Because"), "tightened-en-owing-to-fact"),
    ("full", "in light of the fact that", re.compile(r"\bin light of the fact that\b", re.I), _case_to("because", "Because"), "tightened-en-in-light-of"),
    ("full", "despite the fact that", re.compile(r"\bdespite the fact that\b", re.I), _case_to("although", "Although"), "tightened-en-despite-fact"),
    ("full", "regardless of the fact that", re.compile(r"\bregardless of the fact that\b", re.I), _case_to("even though", "Even though"), "tightened-en-regardless-fact"),
    ("full", "has the ability to", re.compile(r"\bhas the ability to\b", re.I), _case_to("can", "Can"), "tightened-en-has-ability"),
    ("full", "have the ability to", re.compile(r"\bhave the ability to\b", re.I), _case_to("can", "Can"), "tightened-en-have-ability"),
    ("full", "is able to", re.compile(r"\bis able to\b", re.I), "can", "tightened-en-is-able"),
    ("full", "are able to", re.compile(r"\bare able to\b", re.I), "can", "tightened-en-are-able"),
    ("full", "at this point in time", re.compile(r"\bat this point in time\b", re.I), _case_to("now", "Now"), "tightened-en-at-this-point"),
    ("full", "at the present time", re.compile(r"\bat the present time\b", re.I), _case_to("currently", "Currently"), "tightened-en-present-time"),
    ("full", "prior to", re.compile(r"\bprior to\b", re.I), _case_to("before", "Before"), "tightened-en-prior-to"),
    ("full", "subsequent to", re.compile(r"\bsubsequent to\b", re.I), _case_to("after", "After"), "tightened-en-subsequent-to"),
    ("full", "in the event that", re.compile(r"\bin the event that\b", re.I), _case_to("if", "If"), "tightened-en-in-event"),
    ("full", "in the near future", re.compile(r"\bin the near future\b", re.I), "soon", "tightened-en-near-future"),
    ("full", "with ", re.compile(r"\bwith (?:regard|respect) to\b", re.I), _case_to("regarding", "Regarding"), "tightened-en-with-regard"),
    ("full", "in terms of", re.compile(r"\bin terms of\b", re.I), _case_to("for", "For"), "tightened-en-in-terms-of"),
    ("full", "a large number of", re.compile(r"\ba large number of\b", re.I), _case_to("many", "Many"), "tightened-en-large-number"),
    ("full", "a majority of", re.compile(r"\ba majority of\b", re.I), _case_to("most", "Most"), "tightened-en-majority"),
    ("full", "a sufficient amount of", re.compile(r"\ba sufficient amount of\b", re.I), _case_to("enough", "Enough"), "tightened-en-sufficient"),
    ("full", "on a daily basis", re.compile(r"\bon a daily basis\b", re.I), "daily", "tightened-en-daily"),
    ("full", "on a regular basis", re.compile(r"\bon a regular basis\b", re.I), "regularly", "tightened-en-regularly"),
    ("full", "make use of", re.compile(r"\bmake use of\b", re.I), _case_to("use", "Use"), "tightened-en-make-use"),
    ("full", "take into consideration", re.compile(r"\btake into consideration\b", re.I), _case_to("consider", "Consider"), "tightened-en-take-into-consid"),
    ("full", "conduct an investigation", re.compile(r"\bconduct an investigation\b", re.I), _case_to("investigate", "Investigate"), "tightened-en-investigate"),
    ("full", "perform an analysis", re.compile(r"\bperform an analysis\b", re.I), _case_to("analyze", "Analyze"), "tightened-en-analyze"),
    ("full", "make a decision", re.compile(r"\bmake a decision\b", re.I), _case_to("decide", "Decide"), "tightened-en-decide"),
    ("full", "reach a conclusion", re.compile(r"\breach a conclusion\b", re.I), _case_to("conclude", "Conclude"), "tightened-en-conclude"),
    ("full", "provide assistance", re.compile(r"\bprovide assistance\b", re.I), _case_to("help", "Help"), "tightened-en-assist"),
    ("full", "unlock the power of", re.compile(r"\bunlock the power of\b", re.I), _case_to("use", "Use"), "de-slopped-en-unlock-power"),
    ("full", "unleash the power of", re.compile(r"\bunleash the power of\b", re.I), _case_to("use", "Use"), "de-slopped-en-unleash-power"),
    ("full", "delve into", re.compile(r"\bdelve into\b", re.I), _case_to("examine", "Examine"), "de-slopped-en-delve-into"),
    ("full", "delves into", re.compile(r"\bdelves into\b", re.I), _case_to("examines", "Examines"), "de-slopped-en-delves-into"),
    ("full", "delving into", re.compile(r"\bdelving into\b", re.I), _case_to("examining", "Examining"), "de-slopped-en-delving-into"),
    ("full", "testament to", re.compile(r"\bserves as a testament to\b", re.I), "reflects", "de-slopped-en-testament"),
    ("full", "pivotal role", re.compile(r"\bplays a pivotal role in\b", re.I), "drives", "de-slopped-en-pivotal-role"),
    ("full", "ever-evolving", re.compile(r"\bin today's ever-evolving [a-z]+ landscape,[ \t]*", re.I), "", "de-slopped-en-evolving-landscape"),
    ("full", "fast-paced world", re.compile(r"\bin today's fast-paced world,[ \t]*", re.I), "", "de-slopped-en-fast-paced"),
    ("full", "needless to say", re.compile(r"(?:^|(?<=[.!?]\s))needless to say,[ \t]*([A-Za-z])", re.I), _cap_after, "de-slopped-en-needless"),
    ("full", "goes without saying", re.compile(r"(?:^|(?<=[.!?]\s))it goes without saying that[ \t]+([A-Za-z])", re.I), _cap_after, "de-slopped-en-goes-without"),
    ("full", "beyond", re.compile(r"\bproves? beyond (?:a shadow of a )?doubt\b", re.I), "demonstrates empirically", "calibrated-scholarly-proves-beyond"),
    ("full", "irrefutably proves", re.compile(r"\birrefutably proves?\b", re.I), "demonstrates", "calibrated-scholarly-irrefutably"),
    ("full", "undeniably shows", re.compile(r"\bundeniably shows?\b", re.I), "shows", "calibrated-scholarly-undeniably"),
    ("full", "completely solves", re.compile(r"\bcompletely solves\b", re.I), "addresses", "calibrated-scholarly-solves"),
    ("full", "game-changing", re.compile(r"\bgame-changing[ \t]+", re.I), "", "de-slopped-en-game-changing"),
    ("full", "groundbreaking", re.compile(r"\bgroundbreaking[ \t]+", re.I), "", "de-slopped-en-groundbreaking"),
    ("full", "cutting-edge", re.compile(r"\bcutting-edge[ \t]+", re.I), "modern ", "de-slopped-en-cutting-edge"),
    ("full", "paradigm shift", re.compile(r"\ba paradigm shift\b", re.I), "a structural change", "de-slopped-en-paradigm-shift"),
    ("full", "treasure trove", re.compile(r"\ba treasure trove of\b", re.I), "a collection of", "de-slopped-en-treasure-trove"),
    ("full", "plethora of", re.compile(r"\ba plethora of\b", re.I), "many", "de-slopped-en-plethora"),
    ("full", "myriad of", re.compile(r"\ba myriad of\b", re.I), "many", "de-slopped-en-myriad"),
    ("full", "embark on", re.compile(r"\bembark on this journey\b", re.I), "begin", "de-slopped-en-embark"),
)

SURGERY_PASSES_V4: List[PassEntry] = [
    *((tier, lit.lower(), None, lit, repl, tag) for tier, lit, repl, tag in _LITERAL_SWAPS),
    *((tier, hint.lower(), pat, None, repl, tag) for tier, hint, pat, repl, tag in _REGEX_PASSES),
]

_PASSES_BY_MODE: Dict[str, Tuple[PassEntry, ...]] = {
    "formal-safe": tuple(p for p in SURGERY_PASSES_V4 if p[0] == "formal"),
    "balanced": tuple(p for p in SURGERY_PASSES_V4 if p[0] in ("formal", "balanced")),
    "voice-match": tuple(p for p in SURGERY_PASSES_V4 if p[0] in ("formal", "balanced")),
    "full": tuple(SURGERY_PASSES_V4),
}


def apply_surgery_passes(cur: str, mode: str) -> Tuple[str, List[str]]:
    passes = _PASSES_BY_MODE.get(mode, _PASSES_BY_MODE["full"])
    fixes: List[str] = []
    cur_low = cur.lower()
    for _, hint, pat, lit, repl, tag in passes:
        if hint and hint not in cur_low:
            continue
        if lit is not None:
            if lit in cur:
                cur = cur.replace(lit, str(repl))
                cur_low = cur.lower()
                fixes.append(tag)
        elif pat is not None:
            nxt = pat.sub(repl, cur)
            if nxt != cur:
                cur = nxt
                cur_low = cur.lower()
                fixes.append(tag)
    return cur, fixes


__all__ = ["SURGERY_PASSES_V4", "apply_surgery_passes"]
