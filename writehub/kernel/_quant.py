"""Canonical quantity, SI unit, thousands-comma, CJK magnitude & polarity parser for kernel/plugins."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Set, Tuple

_VER_MASK_RE = re.compile(
    r"\bv\d+(?:\.\d+)+\b|\b\d+\.\d+\.\d+(?:\.\d+)*\b|\b(?:19|20)\d{2}[-/.]\d{1,2}(?:[-/.]\d{1,2})?\b|\bport\s+\d{2,5}\b",
    re.I,
)
_HTTP_CODE_RE = re.compile(r"\bHTTP(?:/\d(?:\.\d)?)?\s*([1-5]\d{2})\b", re.I)
_SUBCLAUSE_SPLIT_RE = re.compile(
    r"[，；;。！？!?\n]+|(?<!\d),(?!\d)|(?<!\d)\.\s+|\s+(?:and|while|whereas)\s+|(?:而|并且|同时)(?=[A-Za-z\u4e00-\u9fff])",
    re.I,
)
QUANTITY_RE = re.compile(
    r"(?<![A-Za-z0-9_./\-−])([+\-−])?\s*([¥$€£])?\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(?!\.\d)\s*(万|亿)?\s*"
    r"(%|ms|us|ns|s|sec|secs|min|mins|h|hr|hrs|hz|khz|mhz|ghz|kb|mb|gb|tb|pb|fps|qps|rps|bps|lufs|"
    r"cny|usd|rmb|eur|gbp|port|users?|active\s+users?|nodes?|runs?|scripts?|files?|modules?|tests?|items?|cards?|slides?|pages?|chapters?|endpoints?|bugs?|cases?|"
    r"x|倍|毫秒|微秒|秒|分钟|小时|天|个月|年|元|美元|欧元|英镑|人|名|个节点|个文件|个脚本|个模块|个测试|项测试|项单测|张图|张卡片|项|页|章|篇|集|次|条|行|字)?(?![A-Za-z])",
    re.I,
)

_SI_FACTORS: Dict[str, Tuple[str, float]] = {
    "ns": ("ms", 1e-6), "us": ("ms", 1e-3), "微秒": ("ms", 1e-3), "ms": ("ms", 1.0), "毫秒": ("ms", 1.0),
    "s": ("ms", 1000.0), "sec": ("ms", 1000.0), "secs": ("ms", 1000.0), "秒": ("ms", 1000.0),
    "min": ("ms", 60_000.0), "mins": ("ms", 60_000.0), "分钟": ("ms", 60_000.0),
    "h": ("ms", 3_600_000.0), "hr": ("ms", 3_600_000.0), "hrs": ("ms", 3_600_000.0), "小时": ("ms", 3_600_000.0),
    "kb": ("mb", 1.0 / 1024.0), "mb": ("mb", 1.0), "gb": ("mb", 1024.0), "tb": ("mb", 1_048_576.0), "pb": ("mb", 1_073_741_824.0),
    "hz": ("hz", 1.0), "khz": ("hz", 1000.0), "mhz": ("hz", 1_000_000.0), "ghz": ("hz", 1_000_000_000.0),
    "¥": ("cny", 1.0), "元": ("cny", 1.0), "rmb": ("cny", 1.0), "cny": ("cny", 1.0),
    "$": ("usd", 1.0), "美元": ("usd", 1.0), "usd": ("usd", 1.0),
    "€": ("eur", 1.0), "欧元": ("eur", 1.0), "eur": ("eur", 1.0),
    "£": ("gbp", 1.0), "英镑": ("gbp", 1.0), "gbp": ("gbp", 1.0),
    "%": ("%", 1.0), "x": ("x", 1.0), "倍": ("x", 1.0),
    "user": ("users", 1.0), "users": ("users", 1.0), "active users": ("users", 1.0), "active user": ("users", 1.0), "人": ("users", 1.0), "名": ("users", 1.0),
    "node": ("nodes", 1.0), "nodes": ("nodes", 1.0), "个节点": ("nodes", 1.0),
    "script": ("scripts", 1.0), "scripts": ("scripts", 1.0), "个脚本": ("scripts", 1.0),
    "file": ("files", 1.0), "files": ("files", 1.0), "个文件": ("files", 1.0),
    "module": ("modules", 1.0), "modules": ("modules", 1.0), "个模块": ("modules", 1.0),
    "test": ("tests", 1.0), "tests": ("tests", 1.0), "个测试": ("tests", 1.0), "项测试": ("tests", 1.0), "项单测": ("tests", 1.0),
    "item": ("items", 1.0), "items": ("items", 1.0), "项": ("items", 1.0),
    "card": ("cards", 1.0), "cards": ("cards", 1.0), "张图": ("cards", 1.0), "张卡片": ("cards", 1.0),
    "chapter": ("chapters", 1.0), "chapters": ("chapters", 1.0), "章": ("chapters", 1.0),
    "字": ("chars", 1.0), "page": ("pages", 1.0), "pages": ("pages", 1.0), "页": ("pages", 1.0),
}

_NEG_OUTCOME_RE = re.compile(
    r"(?:失败率|错误率|故障率|丢包率|亏损|赤字|崩溃|超时|宕机|瘫痪|\b(?:failure\s+rate|error\s+rate|outage|downtime|crash|deficit)\b)",
    re.I,
)
_POS_OUTCOME_RE = re.compile(
    r"(?:通过率|成功率|命中率|完好率|可用性|零宕机|零故障|无宕机|盈利|\b(?:pass\s+rate|success\s+rate|hit\s+rate|uptime|zero\s+downtime)\b)",
    re.I,
)
_ZERO_SHIELD_RE = re.compile(r"(?:零|无|0\s*个?|zero|no)\s*(?:宕机|故障|错误|失败|崩溃|downtime|outage|failures?|errors?)", re.I)
_DIR_UP_RE = re.compile(r"(?:上升|增加|暴涨|上涨|升至|提高|增长|飙升|\b(?:increased?|rose|risen|grew|grown|climbed)\b)", re.I)
_DIR_DOWN_RE = re.compile(r"(?:下降|降低|缩减|降至|减少|下跌|压缩|\b(?:dropped?|decreased?|reduced?|fell|lowered|cut)\b)", re.I)
_GENERIC_METRIC_WORDS = frozenset({
    "latency", "throughput", "memory", "usage", "utilization", "ratio", "score", "time", "speed",
    "延迟", "耗时", "占用率", "使用率", "命中率", "通过率", "失败率", "错误率", "吞吐", "吞吐量", "内存", "系统", "服务",
})
_SUBJ_STOP = frozenset({
    "高达", "仅", "仅为", "升至", "降至", "达到", "突破", "实现", "保障", "导致", "上升", "下降", "增加", "减少",
    "served", "active", "baseline", "measured", "only", "across", "with", "from", "dropped", "increased", "rate",
    "went", "achieving", "reduction", "speedup", "new",
})


def parse_number_float(int_part: str, dec_part: str = "", mag: str = "", sign: str = "") -> float:
    base = float(int_part.replace(",", "") + (("." + dec_part) if dec_part else ""))
    if mag == "万":
        base *= 10_000.0
    elif mag == "亿":
        base *= 100_000_000.0
    if sign in ("-", "−"):
        base = -base
    return round(base, 6)


def canonicalize_unit(prefix_sym: str, unit_raw: str) -> Tuple[str, float]:
    u = re.sub(r"\s+", " ", (unit_raw or prefix_sym or "").strip().lower())
    if prefix_sym and not unit_raw:
        u = prefix_sym.strip().lower()
    if u in _SI_FACTORS:
        return _SI_FACTORS[u]
    return (u, 1.0)


def detect_clause_polarity(clause: str) -> int:
    if _ZERO_SHIELD_RE.search(clause) or _POS_OUTCOME_RE.search(clause):
        return 1
    if _NEG_OUTCOME_RE.search(clause):
        return -1
    return 0


def detect_clause_direction(clause: str) -> int:
    has_up = bool(_DIR_UP_RE.search(clause))
    has_dn = bool(_DIR_DOWN_RE.search(clause))
    if has_up and not has_dn:
        return 1
    if has_dn and not has_up:
        return -1
    return 0


def extract_subject_tokens(clause: str) -> Set[str]:
    low_cl = _HTTP_CODE_RE.sub(" ", clause.lower())
    cleaned = QUANTITY_RE.sub(" ", low_cl)
    compound = re.findall(r"\b(?:service|model|node|system|tier|phase)\s+[a-z0-9]+\b", cleaned)
    toks = re.findall(r"[a-z][a-z0-9_]{1,15}|[\u4e00-\u9fff]{2,4}", cleaned)
    out: Set[str] = {re.sub(r"\s+", "_", c) for c in compound}
    for t in toks:
        for sw in ("高达", "升至", "降至", "上升", "下降", "增加", "减少", "突破", "保障", "导致", "仅"):
            if len(t) > 2 and t.endswith(sw):
                t = t[: -len(sw)]
            if len(t) > 2 and t.startswith(sw):
                t = t[len(sw) :]
        if len(t) >= 2 and t not in _SUBJ_STOP:
            out.add(t)
    return out


def extract_5tuples(text: str) -> List[Dict[str, Any]]:
    tuples: List[Dict[str, Any]] = []
    safe_text = _VER_MASK_RE.sub(" ", text)
    for sub_clause in _SUBCLAUSE_SPLIT_RE.split(safe_text):
        sc = sub_clause.strip()
        if not sc:
            continue
        pol = detect_clause_polarity(sc)
        direction = detect_clause_direction(sc)
        subj = extract_subject_tokens(sc)
        entities = {w for w in subj if w not in _GENERIC_METRIC_WORDS}
        for hm in _HTTP_CODE_RE.finditer(sc):
            tuples.append({
                "raw": hm.group(0).strip(), "clause": sc, "subjects": subj, "entities": entities,
                "metric": "http_status", "polarity": pol, "direction": direction,
                "value": float(hm.group(1)), "unit": "http_status",
            })
        sc_no_http = _HTTP_CODE_RE.sub(" ", sc)
        for m in QUANTITY_RE.finditer(sc_no_http):
            sgn, sym, ip, dp, mag, unit = m.group(1) or "", m.group(2) or "", m.group(3), m.group(4) or "", m.group(5) or "", m.group(6) or ""
            raw_tok = m.group(0).strip()
            if not sgn and not sym and not mag and not unit and "," not in ip and not dp:
                if 1900 <= int(ip) <= 2099:
                    continue
            val = parse_number_float(ip, dp, mag, sgn)
            b_unit, factor = canonicalize_unit(sym, unit)
            c_val = round(val * factor, 6)
            metric_hint = next((w for w in ("占用率", "命中率", "通过率", "失败率", "延迟", "吞吐", "内存", "latency", "cpu", "cache", "memory", "users", "speedup") if w in sc.lower()), b_unit or "scalar")
            tuples.append({
                "raw": raw_tok,
                "clause": sc,
                "subjects": subj,
                "entities": entities,
                "metric": metric_hint,
                "polarity": pol,
                "direction": direction,
                "value": c_val,
                "unit": b_unit,
            })
    return tuples


def values_close(a: float, b: float, rel_tol: float = 0.005) -> bool:
    if a == b:
        return True
    scale = max(abs(a), abs(b), 1e-9)
    return abs(a - b) / scale <= rel_tol


__all__ = [
    "QUANTITY_RE", "canonicalize_unit", "detect_clause_polarity",
    "extract_5tuples", "extract_subject_tokens", "parse_number_float", "values_close",
]
