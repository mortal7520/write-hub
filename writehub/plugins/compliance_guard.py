"""Ad-law, homophone diversion & QA leak blocker."""

from __future__ import annotations
import re
from typing import Any, Dict, List, Mapping, Optional
from ..kernel.contracts import SCHEMA_VERSION, load_local_overlay
from ..kernel.fast_core import compile_trie_regex, get_ir, mk_fnd

MODULE_MANIFEST = {
    "id": "compliance_guard",
    "slot": "plugin",
    "version": "4.0.0",
    "capabilities": ['compliance_guard:audit'],
    "uses_slots": [],
    "fallback": "skip_in_audit",
}

_RULES = (
    ("adlaw-absolute-claim", "blocking", re.compile(r"(?:国家级|世界级|宇宙级|最高级|最佳|第一品牌|全网最低|全网第一|销量第一|排名第一|史无前例|绝无仅有|前无古人|顶级品质|天花板级|仅此一家|独一无二|第\s*1\s*(?:品牌|名|选择)|(?<![A-Za-z0-9])(?:NO\.?\s*1|TOP\.?\s*1|YYDS)(?![A-Za-z0-9]))", re.I), "Cite tested scope.", None),
    ("adlaw-guarantee-inducement", "blocking", re.compile(r"(?:绝对有效|100%\s*有效|百分百有效|稳赚不赔|包过|免考包过|包治|彻底根治|根治|零风险|闭眼入|假一赔万|不买后悔|当天见效|立竿见影)"), "Remove guaranteed claims.", None),
    ("adlaw-medical-cosmetic-claim", "blocking", re.compile(r"(?:消炎杀菌|排毒养颜|溶脂瘦身|闪电减肥|暴瘦不反弹|一洗白|彻底祛斑|促生发|治疗失眠|调节内分泌)"), "Remove medical efficacy claim.", None),
    ("adlaw-financial-inducement", "blocking", re.compile(r"(?:财富自由|躺赚|零成本暴富|无本万利|保本保息|高收益零风险|日入过万|月入(?:十万|过万))"), "Remove financial inducement.", None),
    ("platform-homophone-diversion", "blocking", re.compile(r"(?:薇\s*信|威\s*信|微\s*[xX]|绿泡泡|某宝|某音|猫狗平台|小红薯私信|小破站私信|私聊暗号|主页简介加|(?<![A-Za-z0-9])(?:加\s*[vV]|[vV]\s*我|[vV][xX]\s*(?:联系|加|详聊))(?![A-Za-z0-9]))"), "Avoid homophone diversion.", None),
    ("adlaw-fake-urgency", "review_required", re.compile(r"(?:错过再等一年|再不抢就没了|最后三分钟抢购|全网限量秒杀)"), "Use real dates/inventory.", None),
    ("platform-engagement-bait", "review_required", re.compile(r"(?:一键三连|一键四连|点赞抽奖|求关注转发|扣\s*1\s*领取|评论区打想要)"), "Use genuine question.", ("xhs_cards", "wechat_article", "short_video_script", "social_microblog")),
    ("internal-draft-qa-leak", "blocking", re.compile(r"(?:内部文案草稿|未获外发(?:或发布)?授权|待补充截图|仅供参考请勿外传|内部评审记录|自查得分|AI生成仅供参考|本轮未创建商品|修订记录[（(]20\d{2})"), "Strip internal review headers.", None),
)
_AIGC_RE = re.compile(r"(?:AI辅助|AI生成|由AI生成|AIGC|人工智能生成|synthetic media|AI-generated)", re.I)
_ZH_COMP_TRIE = compile_trie_regex("国家级|世界级|宇宙级|最高级|最佳|第一品牌|全网最低|全网第一|销量第一|排名第一|史无前例|绝无仅有|前无古人|顶级品质|天花板级|仅此一家|独一无二|绝对有效|百分百有效|稳赚不赔|包过|包治|彻底根治|根治|零风险|闭眼入|假一赔万|不买后悔|当天见效|立竿见影|消炎杀菌|排毒养颜|溶脂瘦身|闪电减肥|暴瘦不反弹|一洗白|彻底祛斑|促生发|治疗失眠|调节内分泌|财富自由|躺赚|零成本暴富|无本万利|保本保息|高收益零风险|日入过万|月入十万|月入过万|绿泡泡|某宝|某音|猫狗平台|小红薯私信|小破站私信|私聊暗号|主页简介加|错过再等一年|再不抢就没了|最后三分钟抢购|全网限量秒杀|一键三连|一键四连|点赞抽奖|求关注转发|评论区打想要|内部文案草稿|未获外发|待补充截图|仅供参考请勿外传|内部评审记录|自查得分|AI生成仅供参考|本轮未创建商品|修订记录".split("|"), flags=0)
_COMM = frozenset({"ecommerce_listing", "wechat_article", "xhs_cards", "short_video_script", "overseas_en_copy", "open_source_launch", "general_prose_biz", "social_microblog", "finance_investment_memo", "drama_vertical", "livestream_podcast", "email_newsletter_crm"})
def check_compliance(text: str, domain_id: str = "ecommerce_listing", context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    ctx, ir = context or {}, get_ir(text, context)
    fnds, cats, is_fic, is_comm, msk = [], [], domain_id in ("novel_male", "novel_female"), domain_id in _COMM, ir.masked
    low = ir.masked_low or text.lower()
    maybe_special = ("有效" in msk or "薇" in msk or "威" in msk or "微" in msk or "加" in msk or "扣" in msk or "第" in msk or "vx" in low or "yyds" in low or (("no" in low or "top" in low) and "1" in msk) or "v我" in low or "v 我" in low)
    if maybe_special or (_ZH_COMP_TRIE is not None and _ZH_COMP_TRIE.search(msk) is not None):
        for rid, sev, pat, sug, alw in _RULES:
            if rid != "internal-draft-qa-leak" and (is_fic or not is_comm):
                continue
            if alw is not None and domain_id not in alw:
                continue
            for m in pat.finditer(msk):
                cats.append(rid)
                fnds.append(mk_fnd(rid, sev, ir.line_at(m.start(), "raw"), f"Compliance violation '{m.group(0)}' ({rid}).", m.group(0), sug))
    has_aigc = bool(_AIGC_RE.search(text)) if ("ai" in low or "人工智能" in text or "synthetic" in low or ctx.get("require_aigc_disclosure")) else False
    if bool(ctx.get("require_aigc_disclosure", False)) and domain_id in ("drama_vertical", "short_video_script") and not has_aigc:
        cats.append("aigc-disclosure-missing")
        fnds.append(mk_fnd("aigc-disclosure-missing", "review_required", 1, "Video/drama needs AIGC disclosure label.", "", "Add explicit AIGC label."))
    if domain_id in ("overseas_en_copy", "open_source_launch", "ecommerce_listing") and (eh := re.search(r"\b(?:10,?000%\s*ROI|0\.0001\s*ms|guaranteed\s+100%|zero-effort\s+riches)\b", ir.masked, re.I)):
        cats.append("en-ftc-ungrounded-claim")
        fnds.append(mk_fnd("en-ftc-ungrounded-claim", "blocking", ir.line_at(eh.start(), "raw"), f"Ungrounded commercial claim '{eh.group(0)}'.", eh.group(0), "Cite benchmarks."))
    ov = ctx.get("overlay") or (load_local_overlay() if ctx.get("load_runtime_overlay", False) else None)
    if isinstance(ov, Mapping):
        for r in ov.get("blacklist_rules", ()):
            if not isinstance(r, Mapping):
                continue
            rid, rsn = str(r.get("id", "blacklist-rule")), str(r.get("reason", "Stop-loss item"))
            for ps in r.get("patterns", ()):
                if not (p := str(ps).strip()):
                    continue
                try:
                    m = re.search(p, text, flags=re.I)
                except re.error:
                    m = None
                if m:
                    cats.append(cd := f"overlay-blacklist:{rid}")
                    fnds.append(mk_fnd(cd, "blocking", ir.line_at(m.start(), "raw"), f"Blacklist [{rid}]: {rsn}", m.group(0)[:60], "Remove retired item."))
                    break
    blk, rev = sum(1 for f in fnds if f["severity"] == "blocking"), sum(1 for f in fnds if f["severity"] == "review_required")
    return {"plugin": "compliance_guard", "schema_version": SCHEMA_VERSION, "domain_id": domain_id, "scope": "fiction_safe" if is_fic else ("commercial_public" if domain_id in _COMM else "script"), "passed": blk == 0, "blocking_count": blk, "review_required_count": rev, "findings": fnds, "metrics": {"checked_rules": len(_RULES), "findings_count": len(fnds), "blocking_count": blk, "review_required_count": rev, "has_aigc_disclosure": has_aigc, "categories_hit": list(dict.fromkeys(cats))}}
audit_compliance = check_compliance
def run_plugin_audit(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    return check_compliance(text, domain_id=domain_id, context=context)
