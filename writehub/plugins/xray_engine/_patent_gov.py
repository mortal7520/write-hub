"""Patent claim antecedent/dependency, GB/T 9704, clinical dosing & L10n X-Ray checks."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List, Mapping, Optional

from ...kernel.fast_core import DocumentIR, mk_fnd as _f

_CLAIM_LN_RE = re.compile(r"(?m)^(\d+)\.\s+(.+?)(?=(?:\n\d+\.\s)|\Z)", re.DOTALL)
_CLAIMS_HDR_RE = re.compile(r"(?im)^#{1,3}\s*(?:Claims|权利要求书?)")
_SAID_ZH_RE = re.compile(r"所述([\u4e00-\u9fff]{2,8}?)(?=[的与和及或设位于连接、，。；：\s]|$)")
_SAID_EN_RE = re.compile(r"\bsaid\s+([a-z][a-z0-9_-]*(?:\s+[a-z0-9_-]+){0,2})\b", re.I)
_DEP_GRP_RE = re.compile(
    r"(?:根据|如)?权利要求\s*(\d+(?:\s*(?:或者|以及|[、,，或和与及至到\-~]|or|and|to)\s*\d+)*)|\bclaims?\s+(\d+(?:\s*(?:[,/\-~]|or|and|to)\s*\d+)*)",
    re.I,
)
_DEP_RNG_RE = re.compile(r"(\d+)\s*(?:[至到\-~]|to)\s*(\d+)", re.I)
_GOV_LVLS = tuple(
    (i, re.compile(p))
    for i, p in (
        (1, r"^[一二三四五六七八九十]+、"),
        (2, r"^[（(][一二三四五六七八九十]+[)）]"),
        (3, r"^\d+[.．、]\s*\S"),
        (4, r"^[（(]\d+[)）]"),
    )
)
_DOSE_RE = re.compile(r"(?:(?<![0-9])\.\d+\s*(?:mg|mcg|g|mL|IU)\b|(?:\d+\.0+\s*(?:mg|mcg|mL)\b)|\b\d+\s*U\b|\b(?:q\.d\.|q\.o\.d\.)(?=\s|[，。,.;；)）]|$))")
_PH_TOK_RE = re.compile(r"\{\{[A-Za-z0-9_.:-]+\}\}|\{[A-Za-z_][A-Za-z0-9_.:-]*\}|%(?:\([A-Za-z0-9_]+\))?(?:\d+\$)?[sdif]")
_ICU_COMPLEX_RE = re.compile(r"\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*,\s*(plural|select|selectordinal)\b")
_HTML_TAG_RE = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9]*)\b[^>]*>")
_NEWS_OP_RE = re.compile(r"(?:笔者认为|小编觉得|我认为|依我看)")


def _claim_refs(s: str, defined: Optional[Mapping[int, Any]] = None) -> List[int]:
    out: List[int] = []
    for m in _DEP_GRP_RE.finditer(s):
        def _exp(rm: re.Match[str]) -> str:
            lo, hi = int(rm.group(1)), int(rm.group(2))
            if hi < lo:
                out.extend((lo, hi))
            elif defined is not None:
                if (miss := next((x for x in range(lo, hi + 1) if x not in defined), None)) is not None:
                    out.append(miss)
                out.extend(k for k in sorted(defined) if lo <= k <= hi)
            else:
                out.extend(range(lo, hi + 1) if hi - lo <= 10000 else (lo, hi, -1))
            return ""

        rem = _DEP_RNG_RE.sub(_exp, m.group(1) or m.group(2) or "")
        out.extend(int(n) for n in re.findall(r"\d+", rem))
    return out


def audit_patent_claims(ir: DocumentIR) -> List[Dict[str, Any]]:
    hm = _CLAIMS_HDR_RE.search(ir.raw)
    scope = ir.raw[hm.start():] if hm else ir.raw
    off, fnds = len(ir.raw) - len(scope), []
    claims = {int(m.group(1)): (m.group(2), off + m.start()) for m in _CLAIM_LN_RE.finditer(scope)}
    for cn, (cb, cs) in claims.items():
        refs = _claim_refs(cb, claims)
        anc: set[int] = set()
        st_dfs: Dict[int, int] = {cn: 1}
        bad = False

        def _walk(cur: int, nxt: int) -> None:
            nonlocal bad
            if bad:
                return
            if nxt >= cur or nxt not in claims or st_dfs.get(nxt) == 1:
                bad = True
                return
            anc.add(nxt)
            if st_dfs.get(nxt) == 2:
                return
            st_dfs[nxt] = 1
            for dr in _claim_refs(claims[nxt][0], claims):
                _walk(nxt, dr)
            st_dfs[nxt] = 2

        for r in refs:
            _walk(cn, r)
        if bad:
            fnds.append(_f("patent-invalid-claim-dependency", "blocking", ir.line_at(cs, "raw"), f"Claim {cn} references missing/forward/cyclic claim {refs}.", cb[:40], "Depend only on acyclic prior claims."))
        pctx = "\n".join(claims[r][0] for r in sorted(anc) if r in claims and r < cn)
        for sm in _SAID_ZH_RE.finditer(cb):
            t = sm.group(1).rstrip("上下内外中端") or sm.group(1)
            if t not in (pr := pctx + "\n" + cb[:sm.start()]) and (t[-2:] if len(t) >= 3 else t) not in pr:
                fnds.append(_f("patent-missing-antecedent-basis", "blocking", ir.line_at(cs + sm.start(), "raw"), f"Claim {cn} '所述{t}' lacks antecedent.", f"所述{t}", f"Introduce '{t}' first."))
                break
        for em in _SAID_EN_RE.finditer(cb):
            if em.group(1).lower() not in (pctx + "\n" + cb[:em.start()]).lower():
                fnds.append(_f("patent-missing-antecedent-basis", "blocking", ir.line_at(cs + em.start(), "raw"), f"Claim {cn} 'said {em.group(1)}' lacks antecedent.", f"said {em.group(1)}", f"Introduce 'a {em.group(1)}' first."))
                break
    return fnds


def audit_gov_gbt9704(ir: DocumentIR) -> List[Dict[str, Any]]:
    fnds, lvls, hier_reported = [], [], False
    for idx, ln in enumerate(ir.raw.splitlines(), start=1):
        st = ln.strip()
        if ("发文字号" in st or re.search(r"[\u4e00-\u9fff]{2,6}\[\d{4}\]\d+号", st)) and re.search(r"\[\d{4}\]\d+号", st):
            fnds.append(_f("gov-wenhao-halfwidth-bracket", "review_required", idx, "Use full-width brackets 〔YYYY〕.", st[:40], "Swap [YYYY] -> 〔YYYY〕."))
        if re.match(r"^(?:成文日期|日期)[：:]?\s*(?:[一二三四五六七八九〇零○]+年|\d{4}年(?:0\d月|\d{1,2}月0\d日))", st):
            fnds.append(_f("gov-date-format-gbt9704", "advisory", idx, "GB/T 9704-2012 §7.3.5.4 closing date uses full Arabic numerals without zero-padding (YYYY年M月D日).", st[:36], "Format as 2026年5月1日"))
        for lvl, pat in _GOV_LVLS:
            if pat.match(st):
                if not hier_reported and ((lvls and lvl - lvls[-1] > 1) or (not lvls and lvl > 1)):
                    fnds.append(_f("gov-hierarchy-level-skip", "review_required", idx, f"Invalid GB/T 9704 jump to level {lvl}.", st[:40], "Follow 一、->（一）->1.->（1）."))
                    hier_reported = True
                lvls.append(lvl)
                break
    return fnds


def audit_vertical_safety(text: str, ir: DocumentIR, dom: str, source_text: str) -> List[Dict[str, Any]]:
    fnds: List[Dict[str, Any]] = []
    if dom == "medical_clinical" and (md := _DOSE_RE.search(ir.masked)):
        fnds.append(_f("clinical-unsafe-dose-notation", "blocking", ir.line_at(md.start(), "raw"), f"High-risk clinical notation '{md.group(0)}' (Do-Not-Use list).", md.group(0), "Write leading zero (0.5 mg), no trailing zero, full 'units'/'daily'."))
    if dom == "news_journalism" and len(ir.clean_body) >= 100:
        if (mo := _NEWS_OP_RE.search(ir.masked)):
            fnds.append(_f("news-editorial-intrusion", "review_required", ir.line_at(mo.start(), "raw"), f"First-person '{mo.group(0)}' in news.", mo.group(0), "Attribute to named sources."))
        if not re.search(r"(?:\d{1,2}月\d{1,2}日|今天|昨日|本周|\d{4}年|\b20\d{2}\b)", " ".join(ir.paragraphs[:2])):
            fnds.append(_f("news-missing-5w1h-time", "advisory", 1, "News lead lacks explicit date/time.", "", "Add 5W1H temporal anchor."))
    if source_text.strip() and (dom == "bilingual_localization" or _PH_TOK_RE.search(source_text) or _ICU_COMPLEX_RE.search(source_text)):
        if (
            Counter(_PH_TOK_RE.findall(source_text)) != Counter(_PH_TOK_RE.findall(text))
            or Counter(_ICU_COMPLEX_RE.findall(source_text)) != Counter(_ICU_COMPLEX_RE.findall(text))
            or Counter(_HTML_TAG_RE.findall(source_text)) != Counter(_HTML_TAG_RE.findall(text))
        ):
            fnds.append(_f("xray-l10n-placeholder-mismatch", "blocking", 1, "Localization placeholder, ICU argument, or HTML tag mismatch vs source.", "", "Match all {var}/{{icu}}/%s and tags."))
    return fnds
