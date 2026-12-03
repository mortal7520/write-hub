"""MCP 2025-11-25 prompts/list & prompts/get builder exposing all 40 domain-native recipes."""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional

from ..kernel.registry import get_domain
from .recipes import get_recipe, list_recipes

FAMILY_SOUL_GUIDES: Dict[str, str] = {
    "narrative_everyday": (
        "爽感/张力与活人感第一：写小说聚焦利益/情绪预期差、带潜台词的活人对白与单句重锤断章，严禁写成大纲汇报腔或按清单凑字数；"
        "写日常消息开门见山说事，禁空转冒号列表与客服套话。"
    ),
    "media_commerce": (
        "一手偏见与真实信任锚点第一：按「见→感→思→行」自然推进，带真实取舍与使用边界；"
        "严禁「有以下几种情况：」空转列表、段首零回指空评及编造个人经历。"
    ),
    "av_spoken": (
        "前3秒抓手与真人口语呼吸第一：允许短促残句、自然语气词与打断，严禁角色同腔念书面申论稿或旁白总结中心思想。"
    ),
    "tech_dev": (
        "可复现硬核证据与诚实取舍第一：两行讲清解决的具体瓶颈，紧接实测命令/延迟对比与不适用场景，保留精准技术术语。"
    ),
    "academic_ip": (
        "信息守恒、论断强度精确与引文零幻觉第一：尊重规范学术被动句与术语，严禁编造数据/引文或擅自拔高因果强度。"
    ),
    "biz_gov_legal": (
        "结论前置（BLUF）、权责时限闭环与文体规范第一：尊重公文/法务层级编号，删除无数字支撑的空转表态套话。"
    ),
    "med_edu_l10n": (
        "安全红线与事实零编造第一：严禁删改剂量单位、❌否定警示与就医兜底提示，严禁编造病例；本地化确保100%占位符对称。"
    ),
}


def list_mcp_prompts() -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for rec in list_recipes():
        out.append({
            "name": rec["slug"],
            "description": f"[{rec['domain_id']}] {rec['title']}: {rec['summary']}",
            "arguments": [
                {"name": "topic", "description": "Primary topic, scene, or task objective", "required": True},
                {"name": "evidence", "description": "Optional verified facts, metrics, or source material", "required": False},
                {"name": "audience", "description": "Optional target reader or recipient", "required": False},
            ],
        })
    return out


def get_mcp_prompt(name: str, arguments: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    rec = get_recipe(name)
    if rec is None:
        raise KeyError(f"Unknown MCP prompt recipe: {name}")
    args = dict(arguments or {})
    topic = str(args.get("topic") or args.get("prompt") or rec["title"]).strip()
    evidence = str(args.get("evidence") or "").strip()
    audience = str(args.get("audience") or "domain-native reader").strip()
    prof = get_domain(rec["domain_id"])
    soul = FAMILY_SOUL_GUIDES.get(prof.family, FAMILY_SOUL_GUIDES["tech_dev"])
    text = (
        f"# WriteHub Recipe: {rec['title']} (`{rec['slug']}`)\n"
        f"- Target Domain: `{prof.domain_id}` ({prof.display_name}, register=`{prof.register}`)\n"
        f"- Audience: {audience}\n"
        f"- Topic / Objective: {topic}\n"
        f"- Workflow Focus: {rec['summary']}\n"
        f"- Domain-Native Principle: {soul}\n"
        + (f"- Verified Material (Information Conservation — do not invent beyond this):\n{evidence}\n" if evidence else "- Material Rule: Use only real facts; mark missing empirical numbers for author confirmation rather than fabricating.\n")
        + f"- Polish Mode After Draft: `{rec['recommended_mode']}`\n"
    )
    return {
        "description": f"{rec['title']} ({prof.domain_id})",
        "messages": [
            {
                "role": "user",
                "content": {"type": "text", "text": text},
            }
        ],
    }


__all__ = ["FAMILY_SOUL_GUIDES", "get_mcp_prompt", "list_mcp_prompts"]
