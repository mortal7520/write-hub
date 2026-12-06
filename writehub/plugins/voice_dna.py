"""Voice DNA extractor & protected span guard."""

from __future__ import annotations
import re
from collections import Counter
from typing import Any, Dict, List, Mapping, Optional, Sequence
from ..kernel._cap_handlers import module_manifest
from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.fast_core import FENCED_CODE_RE, FRONTMATTER_RE, INLINE_CODE_RE, URL_RE, WS_RE, get_ir, mk_fnd, strip_frontmatter
from ..kernel.registry import get_domain
from ..kernel.tokenizer import segment_zh_compounds

MODULE_MANIFEST = module_manifest("voice_dna", "plugin", fallback="skip_in_audit")

_HDR_RE = re.compile(r"(?m)^#{1,6}\s+.+$")
_Q_RE = re.compile(r"“([^”\n]{2,300})”|「([^」\n]{2,300})」|\"([^\"\n]{3,300})\"")
_NUM_RE = re.compile(r"\d+(?:\.\d+)?%|[¥$€£]\s*\d+(?:\.\d+)?|\bv\d+\.\d+(?:\.\d+)?\b|\b(?:19|20)\d{2}[-/.]\d{1,2}(?:[-/.]\d{1,2})?\b|\d+(?:\.\d+)?\s*(?:ms|sec|GB|MB|KB|TB|px|fps|Hz|赫兹|元|美元|天|个月|年|毫米|厘米|公里)", re.I)
_PART_RE = re.compile(r"(?:呢|吧|啊|嘛|呀|罢|呗|咯|哦|哇|嘞)(?=[，。！？…\n\r”\"」]|$)")
_POV_Z = (re.compile(r"(?:我|我们|咱|咱们)"), re.compile(r"(?:你|你们|您)"), re.compile(r"(?:他|她|它|他们|她们)"))
_POV_E = (re.compile(r"\b(?:i|we|my|our|me|us)\b", re.I), re.compile(r"\b(?:you|your|yours)\b", re.I), re.compile(r"\b(?:he|she|they|their|him|her|them)\b", re.I))
_ZKW_RE, _EKW_RE = re.compile(r"[\u4e00-\u9fff]{2,3}"), re.compile(r"\b[a-z]{4,}\b", re.I)
_STOP_Z = frozenset("没有,不是,已经,一个,我们,你们,他们,她们,自己,什么,那个,这个,知道,觉得,时候,因为,所以,如果,但是,还是,就是,这么,那么,起来,出来,进去,回来,一样,一直".split(","))
_STOP_E = frozenset("that,this,with,from,they,their,them,have,were,been,will,would,could,should,what,when,where,which,there,about,into,more,some,other,than,then,also,only,very".split(","))
_HARD = frozenset({"fenced_code", "inline_code", "url", "number_anchor", "extra_anchor"})
def build_protected_spans(text: str, *, extra_anchors: Sequence[str] = ()) -> List[Dict[str, Any]]:
    ir, spans, seen = get_ir(text), [], set()
    def _add(k: str, s: int, e: int, v: str) -> None:
        if (k, s, e) not in seen and v.strip():
            seen.add((k, s, e))
            spans.append({"kind": k, "start": s, "end": e, "line": ir.line_at(s, "raw"), "value": v})
    for kind, pat in (("frontmatter", FRONTMATTER_RE), ("fenced_code", FENCED_CODE_RE), ("heading", _HDR_RE), ("inline_code", INLINE_CODE_RE), ("url", URL_RE), ("quote", _Q_RE), ("number_anchor", _NUM_RE)):
        for m in pat.finditer(text):
            _add(kind, m.start(), m.end(), (m.group(1) or m.group(2) or m.group(3) or "") if kind == "quote" else m.group(0))
    for anc in extra_anchors:
        if (nd := str(anc).strip()):
            pos = 0
            while (idx := text.find(nd, pos)) != -1:
                _add("extra_anchor", idx, idx + len(nd), nd)
                pos = idx + len(nd)
    return sorted(spans, key=lambda s: (int(s["start"]), int(s["end"])))
