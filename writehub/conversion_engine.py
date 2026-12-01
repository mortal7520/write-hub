"""Conversion CRO scoring (Seven Sweeps, spoken CPM stopwatch, 125-char fold, Swap Test, visual copy limits, and provenance unlock)."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Tuple

from .contracts import SCHEMA_VERSION
from .rule_engine import compute_text_metrics, strip_frontmatter

_HANZI_RE = re.compile(r"[\u4e00-\u9fff]")
_CONVERSION_DOMAINS = frozenset({
    "ecommerce_listing",
    "overseas_en_copy",
    "xhs_cards",
    "short_video_script",
    "wechat_article",
    "open_source_launch",
})

_SWAP_TEST_PHRASES = (
    "专为现代团队打造",
    "一站式解决方案",
    "效率质的飞跃",
    "赋能千行百业",
    "built for modern teams",
    "all-in-one platform",
    "unlock your team's potential",
)

_PROOF_SIGNAL_RE = re.compile(
    r"(?:\d+(?:\.\d+)?%|\d+\s*(?:个文件|个脚本|分钟|秒|小时|ms|tests?|files?|GB|MB)|[¥$€£]\s*\d+|https?://)",
    re.IGNORECASE,
)

_RISKY_METRIC_RE = re.compile(
    r"(?:\b(?:ROI|CTR|conversion\s+rate|organic\s+traffic|reviews?|rating)\b|转化率|复购率|点击率|销量|好评率|提速\s*\d+)",
    re.IGNORECASE,
)
_RISKY_VALUE_RE = re.compile(r"(?:\d+(?:\.\d+)?\s*(?:%|倍|x|ms|s|万|千)|\btop\s+\d+\b|#\s*\d+)", re.IGNORECASE)
_SOURCE_MARKER_RE = re.compile(
    r"(?:sources?\s*:|retrieved(?:\s+at|\s+on)?\s*:|evidence\s*:|artifact\s*:|https?://|\[source[^\]]*\]|来源|实测|测试日志|截图|账单)",
    re.IGNORECASE,
)

_CONCRETE_PICTURE_RE = re.compile(
    r"(?:脚本|文件|清单|表格|截图|端口|命令行|模板|按钮|步骤|目录|测试|配置|报错|页面|"
    r"\b(?:CLI|PNG|SVG|PPTX|JSON|HTML|Python|SQLite|file|script|button|folder|screenshot|terminal)\b)",
    re.IGNORECASE,
)
_HERO_SLOT_RE = re.compile(r"(?m)^\s*[\[【]主图\s*[1-5][\]】]\s*[：:]?\s*(.+)$")
_SLIDE_SPLIT_RE = re.compile(r"(?m)^(?:---|#{2,3}\s*卡片[^\n]*|#{2,3}\s*Slide[^\n]*|【?卡片\s*\d+】?)\s*$")
_HASHTAG_RE = re.compile(r"(?:^|\s)#[\w\u4e00-\u9fff-]{1,24}")


def classify_hook_type(opening_line: str) -> str:
    """Classify spoken or editorial opening hook across HOW / WHY / WHAT_IF / WOW / WHAT / STATEMENT."""
    line = (opening_line or "").strip()
    if not line:
        return "STATEMENT"
    if re.search(r"(?:如果|假设|假如|\bwhat\s+if\b)", line, re.IGNORECASE):
        return "WHAT_IF"
    if re.search(r"(?:为什么|凭什么|竟然|反常识|反而|\bwhy\b)", line, re.IGNORECASE):
        return "WHY"
    if re.search(r"(?:怎么|如何|一步|三步|手把手|\bhow\s+to\b)", line, re.IGNORECASE):
        return "HOW"
    if re.search(r"(?:\d+(?:\.\d+)?%|\d+\s*倍|从\s*0\s*到|降到|省下|直接砍掉)", line):
        return "WOW"
    if re.search(r"(?:是什么|科普|底层原理|\bwhat\s+is\b)", line, re.IGNORECASE):
        return "WHAT"
    return "STATEMENT"


def scan_material_density(text: str) -> Dict[str, Any]:
    """Scan 5 high-retention material dimensions (shock number, contrast, golden quote, authority/source, pain)."""
    dims = {
        "shock_number": bool(re.search(r"(?:\d+(?:\.\d+)?%|\d+\s*(?:秒|分钟|小时|个文件|个测试|倍|ms|万))", text)),
        "contrast_shift": bool(re.search(r"(?:之前|过去|以前).{1,24}(?:现在|后来|结果|降到|变成)|从.{1,12}到.{1,12}|反而|别再用", text)),
        "golden_quote": bool(re.search(r"(?:本质上|唯一标准|核心在于|记住这句|关键不是)", text)),
        "authority_or_source": bool(_SOURCE_MARKER_RE.search(text)),
        "visceral_pain": bool(re.search(r"(?:报错|返工|封号|限流|卡死|丢单|超时|踩坑|乱码|漏发)", text)),
    }
    hit_dims = [k for k, v in dims.items() if v]
    return {"dimensions": dims, "hit_count": len(hit_dims), "hit_dimensions": hit_dims}


def evaluate_three_question_gate(text: str, *, swap_hits: int = 0, has_proof: bool = False) -> Dict[str, Any]:
    """Run the MarketingSkills Three-Question Gate: picturable, falsifiable, and Swap-Test clean."""
    picturable = bool(_CONCRETE_PICTURE_RE.search(text))
    falsifiable = bool(has_proof)
    passes_swap = swap_hits == 0
    score = int(picturable) + int(falsifiable) + int(passes_swap)
    return {
        "picturable": picturable,
        "falsifiable": falsifiable,
        "passes_swap_test": passes_swap,
        "score_out_of_3": score,
    }


def extract_need_unlocks(text: str) -> List[Dict[str, Any]]:
    """Flag risky commercial outcome metrics that lack a nearby verifiable source marker within +-2 lines."""
    lines = strip_frontmatter(text).splitlines()
    unlocks: List[Dict[str, Any]] = []
    in_fence = False
    for idx, raw in enumerate(lines):
        s = raw.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or not s:
            continue
        if _RISKY_METRIC_RE.search(s) and _RISKY_VALUE_RE.search(s):
            lo = max(0, idx - 2)
            hi = min(len(lines), idx + 3)
            window = "\n".join(lines[lo:hi])
            if not _SOURCE_MARKER_RE.search(window):
                unlocks.append(
                    {
                        "line": idx + 1,
                        "excerpt": s[:64],
                        "need_tag": f"[NEED: provide source URL, test log, or order/benchmark screenshot for L{idx + 1} metric]",
                    }
                )
    return unlocks


def _strip_script_cues(text: str) -> str:
    lines: List[str] = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("[") and "|" in s and "]" in s:
            right = s.split("]", 1)[1].strip()
            parts = s[1:].split("]", 1)[0].split("|")
            if len(parts) >= 3 and parts[2].strip() and not right:
                lines.append(parts[2].strip())
            elif right:
                lines.append(right)
            else:
                lines.append(parts[-1].strip())
        else:
            lines.append(s)
    return "\n".join(lines)


def _estimate_spoken_pacing(text: str, cpm_target: float = 200.0) -> Dict[str, Any]:
    spoken = _strip_script_cues(strip_frontmatter(text))
    hanzi_cnt = len(_HANZI_RE.findall(spoken))
    en_words = len(re.findall(r"\b[A-Za-z0-9'-]+\b", re.sub(r"[\u4e00-\u9fff]", " ", spoken)))
    effective_units = hanzi_cnt + int(en_words * 1.4)
    rate = max(60.0, cpm_target)
    est_seconds = round((effective_units / rate) * 60.0, 2)

    beats: List[Dict[str, Any]] = []
    max_beat_sec = 0.0
    for idx, ln in enumerate(spoken.splitlines(), start=1):
        clean_ln = ln.strip()
        if not clean_ln:
            continue
        ln_hz = len(_HANZI_RE.findall(clean_ln))
        ln_en = len(re.findall(r"\b[A-Za-z0-9'-]+\b", re.sub(r"[\u4e00-\u9fff]", " ", clean_ln)))
        ln_units = ln_hz + int(ln_en * 1.4)
        beat_sec = round((ln_units / rate) * 60.0, 2)
        max_beat_sec = max(max_beat_sec, beat_sec)
        beats.append({"beat_index": idx, "units": ln_units, "est_sec": beat_sec, "preview": clean_ln[:28]})

    first_line = next((ln.strip() for ln in spoken.splitlines() if ln.strip()), "")
    first_3s_budget = max(8, int(cpm_target / 20.0))
    return {
        "effective_spoken_units": effective_units,
        "target_cpm": cpm_target,
        "estimated_duration_sec": est_seconds,
        "max_beat_duration_sec": max_beat_sec,
        "beats": beats,
        "opening_beat_len": len(re.sub(r"\s+", "", first_line)),
        "first_3s_char_budget": first_3s_budget,
        "hook_type": classify_hook_type(first_line),
        "hook_has_concrete_anchor": bool(
            _PROOF_SIGNAL_RE.search(first_line)
            or "?" in first_line
            or "？" in first_line
            or "别再" in first_line
            or "stop" in first_line.lower()
        ),
    }


def score_conversion(
    text: str,
    domain_id: str = "ecommerce_listing",
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Evaluate conversion readiness, mobile fold clarity, Swap Test specificity, visual copy limits, and spoken pacing."""
    ctx = dict(context or {})
    if domain_id not in _CONVERSION_DOMAINS:
        return {
            "plugin": "conversion_engine",
            "schema_version": SCHEMA_VERSION,
            "domain_id": domain_id,
            "skipped": True,
            "passed": True,
            "findings": [],
            "metrics": {"skipped_for_domain": True},
        }

    clean = strip_frontmatter(text).strip()
    compact = re.sub(r"\s+", " ", clean)
    fold_window = compact[:125]
    findings: List[Dict[str, Any]] = []
    text_metrics = compute_text_metrics(text)

    # 1. Swap-Test generic slogan detection
    lowered = clean.lower()
    swap_hits = 0
    for phrase in _SWAP_TEST_PHRASES:
        if phrase in lowered:
            swap_hits += 1
            findings.append(
                {
                    "rule_id": "cro-swap-test-generic",
                    "severity": "review_required",
                    "line": 1,
                    "message": f"Generic Swap-Test phrasing '{phrase}' could apply to any product.",
                    "excerpt": phrase,
                    "suggestion": "Name exact mechanism, artifact counts, or verified user constraint.",
                }
            )

    # 2. First 125-char mobile fold clarity + concrete proof signal
    has_proof_anywhere = bool(_PROOF_SIGNAL_RE.search(clean))
    if not has_proof_anywhere and domain_id in ("ecommerce_listing", "overseas_en_copy", "open_source_launch"):
        if len(compact) >= 20 or swap_hits > 0:
            findings.append(
                {
                    "rule_id": "cro-missing-concrete-proof",
                    "severity": "review_required",
                    "line": 1,
                    "message": "Copy contains zero concrete measurements, counts, prices, or verifiable links.",
                    "excerpt": fold_window[:48],
                    "suggestion": "Add verified numbers/specs or emit [NEED: verified metric/file count].",
                }
            )

    # 2b. Unsourced risky commercial metrics -> explicit [NEED: ...] unlocks
    need_items = extract_need_unlocks(text)
    for item in need_items[:3]:
        findings.append(
            {
                "rule_id": "cro-unsourced-metric-claim",
                "severity": "review_required",
                "line": item["line"],
                "message": "Commercial metric claim lacks a nearby verifiable source marker within 2 lines.",
                "excerpt": item["excerpt"],
                "suggestion": item["need_tag"],
            }
        )

    three_q = evaluate_three_question_gate(clean, swap_hits=swap_hits, has_proof=has_proof_anywhere)
    material = scan_material_density(clean)

    # 3. Domain-specific checks
    pacing: Dict[str, Any] = {}
    if domain_id == "short_video_script":
        pacing = _estimate_spoken_pacing(text, cpm_target=float(ctx.get("cpm_target", 200.0)))
        if pacing["estimated_duration_sec"] > 120.0:
            findings.append(
                {
                    "rule_id": "spoken-duration-over-120s",
                    "severity": "review_required",
                    "line": 1,
                    "message": f"Estimated spoken runtime {pacing['estimated_duration_sec']}s exceeds 120s crisp short-video ceiling.",
                    "excerpt": "",
                    "suggestion": "Trim secondary clauses to land cleanly between 30s and 75s.",
                }
            )
        if pacing["opening_beat_len"] > 38:
            findings.append(
                {
                    "rule_id": "spoken-hook-overlong",
                    "severity": "review_required",
                    "line": 1,
                    "message": "Opening beat is too long for a 3-second cold hook.",
                    "excerpt": "",
                    "suggestion": "Lead with one <= 20-char hook before explaining background.",
                }
            )
        if pacing["max_beat_duration_sec"] > 12.0:
            findings.append(
                {
                    "rule_id": "spoken-beat-over-12s",
                    "severity": "review_required",
                    "line": 1,
                    "message": f"Single spoken beat takes {pacing['max_beat_duration_sec']}s (> 12s breath ceiling).",
                    "excerpt": "",
                    "suggestion": "Break long spoken line across 2 visual cuts.",
                }
            )
        if len(compact) >= 120 and material["hit_count"] == 0:
            findings.append(
                {
                    "rule_id": "spoken-thin-material",
                    "severity": "review_required",
                    "line": 1,
                    "message": "Short-video draft lacks any concrete material anchor (shock number, contrast, source, or pain).",
                    "excerpt": fold_window[:48],
                    "suggestion": "Supply at least 1 verifiable test number, before/after contrast, or concrete pitfall.",
                }
            )

    if domain_id == "xhs_cards":
        non_empty = [ln.strip() for ln in clean.splitlines() if ln.strip()]
        if non_empty:
            first_head = re.sub(r"^[#>\-\s]+", "", non_empty[0])
            if len(first_head) > 20:
                findings.append(
                    {
                        "rule_id": "xhs-cover-title-overlong",
                        "severity": "review_required",
                        "line": 1,
                        "message": f"Cover headline is {len(first_head)} chars; mobile 3:4 card covers scan best <= 14 chars.",
                        "excerpt": first_head[:24],
                        "suggestion": "Tighten cover title to <= 12-14 punchy characters.",
                    }
                )
        slides = [s.strip() for s in _SLIDE_SPLIT_RE.split(clean) if s.strip()]
        if len(slides) >= 2:
            for sidx, slide in enumerate(slides, start=1):
                body_chars = len(re.sub(r"\s+", "", slide))
                if body_chars > 55:
                    findings.append(
                        {
                            "rule_id": "xhs-slide-over-55-chars",
                            "severity": "review_required",
                            "line": 1,
                            "message": f"3:4 visual card slide #{sidx} has {body_chars} chars (> 55 readable ceiling).",
                            "excerpt": slide[:32],
                            "suggestion": "Keep each visual card slide within 45-55 crisp characters.",
                        }
                    )
                    break
        hashtag_count = len(_HASHTAG_RE.findall(clean))
        if hashtag_count > 8:
            findings.append(
                {
                    "rule_id": "xhs-hashtag-overload",
                    "severity": "review_required",
                    "line": 1,
                    "message": f"Found {hashtag_count} hashtags (> 8 clean distribution cap).",
                    "excerpt": "",
                    "suggestion": "Keep 3-6 targeted hashtags aligned with actual note content.",
                }
            )

    if domain_id == "ecommerce_listing":
        for slot_m in _HERO_SLOT_RE.finditer(clean):
            slot_txt = re.sub(r"\s+", "", slot_m.group(1))
            hz = len(_HANZI_RE.findall(slot_txt))
            if hz > 14:
                findings.append(
                    {
                        "rule_id": "ecom-hero-image-text-overlong",
                        "severity": "review_required",
                        "line": clean[: slot_m.start()].count("\n") + 1,
                        "message": f"Main image cover copy has {hz} Hanzi (> 14 mobile-thumb limit).",
                        "excerpt": slot_txt[:24],
                        "suggestion": "Compress hero visual headline to <= 10-12 bold Hanzi with <= 3 proof points.",
                    }
                )
                break
        if len(compact) >= 120 and not re.search(
            r"(?:适合|适用|包含|清单|格式|注意|边界|includes|format|requires)", clean, re.IGNORECASE
        ):
            findings.append(
                {
                    "rule_id": "ecom-missing-suitability-boundary",
                    "severity": "review_required",
                    "line": 1,
                    "message": "Listing lacks explicit included-inventory or suitability boundary.",
                    "excerpt": fold_window[:48],
                    "suggestion": "State exact included files and who should NOT buy to prevent disputes.",
                }
            )

    sweep_score = 100 - len(findings) * 12
    if text_metrics.get("long_mobile_paras", 0) > 2:
        sweep_score -= 10
    sweep_score = max(35, min(100, sweep_score))

    blocking_count = sum(1 for f in findings if f["severity"] == "blocking")
    return {
        "plugin": "conversion_engine",
        "schema_version": SCHEMA_VERSION,
        "domain_id": domain_id,
        "passed": blocking_count == 0,
        "seven_sweeps_score": sweep_score,
        "fold_125_preview": fold_window,
        "three_question_gate": three_q,
        "material_density": material,
        "pacing": pacing,
        "need_unlocks": [item["need_tag"] for item in need_items],
        "findings": findings,
        "metrics": {
            "seven_sweeps_score": sweep_score,
            "has_concrete_proof": has_proof_anywhere,
            "fold_preview_len": len(fold_window),
            "three_question_score": three_q["score_out_of_3"],
            "material_dims_hit": material["hit_count"],
            "need_unlocks_count": len(need_items),
            **({"estimated_duration_sec": pacing["estimated_duration_sec"], "hook_type": pacing["hook_type"]} if pacing else {}),
        },
    }


analyze_conversion = score_conversion


def run_plugin_audit(
    text: str,
    domain_id: str,
    context: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Unified WriteHub plugin entrypoint for conversion_engine."""
    return score_conversion(text, domain_id=domain_id, context=context)
