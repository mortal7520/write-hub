"""Deep Golden Three Chapters pacing/escalation engine & bilingual Lorebook with cross-chapter continuity contradiction detector."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List, Mapping, Sequence, Tuple

from ..kernel._cap_handlers import module_manifest

MODULE_MANIFEST = module_manifest("fiction_craft", "plugin", fallback="skip_in_audit")

_HOOK_RE = re.compile(r"(?:退婚|追杀|危机|死|血|崩塌|背叛|赔|债|系统|秘密|交易|筹码|倒计时|突然|一声巨响|推门|枪|刀|杀|案|失踪|发现|赌|威胁|[？！!?])")
_EXPOSITION_RE = re.compile(r"(?:千年前|百年前|相传|据说|在这个世界上|大陆分为|修仙体系分为|历史可以追溯到|背景介绍|众所周知|总共有.{1,6}个境界)")
_ACTION_RE = re.compile(r"(?:冲|拔出|推开|抓起|甩手|一脚|转身|冷哼|皱眉|拍案|喝道|砸|刺|挡住|抢过|拽|扔|盯|起身|逼近)")
_CLIFF_RE = re.compile(r"(?:[？?!！…]$|(?:就在这时|忽然|下一秒|门开了|电话响了|背后传来|转身一看|赫然是|竟然是|脸色骤变|停住了))")
_STAKES_RE = re.compile(r"(?:死|命|杀|毁|灭|曝光|破产|退婚|通缉|围剿|背叛|赌注|底牌|失控|倒计时|威胁|悬赏|危机)")
_ZH_NAME_RE = re.compile(r"(?<![\u4e00-\u9fff])([赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜林陆顾苏叶沈萧谢白唐宋楚段慕容司徒欧阳上官][\u4e00-\u9fff]{1,2}?)(?=(?:冷哼|皱眉|转身|起身|抬眼|盯着|冲进|拿出|掏出|追至|说道|笑道|问道|死了|身亡|断气|道|说|问|笑|看|走|站))")
_EN_NAME_RE = re.compile(r"\b([A-Z][a-z]{2,14})\s+(?:said|asked|whispered|shouted|turned|grabbed|stared|smiled|died|fell)\b")
_LOC_RE = re.compile(r"(?:^|(?<=[在到进出回离至向的着过]))([\u4e00-\u9fff]{2,3}(?:城|镇|村|宗|派|阁|殿|府|楼|街|巷|市|局|院|宫|山|谷|岛|帮|盟|会))")
_ITEM_RE = re.compile(r"(?:拿出|掏出|握紧|举起|递过|亮出|取出|戴着|毁掉|摔碎)(?:一块|一把|一枚|一张|一本|一柄|一支|那枚|那把|那张)?([\u4e00-\u9fff]{2,6})")
_QUOTE_RE = re.compile(r"[“「\"][^”」\"\n]{2,300}[”」\"]")
_DEATH_CUE_RE = re.compile(r"(?:已死|死了|身亡|断气|毙命|咽气|尸骨无存|\b(?:died|was killed|is dead|bled out)\b)", re.I)
_REVIVE_CUE_RE = re.compile(r"(?:复活|重生|回忆|梦中|flashback|resurrected|dreamed|recalled)", re.I)
_DESTROY_CUE_RE = re.compile(r"(?:碎裂|粉碎|毁掉|摔碎|烧毁|化为灰烬|\b(?:destroyed|shattered|burned)\b)", re.I)


def audit_golden_three_chapters(
    chapters: Sequence[str],
    *,
    platform: str = "qidian",
) -> Dict[str, Any]:
    """Deep Golden Three Chapters audit: 300-char hook, exposition ceiling, action immediacy, stakes escalation & cliffhangers."""
    chs = [str(c or "").strip() for c in chapters if str(c or "").strip()][:3]
    if not chs:
        raise ValueError("Provide 1 to 3 opening chapters for Golden Three Chapters audit.")
    plat = (platform or "qidian").strip().lower()
    findings: List[Dict[str, Any]] = []
    per_chapter: List[Dict[str, Any]] = []
    stakes_curve: List[float] = []

    for idx, ch in enumerate(chs, start=1):
        head300 = ch[:300]
        tail220 = ch[-220:]
        paras = [p.strip() for p in ch.splitlines() if p.strip()]
        exp_ratio = round(sum(1 for p in paras if _EXPOSITION_RE.search(p)) / max(1, len(paras)), 3)
        has_hook = bool(_HOOK_RE.search(head300))
        has_cliff = bool(_CLIFF_RE.search(tail220))
        quotes = _QUOTE_RE.findall(ch)
        dial_ratio = round(sum(len(q) for q in quotes) / max(1, len(ch)), 3)
        action_density = round(len(_ACTION_RE.findall(ch)) / max(1.0, len(ch) / 500.0), 2)
        stakes_density = round(len(_STAKES_RE.findall(ch)) / max(1.0, len(ch) / 500.0), 2)
        stakes_curve.append(stakes_density)

        if idx == 1 and not has_hook:
            findings.append({"code": "golden3-ch1-missing-hook", "severity": "review_required", "chapter": 1, "message": "第 1 章前 300 字未见明确冲突、危机或悬念钩子（读者滑走风险高）。"})
        if exp_ratio > 0.30:
            findings.append({"code": "golden3-exposition-wall", "severity": "review_required", "chapter": idx, "message": f"第 {idx} 章背景设定/世界观灌水段占比 {exp_ratio:.0%}（>30% 红线），应把设定揉进人物冲突。"})
        if not has_cliff:
            findings.append({"code": "golden3-weak-chapter-end", "severity": "advisory", "chapter": idx, "message": f"第 {idx} 章结尾缺少未解悬念或行动牵引，建议留钩子拉高追读率。"})
        if plat == "fanqie" and len(ch) > 2200 and dial_ratio < 0.14:
            findings.append({"code": "golden3-fanqie-low-dialogue", "severity": "advisory", "chapter": idx, "message": f"番茄向第 {idx} 章对话占比偏低 ({dial_ratio:.0%})，移动端节奏易发沉。"})
        if idx == 1 and len(ch) >= 400 and action_density < 0.5 and dial_ratio < 0.08:
            findings.append({"code": "golden3-passive-opening", "severity": "review_required", "chapter": 1, "message": "开篇静态旁白过多、人物动作与对话极少，缺少即时代入感。"})

        per_chapter.append({
            "chapter": idx,
            "chars": len(ch),
            "hook_in_first_300": has_hook,
            "exposition_ratio": exp_ratio,
            "chapter_end_pull": has_cliff,
            "dialogue_ratio": dial_ratio,
            "action_density_per_500c": action_density,
            "stakes_density_per_500c": stakes_density,
        })

    if len(stakes_curve) == 3 and stakes_curve[2] < stakes_curve[0] * 0.5 and stakes_curve[0] > 0:
        findings.append({"code": "golden3-flat-or-dropping-escalation", "severity": "advisory", "chapter": 3, "message": f"前 3 章冲突强度回落 ({stakes_curve})，第 3 章需要把筹码再抬一档。"})

    return {
        "ok": True,
        "platform": plat,
        "chapters_checked": len(chs),
        "stakes_escalation_curve": stakes_curve,
        "passed": not any(f["severity"] in ("blocking", "review_required") for f in findings),
        "per_chapter": per_chapter,
        "findings": findings,
    }


def extract_lorebook(chapters: Sequence[str] | Mapping[str, str]) -> Dict[str, Any]:
    """Extract bilingual Lorebook/Codex & detect cross-chapter continuity contradictions (dead-character/destroyed-item reuse)."""
    if isinstance(chapters, Mapping):
        items: List[Tuple[str, str]] = [(str(k), str(v or "")) for k, v in chapters.items()]
    else:
        items = [(f"ch_{i:02d}", str(v or "")) for i, v in enumerate(chapters, start=1)]

    char_cnt: Counter[str] = Counter()
    char_first: Dict[str, str] = {}
    char_dead_at: Dict[str, str] = {}
    loc_cnt: Counter[str] = Counter()
    item_cnt: Counter[str] = Counter()
    item_destroyed_at: Dict[str, str] = {}
    cooccur: Counter[Tuple[str, str]] = Counter()
    continuity_contradictions: List[Dict[str, Any]] = []

    for cid, text in items:
        found_chars = set()
        for m in _ZH_NAME_RE.finditer(text):
            found_chars.add(m.group(1))
            char_cnt[m.group(1)] += 1
            char_first.setdefault(m.group(1), cid)
        for m in _EN_NAME_RE.finditer(text):
            found_chars.add(m.group(1))
            char_cnt[m.group(1)] += 1
            char_first.setdefault(m.group(1), cid)
        for m in _LOC_RE.finditer(text):
            loc_cnt[m.group(1)] += 1
        found_items = set()
        for m in _ITEM_RE.finditer(text):
            it = m.group(1)
            item_cnt[it] += 1
            found_items.add(it)

        # Cross-chapter continuity check on sentences
        has_revive_ctx = bool(_REVIVE_CUE_RE.search(text))
        for nm in found_chars:
            if nm in char_dead_at and not has_revive_ctx:
                continuity_contradictions.append({
                    "code": "lore-dead-character-acting",
                    "severity": "blocking",
                    "entity": nm,
                    "chapter": cid,
                    "prior_event_chapter": char_dead_at[nm],
                    "message": f"角色 '{nm}' 已在 {char_dead_at[nm]} 死亡，但在 {cid} 无回忆/复活上下文下再次行动发言。",
                })
        for it in found_items:
            if it in item_destroyed_at:
                continuity_contradictions.append({
                    "code": "lore-destroyed-item-reused",
                    "severity": "review_required",
                    "entity": it,
                    "chapter": cid,
                    "prior_event_chapter": item_destroyed_at[it],
                    "message": f"道具 '{it}' 已在 {item_destroyed_at[it]} 损毁，但在 {cid} 再次被拿出使用。",
                })

        # Update death / destruction timeline AFTER checking current chapter against prior chapters
        for sent in re.split(r"[。！？!?\n]+", text):
            if _DEATH_CUE_RE.search(sent):
                for nm in found_chars:
                    if nm in sent and nm not in char_dead_at:
                        char_dead_at[nm] = cid
            if _DESTROY_CUE_RE.search(sent):
                for it in found_items:
                    if it in sent and it not in item_destroyed_at:
                        item_destroyed_at[it] = cid

        fc_sorted = sorted(found_chars)
        for i, a in enumerate(fc_sorted):
            for b in fc_sorted[i + 1 :]:
                cooccur[(a, b)] += 1

    characters = [{"name": nm, "mentions": cnt, "first_seen": char_first[nm], "status": f"dead@{char_dead_at[nm]}" if nm in char_dead_at else "active"} for nm, cnt in char_cnt.most_common(40)]
    locations = [{"name": nm, "mentions": cnt} for nm, cnt in loc_cnt.most_common(30)]
    artifacts = [{"name": nm, "mentions": cnt, "status": f"destroyed@{item_destroyed_at[nm]}" if nm in item_destroyed_at else "intact"} for nm, cnt in item_cnt.most_common(30)]
    relationships = [{"pair": [a, b], "shared_chapters": cnt} for (a, b), cnt in cooccur.most_common(30)]
    return {
        "ok": True,
        "passed": not any(c["severity"] == "blocking" for c in continuity_contradictions),
        "chapters_scanned": len(items),
        "characters": characters,
        "locations_and_factions": locations,
        "items_and_artifacts": artifacts,
        "relationships": relationships,
        "continuity_contradictions": continuity_contradictions,
        "canon_ir_seed": {
            "characters": {c["name"]: {"first_seen": c["first_seen"], "mentions": c["mentions"], "status": c["status"]} for c in characters},
            "locations": [l["name"] for l in locations],
            "items": [it["name"] for it in artifacts],
        },
    }


__all__ = ["MODULE_MANIFEST", "audit_golden_three_chapters", "extract_lorebook"]
