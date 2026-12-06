"""7-family anti-checklist vitality guard & empirically validated structural AI-tell detector."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from ..kernel._cap_handlers import module_manifest
from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.fast_core import DocumentIR, get_ir, mk_fnd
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
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_DIALOGUE_SPAN_RE = re.compile(r"(?:“[^”\n]{1,1200}”|「[^」\n]{1,1200}」|『[^』\n]{1,1200}』|\"[^\"\n]{1,1200}\")")
_SANDWICH_RE = re.compile(r"(?:“[^”\n]{1,800}”[^“”\n]{2,}“[^”\n]{1,800}”|「[^」\n]{1,800}」[^「」\n]{2,}「[^」\n]{1,800}」|『[^』\n]{1,800}』[^『』\n]{2,}『[^』\n]{1,800}』|\"[^\"\n]{1,800}\"[^\"\n]{2,}\"[^\"\n]{1,800}\")")
_AI_PET_WORDS: Tuple[str, ...] = ("偏偏", "偏生", "硬生生", "硬是", "登时", "霎时", "立时", "陡地", "陡然", "半步", "半寸", "半秒", "半拍", "半息", "半分", "半点", "好在", "倒是")
_AI_PET_RE = re.compile("|".join(sorted(_AI_PET_WORDS, key=len, reverse=True)))
_BRACKET_LEAK_RE = re.compile(r"【[^】\n]{1,40}】")
_STOCK_TELL_RE = re.compile(r"(?:目光瞬间一凝|目光一凝|神色彻底沉冷|神色沉冷|脸色瞬间白透|脸色骤变|背脊一寸寸绷直|瞳孔微缩|瞳孔骤缩|喉结滚动|眸色一暗|呼吸一滞|下颌紧绷)")
_SUMMARY_TELLING_RE = re.compile(r"(?:这些天(?:他|她)一直|(?:他|她)暗中已盘算|由此可见|说到底全|不难看出|归根结底|这意味着)")
_DEFENSIVE_ZH_RE = re.compile(r"(?:(?:遗憾的是|必须承认|不得不承认|诚然)[^。！？\n]{2,40}(?:有限|不足|落后|尚未|谨慎)|因此应谨慎(?:理解|看待|解读)(?:这些|上述)?结果|仍明显落后于|效果(?:较为)?有限)")
_DEFENSIVE_EN_RE = re.compile(r"\b(?:unfortunately[^.!?\n]{0,60}(?:limited|lags?|inferior|not\s+yet)|results?\s+should\s+be\s+interpreted\s+with\s+(?:great\s+)?caution|we\s+must\s+admit\s+that\s+our\s+(?:method|approach)|still\s+(?:lags?|falls?)\s+(?:far\s+)?behind)\b", re.I)
_OPENING_QUESTION_RE = re.compile(r"[？?]\s*$")
_OPENING_NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|％|倍|万|亿|年|小时|分钟|ms|s|x)", re.I)
_OPENING_CONTRAST_RE = re.compile(r"(?:不是.{1,18}而是|你以为.{1,18}其实|与其.{1,18}不如|most people think|contrary to)", re.I)


def audit_cn_structural_gates(text: str, domain_id: str = "novel_male", *, ir: Optional[DocumentIR] = None) -> Dict[str, Any]:
    doc = ir if ir is not None else get_ir(text)
    hz, paras, findings = int(doc.metrics.get("hanzi_count", len(doc.hanzi))), [p for p in doc.paragraphs if p and not p.startswith("#")], []
    if hz < 180 or not paras:
        return {"passed": True, "skipped": True, "metrics": {"hanzi_count": hz}, "findings": []}
    diag_paras = [p for p in paras if _DIALOGUE_SPAN_RE.search(p)]
    sand_n = sum(1 for p in diag_paras if _SANDWICH_RE.search(p))
    sand_r = round(sand_n / max(1, len(diag_paras)), 3) if diag_paras else 0.0
    p_cjk = [len(_CJK_RE.findall(p)) for p in paras]
    mid_n, short_n = sum(1 for c in p_cjk if 40 <= c <= 100), sum(1 for c in p_cjk if 0 < c <= 20)
    mid_r, short_r = round(mid_n / len(paras), 3), round(short_n / len(paras), 3)
    pets, brks, stocks, tells = _AI_PET_RE.findall(doc.non_dialogue_body), _BRACKET_LEAK_RE.findall(doc.masked_body), _STOCK_TELL_RE.findall(doc.non_dialogue_body), _SUMMARY_TELLING_RE.findall(doc.non_dialogue_body)
    pet_3k = round(len(pets) * 3000.0 / max(1, hz), 2)
    if len(diag_paras) >= 4 and sand_r > 0.25:
        findings.append(mk_fnd("cn-sandwich-dialogue-overuse", "review_required", 1, f"三明治对话占比过高（{sand_n}/{len(diag_paras)} = {sand_r:.0%} > 25%）。", diag_paras[0][:56], "拆成干净动作起句或纯对话交替，不要每段硬夹神态。"))
    if len(paras) >= 6 and mid_r > 0.55:
        findings.append(mk_fnd("cn-uniform-sausage-paragraphs", "advisory", 1, f"40-100 字中段占比过高（{mid_n}/{len(paras)} = {mid_r:.0%} > 55%）。", paras[0][:56], "拉开段落长度反差，冲突处切 <=20 字短段。"))
    if len(paras) >= 6 and short_r < 0.15:
        findings.append(mk_fnd("cn-missing-breath-paragraphs", "advisory", 1, f"<=20 字短促呼吸段不足（{short_n}/{len(paras)} = {short_r:.0%} < 15%）。", paras[0][:56], "在反转或关键动作落点留出单句短段。"))
    if pet_3k > 4.0 and len(pets) >= 2:
        findings.append(mk_fnd("cn-ai-pet-word-density", "review_required", 1, f"AI 口头禅密度偏高（{pet_3k}/3k 字：{', '.join(dict.fromkeys(pets[:5]))}）。", ", ".join(pets[:4]), "删掉惯性副词，改用具体动作承接。"))
    if brks and domain_id in ("novel_male", "novel_female"):
        findings.append(mk_fnd("cn-outline-bracket-leak", "blocking", 1, f"正文混入方头括号大纲标记（{len(brks)} 处：{brks[0]}）。", brks[0], "删去正文中的【】标签，收回大纲备注。"))
    if len(stocks) >= 2:
        findings.append(mk_fnd("cn-stock-melodrama-tells", "advisory", 1, f"高频网文套话表情包重复（{', '.join(dict.fromkeys(stocks[:4]))}）。", stocks[0], "换掉现成神态模板，写贴合人物身份的具体小动作。"))
    if len(tells) >= 2 and domain_id in ("novel_male", "novel_female"):
        findings.append(mk_fnd("cn-arc-summary-telling", "advisory", 1, f"旁白总结式'告诉而非展示'（{', '.join(dict.fromkeys(tells[:3]))}）。", tells[0], "删掉旁白替读者下的结论，只展示行为与后果。"))
    return {"passed": not any(f["severity"] == "blocking" for f in findings), "skipped": False, "metrics": {"hanzi_count": hz, "sandwich_dialogue_ratio": sand_r, "mid_band_paragraph_ratio": mid_r, "short_para_ratio": short_r, "ai_pet_word_per_3k": pet_3k, "bracket_leak_count": len(brks), "stock_tell_count": len(stocks)}, "findings": findings}


def audit_anti_defensive(text: str, domain_id: str = "academic_paper", *, ir: Optional[DocumentIR] = None) -> List[Dict[str, Any]]:
    _ = domain_id
    doc = ir if ir is not None else get_ir(text)
    body, low = doc.masked_body, doc.masked_low
    findings: List[Dict[str, Any]] = []
    if any(k in body for k in ("遗憾", "承认", "诚然", "谨慎", "落后", "有限")):
        for m in _DEFENSIVE_ZH_RE.finditer(body):
            findings.append(mk_fnd("anti-defensive-self-undermining", "review_required", doc.line_at(m.start(), "body"), f"防御性自我削弱表达 '{m.group(0)[:56]}'。", m.group(0)[:60], "平实陈述已测范围与未测边界，删掉'遗憾的是/应谨慎看待'等心虚修饰。"))
            if len(findings) >= 3:
                return findings
    if any(k in low for k in ("unfortunately", "caution", "admit", "behind")):
        for m in _DEFENSIVE_EN_RE.finditer(body):
            findings.append(mk_fnd("anti-defensive-self-undermining", "review_required", doc.line_at(m.start(), "body"), f"防御性自我削弱表达 '{m.group(0)[:56]}'。", m.group(0)[:60], "平实陈述已测范围与未测边界，删掉'遗憾的是/应谨慎看待'等心虚修饰。"))
            if len(findings) >= 3:
                return findings
    return findings


def extract_style_signature(text: str, *, ir: Optional[DocumentIR] = None) -> Dict[str, Any]:
    doc = ir if ir is not None else get_ir(text)
    paras = [p for p in doc.paragraphs if p and not p.startswith("#")]
    first = paras[0] if paras else ""
    om = "contrast_inversion" if _OPENING_CONTRAST_RE.search(first) else ("question_hook" if _OPENING_QUESTION_RE.search(first) else ("numeric_lead" if _OPENING_NUM_RE.search(first) else ("dialogue_open" if first.startswith(("“", '"', "「")) else "direct_statement")))
    has_list, has_tbl = bool(re.search(r"(?m)^\s*(?:[-*]|\d+[.)、])\s+", doc.masked_body)), ("|" in doc.raw and bool(re.search(r"(?m)^\|.+\|$", doc.raw)))
    shape = "list_heavy" if has_list and len(paras) <= 8 else ("table_backed" if has_tbl else "narrative_prose")
    avg_p = round(sum(len(p) for p in paras) / max(1, len(paras)), 1)
    return {"opening_move": om, "shape": shape, "para_band": "short" if avg_p < 45 else ("medium" if avg_p < 110 else "long"), "avg_para_chars": avg_p}


class StyleLedger:
    """Rolling appearance/style ledger (last N=6 pieces) preventing self-homogenization."""
    def __init__(self, path: Optional[Path] = None, *, window: int = 6) -> None:
        self.path, self.window = (Path(path) if path is not None else None), max(2, int(window))
        self._entries: List[Dict[str, Any]] = []
        if self.path is not None and self.path.is_file():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                self._entries = list(raw) if isinstance(raw, list) else []
            except Exception as exc:
                _ = exc
    def check_and_record(self, text: str, *, domain_id: str = "general_prose_biz", record: bool = True) -> Dict[str, Any]:
        sig = {**extract_style_signature(text), "domain_id": domain_id}
        recent, warnings = self._entries[-self.window :], []
        so = sum(1 for e in recent if e.get("opening_move") == sig["opening_move"])
        ss = sum(1 for e in recent if e.get("shape") == sig["shape"] and e.get("para_band") == sig["para_band"])
        if so >= 3:
            warnings.append({"code": "style-ledger-opening-collision", "severity": "advisory", "message": f"最近 {len(recent)} 篇中已有 {so} 篇使用相同开头套路 ({sig['opening_move']})，建议换切口。"})
        if ss >= 4:
            warnings.append({"code": "style-ledger-shape-collision", "severity": "advisory", "message": f"最近 {len(recent)} 篇中已有 {ss} 篇呈相同板式 ({sig['shape']}/{sig['para_band']})，建议调整节奏。"})
        if record:
            self._entries = (self._entries + [sig])[-self.window :]
            if self.path is not None:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_text(json.dumps(self._entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {"signature": sig, "recent_count": len(recent), "warnings": warnings, "passed": True}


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

    # 5. Reclaimed Chinese 5-gate structural checks (novel) & Anti-Defensive check (academic/biz/tech)
    cn_gates_metrics: Dict[str, Any] = {}
    if prof.domain_id in ("novel_male", "novel_female"):
        cg = audit_cn_structural_gates(text, prof.domain_id, ir=ir)
        cn_gates_metrics = dict(cg.get("metrics") or {})
        fnds.extend(cg.get("findings") or ())
    if fam in ("academic_ip", "tech_dev", "biz_gov_legal"):
        fnds.extend(audit_anti_defensive(text, prof.domain_id, ir=ir))

    vitality_score = max(0.0, round(100.0 - 18.0 * sum(1 for f in fnds if f["severity"] == "review_required") - 8.0 * sum(1 for f in fnds if f["severity"] == "advisory"), 1))
    return {
        "schema_version": SCHEMA_VERSION,
        "plugin": "vitality_guard",
        "domain_id": prof.domain_id,
        "family": fam,
        "passed": not any(f["severity"] == "blocking" for f in fnds),
        "vitality_score": vitality_score,
        "findings": fnds,
        "metrics": {"vitality_score": vitality_score, "vitality_findings": len(fnds), **cn_gates_metrics},
    }


__all__ = ["MODULE_MANIFEST", "StyleLedger", "audit_anti_defensive", "audit_cn_structural_gates", "audit_domain_vitality", "extract_style_signature"]
