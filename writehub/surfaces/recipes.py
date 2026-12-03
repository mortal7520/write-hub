"""Catalog of 40 built-in writing workflow recipes across 32 domains."""

from __future__ import annotations
from typing import Any, Dict, List, Optional

MODULE_MANIFEST = {
    "id": "recipes",
    "slot": "surface",
    "version": "4.0.0",
    "capabilities": ['surface:list_recipes', 'surface:search_recipes'],
    "uses_slots": [],
    "fallback": "empty_list",
}

_RECIPE_TEXT = """
everyday-quick-reply|everyday|everyday_writing|Direct Peer/Work Reply|Conclusion first, exact schedule, zero apologetic bloat.|balanced
say-no-without-friction|everyday|everyday_writing|Refuse Politely Without Friction|Concise ack, hard boundary, narrower alternative.|balanced
rough-notes-to-memo|everyday|everyday_writing|Turn Notes Into Clean Prose|Group scattered bullets into 2-4 crisp factual paragraphs.|balanced
en-zh-de-translationese|everyday|everyday_writing|EN->ZH Natural Localization|Break nested '的' chains and empty '进行/予以' padding.|full
incident-apology-update|everyday|everyday_writing|Own Miss & Ship Verified Fix|One-line ownership, verified fix diff & exact ETA.|balanced
anchor-wheel-voice-clone|everyday|everyday_writing|Evolve Style From Real Edits|Ingest AnchorWheel sidebar edits into CIPHER rules.|voice-match
github-readme-launch|tech_oss|open_source_launch|GitHub README Launch Kit|Mechanism, reproducible quickstart, benchmarks, MIT.|formal-safe
release-notes-changelog|tech_oss|open_source_launch|Grounded Release Notes|Highlights bound to tested command outputs, zero hype.|formal-safe
show-hn-post|tech_oss|open_source_launch|Show HN Empirical Story|Concrete problem, architecture trade-off, honest limits.|balanced
bug-bounty-clinical-report|tech_oss|tech_security_report|Clinical Security / RFC Report|Two-sentence summary, exact request/response repro.|formal-safe
rfc-adr-synthesis|tech_oss|tech_security_report|Architecture Decision Record|Options table, rejected alternatives, blast radius.|formal-safe
api-runbook-contract|tech_oss|api_developer_docs|API Reference & Agent SKILL|Auth contract, typed errors, runnable curl & invariants.|formal-safe
sci-latex-imrad-paper|academic_ip|academic_paper|SCI/ACL/IEEE LaTeX Manuscript|CARS intro, IMRaD evaluation & \\cite/BibTeX verification.|formal-safe
zh-core-journal-thesis|academic_ip|academic_thesis_zh|中文核心期刊/硕博学位论文|四要素摘要、GB/T 7714 引文闭环与图表现序核查。|formal-safe
nsfc-grant-proposal|academic_ip|academic_thesis_zh|国家自然基金 / 立项标书|科学问题属性、技术路线闭环与量化考核指标。|formal-safe
reviewer-rebuttal-letter|academic_ip|peer_review_rebuttal|Point-by-Point Author Rebuttal|Calm Q&A matrix pinned to Section/Line/Table diffs.|formal-safe
patent-claims-antecedent|academic_ip|patent_ip_spec|Patent Claims & Antecedent Guard|Strict '所述'/'said' antecedent check across claims.|formal-safe
worked-courseware-handout|academic_ip|edu_courseware|Pedagogical Lecture Handout|Objective->intuition->worked example->rubric.|balanced
gbt9704-official-notice|biz_gov_med_l10n|gov_official|GB/T 9704 Official Notice|4-level hierarchy 一/(一)/1./(1) with norm date & owners.|formal-safe
commercial-contract-review|biz_gov_med_l10n|legal_contract|Contract / ToS Normative Polish|Binding actor/modal, cure window & governing law.|formal-safe
investment-diligence-memo|biz_gov_med_l10n|finance_investment_memo|Investment Diligence Memo|Evidence-locked multiples & explicit downside risks.|formal-safe
star-xyz-resume-review|biz_gov_med_l10n|career_resume|Google XYZ Resume Review|Quantified scope & delta grounded in verified systems.|balanced
crisis-accountable-statement|biz_gov_med_l10n|crisis_pr_support|Accountable Crisis Statement|Root cause, impact window, shipped fix & user remedy.|formal-safe
clinical-patient-guide|biz_gov_med_l10n|medical_clinical|Clinical Summary & Patient Guide|Plain readability + strict dosing & supervision notice.|formal-safe
news-5w1h-dispatch|biz_gov_med_l10n|news_journalism|Inverted-Pyramid 5W1H Dispatch|Dated attributed lead in <=2 paras without intrusion.|formal-safe
bilingual-l10n-qa|biz_gov_med_l10n|bilingual_localization|EN<->ZH Localization & QA|100% {var}/{{icu}}/%s symmetry & natural idioms.|balanced
system-prompt-audit|biz_gov_med_l10n|prompt_agent_spec|Agent System Prompt Check|Deterministic tool contracts with zero conflicting rules.|formal-safe
wechat-empirical-column|copy_media|wechat_article|WeChat Empirical Longform|Mobile-scannable blocks, proof tables & safe inline HTML.|balanced
wechat-friend-chat-viral|copy_media|wechat_article|WeChat Low-Defense Friend Essay|Spoken pitfall open, debug log & calm practical close.|full
xhs-5card-visual-deck|copy_media|xhs_cards|Xiaohongshu 3:4 5-Card Deck|<=12-char cover, 3 before/after cards & clean CTA.|balanced
xianyu-peer-seller-sku|copy_media|ecommerce_listing|Peer Builder Digital SKU Copy|Inventory count, OS scope, non-fit list & delivery terms.|balanced
douyin-3s-spoken-hook|copy_media|short_video_script|Douyin/Reels 3s Hook + SRT|[Visual ¦ Sec ¦ Spoken] timeline at 180-220 Hanzi/min + .srt.|full
saas-landing-seven-sweeps|copy_media|overseas_en_copy|SaaS Landing (Seven Sweeps)|Pass Competitor Swap Test & lock measured proof.|balanced
ab-headline-arena|copy_media|ecommerce_listing|Bradley-Terry Copy Arena|Compare 2-16 drafts via Bradley-Terry & CRO gate.|balanced
x-thread-and-newsletter|copy_media|social_microblog|X/Weibo Thread & Newsletter|Sharp thesis in line 1, <=3 tags & concrete close.|balanced
tomato-serial-chapter|narrative|novel_male|Fast-Paced Serial Chapter|2-3 Pressure Units, friction in 300 chars, open hook.|balanced
qidian-worldbuilding-chapter|narrative|novel_male|World-Building Chapter (3k words)|Canon resource/injury tracking & smart antagonist.|balanced
female-angst-restraint-scene|narrative|novel_female|Restrained Emotional Scene|Close FID sensory objects, zero melodrama tropes.|balanced
vertical-drama-9x16-episode|narrative|drama_vertical|9:16 Vertical Micro-Drama|3s frame-one hook, shootable cues & <=30% VO cap.|balanced
stage-screenplay-and-live|narrative|screenplay_stage|Screenplay & Livestream Cue Sheet|INT./EXT. blocking or timed Q&A cue blocks.|balanced
""".strip().splitlines()
_RECIPES = tuple({"slug": r[0], "category": r[1], "domain_id": r[2], "title": r[3], "summary": r[4], "recommended_mode": r[5]} for ln in _RECIPE_TEXT for r in ([x.replace("¦", "|") for x in ln.split("|")],))
def list_recipes(*, category: Optional[str] = None, domain_id: Optional[str] = None) -> List[Dict[str, Any]]:
    c, d = (category or "").strip().lower(), (domain_id or "").strip().lower()
    return [dict(r) for r in _RECIPES if (not c or r["category"] == c) and (not d or r["domain_id"] == d)]
def get_recipe(slug: str) -> Optional[Dict[str, Any]]:
    k = slug.strip().lower()
    return next((dict(r) for r in _RECIPES if r["slug"] == k), None)
def search_recipes(query: str) -> List[Dict[str, Any]]:
    q = query.strip().lower()
    return list_recipes() if not q else [dict(r) for r in _RECIPES if q in f"{r['slug']} {r['category']} {r['domain_id']} {r['title']} {r['summary']}".lower()]
__all__ = ["get_recipe", "list_recipes", "search_recipes"]
