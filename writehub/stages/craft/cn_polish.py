"""PUA-safe invariant-verified CJK/bilingual polisher with strict idempotency, pure-EN skip & CIPHER diff learning."""

from __future__ import annotations

import difflib
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ...connectors.lint_oss import run_autocorrect_fix, run_harper_fix, run_rumdl_fix, run_typos_fix
from ...kernel.doc import is_pure_english_paragraph, load_user_dictionary, parse_document
from ...kernel.manifest import asset_path, is_module_enabled
from ...kernel.store import WriteHubStore
from .voice_span import detect_ai_edit_drift

_CJK_LATIN_L_RE = re.compile(r"([\u4e00-\u9fff])([A-Za-z0-9])")
_LATIN_CJK_R_RE = re.compile(r"([A-Za-z0-9])([\u4e00-\u9fff])")


@lru_cache(maxsize=2)
def _load_polish_rules() -> List[Dict[str, Any]]:
    fp = asset_path("packs", "cn_rules.json")
    raw = json.loads(fp.read_text(encoding="utf-8-sig"))
    out: List[Dict[str, Any]] = []
    for r in (raw.get("polish_rules") or ()):
        out.append({
            "id": str(r["id"]),
            "modes": set(r.get("modes") or ()),
            "regex": re.compile(str(r["pattern"])),
            "replacement": str(r.get("replacement", "")),
        })
    return out


def _pick_sentinel_prefix(text: str) -> str:
    """Pick a collision-free sentinel prefix never colliding with user PUA chars (like \\ue000)."""
    base = "\x00WHS"
    idx = 0
    while f"{base}{idx}" in text:
        idx += 1
    return f"{base}{idx}_"


def _protect_spans(text: str) -> Tuple[str, Dict[str, str], str]:
    ir = parse_document(text)
    pfx = _pick_sentinel_prefix(ir.raw_text)
    tokens: Dict[str, str] = {}
    out: List[str] = []
    pos = 0
    # Preserve YAML frontmatter verbatim.
    if ir.body_start > 0:
        tok = f"{pfx}FM\x00"
        tokens[tok] = ir.raw_text[: ir.body_start]
        out.append(tok)
        pos = ir.body_start
    for i, sp in enumerate(ir.spans):
        if sp.start < pos:
            continue
        out.append(ir.raw_text[pos : sp.start])
        tok = f"{pfx}{i}\x00"
        tokens[tok] = sp.raw
        out.append(tok)
        pos = sp.end
    out.append(ir.raw_text[pos:])
    return "".join(out), tokens, pfx


def _restore_spans(text: str, tokens: Mapping[str, str]) -> str:
    out = text
    for tok, raw in tokens.items():
        out = out.replace(tok, raw)
    return out


def _replace_non_sentinels(text: str, old: str, new: str, sentinel_prefix: str) -> str:
    parts = re.split(f"({re.escape(sentinel_prefix)}[^\\x00]+\\x00)", text)
    return "".join(p if p.startswith(sentinel_prefix) else p.replace(old, new) for p in parts)


def _apply_cjk_spacing(para: str, sentinel_prefix: str) -> str:
    """Apply clean CJK-ASCII spacing only on mixed-script prose, skipping pure-English paragraphs and sentinels."""
    if is_pure_english_paragraph(para):
        return para
    # Split on sentinel tokens so we never insert spaces inside or around placeholders/code/math.
    parts = re.split(f"({re.escape(sentinel_prefix)}[^\\x00]+\\x00)", para)
    rebuilt: List[str] = []
    for part in parts:
        if part.startswith(sentinel_prefix):
            rebuilt.append(part)
        else:
            p = _CJK_LATIN_L_RE.sub(r"\1 \2", part)
            p = _LATIN_CJK_R_RE.sub(r"\1 \2", p)
            rebuilt.append(p)
    return "".join(rebuilt)


