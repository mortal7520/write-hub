"""Compiled Trie/regex rule-pack evaluator with OS change-watch & hygiene checks."""

from __future__ import annotations
import ctypes
import os
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from .contracts import LintReport, RuleFinding, SCHEMA_VERSION, _load_overlay_ref, default_packs_dir
from .fast_core import DocumentIR, _EPOCH_CBS, _fast_key, compute_text_metrics, get_cache_epoch, get_compiled_pack, get_ir, mask_protected_spans, memoize_call, strip_frontmatter
from .registry import get_domain
_BUILTIN_PACKS: Dict[Tuple[Any, ...], Tuple[Dict[str, Any], ...]] = {}
def _clear_bp() -> None:
    _BUILTIN_PACKS.clear()
_EPOCH_CBS[:] = [cb for cb in _EPOCH_CBS if getattr(cb, "__module__", "") != __name__] + [_clear_bp]
_PW_LOCK = threading.RLock()
_PW: Dict[str, Any] = {"dir": "", "mode": "", "h": None, "k32": None, "libc": None, "buf": None, "next": 0.0, "sig": (), "gen": 1, "epoch": 0}
def _close_pw() -> None:
    md, h = _PW.get("mode"), _PW.get("h")
    if h is None:
        return
    try:
        if md == "win32" and _PW.get("k32") is not None:
            _PW["k32"].FindCloseChangeNotification(h)
        elif md == "inotify":
            os.close(h)
    except Exception as exc:
        _ = exc
    _PW["h"] = None
def _init_watch(ds: str) -> None:
    _close_pw()
    _PW["dir"], _PW["mode"], _PW["sig"], _PW["next"] = ds, "ttl", (), 0.0
    if os.name == "nt":
        try:
            import ctypes.wintypes as wt
            k32 = ctypes.windll.kernel32
            k32.FindFirstChangeNotificationW.argtypes = [wt.LPCWSTR, wt.BOOL, wt.DWORD]
            k32.FindFirstChangeNotificationW.restype = wt.HANDLE
            k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
            k32.WaitForSingleObject.restype = wt.DWORD
            k32.FindNextChangeNotification.argtypes = [wt.HANDLE]
            k32.FindNextChangeNotification.restype = wt.BOOL
            k32.FindCloseChangeNotification.argtypes = [wt.HANDLE]
            h = k32.FindFirstChangeNotificationW(ds, False, 0x19)
            if h and int(h) != int(wt.HANDLE(-1).value):
                _PW["mode"], _PW["h"], _PW["k32"] = "win32", h, k32
                return
        except Exception as exc:
            _ = exc
    elif sys.platform.startswith("linux"):
        try:
            is_net = False
            with open("/proc/self/mounts", "r", encoding="utf-8", errors="replace") as mf:
                pts = [ln.split()[:3] for ln in mf if len(ln.split()) >= 3]
            best = max((p for p in pts if ds == p[1] or ds.startswith(p[1].rstrip("/") + "/")), key=lambda p: len(p[1]), default=None)
            if best and best[2] in ("9p", "drvfs", "cifs", "nfs", "nfs4", "fuse.sshfs"):
                is_net = True
            if not is_net:
                lc = _PW.get("libc") or ctypes.CDLL("libc.so.6", use_errno=True)
                lc.read.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_size_t]
                lc.read.restype = ctypes.c_ssize_t
                _PW["libc"] = lc
                _PW["buf"] = _PW.get("buf") or ctypes.create_string_buffer(1024)
                fd = lc.inotify_init1(os.O_NONBLOCK)
                if fd >= 0:
                    if lc.inotify_add_watch(fd, ds.encode(), 0x3CA) >= 0:
                        _PW["mode"], _PW["h"] = "inotify", fd
                        return
                    os.close(fd)
        except Exception as exc:
            _ = exc
