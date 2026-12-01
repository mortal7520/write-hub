"""Twelve-domain orthogonal routing registry, style firewalls, and overlay blacklist enforcement."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .contracts import DomainProfile, load_local_overlay

_DOMAINS: Dict[str, DomainProfile] = {
    "novel_male": DomainProfile(
        domain_id="novel_male",
        display_name="Male-Skew Serial Fiction (Suspense / Historical / Action)",
        language="zh",
        register="fiction_cold",
        dialogue_min=0.14,
        dialogue_max=0.35,
        recommended_length_min=2200,
        recommended_length_max=3600,
        default_packs=("common_zh_quaiwei", "novel_male"),
        forbidden_cross_domain_terms=(
            "LOCK-CHR", "LOCK-BG", "LOCK-STY", "[SFX]", "[CAMERA]",
            "剪映工程导出", "三秒钩子", "口播原词", "蓝链挂载",
            "拍下秒发", "七天无理由", "微商代理",
        ),
        audience_rules=(
            "Standard modern Chinese narration without rural-dialect padding",
            "Limit chapter progression to 2-3 high-tension pressure units",
            "Preserve sensory concreteness and earned physical consequences",
        ),
        lead_track="track_02",
    ),
    "novel_female": DomainProfile(
        domain_id="novel_female",
        display_name="Female-Skew Fiction & Literary Emotional Prose",
        language="zh",
        register="fiction_angst",
        dialogue_min=0.08,
        dialogue_max=0.24,
        recommended_length_min=2000,
        recommended_length_max=3400,
        default_packs=("common_zh_quaiwei", "novel_female", "literary_editorial"),
        forbidden_cross_domain_terms=(
            "LOCK-CHR", "LOCK-BG", "[SFX]", "剪映工程导出",
            "系统提示", "经验包", "签到成功", "拍下自动发",
        ),
        audience_rules=(
            "Free indirect discourse, somatic texture, and restrained subtext",
            "Zero system-gamification tropes or screenplay stage cues",
        ),
        lead_track="track_09",
    ),
    "drama_vertical": DomainProfile(
        domain_id="drama_vertical",
        display_name="9:16 Vertical Motion Comic & Micro-Drama Script",
        language="zh",
        register="script_av",
        dialogue_min=0.35,
        dialogue_max=0.90,
        recommended_length_min=350,
        recommended_length_max=1500,
        default_packs=("drama_vertical", "ad_law_cn"),
        forbidden_cross_domain_terms=(
            "小说章回", "心理独白长篇", "参考文献", "脚注[1]",
        ),
        audience_rules=(
            "Hook within first 3 seconds",
            "Every action line must be shootable micro-acting, never static inner essay",
        ),
        lead_track="track_08",
    ),
    "wechat_article": DomainProfile(
        domain_id="wechat_article",
        display_name="WeChat Official Account Deep Essay & Column",
        language="zh",
        register="nonfiction_column",
        dialogue_min=0.0,
        dialogue_max=0.25,
        recommended_length_min=1000,
        recommended_length_max=4500,
        default_packs=("common_zh_quaiwei", "wechat_article", "ad_law_cn"),
        forbidden_cross_domain_terms=(
            "LOCK-CHR", "[SFX]", "系统提示：", "本章完待续", "主角光环",
        ),
        audience_rules=(
            "Every numeric claim must trace back to verifiable source evidence",
            "Keep paragraphs mobile-scannable (<= 4 screen lines per block)",
            "Avoid fake-colloquial chatbot openers and moralizing closers",
        ),
        lead_track="unified",
    ),
    "xhs_cards": DomainProfile(
        domain_id="xhs_cards",
        display_name="Xiaohongshu 3:4 Visual Card Deck & Note",
        language="zh",
        register="social_cards",
        dialogue_min=0.0,
        dialogue_max=0.20,
        recommended_length_min=120,
        recommended_length_max=1000,
        default_packs=("common_zh_quaiwei", "xhs_cards", "ad_law_cn"),
        forbidden_cross_domain_terms=(
            "LOCK-CHR", "剪映工程导出", "本章待续", "敬请关注后续连载",
        ),
        audience_rules=(
            "Cover headline <= 12 Chinese chars; card body <= 45 chars per slide",
            "Avoid off-platform funnel spam and throttle-trigger hype words",
        ),
        lead_track="unified",
    ),
    "short_video_script": DomainProfile(
        domain_id="short_video_script",
        display_name="Spoken Short-Video Hook & Narration Script",
        language="zh",
        register="spoken_video",
        dialogue_min=0.20,
        dialogue_max=1.0,
        recommended_length_min=180,
        recommended_length_max=1200,
        default_packs=("short_video_spoken", "ad_law_cn"),
        forbidden_cross_domain_terms=(
            "综上所述", "在当今数字化时代", "参考文献", "不可否认的是",
        ),
        audience_rules=(
            "Format segments as [Visual Cue | Est. Seconds | Spoken Line]",
            "Target 180-220 spoken characters per minute with 3-second cold hook",
        ),
        lead_track="track_08",
    ),
    "ecommerce_listing": DomainProfile(
        domain_id="ecommerce_listing",
        display_name="Peer-to-Peer Marketplace & Digital SKU Copy",
        language="zh",
        register="ecommerce_human",
        dialogue_min=0.0,
        dialogue_max=0.30,
        recommended_length_min=120,
        recommended_length_max=1400,
        default_packs=("common_zh_quaiwei", "ecommerce_listing", "ad_law_cn", "conversion_cro"),
        forbidden_cross_domain_terms=(
            "免责声明", "内部复核", "待补充截图", "AI生成仅供参考",
            "LOCK-CHR", "[SFX]", "本章完",
        ),
        audience_rules=(
            "Sound like an experienced builder sharing real, inspected files",
            "Strictly list actual file counts, formats, boundaries, and delivery steps",
            "Zero unverified sales claims or internal QA leakage into public copy",
        ),
        lead_track="unified",
    ),
    "overseas_en_copy": DomainProfile(
        domain_id="overseas_en_copy",
        display_name="English Landing Page, SaaS Copy & Product Docs",
        language="en",
        register="en_landing",
        dialogue_min=0.0,
        dialogue_max=0.20,
        recommended_length_min=80,
        recommended_length_max=3000,
        default_packs=("common_en_humanizer", "overseas_en"),
        forbidden_cross_domain_terms=(
            "LOCK-CHR", "拍下发货", "剪映",
        ),
        audience_rules=(
            "Concrete workflows and real benchmarks beat SaaS adjective soup",
            "Pass Swap Test: never emit generic claims any competitor could copy verbatim",
        ),
        lead_track="unified",
    ),
    "tech_security_report": DomainProfile(
        domain_id="tech_security_report",
        display_name="Technical Spec, Engineering Postmortem & Bug Bounty Report",
        language="en",
        register="en_clinical",
        dialogue_min=0.0,
        dialogue_max=0.10,
        recommended_length_min=100,
        recommended_length_max=4000,
        default_packs=("common_en_humanizer", "tech_security"),
        forbidden_cross_domain_terms=(
            "game-changing", "unlock the power", "全网最低", "震碎",
        ),
        audience_rules=(
            "Clinical factual precision: summary, exact repro steps, HTTP/code proof, real impact",
            "Never dilute technical terminology for fake casual warmth",
        ),
        lead_track="track_02",
    ),
    "general_prose_biz": DomainProfile(
        domain_id="general_prose_biz",
        display_name="General Writing, Formal Proposal, Announcement & Notes",
        language="zh",
        register="formal_prose",
        dialogue_min=0.0,
        dialogue_max=0.30,
        recommended_length_min=80,
        recommended_length_max=5000,
        default_packs=("common_zh_quaiwei", "general_prose_biz"),
        forbidden_cross_domain_terms=(
            "LOCK-CHR", "[SFX]", "拍下自动发", "系统提示：",
        ),
        audience_rules=(
            "Respect formal/legal register boundaries; cut filler without destroying tone",
            "Preserve structured lists/tables when they carry operational specifications",
        ),
        lead_track="unified",
    ),
    "everyday_writing": DomainProfile(
        domain_id="everyday_writing",
        display_name="Everyday Writing, Emails, Replies, Messages & Personal Notes",
        language="zh",
        register="everyday_human",
        dialogue_min=0.0,
        dialogue_max=0.35,
        recommended_length_min=40,
        recommended_length_max=2500,
        default_packs=("common_zh_quaiwei", "everyday_writing"),
        forbidden_cross_domain_terms=(
            "LOCK-CHR", "[SFX]", "拍下自动发", "系统提示：", "本章完待续",
        ),
        audience_rules=(
            "Sound like a direct human speaking plainly without robotic email sign-offs",
            "Skip forced slide-deck bullet formatting in short everyday messages",
        ),
        lead_track="unified",
    ),
    "open_source_launch": DomainProfile(
        domain_id="open_source_launch",
        display_name="GitHub README, Release Notes, Architecture Docs & Show HN Copy",
        language="en",
        register="oss_launch",
        dialogue_min=0.0,
        dialogue_max=0.10,
        recommended_length_min=120,
        recommended_length_max=4500,
        default_packs=("common_en_humanizer", "open_source_launch"),
        forbidden_cross_domain_terms=(
            "LOCK-CHR", "拍下发货", "全网最低", "震碎",
        ),
        audience_rules=(
            "Lead with concrete problem solved, measured metrics, and copy-pasteable commands",
            "Ban hyped announcement openings, stacked decorative emojis, and middle dots",
        ),
        lead_track="unified",
    ),
}

_ROUTE_KEYWORDS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("open_source_launch", ("show hn", "release notes", "开源发布", "github readme", "open source launch", "open-source readme", "changelog launch")),
    ("everyday_writing", ("写邮件", "回复邮件", "写封邮件", "发邮件", "email", "reply", "日常写字", "日常消息", "朋友圈", "请假条", "道歉信", "感谢信", "everyday writing", "personal email", "daily note", "写信", "便签")),
    ("tech_security_report", ("bug bounty", "vulnerability", "idor", "bola", "cve", "poc", "postmortem", "漏洞", "渗透", "复现步骤", "架构设计", "readme")),
    ("overseas_en_copy", ("landing page", "saas", "pricing page", "hero copy", "english copy", "product hunt", "changelog", "出海", "英文落地页")),
    ("drama_vertical", ("漫剧", "短剧", "分镜", "9:16", "dynamic comic", "storyboard", "ep00")),
    ("short_video_script", ("口播", "短视频", "抖音脚本", "视频号脚本", "b站口播", "3秒钩子", "short video", "tiktok script")),
    ("xhs_cards", ("小红书", "图文卡片", "3:4卡片", "cardkit", "xhs")),
    ("wechat_article", ("公众号", "微信长文", "看一看", "搜一搜", "专栏", "wechat article")),
    ("ecommerce_listing", ("闲鱼", "商品文案", "详情页", "主图文案", "卖家话术", "listing", "sku", "ecommerce")),
    ("novel_female", ("女频", "言情", "虐恋", "be美学", "言情小说", "female fiction")),
    ("novel_male", ("小说", "连载", "男频", "悬疑小说", "奇观", "章纲", "chapter", "novel")),
)


def list_domains() -> List[DomainProfile]:
    return [ _DOMAINS[k] for k in sorted(_DOMAINS.keys()) ]


def get_domain(domain_id: str) -> DomainProfile:
    key = domain_id.strip().lower()
    if key not in _DOMAINS:
        valid = ", ".join(sorted(_DOMAINS.keys()))
        raise KeyError(f"Unknown domain '{domain_id}'. Valid domains: {valid}")
    return _DOMAINS[key]


def route_task(
    prompt_or_text: str,
    *,
    explicit_domain: Optional[str] = None,
    channel: Optional[str] = None,
) -> Dict[str, Any]:
    """Deterministically route any writing/copywriting task to its domain profile."""
    if explicit_domain and explicit_domain.strip():
        prof = get_domain(explicit_domain)
        return {
            "domain_id": prof.domain_id,
            "confidence": 1.0,
            "matched_by": "explicit",
            "profile": prof.to_dict(),
        }

    hay = f"{channel or ''} {prompt_or_text}".lower()
    best_domain = "general_prose_biz"
    best_hits = 0
    matched_terms: List[str] = []
    for dom_id, keywords in _ROUTE_KEYWORDS:
        hits = [kw for kw in keywords if kw in hay]
        if len(hits) > best_hits:
            best_hits = len(hits)
            best_domain = dom_id
            matched_terms = hits

    if best_hits == 0 and channel:
        ch = channel.strip().lower()
        if ch in _DOMAINS:
            best_domain = ch
            best_hits = 1
            matched_terms = [ch]

    prof = _DOMAINS[best_domain]
    confidence = min(1.0, 0.45 + 0.18 * best_hits) if best_hits > 0 else 0.35
    return {
        "domain_id": prof.domain_id,
        "confidence": round(confidence, 2),
        "matched_by": "keyword_match" if best_hits > 0 else "default_fallback",
        "matched_terms": matched_terms,
        "profile": prof.to_dict(),
    }


def check_firewalls_and_blacklist(
    text: str,
    domain_id: str,
    *,
    overlay: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Enforce cross-domain style isolation and machine-local stop-loss blacklists."""
    prof = get_domain(domain_id)
    ov = dict(overlay) if overlay is not None else load_local_overlay()
    findings: List[Dict[str, Any]] = []

    lines = text.splitlines()
    for term in prof.forbidden_cross_domain_terms:
        if term in text:
            line_no = next((idx + 1 for idx, ln in enumerate(lines) if term in ln), 1)
            findings.append(
                {
                    "code": "cross-domain-bleed",
                    "severity": "blocking",
                    "line": line_no,
                    "term": term,
                    "message": f"Domain '{prof.domain_id}' forbids cross-domain artifact or phrasing: {term}",
                }
            )

    domain_overrides = ov.get("domain_overrides", {})
    if isinstance(domain_overrides, Mapping):
        dom_ov = domain_overrides.get(prof.domain_id, {})
        if isinstance(dom_ov, Mapping):
            for term in dom_ov.get("forbidden_terms", ()):
                t = str(term)
                if t and t in text:
                    line_no = next((idx + 1 for idx, ln in enumerate(lines) if t in ln), 1)
                    findings.append(
                        {
                            "code": "overlay-domain-forbidden",
                            "severity": "blocking",
                            "line": line_no,
                            "term": t,
                            "message": f"Local overlay forbids term in '{prof.domain_id}': {t}",
                        }
                    )

    for rule in ov.get("blacklist_rules", ()):
        if not isinstance(rule, Mapping):
            continue
        rid = str(rule.get("id", "blacklist-rule"))
        reason = str(rule.get("reason", "Permanently retired stop-loss item"))
        patterns = rule.get("patterns", ())
        for pat in patterns:
            p_str = str(pat)
            if not p_str:
                continue
            try:
                m = re.search(p_str, text, flags=re.IGNORECASE)
            except re.error:
                m = None
            if m:
                line_no = text[: m.start()].count("\n") + 1
                findings.append(
                    {
                        "code": f"stop-loss-blacklist:{rid}",
                        "severity": "blocking",
                        "line": line_no,
                        "term": m.group(0),
                        "message": f"Matched local stop-loss blacklist [{rid}]: {reason}",
                    }
                )
                break

    passed = not any(f["severity"] == "blocking" for f in findings)
    return {
        "passed": passed,
        "domain_id": prof.domain_id,
        "register": prof.register,
        "findings": findings,
    }