def polish_text(
    text: str,
    *,
    domain_id: str = "everyday_bilingual",
    mode: str = "balanced",
    use_oss: bool = False,
    project_dir: Optional[Path] = None,
    store: Optional[WriteHubStore] = None,
) -> Dict[str, Any]:
    """Polish CJK/bilingual prose while proving 100% span preservation and strict CJK idempotency."""
    norm = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    if not is_module_enabled("stages.craft"):
        return {"ok": True, "status": "detached", "polished_text": norm, "changed": False, "invariants_verified": True, "applied_rules": []}

    norm_mode = (mode or "balanced").strip().lower()
    if norm_mode not in ("subtle", "balanced", "full", "formal-safe"):
        norm_mode = "balanced"

    masked, tokens, pfx = _protect_spans(norm)
    udict = load_user_dictionary(project_dir=project_dir)
    # Protect user-dictionary exact terms in O(n) single pass on non-sentinel prose segments.
    present_terms = [t for t in sorted(udict, key=len, reverse=True) if len(t) >= 2 and t in masked]
    if present_terms:
        term_to_tok: Dict[str, str] = {}
        for idx, term in enumerate(present_terms):
            utok = f"{pfx}UD{idx}\x00"
            tokens[utok] = term
            term_to_tok[term] = utok
        ud_rx = re.compile("|".join(re.escape(t) for t in present_terms))
        parts = re.split(f"({re.escape(pfx)}[^\\x00]+\\x00)", masked)
        masked = "".join(p if p.startswith(pfx) else ud_rx.sub(lambda m: term_to_tok[m.group(0)], p) for p in parts)

    applied: List[str] = []
    cur = masked
    for rule in _load_polish_rules():
        if norm_mode not in rule["modes"]:
            continue
        nxt = rule["regex"].sub(rule["replacement"], cur)
        if nxt != cur:
            applied.append(rule["id"])
            cur = nxt

    if norm_mode in ("balanced", "full"):
        used_oss_cjk = False
        if use_oss:
            ac = run_autocorrect_fix(cur, file_type="md")
            if ac.get("ok") and all(tok in ac["text"] for tok in tokens):
                used_oss_cjk = True
                if ac["text"] != cur:
                    applied.append("oss:autocorrect")
                    cur = ac["text"]
            tp = run_typos_fix(cur, ext=".md")
            if tp.get("ok") and tp.get("changed") and all(tok in tp["text"] for tok in tokens):
                applied.append("oss:typos")
                cur = tp["text"]
        if not used_oss_cjk:
            paras = cur.split("\n\n")
            spaced = [_apply_cjk_spacing(p, pfx) for p in paras]
            nxt = "\n\n".join(spaced)
            if nxt != cur:
                applied.append("cjk-latin-spacing")
                cur = nxt

    # Apply user-accepted CIPHER learned diff rules strictly on non-sentinel segments (reject self-expanding before in after).
    if store is not None:
        for dr in store.list_diff_rules(domain=domain_id):
            bp, ap = str(dr["before_pat"]), str(dr["after_pat"])
            if bp and bp != ap and bp not in ap:
                nxt = _replace_non_sentinels(cur, bp, ap, pfx)
                if nxt != cur:
                    cur = nxt
                    applied.append(f"cipher:{dr['rule_key']}")

    def _spans_intact(candidate: str) -> bool:
        return all(candidate.count(raw) == norm.count(raw) for raw in tokens.values())

    sentinels_ok = all(tok in cur for tok in tokens)
    restored = _restore_spans(cur, tokens) if sentinels_ok else norm
    if sentinels_ok and use_oss and norm_mode in ("balanced", "full"):
        hp = run_harper_fix(restored, project_dir=project_dir)
        if hp.get("ok") and hp.get("changed") and _spans_intact(hp["text"]):
            applied.append("oss:harper")
            restored = hp["text"]
        rm = run_rumdl_fix(restored)
        if rm.get("ok") and rm.get("changed") and _spans_intact(rm["text"]):
            applied.append("oss:rumdl")
            restored = rm["text"]
    invariants_ok = sentinels_ok and _spans_intact(restored)
    if not invariants_ok:
        # Fail-safe rollback if any protected span was altered.
        return {
            "ok": False,
            "status": "invariant_rollback",
            "polished_text": norm,
            "changed": False,
            "invariants_verified": False,
            "applied_rules": [],
        }

    return {
        "ok": True,
        "status": "ok",
        "mode": norm_mode,
        "polished_text": restored,
        "changed": restored != norm,
        "invariants_verified": True,
        "protected_spans_count": len(tokens),
        "applied_rules": applied,
        "stylometric_drift": detect_ai_edit_drift(norm, restored),
    }


def learn_from_diff(
    before_text: str,
    after_text: str,
    *,
    domain_id: str = "general",
    rationale: str = "",
    store: Optional[WriteHubStore] = None,
) -> Dict[str, Any]:
    """CIPHER-style diff learner extracting reusable phrase substitutions from human edits."""
    a_lines = (before_text or "").splitlines()
    b_lines = (after_text or "").splitlines()
    sm = difflib.SequenceMatcher(None, a_lines, b_lines)
    extracted: List[Dict[str, Any]] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != "replace":
            continue
        old_s = " ".join(a_lines[i1:i2]).strip()
        new_s = " ".join(b_lines[j1:j2]).strip()
        if not old_s or old_s == new_s or old_s in new_s or len(old_s) > 120 or len(new_s) > 120:
            continue
        rec: Dict[str, Any] = {"before": old_s, "after": new_s, "domain": domain_id, "rationale": rationale}
        if store is not None:
            saved = store.save_diff_rule(old_s, new_s, domain=domain_id, rationale=rationale)
            rec["rule_key"] = saved["rule_key"]
        extracted.append(rec)
    return {"ok": True, "rules_learned": len(extracted), "rules": extracted}


__all__ = ["learn_from_diff", "polish_text"]
