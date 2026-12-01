"""24 built-in structured workflows for everyday writing, copywriting, technical reports, and fiction."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

_RECIPES: Tuple[Dict[str, Any], ...] = (
    # Everyday Writing / 写字 (6)
    {"slug": "everyday-quick-reply", "category": "everyday", "domain_id": "everyday_writing", "title": "Direct Workplace / Peer Reply", "summary": "Answer with conclusion first, exact schedule/action, zero apologetic bloat.", "recommended_mode": "balanced"},
    {"slug": "say-no-without-friction", "category": "everyday", "domain_id": "everyday_writing", "title": "Refuse Politely Without Over-Explaining", "summary": "Acknowledge request in one clause, state hard boundary, suggest narrower option.", "recommended_mode": "balanced"},
    {"slug": "rough-notes-to-memo", "category": "everyday", "domain_id": "everyday_writing", "title": "Turn Bullet Notes Into Clean Prose", "summary": "Synthesize scattered bullets into 2-4 factual paragraphs without generic glue.", "recommended_mode": "balanced"},
    {"slug": "en-zh-de-translationese", "category": "everyday", "domain_id": "everyday_writing", "title": "EN->ZH Natural Localization & De-Translationese", "summary": "Break nested '的' chains and empty '进行/予以' nominalizations cleanly.", "recommended_mode": "full"},
    {"slug": "incident-apology-update", "category": "everyday", "domain_id": "everyday_writing", "title": "Own Miss & Ship Verified Fix", "summary": "One-line ownership, verified fix diff, and exact ETA to re-check.", "recommended_mode": "balanced"},
    {"slug": "anchor-wheel-voice-clone", "category": "everyday", "domain_id": "everyday_writing", "title": "Evolve Style From My Real Edits", "summary": "Ingest AnchorWheel sidebar edits and manual diffs into CIPHER verified rules.", "recommended_mode": "voice-match"},
    # Tech & Open-Source (5)
    {"slug": "github-readme-launch", "category": "tech_oss", "domain_id": "open_source_launch", "title": "GitHub README Launch Kit", "summary": "Above-the-fold mechanism, reproducible quickstart, benchmark table, MIT proof.", "recommended_mode": "formal-safe"},
    {"slug": "release-notes-changelog", "category": "tech_oss", "domain_id": "open_source_launch", "title": "Grounded Release Notes", "summary": "Every highlight bound to tested command outputs, zero marketing fuzz.", "recommended_mode": "formal-safe"},
    {"slug": "show-hn-post", "category": "tech_oss", "domain_id": "open_source_launch", "title": "Show HN Empirical Story", "summary": "Concrete problem, architecture trade-off, honest limits, reproducible demo.", "recommended_mode": "balanced"},
    {"slug": "bug-bounty-clinical-report", "category": "tech_oss", "domain_id": "tech_security_report", "title": "Clinical Vulnerability / RFC Report", "summary": "Two-sentence summary, exact request/response repro, zero exaggeration.", "recommended_mode": "formal-safe"},
    {"slug": "rfc-adr-synthesis", "category": "tech_oss", "domain_id": "tech_security_report", "title": "Architecture Decision Record (ADR)", "summary": "Options table, rejected alternatives, blast radius, explicit rollbacks.", "recommended_mode": "formal-safe"},
    # Copywriting & Media (8)
    {"slug": "wechat-empirical-column", "category": "copy_media", "domain_id": "wechat_article", "title": "WeChat Empirical Longform Column", "summary": "Mobile-scannable short paragraphs, grounded proof tables, safe 2026 HTML.", "recommended_mode": "balanced"},
    {"slug": "wechat-friend-chat-viral", "category": "copy_media", "domain_id": "wechat_article", "title": "WeChat Low-Defense Friend-Chat Essay", "summary": "Spoken opening pitfall, empirical debugging log, calm practical close.", "recommended_mode": "full"},
    {"slug": "xhs-5card-visual-deck", "category": "copy_media", "domain_id": "xhs_cards", "title": "Xiaohongshu 3:4 Visual 5-Card Deck", "summary": "<=12-char hook cover, 3 before/after cards, non-spammy scope CTA.", "recommended_mode": "balanced"},
    {"slug": "xianyu-peer-seller-sku", "category": "copy_media", "domain_id": "ecommerce_listing", "title": "Peer Builder Digital SKU Listing", "summary": "Inventory count, OS compatibility, who should skip, delivery terms.", "recommended_mode": "balanced"},
    {"slug": "douyin-3s-spoken-hook", "category": "copy_media", "domain_id": "short_video_script", "title": "Douyin/Reels 3s Hook Spoken Script", "summary": "[Visual | Sec | Spoken] timeline tuned to 180-220 Hanzi/min.", "recommended_mode": "full"},
    {"slug": "saas-landing-seven-sweeps", "category": "copy_media", "domain_id": "overseas_en_copy", "title": "SaaS Landing Page (Seven Sweeps)", "summary": "Pass Competitor Swap Test, strip AI buzzwords, lock metric proof.", "recommended_mode": "balanced"},
    {"slug": "ab-headline-arena", "category": "copy_media", "domain_id": "ecommerce_listing", "title": "Bradley-Terry Multi-Variant Copy Arena", "summary": "Compare 2-8 titles/drafts across fact grounding, anti-slop, and specificity.", "recommended_mode": "balanced"},
    {"slug": "ecommerce-5slide-main-images", "category": "copy_media", "domain_id": "ecommerce_listing", "title": "5-Slide Main Image Visual Copy Plan", "summary": "Plan hero image + comparison + inventory + boundary + fulfillment slides.", "recommended_mode": "balanced"},
    # Narrative & Script (5)
    {"slug": "tomato-serial-chapter", "category": "narrative", "domain_id": "novel_male", "title": "Fast-Paced Serial Chapter (2,200w)", "summary": "2-3 Pressure Units, physical conflict within 300 chars, unresolved hook.", "recommended_mode": "balanced"},
    {"slug": "qidian-worldbuilding-chapter", "category": "narrative", "domain_id": "novel_male", "title": "Structured World-Building Chapter (3,000w)", "summary": "Strict resource/injury canon tracking, smart opponent agency.", "recommended_mode": "balanced"},
    {"slug": "female-angst-restraint-scene", "category": "narrative", "domain_id": "novel_female", "title": "Restrained Emotional Fiction Scene", "summary": "Close FID sensory objects, zero melodramatic clichés, earned rupture.", "recommended_mode": "balanced"},
    {"slug": "vertical-drama-9x16-episode", "category": "narrative", "domain_id": "drama_vertical", "title": "9:16 Vertical Micro-Drama Episode", "summary": "3s frame-one hook, shootable micro-acting, <=30% VO cap.", "recommended_mode": "balanced"},
    {"slug": "three-layer-story-deslop", "category": "narrative", "domain_id": "novel_male", "title": "3-Layer Narrative Deslop Pass", "summary": "Audit expression, pacing, and story causality without flattening cadence.", "recommended_mode": "subtle"},
)


def list_recipes(*, category: Optional[str] = None, domain_id: Optional[str] = None) -> List[Dict[str, Any]]:
    items = list(_RECIPES)
    if category:
        items = [r for r in items if r["category"] == category.strip().lower()]
    if domain_id:
        items = [r for r in items if r["domain_id"] == domain_id.strip().lower()]
    return [dict(r) for r in items]


def get_recipe(slug: str) -> Optional[Dict[str, Any]]:
    key = slug.strip().lower()
    for r in _RECIPES:
        if r["slug"] == key:
            return dict(r)
    return None


def search_recipes(query: str) -> List[Dict[str, Any]]:
    q = query.strip().lower()
    if not q:
        return list_recipes()
    hits: List[Dict[str, Any]] = []
    for r in _RECIPES:
        hay = f"{r['slug']} {r['category']} {r['domain_id']} {r['title']} {r['summary']}".lower()
        if q in hay:
            hits.append(dict(r))
    return hits


__all__ = ["get_recipe", "list_recipes", "search_recipes"]
