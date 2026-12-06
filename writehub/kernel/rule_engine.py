"""Compiled Trie/regex rule-pack evaluator with OS change-watch & hygiene checks."""

from __future__ import annotations
import ctypes
import os
import re
import sys
import threading
import time
from pathlib import Path, PureWindowsPath
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from ._lint_filters import filter_findings, load_accepted_vocab
from ._pack_compiler import _UNSAFE_LOWER
from itertools import islice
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
    _PW["dir"], _PW["mode"], _PW["sig"], _PW["next"] = ds, "ttl", None, 0.0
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
                _BUILTIN_PACKS.clear()
                _PW["gen"] += 1
            _PW["env"] = ev if pdir is None else None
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
            if _PW["sig"] is not None and sig != _PW["sig"]:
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
        # Both CLI and HTTP receive pack names. Treat them as IDs on every OS.
        if not nm or nm in (".", "..") or PureWindowsPath(nm).name != nm or ":" in nm or "\x00" in nm:
            continue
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
def _rule_hits(rule: Mapping[str, Any], source: str, lowered: Optional[str]):
    for literal, low in rule["_literals"]:
        if not rule["_flags"]:
            pos = source.find(literal)
        elif lowered is not None and not _UNSAFE_LOWER.search(literal):
            pos = lowered.find(low)
        else:
            hit = re.search(re.escape(literal), source, rule["_flags"])
            pos = hit.start() if hit else -1
        if pos >= 0:
            yield pos, source[pos:pos + len(literal)]
    for pattern in rule["_compiled"]:
        for hit in pattern.finditer(source):
            yield hit.start(), hit.group()


def _occurrences(rule: Mapping[str, Any], source: str, lowered: Optional[str]):
    patterns = rule["_compiled"]
    if lowered is not None and rule["_occurrence_terms"]:
        present = [term for term in rule["_occurrence_terms"] if term in lowered]
        if not present:
            return
        if len(present) == 1:
            term = present[0]
            pos = lowered.find(term)
            while pos >= 0:
                hit = patterns[0].match(source, pos)
                if hit:
                    yield hit
                pos = lowered.find(term, hit.end() if hit else pos + 1)
            return
    for pattern in patterns:
        yield from pattern.finditer(source)


def _eval_pack_rule(r: Mapping[str, Any], pid: str, ir: DocumentIR, sc: str, filtered: Optional[str], m: Mapping[str, Any], scale: float, fnds: List[RuleFinding]) -> None:
    kind = r["_k"]
    hints = r["_hints"]
    if kind not in ("metric", "repetition") and filtered is not None and hints:
        for h in hints:
            if h in filtered:
                break
        else:
            return
    if kind in ("existence", "substitution"):
        limit = max(0, int(r.get("max_hits_reported", 3)))
        for pos, matched in islice(_rule_hits(r, sc, filtered), limit):
            rid, sv, msg, sug, pn = _rmeta(r)
            replacement = r.get("replacement", "")
            message = msg.format(match=matched, replacement=replacement)
            fnds.append(RuleFinding(rid, pid, sv, ir.line_at(pos, "raw"), message, matched[:80], sug or (f"Prefer: {replacement}" if replacement else ""), pn))
    elif kind == "occurrence":
        matches = _occurrences(r, sc, filtered)
        sample = list(islice(matches, 4))
        count = len(sample) + sum(1 for _ in matches)
        p1k, mc, m1k = round(count / scale, 2), r.get("max_count"), r.get("max_per_1k")
        if (mc is not None and count > int(mc)) or (m1k is not None and p1k > float(m1k)):
            rid, sv, msg, sug, pn = _rmeta(r)
            first_hit = sample[0].group() if sample else ""
            msg_fmt = msg.replace("{match}", first_hit)
            fnds.append(RuleFinding(rid, pid, sv, ir.line_at(sample[0].start() if sample else 0, "raw"), f"{msg_fmt} (count={count}, per_1k={p1k})", ", ".join(dict.fromkeys(h.group() for h in sample))[:80], sug, pn))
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


def _safe_lower(source: str, cached: Optional[str] = None) -> Optional[str]:
    if not source.isascii() and _UNSAFE_LOWER.search(source):
        return None
    return cached if cached is not None else source.lower()


def _run_pack(pdata: Mapping[str, Any], *, ir: DocumentIR, reg: str,
              lowered: Optional[Dict[int, Optional[str]]] = None) -> List[RuleFinding]:
    pid = str(pdata.get("pack_id", "custom"))
    if reg in pdata.get("exempt_registers", ()):
        return []
    if lowered is None:
        lowered = {id(ir.masked): _safe_lower(ir.masked, ir.masked_low or None)}
    rules = pdata["rules"]
    prefilter = pdata.get("_prefilter")
    if prefilter is not None:
        masked = lowered[id(ir.masked)]
        if masked is not None and not prefilter.search(masked):
            rules = pdata["_always_rules"]
    if not rules:
        return []
    fnds: List[RuleFinding] = []
    m: Optional[Mapping[str, Any]] = None
    scale = 1.0
    for r in rules:
        if reg not in r["_exempt"]:
            if m is None and r["_k"] in ("occurrence", "metric"):
                m = ir.metrics
                scale = max(1.0, (m["hanzi_count"] if m["hanzi_count"] >= 40 else m["word_count"]) / 1000.0)
            sc = ir.non_dialogue_body if r["_md"] else ir.masked if r["_mk"] else ir.raw
            key = id(sc)
            if key not in lowered:
                lowered[key] = _safe_lower(sc)
            try:
                _eval_pack_rule(r, pid, ir, sc, lowered[key], m if m is not None else {}, scale, fnds)
            except (ValueError, TypeError, KeyError, IndexError) as exc:
                fnds.append(RuleFinding("invalid-rule-pack", pid, "review_required", 1,
                                        f"Invalid rule {r.get('id', 'rule')}: {exc}"))
    return fnds
