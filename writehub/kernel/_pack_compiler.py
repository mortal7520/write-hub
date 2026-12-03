"""Prefix-Trie C-regex builder & rule-pack JSON compiler for WriteHub kernel."""

from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

SNAPSHOT_SCHEMA = "writehub-packs-snapshot/v5"

_META = frozenset(".^$*+?{}[]\\|()")
_SEV = {"b": "blocking", "r": "review_required", "a": "advisory"}
_REG = {
    "fp": "formal_prose", "ec": "en_clinical", "el": "en_landing", "sa": "script_av",
    "sv": "spoken_video", "eh": "ecommerce_human", "fc": "fiction_cold", "fa": "fiction_angst",
    "ev": "everyday_human", "sc": "social_cards", "mp": "microblog_punchy", "as": "academic_scholarly",
    "az": "academic_zh", "ln": "legal_normative", "od": "official_document",
}
_KEXP = {
    "i": "id", "k": "kind", "sv": "severity", "p": "patterns", "l": "literals", "m": "message", "s": "suggestion",
    "ex": "exempt_registers", "mc": "max_count", "m1k": "max_per_1k", "mt": "metric",
    "mn": "min_value", "mx": "max_value", "mg": "min_chars_before_check", "tr": "trigger_pattern",
    "rq": "requires_pattern", "pc": "prefix_chars", "mo": "max_consecutive_openers",
    "cs": "case_sensitive", "mk": "mask_code", "md": "mask_dialogue", "rp": "replacement", "h": "hints",
}
_WB_ALT_RE = re.compile(r"^(?:\\b|\(\?m\)\^)*\(\?:([^)\\?*+\[\]{}.$^]+)\)(?:\\b|\$)*$")
_TRIE_LOCK = threading.RLock()
_TRIE_CACHE: Dict[Tuple[Tuple[str, ...], int], Optional[re.Pattern[str]]] = {}


def extract_literal_terms(pattern: str) -> Optional[List[str]]:
    if not pattern:
        return None
    ps = pattern.split("|") if "|" in pattern else [pattern]
    return ps if all(p and not any(c in _META for c in p) for p in ps) else None


def compile_trie_regex(literals: Sequence[str], flags: int = 0) -> Optional[re.Pattern[str]]:
    cl = tuple(sorted({str(x) for x in literals if str(x)}, key=lambda s: (-len(s), s)))
    if not cl:
        return None
    ck = (cl, int(flags))
    with _TRIE_LOCK:
        if ck in _TRIE_CACHE:
            return _TRIE_CACHE[ck]
    root: Dict[str, Any] = {}
    for w in cl:
        nd = root
        for ch in w:
            nd = nd.setdefault(ch, {})
        nd[""] = True

    def _emit(nd: Dict[str, Any]) -> str:
        end, br, sg = "" in nd, [], []
        if not (kids := [k for k in nd if k]):
            return ""
        for ch in sorted(kids):
            sub = _emit(nd[ch])
            (br.append(re.escape(ch) + sub) if sub else sg.append(re.escape(ch)))
        if sg:
            br.append("[" + "".join(sg) + "]" if len(sg) > 1 else sg[0])
        body = br[0] if len(br) == 1 else "(?:" + "|".join(br) + ")"
        return "(?:" + body + ")?" if end else body

    pat = re.compile(_emit(root), flags)
    with _TRIE_LOCK:
        _TRIE_CACHE[ck] = pat
    return pat


def _auto_hints(ps: Sequence[str]) -> Tuple[str, ...]:
    out: List[str] = []
    for p in ps:
        if (lp := extract_literal_terms(p)):
            out.extend(lp)
        elif (m := _WB_ALT_RE.match(p)) and (lp2 := extract_literal_terms(m.group(1))):
            out.extend(lp2)
        else:
            return ()
    return tuple(dict.fromkeys(x.lower() for x in out if x)) if all(c.isascii() or ord(c) >= 0x3000 for x in out for c in x) else ()


def _normalize_raw_rule(item: Any) -> Optional[Dict[str, Any]]:
    if isinstance(item, (list, tuple)):
        return {
            "id": str(item[0]), "kind": "existence",
            "severity": _SEV.get(str(item[1]).lower(), str(item[1]).lower()),
            "patterns": [str(item[2])] if isinstance(item[2], str) else [str(x) for x in item[2]],
            "message": str(item[3]) if len(item) > 3 else str(item[0]),
            "suggestion": str(item[4]) if len(item) > 4 else "",
        }
    if isinstance(item, Mapping):
        return {
            _KEXP.get(k, k): (
                [v] if (_KEXP.get(k, k) in ("patterns", "literals") and isinstance(v, str))
                else (_SEV.get(str(v).lower(), str(v).lower()) if _KEXP.get(k, k) == "severity" else v)
            )
            for k, v in item.items()
        }
    return None