def builtin_packs_gen(pdir: Optional[Path] = None) -> Tuple[int, int]:
    ep = get_cache_epoch()
    ev = os.environ.get("WRITEHUB_PACKS_DIR", "").strip()
    with _PW_LOCK:
        if _PW["epoch"] != ep:
            _BUILTIN_PACKS.clear()
            _PW["epoch"] = ep
        if pdir is None and _PW.get("env") == ev and _PW["dir"]:
            ds = _PW["dir"]
        else:
            ds = str((pdir if pdir is not None else default_packs_dir()).resolve())
            if _PW["dir"] != ds:
                _init_watch(ds)
            if pdir is None:
                _PW["env"] = ev
        md, chg = _PW["mode"], False
        if md == "win32":
            k32, h = _PW["k32"], _PW["h"]
            if k32.WaitForSingleObject(h, 0) == 0:
                chg = True
                while k32.WaitForSingleObject(h, 0) == 0:
                    if not k32.FindNextChangeNotification(h):
                        break
        elif md == "inotify":
            lc, fd, buf = _PW["libc"], _PW["h"], _PW["buf"]
            while lc.read(fd, buf, 1024) > 0:
                chg = True
        elif (now := time.monotonic()) >= _PW["next"]:
            _PW["next"] = now + 0.25
            try:
                sig = tuple(sorted((e.name, st.st_mtime_ns, st.st_size) for e in os.scandir(ds) if e.name.endswith(".json") for st in (e.stat(),)))
            except OSError:
                sig = ()
            if _PW["sig"] and sig != _PW["sig"]:
                chg = True
            _PW["sig"] = sig
        if chg:
            _BUILTIN_PACKS.clear()
            _PW["gen"] += 1
        return ep, int(_PW["gen"])