def lint_text(text: str, domain_id: str, *, packs_dir: Optional[Path] = None, extra_packs: Sequence[str] = (), overlay: Optional[Mapping[str, Any]] = None, ban_middle_dot: bool = True, doc_ir: Optional[DocumentIR] = None, pack_memo: Optional[Dict[Tuple[str, ...], Tuple[Dict[str, Any], ...]]] = None, profile: bool = False) -> LintReport:
    prof, ov = get_domain(domain_id), (overlay if overlay is not None else _load_overlay_ref())
    no_c = os.environ.get("WRITEHUB_NO_CACHE") == "1"
    use_built = packs_dir is None and not ov.get("extra_packs_dirs")
    pg = builtin_packs_gen() if (use_built and pack_memo is None) else (0, 0)
    vk = ("_vocab", ov.get("_ov_sig", ""))
    if pack_memo is not None and vk in pack_memo:
        vocab, v_sig = pack_memo[vk]
    else:
        vocab, v_sig = load_accepted_vocab(ov)
        if pack_memo is not None:
            pack_memo[vk] = (vocab, v_sig)
    use_memo = use_built and overlay is None and doc_ir is None and pack_memo is None and not no_c and not profile
    def _run() -> LintReport:
        ir = doc_ir if (doc_ir is not None and doc_ir.raw == text) else get_ir(text)
        fnds: List[RuleFinding] = []
        if "sk-" in text or "ghp_" in text or "github_pat_" in text:
            if (sm := _SEC_PATS[0][1].search(text)):
                fnds.append(RuleFinding("credential-leak:api-key-literal", "core_security", "blocking", ir.line_at(sm.start(), "raw"), "Detected secret/token/cookie in copy.", "[REDACTED]"))
        if "PRIVATE KEY" in text:
            if (sm := _SEC_PATS[1][1].search(text)):
                fnds.append(RuleFinding("credential-leak:private-key-pem", "core_security", "blocking", ir.line_at(sm.start(), "raw"), "Detected secret/token/cookie in copy.", "[REDACTED]"))
        raw_low = _safe_lower(text, (ir.masked_low or None) if ir.masked is text else None)
        lowered = {id(text): raw_low}
        if id(ir.masked) not in lowered:
            lowered[id(ir.masked)] = _safe_lower(ir.masked, ir.masked_low or None)
        if (any(term in raw_low for term in ("cookie", "sid_tt", "sessionid"))
                if raw_low is not None else _SEC2_TRIG_RE.search(text)):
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
        compiled = pack_memo.get(pnames) if (pack_memo is not None and not no_c) else None
        if compiled is None and use_built and not no_c:
            compiled = _BUILTIN_PACKS.get(bk)
        if compiled is None:
            pds = []
            for pf in _resolve_packs(pnames, packs_dir, ov):
                try:
                    pds.append(get_compiled_pack(pf))
                except (ValueError, TypeError, OSError, re.error, KeyError, IndexError) as exc:
                    fnds.append(RuleFinding("invalid-rule-pack", pf.stem, "review_required", 1, f"Failed parsing {pf.name}: {exc}"))
            compiled = tuple(pds)
            if use_built and not no_c and len(compiled) == len(pnames):
                _BUILTIN_PACKS[bk] = compiled
        if pack_memo is not None and not no_c and len(compiled) == len(pnames):
            pack_memo[pnames] = compiled
        prof_rows: List[Dict[str, Any]] = []
        for pd in compiled:
            loaded.append(pd["pack_id"])
            t0 = time.perf_counter() if profile else 0.0
            pf = _run_pack(pd, ir=ir, reg=prof.register, lowered=lowered)
            if profile:
                prof_rows.append({"pack_id": pd["pack_id"], "rules": len(pd["rules"]), "hits": len(pf), "ms": round((time.perf_counter() - t0) * 1000.0, 3)})
            fnds.extend(pf)
        fnds = filter_findings(fnds, raw_text=text, accepted_vocab=vocab)
        blk, rev, adv = sum(1 for f in fnds if f.severity == "blocking"), sum(1 for f in fnds if f.severity == "review_required"), sum(1 for f in fnds if f.severity == "advisory")
        m_out = dict(ir.metrics)
        if profile:
            m_out["_profile_top_rules"] = sorted(prof_rows, key=lambda x: -x["ms"])[:10]
        return LintReport(SCHEMA_VERSION, prof.domain_id, prof.register, blk == 0, int(m_out["char_count"]), int(m_out["hanzi_count"]), int(m_out["word_count"]), blk, rev, adv, loaded, fnds, m_out)
    return memoize_call("lint", (*_fast_key(text), prof.domain_id, tuple(extra_packs), ban_middle_dot, ov.get("_ov_sig", ""), v_sig, pg), _run) if use_memo else _run()
_load_pack_nocache = get_compiled_pack
__all__ = ["_load_pack_nocache", "builtin_packs_gen", "compute_text_metrics", "lint_text", "mask_protected_spans", "strip_frontmatter"]
