"""China Ad-Law, homophone traffic-diversion, internal QA leak, and AIGC disclosure compliance guard."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .contracts import SCHEMA_VERSION, load_local_overlay
from .rule_engine import mask_protected_spans

# Compiled rules tuned with boundary guards so legitimate technical versions (e.g., Top 10, V1) never false-trigger.
_AD_LAW_RULES: Tuple[Tuple[str, str, re.Pattern[str], str, Optional[Tuple[str, ...]]], ...] = (
    (
        "adlaw-absolute-claim",
        "blocking",
        re.compile(
            r"(?:国家级|世界级|宇宙级|最高级|最佳|第一品牌|全网最低|全网第一|销量第一|排名第一|"
            r"史无前例|绝无仅有|前无古人|顶级品质|天花板级|仅此一家|独一无二|"
            r"第\s*1\s*(?:品牌|名|选择)|(?<![A-Za-z0-9])(?:NO\.?\s*1|TOP\.?\s*1|YYDS)(?![A-Za-z0-9]))",
            re.IGNORECASE,
        ),
        "Replace absolute superlative or ranking claim with specific tested scope or factual specs.",
        None,
    ),
    (
        "adlaw-guarantee-inducement",
        "blocking",
        re.compile(
            r"(?:绝对有效|100%\s*有效|百分百有效|稳赚不赔|包过|免考包过|包治|彻底根治|根治|"
            r"零风险|闭眼入|假一赔万|不买后悔|当天见效|立竿见影)"
        ),
        "Remove guaranteed outcome or inducement phrasing; describe verifiable behavior and scope limits.",
        None,
    ),
    (
        "adlaw-medical-cosmetic-claim",
        "blocking",
        re.compile(
            r"(?:消炎杀菌|排毒养颜|溶脂瘦身|闪电减肥|暴瘦不反弹|一洗白|彻底祛斑|促生发|治疗失眠|调节内分泌)"
        ),
        "Remove unauthorized medical or cosmetic efficacy phrasing unless backed by statutory filing.",
        None,
    ),
    (
        "adlaw-financial-inducement",
        "blocking",
        re.compile(
            r"(?:财富自由|躺赚|零成本暴富|无本万利|保本保息|高收益零风险|日入过万|月入(?:十万|过万))"
        ),
        "Remove unverified income or financial return inducement phrasing.",
        None,
    ),
    (
        "platform-homophone-diversion",
        "blocking",
        re.compile(
            r"(?:薇\s*信|威\s*信|微\s*[xX]|绿泡泡|某宝|某音|猫狗平台|小红薯私信|小破站私信|私聊暗号|主页简介加|"
            r"(?<![A-Za-z0-9])(?:加\s*[vV]|[vV]\s*我|[vV][xX]\s*(?:联系|加|详聊))(?![A-Za-z0-9]))"
        ),
        "Avoid homophone or split-character off-platform traffic diversion phrases.",
        None,
    ),
    (
        "adlaw-fake-urgency",
        "review_required",
        re.compile(r"(?:错过再等一年|再不抢就没了|最后三分钟抢购|全网限量秒杀)"),
        "Replace artificial scarcity pressure with real schedule dates or fixed inventory notes.",
        None,
    ),
    (
        "platform-engagement-bait",
        "review_required",
        re.compile(r"(?:一键三连|一键四连|点赞抽奖|求关注转发|扣\s*1\s*领取|评论区打想要)"),
        "Replace explicit algorithmic bait with genuine question or bookmark utility.",
        ("xhs_cards", "wechat_article", "short_video_script"),
    ),
    (
        "internal-draft-qa-leak",
        "blocking",
        re.compile(
            r"(?:内部文案草稿|未获外发(?:或发布)?授权|待补充截图|仅供参考请勿外传|内部评审记录|"
            r"自查得分|AI生成仅供参考|本轮未创建商品|修订记录[（(]20\d{2})"
        ),
        "Strip internal review checklists, QA caveats, and draft notices from public-facing copy.",
        None,
    ),
)

_AIGC_DISCLOSURE_RE = re.compile(
    r"(?:AI辅助|AI生成|由AI生成|AIGC|人工智能生成|synthetic media|AI-generated)",
    re.IGNORECASE,
)
_COMMERCIAL_AND_PUBLIC_DOMAINS = frozenset({
    "ecommerce_listing",
    "wechat_article",
    "xhs_cards",
    "short_video_script",
    "overseas_en_copy",
    "open_source_launch",
    "general_prose_biz",
})


def _line_at(text: str, pos: int) -> int:
    return text[: max(0, pos)].count("\n") + 1


def check_compliance(
    text: str,
    domain_id: str = "ecommerce_listing",
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Check copy against public ad-law, obfuscated diversion, internal-leak, overlay, and AIGC rules."""
    ctx = dict(context or {})
    masked = mask_protected_spans(text)
    findings: List[Dict[str, Any]] = []
    categories_hit: List[str] = []

    is_fiction = domain_id in ("novel_male", "novel_female")
    for rule_id, severity, pat, suggestion, allowed_domains in _AD_LAW_RULES:
        if is_fiction and rule_id != "internal-draft-qa-leak":
            # Fiction dialogue/narration may legitimately depict character boasts; always block internal QA leaks.
            continue
        if allowed_domains is not None and domain_id not in allowed_domains:
            continue
        for m in pat.finditer(masked):
            categories_hit.append(rule_id)
            findings.append(
                {
                    "rule_id": rule_id,
                    "severity": severity,
                    "line": _line_at(text, m.start()),
                    "message": f"Compliance violation '{m.group(0)}' detected ({rule_id}).",
                    "excerpt": m.group(0),
                    "suggestion": suggestion,
                }
            )

    has_aigc = bool(_AIGC_DISCLOSURE_RE.search(text))
    require_aigc = bool(ctx.get("require_aigc_disclosure", False))
    if require_aigc and domain_id in ("drama_vertical", "short_video_script") and not has_aigc:
        categories_hit.append("aigc-disclosure-missing")
        findings.append(
            {
                "rule_id": "aigc-disclosure-missing",
                "severity": "review_required",
                "line": 1,
                "message": "Synthetic video/drama distribution requires explicit AIGC disclosure label.",
                "excerpt": "",
                "suggestion": "Include an explicit AIGC generation notice in metadata or end card.",
            }
        )

    if domain_id in ("overseas_en_copy", "open_source_launch", "ecommerce_listing"):
        en_hype = re.search(
            r"\b(?:10,?000%\s*ROI|0\.0001\s*ms|guaranteed\s+100%|zero-effort\s+riches)\b",
            masked,
            re.IGNORECASE,
        )
        if en_hype:
            categories_hit.append("en-ftc-ungrounded-claim")
            findings.append(
                {
                    "rule_id": "en-ftc-ungrounded-claim",
                    "severity": "blocking",
                    "line": _line_at(text, en_hype.start()),
                    "message": f"Ungrounded extreme commercial claim '{en_hype.group(0)}'.",
                    "excerpt": en_hype.group(0),
                    "suggestion": "Replace with measured benchmarks and realistic boundaries.",
                }
            )

    # Optional machine-local stop-loss blacklist injected through context or WRITEHUB_HOME overlay
    overlay = ctx.get("overlay")
    if overlay is None and ctx.get("load_runtime_overlay", False):
        overlay = load_local_overlay()
    if isinstance(overlay, Mapping):
        for rule in overlay.get("blacklist_rules", ()):
            if not isinstance(rule, Mapping):
                continue
            rid = str(rule.get("id", "blacklist-rule"))
            reason = str(rule.get("reason", "Stop-loss retired item"))
            for pat_raw in rule.get("patterns", ()):
                pat_str = str(pat_raw).strip()
                if not pat_str:
                    continue
                try:
                    match = re.search(pat_str, text, flags=re.IGNORECASE)
                except re.error:
                    match = None
                if match:
                    code = f"overlay-blacklist:{rid}"
                    categories_hit.append(code)
                    findings.append(
                        {
                            "rule_id": code,
                            "severity": "blocking",
                            "line": _line_at(text, match.start()),
                            "message": f"Matched runtime stop-loss blacklist [{rid}]: {reason}",
                            "excerpt": match.group(0)[:60],
                            "suggestion": "Remove permanently retired stop-loss topics or product references.",
                        }
                    )
                    break

    blocking_count = sum(1 for f in findings if f["severity"] == "blocking")
    review_count = sum(1 for f in findings if f["severity"] == "review_required")
    return {
        "plugin": "compliance_guard",
        "schema_version": SCHEMA_VERSION,
        "domain_id": domain_id,
        "scope": "fiction_safe" if is_fiction else ("commercial_public" if domain_id in _COMMERCIAL_AND_PUBLIC_DOMAINS else "script"),
        "passed": blocking_count == 0,
        "blocking_count": blocking_count,
        "review_required_count": review_count,
        "findings": findings,
        "metrics": {
            "checked_rules": len(_AD_LAW_RULES),
            "findings_count": len(findings),
            "blocking_count": blocking_count,
            "review_required_count": review_count,
            "has_aigc_disclosure": has_aigc,
            "categories_hit": list(dict.fromkeys(categories_hit)),
        },
    }


audit_compliance = check_compliance


def run_plugin_audit(
    text: str,
    domain_id: str,
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified WriteHub plugin entrypoint for compliance_guard."""
    return check_compliance(text, domain_id=domain_id, context=context)
