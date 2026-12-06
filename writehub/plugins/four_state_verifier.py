"""Deep two-stage evidence compressor & four-state atomic claim verifier (unit normalization, subject-object swap, caveat erosion & KB grounding)."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from ..kernel._cap_handlers import module_manifest

MODULE_MANIFEST = module_manifest(
    "four_state_verifier", "plugin", fallback="skip_in_audit",
    uses_slots=["nli_verifier"],
)

_NUM_UNIT_RE = re.compile(r"(?<!\w)(\d+(?:[.,]\d+)?)\s*(%|％|ms|us|s|sec|秒|min|分钟|小时|hr|x|倍|万|亿|KB|MB|GB|TB|元|USD|\$|req/s|fps)?", re.I)
_NEG_RE = re.compile(r"(?:不|未|无|并非|没有|不支持|禁止|不能|无法|\b(?:not|no|never|cannot|can't|without|unsupported|fails? to|does not|did not)\b)", re.I)
_CAVEAT_RE = re.compile(r"(?:仅在|仅支持|除了|除非|前提是|在.{0,10}条件下|不适用于|\b(?:only on|only when|only if|except|unless|provided that|caveat|limited to|excluding)\b)", re.I)
_FACTUAL_CUE_RE = re.compile(r"(?:\d+|支持|兼容|通过|达成|降低|提升|采用|基于|包含|集成|提供|配备|高于|优于|快于|超过|\b(?:supports?|requires?|reduces?|increases?|achieves?|passes?|uses?|runs? on|compatible with|integrates?|provides?|delivers?|includes?|ships?|beats?|outperforms?|faster than|higher than|zero|native)\b)", re.I)
_OPINION_CUE_RE = re.compile(r"(?:^(?:我觉得|我认为|或许|也许|欢迎|谢谢|请参考)|\b(?:in my opinion|i think|maybe|perhaps|feel free|thanks for reading)\b|[？?]\s*$)", re.I)
_COMP_EN_RE = re.compile(r"\b([A-Za-z][A-Za-z0-9_.-]{1,24})\s+(?:is\s+)?(?:faster\s+than|beats?|outperforms?|exceeds?|higher\s+than)\s+([A-Za-z][A-Za-z0-9_.-]{1,24})\b", re.I)
_COMP_ZH_RE = re.compile(r"([A-Za-z0-9\u4e00-\u9fff]{2,12})(?:明显|显著|大幅)?(?:高于|优于|快于|超过|领先于)([A-Za-z0-9\u4e00-\u9fff]{2,12})")
_TOK_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{1,}|[\u4e00-\u9fff]{2,}")
_STOP_TOKS = frozenset({"the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "have", "has", "into", "our", "your", "我们", "你们", "他们", "这个", "那个", "可以", "进行", "通过"})

_UNIT_CANON: Dict[str, Tuple[str, float]] = {
    "us": ("time_s", 1e-6), "ms": ("time_s", 1e-3), "s": ("time_s", 1.0), "sec": ("time_s", 1.0), "秒": ("time_s", 1.0),
    "min": ("time_s", 60.0), "分钟": ("time_s", 60.0), "hr": ("time_s", 3600.0), "小时": ("time_s", 3600.0),
    "kb": ("bytes", 1024.0), "mb": ("bytes", 1024.0 ** 2), "gb": ("bytes", 1024.0 ** 3), "tb": ("bytes", 1024.0 ** 4),
    "%": ("ratio", 0.01), "％": ("ratio", 0.01), "万": ("count", 1e4), "亿": ("count", 1e8),
    "x": ("mult", 1.0), "倍": ("mult", 1.0),
}


def _extract_tokens(text: str) -> Set[str]:
    out: Set[str] = set()
    for m in _TOK_RE.finditer(text or ""):
        t = m.group(0).lower()
        if t in _STOP_TOKS:
            continue
        if len(t) >= 4 and all("\u4e00" <= c <= "\u9fff" for c in t):
            for i in range(len(t) - 1):
                out.add(t[i : i + 2])
        else:
            out.add(t)
    return out


def _canon_num(num_str: str, unit: str) -> Tuple[str, float]:
    val = float(num_str.replace(",", ""))
    u = (unit or "").strip().lower()
    if u in _UNIT_CANON:
        dim, scale = _UNIT_CANON[u]
        return dim, val * scale
    return (u or "bare"), val


def _extract_nums(text: str) -> List[Tuple[str, str, str, float]]:
    out: List[Tuple[str, str, str, float]] = []
    for m in _NUM_UNIT_RE.finditer(text or ""):
        n = m.group(1).replace(",", "")
        u = (m.group(2) or "").strip().lower()
        try:
            dim, cval = _canon_num(n, u)
            out.append((n, u, dim, cval))
        except ValueError:
            continue
    return out


def _nums_compatible(c_num: Tuple[str, str, str, float], ev_nums: Sequence[Tuple[str, str, str, float]]) -> Optional[bool]:
    cn, cu, cdim, cval = c_num
    same_dim = [e for e in ev_nums if e[2] == cdim or cdim == "bare" or e[2] == "bare"]
    if not same_dim:
        return None
    for en, eu, edim, eval_v in same_dim:
        if cn == en and (cu == eu or not cu or not eu):
            return True
        if cdim == edim and cdim != "bare":
            if math.isclose(cval, eval_v, rel_tol=0.02, abs_tol=1e-6):
                return True
        if cdim == "ratio" and edim == "bare" and math.isclose(cval, eval_v, rel_tol=0.02):
            return True
        if cdim == "bare" and edim == "ratio" and math.isclose(cval, eval_v, rel_tol=0.02):
            return True
    return False


def _extract_comparatives(text: str) -> List[Tuple[str, str]]:
    pairs: List[Tuple[str, str]] = []
    for m in _COMP_EN_RE.finditer(text or ""):
        pairs.append((m.group(1).lower(), m.group(2).lower()))
    for m in _COMP_ZH_RE.finditer(text or ""):
        pairs.append((m.group(1).lower(), m.group(2).lower()))
    return pairs


def _pull_kb_evidence(kb_dir: Path, draft_text: str, max_files: int = 4) -> str:
    root = Path(kb_dir).resolve()
    if not root.is_dir():
        return ""
    q_toks = _extract_tokens(draft_text)
    scored: List[Tuple[int, Path, str]] = []
    for fp in sorted(root.rglob("*.md")):
        if fp.name == "index.md":
            continue
        raw = fp.read_text(encoding="utf-8", errors="replace")
        ov = len(q_toks & _extract_tokens(raw[:4000]))
        if ov > 0:
            scored.append((ov, fp, raw[:4000]))
    scored.sort(key=lambda x: -x[0])
    return "\n\n".join(f"<!-- kb:{fp.relative_to(root).as_posix()} -->\n{txt}" for _, fp, txt in scored[:max_files])


def compress_evidence_cards(evidence_text: str, *, max_cards: int = 80) -> Dict[str, Any]:
    """Stage 1: Compress raw evidence into line-numbered atomic evidence cards with normalized units & comparatives."""
    cards: List[Dict[str, Any]] = []
    for ln_no, raw_ln in enumerate((evidence_text or "").replace("\r\n", "\n").splitlines(), start=1):
        st = raw_ln.strip()
        if len(st) < 6 or st.startswith(("```", "---", "|---", "<!--")):
            continue
        for seg in (s.strip() for s in re.split(r"[。！？!?；;]+|\.(?=\s|$)", st) if len(s.strip()) >= 6):
            nums = _extract_nums(seg)
            toks = sorted(_extract_tokens(seg))
            if not nums and len(toks) < 2:
                continue
            m_cav = _CAVEAT_RE.search(seg)
            cards.append({
                "card_id": f"E{len(cards) + 1:02d}",
                "line": ln_no,
                "polarity": "negative" if _NEG_RE.search(seg) else "positive",
                "has_caveat": bool(m_cav),
                "caveat_phrase": m_cav.group(0) if m_cav else "",
                "numbers": [f"{n}{u}" for n, u, _, _ in nums],
                "num_tuples": nums,
                "comparatives": _extract_comparatives(seg),
                "tokens": toks[:28],
                "excerpt": seg[:160],
            })
            if len(cards) >= max_cards:
                break
        if len(cards) >= max_cards:
            break
    return {"ok": True, "cards_count": len(cards), "cards": cards}


def verify_claims_four_state(
    draft_text: str,
    evidence_text: str = "",
    *,
    kb_dir: Optional[Path] = None,
    scope_keywords: Sequence[str] = (),
) -> Dict[str, Any]:
    """Stage 2: Assign SUPPORTED / CONTRADICTED / UNVERIFIED / OUT_OF_SCOPE with unit conversion, swap & caveat checks."""
    combined_ev = evidence_text or ""
    if kb_dir is not None:
        kb_ev = _pull_kb_evidence(kb_dir, draft_text)
        if kb_ev:
            combined_ev = (combined_ev + "\n\n" + kb_ev).strip()
    comp = compress_evidence_cards(combined_ev)
    cards = comp["cards"]
    card_sets = [set(c["tokens"]) for c in cards]
    scope_set = {k.strip().lower() for k in scope_keywords if str(k).strip()}

    verdicts: List[Dict[str, Any]] = []
    counts = {"SUPPORTED": 0, "CONTRADICTED": 0, "UNVERIFIED": 0, "OUT_OF_SCOPE": 0}
    caveat_warnings: List[Dict[str, Any]] = []

    for ln_no, raw_ln in enumerate((draft_text or "").replace("\r\n", "\n").splitlines(), start=1):
        st = raw_ln.strip()
        if not st or st.startswith(("#", "```", "---", "<!--")):
            continue
        for seg in (s.strip() for s in re.split(r"[。！？!?；;]+|\.(?=\s|$)", st) if len(s.strip()) >= 6):
            c_toks = _extract_tokens(seg)
            c_nums = _extract_nums(seg)
            c_comps = _extract_comparatives(seg)
            c_pol = "negative" if _NEG_RE.search(seg) else "positive"
            c_has_cav = bool(_CAVEAT_RE.search(seg))

            if _OPINION_CUE_RE.search(seg) and not c_nums:
                verdict, reason, best_card = "OUT_OF_SCOPE", "Non-factual opinion, greeting, or question.", None
            elif scope_set and not (c_toks & scope_set) and not c_nums:
                verdict, reason, best_card = "OUT_OF_SCOPE", "Outside declared scope_keywords.", None
            elif not _FACTUAL_CUE_RE.search(seg) and not c_nums:
                verdict, reason, best_card = "OUT_OF_SCOPE", "Narrative/transitional sentence without factual claim.", None
            else:
                best_idx, best_ov = -1, 0.0
                for i, cset in enumerate(card_sets):
                    ov = len(c_toks & cset) / max(1, min(len(c_toks), len(cset))) if (c_toks and cset) else 0.0
                    if c_nums and any(_nums_compatible(cn, cards[i]["num_tuples"]) is True for cn in c_nums):
                        ov += 0.35
                    if ov > best_ov:
                        best_ov, best_idx = ov, i

                if best_idx < 0 or best_ov < 0.25:
                    verdict, reason, best_card = "UNVERIFIED", "No matching evidence card found in supplied material.", None
                else:
                    best_card = cards[best_idx]
                    ev_nums = best_card["num_tuples"]
                    ev_comps = best_card["comparatives"]
                    swapped = any((b, a) in ev_comps and (a, b) not in ev_comps for a, b in c_comps)
                    num_conflict = any(_nums_compatible(cn, ev_nums) is False for cn in c_nums) if (c_nums and ev_nums) else False

                    if swapped:
                        verdict = "CONTRADICTED"
                        reason = f"Entity/subject-object direction reversed vs {best_card['card_id']} (L{best_card['line']})."
                    elif num_conflict:
                        verdict = "CONTRADICTED"
                        reason = f"Numeric claim {[f'{n}{u}' for n, u, _, _ in c_nums]} conflicts with {best_card['card_id']} (L{best_card['line']}): {best_card['numbers']}."
                    elif c_pol != best_card["polarity"]:
                        verdict = "CONTRADICTED"
                        reason = f"Polarity mismatch ({c_pol} vs {best_card['polarity']}) against {best_card['card_id']} (L{best_card['line']})."
                    else:
                        verdict = "SUPPORTED"
                        reason = f"Aligned with {best_card['card_id']} (L{best_card['line']})."
                        if best_card["has_caveat"] and not c_has_cav:
                            caveat_warnings.append({
                                "line": ln_no,
                                "evidence_card_id": best_card["card_id"],
                                "evidence_line": best_card["line"],
                                "missing_caveat": best_card["caveat_phrase"],
                                "message": f"L{ln_no} dropped qualifying caveat '{best_card['caveat_phrase']}' present in {best_card['card_id']}.",
                            })

            counts[verdict] += 1
            verdicts.append({
                "line": ln_no,
                "claim": seg[:160],
                "verdict": verdict,
                "reason": reason,
                "evidence_card_id": best_card["card_id"] if best_card else "",
                "evidence_line": best_card["line"] if best_card else 0,
            })

    return {
        "ok": True,
        "passed": counts["CONTRADICTED"] == 0,
        "cards_count": comp["cards_count"],
        "counts": counts,
        "caveat_warnings": caveat_warnings,
        "claims": verdicts,
        "evidence_cards": [{k: v for k, v in c.items() if k != "num_tuples"} for c in cards],
    }


__all__ = ["MODULE_MANIFEST", "compress_evidence_cards", "verify_claims_four_state"]
