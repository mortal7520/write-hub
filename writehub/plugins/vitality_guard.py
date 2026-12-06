"""7-family anti-checklist vitality guard & empirically validated structural AI-tell detector."""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Mapping, Optional

from ..kernel._cap_handlers import module_manifest
from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.fast_core import get_ir, mk_fnd
from ..kernel.registry import get_domain

MODULE_MANIFEST = module_manifest("vitality_guard", "plugin", fallback="skip_in_audit")

# Empirically validated structural AI tells (2.83M-char Chinese corpus: lieflat / chinese-de-ai-writing MIT)
_A3_IDLE_LIST_RE = re.compile(
    r"(?:主要有以下几种(?:情况|原因|表现)|具体体现在以下几个(?:方面|维度)|可以从以下几个(?:方面|角度|维度)来看|主要包括以下几个方面|有以下几点(?:原因|建议|需要注意))[：:]\s*\n\s*(?:[-*•]|\d+[.、])",
)
_A2_ZERO_ANAPHORA_RE = re.compile(
    r"^(?:(?:关键在于|核心在于|更重要的是|更关键的是)[，,]?\s*(?![\u4e00-\u9fff]{0,4}(?:模块|接口|线程|连接池|索引|锁|队列|字段|参数))"
    r"|问题在于[，,]?\s*(?:[这那该此它其](?:一点|件事|个问题|种情况|方面|里)?(?:[，,。]|$)|(?:团队|大家|我们)?(?:要|必须|应当|需要|缺乏重视)))"
)
_A9_FAKE_COLLOQ_RE = re.compile(r"(?:说白了[，,]?|说穿了[，,]?|先说结论[：:，,])")
_A8_VAGUE_GAIN_RE = re.compile(r"(?:取得了(?:较为)?显著的阶段性成果|实现了大幅度的(?:提升|增长|跨越)|效果得到了显著改善)")
_DIGIT_ANCHOR_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|倍|x|ms|s|秒|分钟|小时|天|万|亿|元|MB|GB)", re.I)

# Track 02/09 (Web Novel & Narrative) Checklist-Essay Syndrome patterns
_NOVEL_OUTLINE_PROSE_RE = re.compile(
    r"(?:局势发生了微妙的变化|双方(?:围绕[^，。]{0,12})?展开了激烈的交锋|情绪得到了(?:充分的)?释放|"
    r"按照既定的计划稳步推进|展现出了十分谨慎的态度|掌握了(?:谈判|局势)的主动权|"
    r"深刻地意识到[^。！？\n]{2,20}才是解决[^。！？\n]{2,16}的根本)"
)
_NOVEL_DEAD_ENDING_RE = re.compile(
    r"(?:风波终于尘埃落定|重新恢复了往日的平静|在心中暗暗下定决心[，,]?准备迎接明天|"
    r"准备迎接明天的(?:全新)?挑战|明白未来的路还很长|一切似乎都朝着好的方向发展)[。！？…\s]*$"
)

# Spoken / Vertical Drama written-monotone connectors
_SPOKEN_WRITTEN_GLUE_RE = re.compile(r"(?:与此同时|不仅如此|综上所述|从某种意义上|由此可见|显而易见)")
_SPOKEN_PARTICLE_RE = re.compile(r"[吧呢嘛呀啊啦呗咯哦哈？?！!]")


