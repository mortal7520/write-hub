"""Restored everyday writing blueprints (email/reply/decline/apology/update/X-thread) & workflow recipes."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence

from ...kernel.manifest import is_module_enabled

EVERYDAY_INTENTS: Dict[str, Dict[str, Any]] = {
    "email": {
        "label": "Clear Work Email",
        "beats": ["Bottom-line ask or update in sentence 1", "2-3 concrete facts/dates/owners", "Explicit next action & deadline"],
        "anti_patterns": ["Opening with 3 sentences of filler pleasantries", "Burying the ask at the bottom"],
    },
    "reply": {
        "label": "High-Signal Message Reply",
        "beats": ["Direct answer (Yes / No / Conditional)", "Key constraint or reasoning in 1-2 lines", "Next step"],
        "anti_patterns": ["Hedging without answering the actual question"],
    },
    "decline": {
        "label": "Polite Firm Decline",
        "beats": ["Clear, unambiguous decline in line 1", "Brief non-defensive reason (capacity/scope, no over-apologizing)", "Optional alternative or clean close"],
        "anti_patterns": ["Leaving false hope ('maybe later')", "Over-explaining or self-blaming"],
    },
    "apology": {
        "label": "Accountable Apology & Fix",
        "beats": ["Own the exact mistake without 'if you felt' deflection", "Impact acknowledged", "Concrete fix + prevention step + ETA"],
        "anti_patterns": ["Passive voice ('mistakes were made')", "Blaming external factors first"],
    },
    "update": {
        "label": "Status / Exec Update",
        "beats": ["Current state (Green/Amber/Red) + headline metric", "Done since last update", "Blocker / decision needed with named owner"],
        "anti_patterns": ["Activity log without outcome or decision ask"],
    },
    "x_thread": {
        "label": "X / Twitter Technical or Insight Thread",
        "beats": ["Post 1: Non-obvious concrete finding + proof hook (zero hype)", "Posts 2-5: 1 concrete mechanism/evidence per post", "Final post: Trade-offs, honest boundary, and link/takeaway"],
        "anti_patterns": ["'Thread 🧵👇' clickbait without substance", "Unbacked claims without real numbers/steps"],
    },
}

RECIPES: List[Dict[str, Any]] = [
    {"id": "everyday_reply", "domain": "everyday_bilingual", "stages": ["intake", "craft"], "summary": "10-second direct message/email draft + tone & bloat check."},
    {"id": "wechat_deep_article", "domain": "editorial_wechat", "stages": ["intake", "knowledge", "truth", "craft", "publish"], "summary": "Recon gap -> KB anchors -> fact/provenance check -> Wenyan + CF_HTML draftbox."},
    {"id": "x_launch_thread", "domain": "launch_marketing", "stages": ["intake", "truth", "craft", "publish"], "summary": "Grounded metrics -> anti-hype check -> X thread + resvg PNG visual card."},
    {"id": "ecommerce_honest_listing", "domain": "ecommerce_ad", "stages": ["truth", "craft", "publish"], "summary": "CN Ad-Law compliance + provenance boundary (zero false positives on honest disclaimers)."},
    {"id": "academic_paper_audit", "domain": "academic", "stages": ["truth", "craft", "longform", "publish"], "summary": "Live OpenAlex/Crossref retraction + AIGC FP check + multi-file manuscript + Typst/LaTeX."},
    {"id": "tech_rfc_postmortem", "domain": "technical_doc", "stages": ["intake", "truth", "craft", "longform", "publish"], "summary": "PM scope lock / hostile reviewer2 + data-bound metrics + SARIF/rdjsonl CI export."},
    {"id": "web_novel_chapter", "domain": "fiction_novel", "stages": ["longform", "craft"], "summary": "Facts-only Golden-3 / Lorebook / POV firewall / dialogue-exempt prose check (zero mechanical wash)."},
    {"id": "screenplay_to_pdf", "domain": "screenplay_av", "stages": ["longform", "publish"], "summary": "Fountain <-> FDX + colored revision pages + Afterwriting PDF + AV timeline."},
    {"id": "legal_contract_redline", "domain": "legal_patent", "stages": ["craft", "truth", "publish"], "summary": "Negation-aware legal playbook -> native OOXML Track Changes Redline DOCX."},
    {"id": "book_multi_file_build", "domain": "editorial_wechat", "stages": ["knowledge", "longform", "publish"], "summary": "Unbounded manuscript cross-ref/RTM check -> EPUB 3 + Typst PDF."},
]


def compose_everyday_blueprint(
    intent: str,
    *,
    audience: str = "",
    tone: str = "direct",
    facts: Sequence[str] = (),
) -> Dict[str, Any]:
    """Generate a concise structural blueprint for everyday communication (email, reply, decline, apology, update, x_thread)."""
    if not is_module_enabled("stages.intake"):
        return {"ok": True, "status": "detached", "intent": intent}
    key = (intent or "reply").strip().lower()
    spec = EVERYDAY_INTENTS.get(key)
    if spec is None:
        raise ValueError(f"Unknown everyday intent '{intent}'. Choose: {', '.join(EVERYDAY_INTENTS)}")
    clean_facts = [str(f).strip() for f in facts if str(f).strip()]
    skeleton = "\n".join(f"{i}. {b}" for i, b in enumerate(spec["beats"], 1))
    if clean_facts:
        skeleton += "\n\nGrounded facts to include verbatim:\n" + "\n".join(f"- {f}" for f in clean_facts)
    return {
        "ok": True,
        "intent": key,
        "label": spec["label"],
        "audience": audience or "general recipient",
        "tone": tone,
        "beats": list(spec["beats"]),
        "anti_patterns": list(spec["anti_patterns"]),
        "facts": clean_facts,
        "blueprint_markdown": skeleton,
    }


def list_recipes(domain: str = "") -> List[Dict[str, Any]]:
    d = (domain or "").strip().lower()
    if not d:
        return [dict(r) for r in RECIPES]
    return [dict(r) for r in RECIPES if r["domain"] == d]


def get_recipe(recipe_id: str) -> Dict[str, Any]:
    rid = (recipe_id or "").strip().lower()
    for r in RECIPES:
        if r["id"] == rid:
            return dict(r)
    raise KeyError(f"Unknown recipe '{recipe_id}'.")


__all__ = ["EVERYDAY_INTENTS", "RECIPES", "compose_everyday_blueprint", "get_recipe", "list_recipes"]
