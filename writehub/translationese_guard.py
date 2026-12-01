"""Bilingual anti-translationese and over-defensive writing guard with formal register exemptions."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Set

from .contracts import SCHEMA_VERSION
from .registry import get_domain
from .rule_engine import mask_protected_spans, strip_frontmatter

# Continuous >=3 '的'-modifier chain where each chunk exceeds 6 Hanzi.
_DE_CHAIN_3_RE = re.compile(
    r"([\u4e00-\u9fff]{7,})的([\u4e00-\u9fff]{7,})的([\u4e00-\u9fff]{4,})"
)
_COMPOUND_TECH_ALLOW: Set[str] = {
    "的安全边界",
    "的可用性",
    "的高可用",
    "的可观测性",
    "的可维护性",
    "的稳定性",
}

_REDUCIBLE_NOMINAL_RE = re.compile(
    r"(进行|予以|加以)了?([\u4e00-\u9fff]{2,6})(?:的?(?:处理|操作|探讨|剖析|分析))?"
)
_SAFE_FORMAL_VERB_PHRASES: Set[str] = {
    "进行安全评估",
    "进行评估",
    "予以处置",
    "进行取证",
    "进行单元测试",
    "进行回归测试",
    "进行脱敏",
    "予以驳回",
    "加以区分",
}

_DOUBLE_PASSIVE_RE = re.compile(r"被[^，。！？\n]{1,18}所[\u4e00-\u9fff]{1,6}")
_PRONOUN_PLURAL_RE = re.compile(r"(?:他们|她们|它们)")
_OVER_DEFENSIVE_ZH_RE = re.compile(
    r"(?:需要(?:特别)?(?:说明|强调|指出)的是[^。！？\n]{0,24}(?:并不|并非|不能)|"
    r"当然[^，。！？\n]{0,10}(?:并不意味着|不能一概而论)|"
    r"(?:不要误会|请勿误解)[，,]?我并不是说)"
)
_OVER_DEFENSIVE_EN_RE = re.compile(
    r"\b(?:it is important to note that this does not|"
    r"results may vary depending on|"
    r"don't get me wrong,\s*i(?:'m| am) not saying|"
    r"while this is true,\s*it should be noted that)\b",
    re.IGNORECASE,
)


def _line_at(text: str, pos: int) -> int:
    return text[: max(0, pos)].count("\n") + 1


def audit_translationese(
    text: str,
    domain_id: str = "general_prose_biz",
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Detect Europeanized translationese and over-defensive self-disclaimers."""
    _ = context
    prof = get_domain(domain_id)
    clean = strip_frontmatter(mask_protected_spans(text))
    findings: List[Dict[str, Any]] = []

    is_formal_or_tech = prof.register in ("formal_prose", "en_clinical")
    hanzi_count = len(re.findall(r"[\u4e00-\u9fff]", clean))
    scale_1k = max(1.0, hanzi_count / 1000.0)

    # 1. Stacked 3+ chunk '的' modifier chains (>6 Hanzi per chunk), exempting tech compound terms
    de_chain_hits = 0
    for m in _DE_CHAIN_3_RE.finditer(clean):
        span = m.group(0)
        if any(span.endswith(sfx) for sfx in _COMPOUND_TECH_ALLOW):
            continue
        de_chain_hits += 1
        if de_chain_hits == 1:
            findings.append(
                {
                    "rule_id": "translationese-de-chain",
                    "severity": "review_required" if not is_formal_or_tech else "advisory",
                    "line": _line_at(clean, m.start()),
                    "message": "Long stacked '的' modifier chain reads like Europeanized translationese.",
                    "excerpt": span[:64],
                    "suggestion": "Split long pre-modifiers into short subject-verb clauses in chronological order.",
                }
            )

    # 2. Reducible light-verb nominalizations (进行/予以 + verb) unless whitelisted or formal register
    nom_hits = 0
    if not is_formal_or_tech:
        for m in _REDUCIBLE_NOMINAL_RE.finditer(clean):
            phrase = m.group(0)
            if any(phrase.startswith(ok) or ok in phrase for ok in _SAFE_FORMAL_VERB_PHRASES):
                continue
            nom_hits += 1
            if nom_hits == 1:
                findings.append(
                    {
                        "rule_id": "translationese-light-verb-pad",
                        "severity": "advisory",
                        "line": _line_at(clean, m.start()),
                        "message": f"Reducible light-verb nominalization '{phrase}' weakens direct verb force.",
                        "excerpt": phrase,
                        "suggestion": f"Use direct active verb '{m.group(2)}' instead of '{m.group(1)}...'.",
                    }
                )

    # 3. Double passive marker '被...所'
    dp_hits = list(_DOUBLE_PASSIVE_RE.finditer(clean))
    if dp_hits:
        findings.append(
            {
                "rule_id": "translationese-double-passive",
                "severity": "review_required",
                "line": _line_at(clean, dp_hits[0].start()),
                "message": "Calque double passive ('被...所') detected.",
                "excerpt": dp_hits[0].group(0)[:60],
                "suggestion": "Rewrite in active voice or drop redundant '所'.",
            }
        )

    # 4. Excessive plural pronoun repetition in >=180 Hanzi prose
    pronouns = list(_PRONOUN_PLURAL_RE.finditer(clean))
    pronoun_per_1k = round(len(pronouns) / scale_1k, 2)
    if hanzi_count >= 180 and pronoun_per_1k > 28.0:
        findings.append(
            {
                "rule_id": "translationese-pronoun-bloat",
                "severity": "advisory",
                "line": _line_at(clean, pronouns[0].start()),
                "message": f"Over-explicit plural pronoun frequency ({pronoun_per_1k}/1k Hanzi).",
                "excerpt": pronouns[0].group(0),
                "suggestion": "Omit redundant pronouns when subject continuity is clear from context.",
            }
        )

    # 5. Over-defensive writing (arXiv:2610.36717): claim-then-disclaim hedging
    def_zh = list(_OVER_DEFENSIVE_ZH_RE.finditer(clean))
    def_en = list(_OVER_DEFENSIVE_EN_RE.finditer(clean))
    defensive_total = len(def_zh) + len(def_en)
    if def_zh or def_en:
        first_m = def_zh[0] if def_zh else def_en[0]
        findings.append(
            {
                "rule_id": "over-defensive-disclaimer",
                "severity": "review_required" if defensive_total >= 2 else "advisory",
                "line": _line_at(clean, first_m.start()),
                "message": "Over-defensive claim-then-disclaim hedging weakens reader-facing conviction.",
                "excerpt": first_m.group(0)[:72],
                "suggestion": "State the exact scope/boundary up front instead of self-canceling after every claim.",
            }
        )

    passed = not any(f["severity"] == "blocking" for f in findings)
    return {
        "schema_version": SCHEMA_VERSION,
        "plugin": "translationese_guard",
        "passed": passed,
        "findings": findings,
        "metrics": {
            "de_chain_hits": de_chain_hits,
            "reducible_nominalizations": nom_hits,
            "double_passive_hits": len(dp_hits),
            "pronoun_per_1k": pronoun_per_1k,
            "defensive_hedging_hits": defensive_total,
        },
    }


def run_plugin_audit(
    text: str,
    domain_id: str,
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    return audit_translationese(text, domain_id=domain_id, context=context)


__all__ = ["audit_translationese", "run_plugin_audit"]