def audit_domain_vitality(
    text: str,
    domain_id: str = "general_prose_biz",
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    prof = get_domain(domain_id)
    ctx = context or {}
    ir = get_ir(text, ctx)
    fnds: List[Dict[str, Any]] = []
    paras = list(ir.paragraphs)
    clean = ir.masked_body
    hz_cnt = int(ir.metrics.get("hanzi_count", len(ir.hanzi)))
    fam = prof.family

    # 1. Track 02/09 & Narrative family: protect tension, punch beats, and cliffhanger pull
    if prof.domain_id in ("novel_male", "novel_female"):
        for m_op in _NOVEL_OUTLINE_PROSE_RE.finditer(ir.non_dialogue_body):
            fnds.append(
                mk_fnd(
                    "novel-bureaucratic-outline-prose",
                    "review_required",
                    ir.line_at(m_op.start(), "nondiag"),
                    f"大纲汇报腔 '{m_op.group(0)}' 磨平了网文张力与人味（像按 checklist 凑的标准作文）。",
                    m_op.group(0),
                    "删掉概括性总结，直接写人物动作、利益筹码碰撞或带潜台词的对话。",
                )
            )
            if len(fnds) >= 3:
                break
        if paras and _NOVEL_DEAD_ENDING_RE.search(paras[-1]):
            fnds.append(
                mk_fnd(
                    "novel-dead-chapter-ending",
                    "review_required",
                    max(1, text.rstrip().count("\n") + 1),
                    "章末收成了应试作文式总结陈词，切断了读者半夜滑屏看下一章的冲动。",
                    paras[-1][-60:],
                    "直接砍掉最后两句总结决心的话，停在异常响动、半截狠话或底牌翻开的瞬间。",
                )
            )
        if len(paras) >= 4 and hz_cnt >= 260:
            plens = [len(p) for p in paras]
            punch_cnt = sum(1 for ln_len in plens if ln_len <= 24)
            mean_p = sum(plens) / len(plens)
            std_p = math.sqrt(sum((x - mean_p) ** 2 for x in plens) / max(1, len(plens) - 1))
            p_cv = std_p / max(1.0, mean_p)
            if punch_cnt == 0 and p_cv < 0.24 and mean_p >= 65:
                fnds.append(
                    mk_fnd(
                        "novel-checklist-uniform-blocks",
                        "advisory",
                        1,
                        f"全篇段落呈匀速豆腐块分布（均长 {int(mean_p)} 字，0 个短促单句段），缺乏网文滑屏呼吸差。",
                        paras[0][:50],
                        "在冲突爆点、反转或冷笑反问处拆出 <=20 字的单句独立段，拉开长短节奏。",
                    )
                )
        non_diag_paras = [p for p in paras if p and not p.startswith(("“", '"', "「", "『"))]
        if len(non_diag_paras) >= 8 and float(ir.metrics.get("dialogue_ratio", 0.0)) < 0.25:
            one_sent = sum(1 for p in non_diag_paras if len([x for x in re.split(r"[。！？!?]+", p) if x.strip()]) <= 1 and len(p) <= 32)
            if one_sent / len(non_diag_paras) >= 0.85:
                fnds.append(
                    mk_fnd(
                        "novel-single-sentence-sprawl",
                        "advisory",
                        1,
                        f"连续 {one_sent}/{len(non_diag_paras)} 个叙述段均退化为单句一行，节奏碎散。",
                        non_diag_paras[0][:50],
                        "把同属一个动作链的观察合并成呼吸饱满的自然段，把单句成段留给真正的转折或爆点。",
                    )
                )

    # 2. Empirically validated modern LLM structural tells (A2 / A3 / A9) across Chinese prose/media/everyday
    if prof.language == "zh" and fam not in ("academic_ip",) and prof.domain_id not in ("gov_official", "legal_contract"):
        if (m_a3 := _A3_IDLE_LIST_RE.search(clean)):
            sev = "review_required" if prof.domain_id in ("everyday_writing", "wechat_article", "xhs_cards", "novel_male", "novel_female") else "advisory"
            fnds.append(
                mk_fnd(
                    "zh-idle-leadin-colon-list",
                    sev,
                    ir.line_at(m_a3.start(), "body"),
                    f"空转引导句接冒号列表 '{m_a3.group(0).splitlines()[0]}'（实测 AI 频率为人类 9.4 倍）。",
                    m_a3.group(0).splitlines()[0][:60],
                    "删掉空转预告句直接陈述；短消息或故事体改回连贯自然段落。",
                )
            )
        cur_p_off = 0
        for para in paras[1:]:
            pos_p = clean.find(para, cur_p_off)
            if pos_p >= 0:
                cur_p_off = pos_p + len(para)
            if _A2_ZERO_ANAPHORA_RE.match(para):
                fnds.append(
                    mk_fnd(
                        "zh-zero-anaphora-comment",
                        "advisory",
                        ir.line_at(max(0, pos_p), "body"),
                        f"段首零回指悬空评论 '{para[:16]}'（实测 AI 频率为人类 4.4 倍）。",
                        para[:48],
                        "补上具体指代对象（如'这一步的关键在于'）或直接写具体事实。",
                    )
                )
                break
        fc_hits = list(_A9_FAKE_COLLOQ_RE.finditer(ir.non_dialogue_body))
        if len(fc_hits) >= 2:
            fnds.append(
                mk_fnd(
                    "zh-fake-colloquial-crutch",
                    "advisory",
                    ir.line_at(fc_hits[0].start(), "nondiag"),
                    f"伪口语起手式 '{fc_hits[0].group(0)}' 重复出现（实测 AI 多用 3.2 倍）。",
                    fc_hits[0].group(0),
                    "直接删掉起手口头禅，用真实的个人判断或具体细节说话。",
                )
            )

    # 3. Spoken & Vertical Drama: prevent news-anchor written essay tone in spoken lines
    if fam == "av_spoken" and hz_cnt >= 60:
        glue_n = len(_SPOKEN_WRITTEN_GLUE_RE.findall(clean))
        part_n = len(_SPOKEN_PARTICLE_RE.findall(clean))
        if glue_n >= 2 and part_n == 0:
            fnds.append(
                mk_fnd(
                    "spoken-news-anchor-monotone",
                    "review_required",
                    1,
                    "口播/台词通篇书面连接词且零语气停顿，听感像念申论稿而非真人在说话。",
                    paras[0][:50] if paras else "",
                    "把'与此同时/综上所述'换成口语短句，保留角色呼吸停顿与单音节动词。",
                )
            )

    # 4. Tech / Biz / Academic / Media: A8 vague superlative burying concrete numbers
    if fam in ("tech_dev", "biz_gov_legal", "media_commerce", "academic_ip"):
        for m_vg in _A8_VAGUE_GAIN_RE.finditer(clean):
            win = clean[max(0, m_vg.start() - 40) : min(len(clean), m_vg.end() + 60)]
            if not _DIGIT_ANCHOR_RE.search(win):
                fnds.append(
                    mk_fnd(
                        "vague-claim-burying-numbers",
                        "advisory",
                        ir.line_at(m_vg.start(), "body"),
                        f"空泛拔高词 '{m_vg.group(0)}' 缺乏具体量化锚点支撑。",
                        m_vg.group(0),
                        "直接把延迟、吞吐、工时变化或具体交付件数写到前面，无数字则平实陈述做了什么。",
                    )
                )
                break

    vitality_score = max(0.0, round(100.0 - 18.0 * sum(1 for f in fnds if f["severity"] == "review_required") - 8.0 * sum(1 for f in fnds if f["severity"] == "advisory"), 1))
    return {
        "schema_version": SCHEMA_VERSION,
        "plugin": "vitality_guard",
        "domain_id": prof.domain_id,
        "family": fam,
        "passed": not any(f["severity"] == "blocking" for f in fnds),
        "vitality_score": vitality_score,
        "findings": fnds,
        "metrics": {"vitality_score": vitality_score, "vitality_findings": len(fnds)},
    }


__all__ = ["MODULE_MANIFEST", "audit_domain_vitality"]
