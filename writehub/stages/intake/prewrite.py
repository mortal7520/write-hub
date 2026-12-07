"""Evidence-grounded prewrite planner: combines task prompt, KB/recon findings & domain-specific Socratic questions."""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence

from ...kernel.manifest import is_module_enabled
from ...kernel.profiles import resolve_profile

_DOMAIN_SOCRATIC: Dict[str, List[Dict[str, Any]]] = {
    "fiction": [
        {"perspective": "Reader Hook & Tension", "questions": ["前 300 字内主角面临的直接处境反差或利益受损是什么？", "这一章结束时读者必须翻下一页的具体悬念是什么？"]},
        {"perspective": "Character Motivation", "questions": ["主角此刻的真实私心或短板是什么，而非口号式动机？", "反派/对手为什么觉得自己完全占理？"]},
        {"perspective": "Sensory & Subtext", "questions": ["哪一处情绪可以用具体动作或物件细节落笔，而不是直接解释主题？"]},
    ],
    "academic_tech": [
        {"perspective": "Primary Practitioner", "questions": ["待解决的具体系统瓶颈或失败复现条件是什么？", "最强基线是谁，实测对照口径与环境是否一致？"]},
        {"perspective": "Hostile Reviewer #2", "questions": ["哪个消融实验能证明收益来自你的核心改动而不是附带变化？", "在什么边界或数据规模下该方法会失效？"]},
        {"perspective": "Reproducibility & Deployment", "questions": ["读者照着步骤跑通需要哪些确定前提与可验证验收标准？"]},
    ],
    "commerce_editorial": [
        {"perspective": "Skeptical Reader / Buyer", "questions": ["市面上同类文章/产品已经讲烂了什么，你切入的真实信息差在哪？", "你手里有哪些一手实测数据、踩坑细节或交付边界能证明不是空话？"]},
        {"perspective": "Objection & Risk", "questions": ["谁**不适合**用这个方案，诚实说清边界会不会反而增加信任？", "读完之后读者 5 分钟内能落地的唯一核心动作是什么？"]},
        {"perspective": "Decision Clarity", "questions": ["如果被 AI 摘要成 3 句话，哪条限定前提绝对不能被裁掉？"]},
    ],
}


def _family(profile_id: str) -> str:
    if profile_id in ("fiction_novel", "screenplay_av"):
        return "fiction"
    if profile_id in ("academic", "technical_doc", "medical_clinical", "legal_patent"):
        return "academic_tech"
    return "commerce_editorial"


def build_prewrite_plan(
    topic: str,
    *,
    domain_id: str = "everyday_bilingual",
    assignment_prompt: str = "",
    evidence_snippets: Sequence[str] = (),
    recon_summary: Optional[Mapping[str, Any]] = None,
    target_words: Optional[int] = None,
    perspectives: int = 3,
) -> Dict[str, Any]:
    """Build a grounded prewrite plan anchored on real evidence snippets, recon gaps & Socratic questions (no dead word quotas)."""
    if not is_module_enabled("stages.intake"):
        return {"ok": True, "status": "detached", "topic": topic, "sections": []}

    t = (topic or "Untitled Topic").strip()
    prof = resolve_profile(domain_id)
    fam = _family(prof["id"])
    bank = _DOMAIN_SOCRATIC[fam]
    chosen = bank[: max(1, min(len(bank), int(perspectives)))]
    ev_list = [str(e).strip() for e in evidence_snippets if str(e).strip()]

    sections: List[Dict[str, Any]] = []
    if fam == "fiction":
        specs = [
            ("1. Scene Grounding & Anomaly", "Anchor place, character stake, and one concrete detail anomaly."),
            ("2. Escalation & Friction", "Push conflict through dialogue subtext and irreversible choice."),
            ("3. Turn & Hook", "Shift scene value charge and leave an unresolved next-beat pull."),
        ]
    elif fam == "academic_tech":
        specs = [
            ("1. Problem Statement & Baseline", f"[RETRIEVE: reproducible baseline metrics and failure case for {t}]"),
            ("2. Core Mechanism & Grounded Evidence", f"[RETRIEVE: measured numbers and architecture evidence for {t}]"),
            ("3. Ablation, Trade-Offs & Scope Boundaries", f"[REASON: explicit failure modes, cost, and counter-arguments for {t}]"),
            ("4. Verification & Reproducibility", f"[REASON: executable acceptance checks for {t}]"),
        ]
    else:
        specs = [
            ("1. Reader Situation & Information Gap", f"[RETRIEVE: concrete reader pain point and market gap for {t}]"),
            ("2. First-Hand Proof & Mechanism", f"[RETRIEVE: verified numbers, screenshots, or delivery boundaries for {t}]"),
            ("3. Honest Caveats & Objection Handling", f"[REASON: who this is NOT for and critical caveats for {t}]"),
            ("4. Concrete Next Step", f"[REASON: single verifiable action for {t}]"),
        ]

    tw = int(target_words) if (target_words is not None and int(target_words) > 0) else None
    per_sec = round(tw / len(specs)) if tw else None
    for idx, (heading, guidance) in enumerate(specs):
        sec: Dict[str, Any] = {"heading": heading, "guidance": guidance}
        if per_sec is not None:
            sec["suggested_words"] = per_sec
        if idx < len(ev_list):
            sec["grounded_evidence"] = ev_list[idx]
        sections.append(sec)

    md_parts = [f"# {t}"]
    if assignment_prompt.strip():
        md_parts.append(f"> **Assignment Boundary (Goal, NOT Proven Evidence)**: {assignment_prompt.strip()}")
    if ev_list:
        md_parts.append("## Grounded Evidence Available\n\n" + "\n".join(f"- {e}" for e in ev_list))
    for s in sections:
        hdr = f"## {s['heading']}" + (f" (~{s['suggested_words']} words)" if s.get("suggested_words") else "")
        body = s["guidance"]
        if s.get("grounded_evidence"):
            body += f"\n\nGrounded note: {s['grounded_evidence']}"
        md_parts.append(f"{hdr}\n\n{body}")

    out: Dict[str, Any] = {
        "ok": True,
        "topic": t,
        "profile_id": prof["id"],
        "grounded_evidence_count": len(ev_list),
        "perspectives": chosen,
        "sections": sections,
        "outline_markdown": "\n\n".join(md_parts) + "\n",
    }
    if tw is not None:
        out["target_words"] = tw
    if recon_summary:
        out["recon_calibration"] = dict(recon_summary)
    return out


__all__ = ["build_prewrite_plan"]