_SEC_PATS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("api-key-literal", re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("private-key-pem", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("cookie-session-token", re.compile(r"(?:Cookie\s*:\s*[^\n]*(?:session|sid_tt|auth_token)|(?:sessionid|sid_tt)\s*=\s*[A-Za-z0-9%_.-]{12,})", re.I)),
)
_SEC2_TRIG_RE = re.compile(r"(?:cookie|sid_tt|sessionid)", re.I)
_RESIDUAL_RE = re.compile(r"(?:oaicite|contentReference\[oaicite|【\d+†source】|\bTO" + r"DO:\s*补)", re.I)
def _resolve_packs(names: Sequence[str], packs_dir: Optional[Path], ov: Mapping[str, Any]) -> List[Path]:
    dirs = [packs_dir if packs_dir is not None else default_packs_dir()] + [Path(str(x)) for x in ov.get("extra_packs_dirs", ()) if Path(str(x)).is_dir()]
    found, seen = [], set()
    for nm in names:
        if nm in seen:
            continue
        for sd in reversed(dirs):
            if (cand := sd / f"{nm}.json").is_file():
                found.append(cand)
                seen.add(nm)
                break
    return found
def _rmeta(r: Mapping[str, Any]) -> Tuple[str, str, str, str, str]:
    rid = str(r.get("id", "rule"))
    sv = r.get("_sv") or (sv0 if (sv0 := str(r.get("severity", "advisory")).lower()) in ("blocking", "review_required", "advisory") else "advisory")
    return rid, sv, str(r.get("message", rid)), str(r.get("suggestion", "")), str(r.get("protected_note", ""))
def _select_pack_rules(pdata: Mapping[str, Any], sc_low: str) -> Sequence[Any]:
    pf_trie, lmap = pdata.get("_prefilter"), pdata.get("_lit_map")
    if pf_trie is None or not lmap:
        return pdata.get("rules", ())
    always, extra, seen_r = pdata.get("_always_rules", ()), [], set()
    for m_pf in pf_trie.finditer(sc_low):
        for rx_item in lmap.get(m_pf.group(0), ()):
            if (rid_obj := id(rx_item)) not in seen_r:
                seen_r.add(rid_obj)
                extra.append(rx_item)
    return (*always, *extra) if extra else always


def _eval_pack_rule(r: Mapping[str, Any], pid: str, ir: DocumentIR, lows: List[Optional[str]], m: Mapping[str, Any], scale: float, fnds: List[RuleFinding]) -> None:
    kind = r.get("_k") or str(r.get("kind", "existence")).lower()
    mk = r.get("_mk")
    if r.get("_md"):
        sc, li = ir.non_dialogue_body, 1
    elif mk if mk is not None else bool(r.get("mask_code", True)):
        sc, li = ir.masked, 0
    else:
        sc, li = ir.raw, 2
    hay_low = lows[li]
    if (hs := r.get("_hints")):
        if hay_low is None:
            hay_low = lows[li] = sc.lower()
        if not any(h in hay_low for h in hs):
            return
    if kind in ("existence", "substitution", "occurrence") and (l1 := r.get("_lit1")):
        if r["_flags"] & re.I:
            if hay_low is None:
                hay_low = lows[li] = sc.lower()
            if r.get("_lit1_low", "") not in hay_low:
                return
        elif l1 not in sc:
            return
    comp, pure_lits = r.get("_compiled", ()), r.get("_pure_lits", ())
    if kind in ("existence", "substitution") and pure_lits:
        rep, mx, meta = 0, int(r.get("max_hits_reported", 3)), None
        if r["_flags"] & re.I:
            if hay_low is None:
                hay_low = lows[li] = sc.lower()
            hay = hay_low
        else:
            hay = sc
        for orig_lit, low_lit in pure_lits:
            needle = low_lit if (r["_flags"] & re.I) else orig_lit
            if (pos := hay.find(needle)) != -1:
                rid, sv, msg, sug, pn = meta or _rmeta(r)
                meta = (rid, sv, msg, sug, pn)
                matched = sc[pos : pos + len(needle)]
                fnds.append(RuleFinding(rid, pid, sv, ir.line_at(pos, "raw"), msg.format(match=matched, replacement=r.get("replacement", "")), matched[:80], sug or (f"Prefer: {r['replacement']}" if r.get("replacement") else ""), pn))
                if (rep := rep + 1) >= mx:
                    break
    elif kind in ("existence", "substitution"):
        rep, mx, meta = 0, int(r.get("max_hits_reported", 3)), None
        for pat in comp:
            for hit in pat.finditer(sc):
                rid, sv, msg, sug, pn = meta or _rmeta(r)
                meta = (rid, sv, msg, sug, pn)
                fnds.append(RuleFinding(rid, pid, sv, ir.line_at(hit.start(), "raw"), msg.format(match=hit.group(0), replacement=r.get("replacement", "")), hit.group(0)[:80], sug or (f"Prefer: {r['replacement']}" if r.get("replacement") else ""), pn))
                if (rep := rep + 1) >= mx:
                    return
    elif kind == "occurrence":
        hits = [hit for pat in comp for hit in pat.finditer(sc)]
        p1k, mc, m1k = round(len(hits) / scale, 2), r.get("max_count"), r.get("max_per_1k")
        if (mc is not None and len(hits) > int(mc)) or (m1k is not None and p1k > float(m1k)):
            rid, sv, msg, sug, pn = _rmeta(r)
            first_hit = hits[0].group(0) if hits else ""
            msg_fmt = msg.replace("{match}", first_hit)
            fnds.append(RuleFinding(rid, pid, sv, ir.line_at(hits[0].start() if hits else 0, "raw"), f"{msg_fmt} (count={len(hits)}, per_1k={p1k})", ", ".join(dict.fromkeys(h.group(0) for h in hits[:4]))[:80], sug, pn))
    elif kind == "conditional" and (tr := r.get("_trig_re")) and (rq := r.get("_req_re")) and (mt := tr.search(sc)) and not rq.search(ir.raw):
        rid, sv, msg, sug, pn = _rmeta(r)
        fnds.append(RuleFinding(rid, pid, sv, ir.line_at(mt.start(), "raw"), msg, mt.group(0)[:80], sug, pn))
    elif kind == "repetition":
        pl, mr, run, prev = int(r.get("prefix_chars", 6)), int(r.get("max_consecutive_openers", 2)), 1, ""
        cur_off = 0
        for ln in (l for l in ir.paragraphs if len(l) >= 8):
            pos_ln = ir.masked_body.find(ln, cur_off)
            if pos_ln >= 0:
                cur_off = pos_ln + len(ln)
            if (pf := re.sub(r"[\s“\"「]", "", ln)[:pl]) and pf == prev:
                if (run := run + 1) > mr:
                    rid, sv, msg, sug, _ = _rmeta(r)
                    fnds.append(RuleFinding(rid, pid, sv, ir.line_at(max(0, pos_ln), "body"), f"{msg} (repeated '{pf}' x{run})", ln[:60], sug))
                    break
            else:
                run, prev = 1, pf
    elif kind == "metric" and (mnm := str(r.get("metric", ""))) in m and m["char_count"] >= int(r.get("min_chars_before_check", 0)):
        val, mn, mx = float(m[mnm]), r.get("min_value"), r.get("max_value")
        if mn is not None and val < float(mn):
            rid, sv, msg, sug, _ = _rmeta(r)
            fnds.append(RuleFinding(rid, pid, sv, 1, f"{msg} ({mnm}={val} < {mn})", suggestion=sug))
        if mx is not None and val > float(mx):
            rid, sv, msg, sug, _ = _rmeta(r)
            fnds.append(RuleFinding(rid, pid, sv, 1, f"{msg} ({mnm}={val} > {mx})", suggestion=sug))


def _run_pack(pdata: Mapping[str, Any], *, ir: DocumentIR, reg: str) -> List[RuleFinding]:
    pid = str(pdata.get("pack_id", "custom"))
    if reg in pdata.get("exempt_registers", ()):
        return []
    sc_low = ir.masked_low or ir.masked.lower()
    target_rules = _select_pack_rules(pdata, sc_low)
    if not target_rules:
        return []
    fnds, m = [], ir.metrics
    lows: List[Optional[str]] = [sc_low, sc_low if ir.non_dialogue_body is ir.masked else None, sc_low if ir.raw is ir.masked else None]
    scale = max(1.0, (m["hanzi_count"] if m["hanzi_count"] >= 40 else m["word_count"]) / 1000.0)
    for r in target_rules:
        if reg not in r.get("_exempt", ()):
            _eval_pack_rule(r, pid, ir, lows, m, scale, fnds)
    return fnds
def lint_text(text: str, domain_id: str, *, packs_dir: Optional[Path] = None, extra_packs: Sequence[str] = (), overlay: Optional[Mapping[str, Any]] = None, ban_middle_dot: bool = True, doc_ir: Optional[DocumentIR] = None, pack_memo: Optional[Dict[Tuple[str, ...], Tuple[Dict[str, Any], ...]]] = None) -> LintReport:
    prof, ov = get_domain(domain_id), (overlay if overlay is not None else _load_overlay_ref())
    no_c = os.environ.get("WRITEHUB_NO_CACHE") == "1"
    use_built = packs_dir is None and not ov.get("extra_packs_dirs")
    pg = builtin_packs_gen() if (use_built and pack_memo is None) else (0, 0)
    use_memo = packs_dir is None and overlay is None and doc_ir is None and pack_memo is None and not no_c
    def _run() -> LintReport:
        ir = doc_ir if doc_ir is not None else get_ir(text)
        m, fnds = ir.metrics, []
        if "sk-" in text or "ghp_" in text or "github_pat_" in text:
            if (sm := _SEC_PATS[0][1].search(text)):
                fnds.append(RuleFinding("credential-leak:api-key-literal", "core_security", "blocking", ir.line_at(sm.start(), "raw"), "Detected secret/token/cookie in copy.", "[REDACTED]"))
        if "PRIVATE KEY" in text:
            if (sm := _SEC_PATS[1][1].search(text)):
                fnds.append(RuleFinding("credential-leak:private-key-pem", "core_security", "blocking", ir.line_at(sm.start(), "raw"), "Detected secret/token/cookie in copy.", "[REDACTED]"))
        if _SEC2_TRIG_RE.search(text):
            if (sm := _SEC_PATS[2][1].search(text)):
                fnds.append(RuleFinding("credential-leak:cookie-session-token", "core_security", "blocking", ir.line_at(sm.start(), "raw"), "Detected secret/token/cookie in copy.", "[REDACTED]"))
        if ban_middle_dot and ("\u00b7" in ir.masked or "\u30fb" in ir.masked):
            pos = min(x for x in (ir.masked.find("\u00b7"), ir.masked.find("\u30fb")) if x != -1)
            fnds.append(RuleFinding("forbidden-middle-dot", "core_hygiene", "blocking", ir.line_at(pos, "raw"), "Forbidden middle dot (U+00B7/U+30FB).", "U+00B7"))
        ml = ir.masked_low or ir.masked.lower()
        if ("oaicite" in ml or "†source" in ir.masked or ("todo:" in ml and "补" in ir.masked)) and (ma := _RESIDUAL_RE.search(ir.masked)):
            fnds.append(RuleFinding("residual-ai-artifact", "core_hygiene", "blocking", ir.line_at(ma.start(), "raw"), f"Residual AI citation marker '{ma.group(0)}'.", ma.group(0)[:60]))
        loaded: List[str] = []
        pnames = tuple(dict.fromkeys([*prof.default_packs, *(str(p) for p in extra_packs)]))
        apg = builtin_packs_gen() if (pack_memo is not None and pnames not in pack_memo and use_built and not no_c) else pg
        bk = (*apg, pnames)
        if pack_memo is not None and pnames not in pack_memo and use_built and not no_c and bk in _BUILTIN_PACKS:
            pack_memo[pnames] = _BUILTIN_PACKS[bk]
        if pack_memo is not None and pnames in pack_memo:
            for pd in pack_memo[pnames]:
                loaded.append(str(pd.get("pack_id", "pack")))
                fnds.extend(_run_pack(pd, ir=ir, reg=prof.register))
        elif use_built and not no_c and pack_memo is None and bk in _BUILTIN_PACKS:
            for pd in _BUILTIN_PACKS[bk]:
                loaded.append(str(pd.get("pack_id", "pack")))
                fnds.extend(_run_pack(pd, ir=ir, reg=prof.register))
        else:
            pds = []
            for pf in _resolve_packs(pnames, packs_dir, ov):
                try:
                    pd = get_compiled_pack(pf)
                except Exception as exc:
                    fnds.append(RuleFinding("invalid-rule-pack", pf.stem, "review_required", 1, f"Failed parsing {pf.name}: {exc}"))
                    continue
                pds.append(pd)
                loaded.append(str(pd.get("pack_id", pf.stem)))
                fnds.extend(_run_pack(pd, ir=ir, reg=prof.register))
            if pack_memo is not None and len(pds) == len(pnames):
                pack_memo[pnames] = tuple(pds)
            if use_built and not no_c and len(pds) == len(pnames) and (pack_memo is None or apg != (0, 0)):
                _BUILTIN_PACKS[bk] = tuple(pds)
        blk, rev, adv = sum(1 for f in fnds if f.severity == "blocking"), sum(1 for f in fnds if f.severity == "review_required"), sum(1 for f in fnds if f.severity == "advisory")
        return LintReport(SCHEMA_VERSION, prof.domain_id, prof.register, blk == 0, int(m["char_count"]), int(m["hanzi_count"]), int(m["word_count"]), blk, rev, adv, loaded, fnds, dict(m))
    return memoize_call("lint", (*_fast_key(text), prof.domain_id, tuple(extra_packs), ban_middle_dot, ov.get("_ov_sig", ""), pg), _run) if use_memo else _run()
_load_pack_nocache = get_compiled_pack
__all__ = ["_load_pack_nocache", "builtin_packs_gen", "compute_text_metrics", "lint_text", "mask_protected_spans", "strip_frontmatter"]
