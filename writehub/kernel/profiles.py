"""12 orthogonal writing profiles replacing 32 overlapping v6 dictionaries, plus machine-local overlay merge."""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional

from .manifest import load_overlay

PROFILES: Dict[str, Dict[str, Any]] = {
    "technical_doc": {
        "id": "technical_doc",
        "label": "Technical Docs / Postmortem / RFC",
        "formal": True,
        "use_harper": True,
        "use_vale": True,
        "cn_gates": ["ai_tells", "claude_list", "buzzword_soft"],
        "strict_evidence": True,
        "polish_mode": "formal-safe",
    },
    "academic": {
        "id": "academic",
        "label": "Academic Paper / Thesis (EN & ZH)",
        "formal": True,
        "use_harper": True,
        "use_vale": True,
        "cn_gates": ["ai_tells", "aigc_fp"],
        "strict_evidence": True,
        "polish_mode": "formal-safe",
    },
    "editorial_wechat": {
        "id": "editorial_wechat",
        "label": "Longform Essay / WeChat / Newsletter",
        "formal": False,
        "use_harper": True,
        "use_vale": True,
        "cn_gates": ["ai_tells", "claude_list", "buzzword_strict"],
        "strict_evidence": False,
        "polish_mode": "balanced",
    },
    "launch_marketing": {
        "id": "launch_marketing",
        "label": "Open-Source Launch / Product Copy",
        "formal": False,
        "use_harper": True,
        "use_vale": True,
        "cn_gates": ["ai_tells", "en_hype", "buzzword_strict"],
        "strict_evidence": False,
        "polish_mode": "balanced",
    },
    "ecommerce_ad": {
        "id": "ecommerce_ad",
        "label": "E-Commerce Listing / CN Ad-Law Guard",
        "formal": False,
        "use_harper": False,
        "use_vale": False,
        "cn_gates": ["ai_tells", "cn_ad_law"],
        "strict_evidence": False,
        "polish_mode": "balanced",
    },
    "medical_clinical": {
        "id": "medical_clinical",
        "label": "Medical / Clinical / ISMP Safety",
        "formal": True,
        "use_harper": True,
        "use_vale": True,
        "cn_gates": ["ai_tells", "medical_ismp"],
        "strict_evidence": True,
        "polish_mode": "formal-safe",
    },
    "gov_official": {
        "id": "gov_official",
        "label": "GB/T 9704 Official Document",
        "formal": True,
        "use_harper": False,
        "use_vale": False,
        "cn_gates": ["ai_tells"],
        "strict_evidence": True,
        "polish_mode": "formal-safe",
    },
    "legal_patent": {
        "id": "legal_patent",
        "label": "Legal Contract / Patent Spec",
        "formal": True,
        "use_harper": True,
        "use_vale": False,
        "cn_gates": ["ai_tells"],
        "strict_evidence": True,
        "polish_mode": "formal-safe",
    },
    "business_memo": {
        "id": "business_memo",
        "label": "Executive Memo / PR-FAQ / PRD / Deck",
        "formal": True,
        "use_harper": True,
        "use_vale": True,
        "cn_gates": ["ai_tells", "claude_list", "buzzword_strict"],
        "strict_evidence": False,
        "polish_mode": "balanced",
    },
    "fiction_novel": {
        "id": "fiction_novel",
        "label": "Fiction / Web Novel (Qidian / Fanqie)",
        "formal": False,
        "use_harper": False,
        "use_vale": False,
        "cn_gates": ["ai_tells", "novel_cliche"],
        "strict_evidence": False,
        "polish_mode": "subtle",
    },
    "screenplay_av": {
        "id": "screenplay_av",
        "label": "Fountain Screenplay / Video Script",
        "formal": False,
        "use_harper": True,
        "use_vale": False,
        "cn_gates": ["ai_tells"],
        "strict_evidence": False,
        "polish_mode": "subtle",
    },
    "everyday_bilingual": {
        "id": "everyday_bilingual",
        "label": "Everyday Writing & Bilingual Localization",
        "formal": False,
        "use_harper": True,
        "use_vale": True,
        "cn_gates": ["ai_tells", "claude_list"],
        "strict_evidence": False,
        "polish_mode": "balanced",
    },
}

# Clean domain alias mapping so eval fixtures and callers work seamlessly without bloat.
DOMAIN_ALIASES: Dict[str, str] = {
    "tech_security_report": "technical_doc",
    "api_docs": "technical_doc",
    "academic_paper": "academic",
    "academic_thesis_zh": "academic",
    "wechat_article": "editorial_wechat",
    "zhihu_deep": "editorial_wechat",
    "newsletter": "editorial_wechat",
    "open_source_launch": "launch_marketing",
    "landing_page": "launch_marketing",
    "ecommerce_listing": "ecommerce_ad",
    "xiaohongshu_note": "ecommerce_ad",
    "medical_clinical": "medical_clinical",
    "gov_official": "gov_official",
    "patent_ip_spec": "legal_patent",
    "legal_contract": "legal_patent",
    "general_prose_biz": "business_memo",
    "prd_spec": "business_memo",
    "novel_male": "fiction_novel",
    "novel_female": "fiction_novel",
    "screenplay": "screenplay_av",
    "everyday_writing": "everyday_bilingual",
    "bilingual_localization": "everyday_bilingual",
}


def resolve_profile(domain_or_profile: str = "everyday_bilingual") -> Dict[str, Any]:
    """Resolve a profile ID or domain alias, merging any machine-local overlay overrides."""
    raw = (domain_or_profile or "everyday_bilingual").strip().lower()
    pid = raw if raw in PROFILES else DOMAIN_ALIASES.get(raw, "everyday_bilingual")
    prof = dict(PROFILES[pid])
    prof["requested_domain"] = raw
    ov = load_overlay()
    ov_profs = ov.get("domain_overrides") or ov.get("profiles") or ov.get("domains") or {}
    if isinstance(ov_profs, Mapping):
        extra = ov_profs.get(raw) or ov_profs.get(pid)
        if isinstance(extra, Mapping):
            prof["overlay_applied"] = True
            prof["overlay_rules"] = dict(extra)
    return prof


def list_profiles() -> List[Dict[str, Any]]:
    return [
        {"id": k, "label": v["label"], "formal": v["formal"], "polish_mode": v["polish_mode"]}
        for k, v in PROFILES.items()
    ]


__all__ = ["DOMAIN_ALIASES", "PROFILES", "list_profiles", "resolve_profile"]