def _single(text: str, lang: str = "auto") -> Dict[str, Any]:
    body = strip_frontmatter(text).strip()
    ir = get_ir(body)
    m, scale = ir.metrics, max(1.0, float(ir.metrics.get("char_count", 0)) / 1000.0)
    lns = [ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    is_en = lang == "en" or (int(m.get("hanzi_count", 0)) < 20 and int(m.get("word_count", 0)) > int(m.get("hanzi_count", 0)) * 2)
    p1, p2, p3 = (len(p.findall(body)) for p in (_POV_E if is_en else _POV_Z))
    ptot = max(1, p1 + p2 + p3)
    if is_en:
        toks = [w.lower() for w in _EKW_RE.findall(body) if w.lower() not in _STOP_E]
        sig_terms = [t for t, _ in Counter(toks).most_common(8)]
    else:
        zh_seg = segment_zh_compounds(body, top_k=8)
        sig_terms = [t for t, _ in zh_seg] if zh_seg else [t for t, _ in Counter(w for w in _ZKW_RE.findall(body) if w not in _STOP_Z).most_common(8)]
    return {
        "language": "en" if is_en else "zh", "char_count": int(m.get("char_count", 0)),
        "sentence_mean": float(m.get("sentence_mean", 0.0)), "sentence_cv": float(m.get("sentence_cv", 0.0)),
        "adj_delta": float(m.get("adj_delta", 0.0)), "dialogue_ratio": float(m.get("dialogue_ratio", 0.0)),
        "avg_para_chars": round(sum(len(WS_RE.sub("", l)) for l in lns) / max(1, len(lns)), 2),
        "particle_per_1k": 0.0 if is_en else round(len(_PART_RE.findall(body)) / scale, 2),
        "pronoun_mix": {"first": round(p1 / ptot, 3), "second": round(p2 / ptot, 3), "third": round(p3 / ptot, 3)},
        "punctuation_profile": {k: round(sum(body.count(c) for c in cs) / scale, 2) for k, cs in (("em_dash_per_1k", ("——", "--")), ("ellipsis_per_1k", ("……", "...")), ("exclamation_per_1k", ("！", "!")), ("question_per_1k", ("？", "?")), ("semicolon_per_1k", ("；", ";")))},
        "signature_terms": sig_terms,
    }
def extract_voice_dna(samples: Sequence[str] | str, *, profile_name: str = "custom", domain_id: str = "general_prose_biz") -> Dict[str, Any]:
    prof = get_domain(domain_id)
    sl = [samples] if isinstance(samples, str) else [str(s) for s in samples if str(s).strip()]
    if not sl:
        raise ValueError("extract_voice_dna requires >=1 non-empty sample string.")
    fps, tc = [_single(s, prof.language) for s in sl], Counter()
    for fp in fps:
        tc.update(fp["signature_terms"])
    avg = lambda k, rd=2: round(sum(f[k] for f in fps) / len(fps), rd)
    return {"schema_version": SCHEMA_VERSION, "profile_name": profile_name, "domain_id": prof.domain_id, "register": prof.register, "language": fps[0]["language"], "sample_count": len(fps), "sentence_mean": avg("sentence_mean"), "sentence_cv": avg("sentence_cv", 3), "adj_delta": avg("adj_delta"), "dialogue_ratio": avg("dialogue_ratio", 3), "avg_para_chars": avg("avg_para_chars"), "particle_per_1k": avg("particle_per_1k"), "pronoun_mix": {k: round(sum(f["pronoun_mix"][k] for f in fps) / len(fps), 3) for k in ("first", "second", "third")}, "punctuation_profile": {k: round(sum(f["punctuation_profile"][k] for f in fps) / len(fps), 2) for k in fps[0]["punctuation_profile"]}, "signature_terms": [t for t, _ in tc.most_common(10)]}
def audit_voice_dna(text: str, domain_id: str = "general_prose_biz", *, voice_profile: Optional[Mapping[str, Any]] = None, original_text: Optional[str] = None, extra_anchors: Sequence[str] = (), max_drift: float = 35.0, strict_voice: bool = False) -> Dict[str, Any]:
    prof = get_domain(domain_id)
    live, spans, fnds = _single(text, prof.language), build_protected_spans(text, extra_anchors=extra_anchors), []
    if original_text is not None and original_text.strip():
        rn, rc, seen = WS_RE.sub(" ", text.strip()), WS_RE.sub("", text), set()
        for sp in build_protected_spans(original_text, extra_anchors=extra_anchors):
            k, val = str(sp["kind"]), str(sp["value"])
            if (k not in _HARD and k != "quote") or (key := (k, WS_RE.sub(" ", val.strip()))) in seen or val in text or key[1] in rn or WS_RE.sub("", val) in rc:
                continue
            seen.add(key)
            if k in _HARD:
                fnds.append(mk_fnd("voice-dissolver-anchor-mutated", "blocking", int(sp["line"]), f"Protected {k} anchor vanished: {val[:64]}", val[:80], f"Restore span: {val[:64]}"))
            elif len(WS_RE.sub("", val)) >= 6:
                fnds.append(mk_fnd("voice-dissolver-quote-mutated", "review_required", int(sp["line"]), f"Quote altered: {val[:64]}", val[:80], "Verify quote edit."))
    drift = None
    if voice_profile is not None:
        ma, mb = float(live["sentence_mean"]), max(1.0, float(voice_profile.get("sentence_mean", live["sentence_mean"] or 1.0)))
        cd = min(100.0, (abs(ma - mb) / max(8.0, mb)) * 75.0 + abs(float(live["sentence_cv"]) - float(voice_profile.get("sentence_cv", live["sentence_cv"]))) * 110.0)
        dd = min(100.0, abs(float(live["dialogue_ratio"]) - float(voice_profile.get("dialogue_ratio", live["dialogue_ratio"]))) * 180.0)
        pma, pmb = live["pronoun_mix"], voice_profile.get("pronoun_mix", {})
        pd = min(100.0, sum(abs(float(pma.get(k, 0.0)) - float(pmb.get(k, 0.0))) for k in ("first", "second", "third")) * 55.0)
        ppa, ppb = live["punctuation_profile"], voice_profile.get("punctuation_profile", {})
        pud = min(100.0, abs(float(ppa.get("exclamation_per_1k", 0.0)) - float(ppb.get("exclamation_per_1k", 0.0))) * 4.5 + abs(float(live["particle_per_1k"]) - float(voice_profile.get("particle_per_1k", 0.0))) * 3.0)
        tot = round(0.40 * cd + 0.25 * dd + 0.20 * pd + 0.15 * pud, 2)
        bd = {"cadence": round(cd, 1), "dialogue": round(dd, 1), "pov_pronoun": round(pd, 1), "punctuation": round(pud, 1)}
        top = max(bd, key=bd.get)
        drift = {"drift_score": tot, "voice_fit_score": round(max(0.0, 100.0 - tot), 1), "axis_breakdown": bd, "top_drifted_axis": top}
        if tot > max_drift and int(live["char_count"]) >= 120:
            fnds.append(mk_fnd("voice-dna-cadence-drift", "blocking" if (strict_voice and tot > max_drift * 1.35) else "review_required", 1, f"Drifted from Voice DNA '{voice_profile.get('profile_name', 'custom')}' ({tot}>{max_drift}).", f"voice_fit={drift['voice_fit_score']}/100", f"Recalibrate {top}."))
    mets: Dict[str, Any] = {"domain_id": prof.domain_id, "register": prof.register, "protected_spans_count": len(spans), "live_voice_dna": live, **({"drift": drift} if drift is not None else {})}
    return {"schema_version": SCHEMA_VERSION, "plugin": "voice_dna", "passed": not any(f["severity"] == "blocking" for f in fnds), "metrics": mets, "protected_spans": spans, "findings": fnds}
def calibrate_relative_phrase_overuse(
    draft_text: str,
    reference_samples: Sequence[str] | str,
    *,
    min_draft_count: int = 3,
    ratio_threshold: float = 3.0,
) -> Dict[str, Any]:
    """Compare phrase rates against the author's own corpus so authentic signature phrases are exempted."""
    refs = [reference_samples] if isinstance(reference_samples, str) else [str(s) for s in reference_samples if str(s).strip()]
    ref_blob = "\n".join(refs)
    dr_body = strip_frontmatter(draft_text)
    is_en = len(re.findall(r"[\u4e00-\u9fff]", dr_body)) < 20 and len(re.findall(r"[A-Za-z]+", dr_body)) > 20

    def _ngrams(txt: str) -> Tuple[Counter[str], float]:
        if is_en:
            ws = [w.lower() for w in re.findall(r"\b[a-z]{2,}\b", txt)]
            cnt = Counter(f"{a} {b}" for a, b in zip(ws, ws[1:]))
            return cnt, max(1.0, len(ws) / 1000.0)
        cnt: Counter[str] = Counter()
        for seg in re.findall(r"[\u4e00-\u9fff]{3,}", txt):
            for n in (3, 4):
                for i in range(len(seg) - n + 1):
                    ph = seg[i : i + n]
                    if ph not in _STOP_Z:
                        cnt[ph] += 1
        return cnt, max(1.0, len(re.findall(r"[\u4e00-\u9fff]", txt)) / 1000.0)

    d_cnt, d_scale = _ngrams(dr_body)
    r_cnt, r_scale = _ngrams(ref_blob)
    author_sigs = {ph for ph, c in r_cnt.items() if c >= 2}
    overused: List[Dict[str, Any]] = []
    exempted: List[str] = []
    for ph, cnt in d_cnt.most_common(40):
        if ph in author_sigs:
            if ph not in exempted:
                exempted.append(ph)
            continue
        if cnt < min_draft_count:
            continue
        d_rate = cnt / d_scale
        r_rate = (r_cnt.get(ph, 0) + 0.25) / r_scale
        ratio = round(d_rate / max(0.05, r_rate), 2)
        if ratio >= ratio_threshold:
            overused.append({"phrase": ph, "draft_count": cnt, "ref_count": r_cnt.get(ph, 0), "relative_ratio": ratio})
    return {"overused_phrases": overused[:12], "author_exempted_phrases": exempted[:12]}


def run_plugin_audit(text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    ctx = context or {}
    vp = ctx.get("voice_profile") if isinstance(ctx.get("voice_profile"), Mapping) else (ctx.get("voice_dna") if isinstance(ctx.get("voice_dna"), Mapping) else None)
    ex = ctx.get("exemplars")
    has_ex = isinstance(ex, Sequence) and not isinstance(ex, str) and bool(ex)
    orig = ctx.get("original_text")
    pa_raw = ctx.get("protected_anchors")
    has_pa = isinstance(pa_raw, Sequence) and bool(pa_raw)
    if vp is None and not has_ex and orig is None and not has_pa:
        return {"schema_version": SCHEMA_VERSION, "plugin": "voice_dna", "passed": True, "metrics": {"domain_id": domain_id, "register": str(ctx.get("register", "")), "protected_spans_count": 0}, "protected_spans": [], "findings": []}
    if vp is None and has_ex:
        vp = extract_voice_dna(list(ex), profile_name="context_exemplars", domain_id=domain_id)
    pa = tuple(str(x) for x in pa_raw) if has_pa else ()
    return audit_voice_dna(text, domain_id=domain_id, voice_profile=vp, original_text=str(orig) if orig is not None else None, extra_anchors=pa, max_drift=float(ctx.get("max_voice_drift", 35.0)), strict_voice=bool(ctx.get("strict_voice", False)))
__all__ = ["audit_voice_dna", "build_protected_spans", "calibrate_relative_phrase_overuse", "extract_voice_dna", "run_plugin_audit"]