def _compile_single_rule(r: Dict[str, Any]) -> Tuple[List[str], bool]:
    fl = 0 if bool(r.get("case_sensitive", False)) else re.I
    r.setdefault("kind", "existence")
    r.setdefault("severity", "advisory")
    r["_k"], sv0 = str(r["kind"]).lower(), str(r["severity"]).lower()
    r["_sv"] = sv0 if sv0 in ("blocking", "review_required", "advisory") else "advisory"
    r["_mk"] = bool(r.get("mask_code", True))
    r["_md"] = bool(r.get("mask_dialogue", False))
    r["_flags"] = fl
    r["_exempt"] = frozenset(_REG.get(str(x), str(x)) for x in r.get("exempt_registers", ()))
    lits = [str(x) for x in (r.get("literals") or ()) if str(x)]
    rxs: List[re.Pattern[str]] = []
    has_rx = False
    ps = [str(x) for x in r.get("patterns", ())] + ([str(r["pattern"])] if r.get("pattern") else [])
    for p in ps:
        lp = extract_literal_terms(p)
        if lp:
            lits.extend(lp)
        else:
            has_rx = True
            rxs.append(re.compile(p, flags=fl))
    pure_lits = bool(r.get("literals")) and not ps and not has_rx
    if not pure_lits and lits and (tp := compile_trie_regex(lits, flags=fl)) is not None:
        rxs.insert(0, tp)
    r["_compiled"] = tuple(rxs)
    r["_pure_lits"] = tuple((x, x.lower()) for x in lits) if pure_lits else ()
    l1 = lits[0] if (len(lits) == 1 and len(rxs) == 1) else ""
    r["_lit1"], r["_lit1_low"] = l1, (l1.lower() if l1 else "")
    hs = tuple(str(x).lower() for x in (r.get("hints") or ()))
    if hs:
        r["_hints"] = hs
    elif r["_k"] == "conditional" and r.get("trigger_pattern"):
        r["_hints"] = _auto_hints((str(r["trigger_pattern"]),))
    elif lits and not l1 and not has_rx:
        r["_hints"] = tuple(dict.fromkeys(x.lower() for x in lits))
    else:
        r["_hints"] = _auto_hints(ps) if (ps and not l1) else ()
    r["_trig_lit"] = tuple(extract_literal_terms(str(r.get("trigger_pattern", ""))) or ())
    if r.get("trigger_pattern"):
        r["_trig_re"] = re.compile(str(r["trigger_pattern"]), flags=fl)
    if r.get("requires_pattern"):
        r["_req_re"] = re.compile(str(r["requires_pattern"]), flags=fl)
    return lits, has_rx


def _build_expanded_lit_map(lit_map: Mapping[str, List[Any]]) -> Dict[str, Tuple[Any, ...]]:
    keys_low = list(lit_map.keys())
    expanded: Dict[str, Tuple[Any, ...]] = {}
    for k1 in keys_low:
        acc = list(lit_map[k1])
        seen_ids = {id(x) for x in acc}
        for k2 in keys_low:
            if k2 != k1 and k2 in k1:
                for rx_sub in lit_map[k2]:
                    if id(rx_sub) not in seen_ids:
                        seen_ids.add(id(rx_sub))
                        acc.append(rx_sub)
        expanded[k1] = tuple(acc)
    return expanded


def compile_pack_bytes(path: Path, raw_b: bytes) -> Dict[str, Any]:
    raw = json.loads(raw_b.decode("utf-8-sig"))
    rules: List[Dict[str, Any]] = []
    non_lit_rules: List[Dict[str, Any]] = []
    pf_lits: List[str] = []
    lit_map: Dict[str, List[Any]] = {}
    for item in raw.get("rules", ()):
        r = _normalize_raw_rule(item)
        if r is None:
            continue
        lits, has_rx = _compile_single_rule(r)
        rules.append(r)
        if r["kind"] in ("repetition", "metric") or not r["_mk"] or has_rx or (r["_k"] == "conditional" and not r["_trig_lit"]):
            non_lit_rules.append(r)
        elif lits and r["_k"] != "conditional":
            pf_lits.extend(lits)
            for lx in dict.fromkeys(x.lower() for x in lits if x):
                lit_map.setdefault(lx, []).append(r)
        elif r["_k"] == "conditional" and r["_trig_lit"]:
            pf_lits.extend(r["_trig_lit"])
            for lx in dict.fromkeys(x.lower() for x in r["_trig_lit"] if x):
                lit_map.setdefault(lx, []).append(r)
        else:
            non_lit_rules.append(r)
    lit_tuple = tuple(dict.fromkeys(x.lower() for x in pf_lits if x)) if len(pf_lits) >= 4 else ()
    expanded_map = _build_expanded_lit_map(lit_map)
    pf_trie = compile_trie_regex(list(lit_map.keys()), flags=0) if len(lit_map) >= 4 else None
    return {
        "pack_id": str(raw.get("pack_id", path.stem)),
        "exempt_registers": frozenset(_REG.get(str(x), str(x)) for x in (raw.get("exempt_registers") or raw.get("ex") or ())),
        "rules": tuple(rules),
        "_prefilter": pf_trie,
        "_lit_tuple": lit_tuple,
        "_lit_map": expanded_map,
        "_always_rules": tuple(non_lit_rules),
    }


def load_pack_cached(
    path: Path,
    lock: threading.RLock,
    pack_cache: Dict[Tuple[int, str, int, int], Tuple[bytes, Dict[str, Any]]],
    epoch_getter: Any,
) -> Dict[str, Any]:
    st = path.stat()
    no_c, raw_b = os.environ.get("WRITEHUB_NO_CACHE") == "1", None
    pk_p = os.path.normcase(os.path.abspath(str(path)))
    with lock:
        ep = int(epoch_getter())
        key = (ep, pk_p, int(st.st_mtime_ns), int(st.st_size))
        if (ent := pack_cache.get(key)) is not None:
            if not no_c:
                return ent[1]
            raw_b = path.read_bytes()
            if ent[0] == raw_b:
                return ent[1]
    raw_b = raw_b if raw_b is not None else path.read_bytes()
    pk = compile_pack_bytes(path, raw_b)
    with lock:
        if int(epoch_getter()) == ep:
            pack_cache[key] = (raw_b, pk)
    return pk


def _snapshot_path() -> Path:
    env_home = os.environ.get("WRITEHUB_HOME", "").strip()
    if env_home:
        return Path(env_home) / "data" / "packs_compiled.pkl"
    env_data = os.environ.get("WRITEHUB_DATA_DIR", "").strip()
    if env_data:
        return Path(env_data) / "packs_compiled.pkl"
    return Path.home() / ".writehub" / "data" / "packs_compiled.pkl"


def load_packs_snapshot(packs_dir: Path) -> Dict[str, Dict[str, Any]]:
    pdir = Path(packs_dir)
    files = sorted(pdir.glob("*.json"))
    sig = [[p.name, int(st.st_mtime_ns), int(st.st_size)] for p in files for st in (p.stat(),)]
    no_c = os.environ.get("WRITEHUB_NO_CACHE") == "1"
    spath = _snapshot_path()
    raw_texts: Optional[Dict[str, str]] = None
    if not no_c and spath.is_file():
        try:
            cached = json.loads(spath.read_text(encoding="utf-8"))
            if isinstance(cached, dict) and cached.get("schema") == SNAPSHOT_SCHEMA and cached.get("sig") == sig:
                raw_texts = dict(cached.get("raw_packs") or {})
        except Exception as exc:
            _ = exc
    compiled: Dict[str, Dict[str, Any]] = {}
    if raw_texts and len(raw_texts) == len(files):
        for fp in files:
            compiled[fp.stem] = compile_pack_bytes(fp, raw_texts[fp.stem].encode("utf-8"))
        return compiled
    saved_raw: Dict[str, str] = {}
    for fp in files:
        rb = fp.read_bytes()
        saved_raw[fp.stem] = rb.decode("utf-8-sig")
        compiled[fp.stem] = compile_pack_bytes(fp, rb)
    if not no_c:
        try:
            spath.parent.mkdir(parents=True, exist_ok=True)
            tmp_p = spath.with_name(f"{spath.name}.{os.getpid()}.{threading.get_ident()}.tmp")
            tmp_p.write_text(json.dumps({"schema": SNAPSHOT_SCHEMA, "sig": sig, "raw_packs": saved_raw}, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp_p, spath)
        except OSError as exc:
            _ = exc
    return compiled
