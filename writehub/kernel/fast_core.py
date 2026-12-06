"""Single-pass DocumentIR, bisect line index, Prefix-Trie C-regex & versioned cache."""

from __future__ import annotations

import bisect, copy, hashlib, importlib, marshal, math, os, pickle, re, sys, threading
from collections import Counter, OrderedDict
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from ._pack_compiler import _auto_hints, compile_trie_regex, extract_literal_terms, load_pack_cached, load_packs_snapshot
from .tokenizer import sentence_beat_lengths

V2_BASELINE: Dict[str, Any] = {
    "commit": "908b65591e9b1aa84a838558f5b29478d9d3b5d6",
    "total_repo_bytes": 777560, "writehub_pkg_bytes": 471635, "public_bytes": 83308, "packs_bytes": 32230,
    "audit_ms": 12.253, "lint_ms": 2.745, "polish_ms": 2.996, "cli_per_doc_ms": 134.14,
}


def measure_repo_bytes(root: Optional[Path] = None) -> Dict[str, Any]:
    return importlib.import_module("writehub.kernel._bench").measure_repo_bytes(root)
def run_benchmark(iterations: int = 80) -> Dict[str, Any]:
    return importlib.import_module("writehub.kernel._bench").run_benchmark(iterations=iterations)
_PKG_PARENT = Path(__file__).resolve().parent.parent.parent
_BUNDLED_ROOT = Path(__file__).resolve().parent.parent / "_bundled"
_REPO_ROOT = _BUNDLED_ROOT if (not (_PKG_PARENT / "modules.json").is_file() and (_BUNDLED_ROOT / "modules.json").is_file()) else _PKG_PARENT
def repo_root() -> Path:
    return _REPO_ROOT


def default_packs_dir() -> Path:
    env_dir = os.environ.get("WRITEHUB_PACKS_DIR", "").strip()
    return Path(env_dir) if env_dir else _REPO_ROOT / "packs"


HANZI_RE = re.compile(r"[\u4e00-\u9fff]")
HANZI_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
WORD_RE = re.compile(r"[A-Za-z0-9_'-]+|[\u4e00-\u9fff]")
LATIN_WORD_RE = re.compile(r"[A-Za-z0-9_'-]+")
DIALOGUE_SPAN_RE = re.compile(r"[“\"]([^”\"\n]{1,300})[”\"]|「([^」\n]{1,300})」")
QUOTE_STRIP_RE = re.compile(r"[“\"「『][^”\"」』\n]{0,360}[”\"」』]")
SENTENCE_SPLIT_RE = re.compile(r"[。！？!?]+")
EN_SENT_SPLIT_RE = re.compile(
    r"(?<!\bDr)(?<!\bMr)(?<!\bMs)(?<!\bvs)(?<!\bEq)(?<!\bNo)(?<!\be\.g)(?<!\bi\.e)(?<!\bFig)(?<!\bSec)[.!?]\s+|\n{2,}"
)
_EN_CAND_RE = re.compile(r"[.!?]\s+|\n{2,}")
_EN_ABBR_END_RE = re.compile(r"\b(?:Dr|Mr|Ms|vs|Eq|No|e\.g|i\.e|Fig|Sec)\Z")
WS_RE, NL_RE = re.compile(r"\s+"), re.compile(r"\n")
FRONTMATTER_RE = re.compile(r"\A---\s*\n.*?\n---\s*(?:\n|\Z)", re.DOTALL)
FENCED_CODE_RE = re.compile(r"```[^\n]*\n.*?```|~~~[^\n]*\n.*?~~~", re.DOTALL)
LATEX_BLOCK_RE = re.compile(
    r"\$\$.*?\$\$|\\\[.*?\\\]|\\begin\{(equation\*?|align\*?|gather\*?|multline\*?|tikzpicture|tabular|verbatim|lstlisting|minted)\}.*?\\end\{\1\}",
    re.DOTALL,
)
LATEX_INLINE_RE = re.compile(
    r"\$\$[^\n]+?\$\$|\\\[[^\n]+?\\\]|\\\(.*?\\\)|\$(?!\s)(?:(?=[^$\n]*[\\^_{}=<>+\-*/])[^$\n]*|[A-Za-z\u4e00-\u9fff][^$\n]{0,40}?)(?<!\s)\$(?!\d)|\\(?:cite[a-zA-Z]*|ref|eqref|autoref|label|url|texttt)\{[^}\n]+\}"
)
BLOCKQUOTE_RE, INLINE_CODE_RE = re.compile(r"(?m)^>\s.*$"), re.compile(r"`[^`\n]+`")
URL_RE, WIN_PATH_RE = re.compile(r"https?://[^\s)>\]\"']+"), re.compile(r"[A-Za-z]:\\[^\s\"'<>|]+")

_LOCK, _EPOCH, _TLS = threading.RLock(), 1, threading.local()
_DOC_CACHE: "OrderedDict[Tuple[int, int, str, str], DocumentIR]" = OrderedDict()
_CALL_CACHE: "OrderedDict[Tuple[Any, ...], Any]" = OrderedDict()
_PACK_CACHE: Dict[Tuple[int, str, int, int], Tuple[bytes, Dict[str, Any]]] = {}
_EPOCH_CBS: List[Callable[[], None]] = []
_ZH_FN = tuple("的了着是在有和与及或而被把对将就也都很太更")
_EN_ST = tuple("the,a,an,is,are,was,were,in,on,at,to,of,and,or,for,with,that,this,it".split(","))


def _split_en_sents(s: str) -> List[str]:
    out, last = [], 0
    for m in _EN_CAND_RE.finditer(s):
        st = m.start()
        if s[st] != "\n" and _EN_ABBR_END_RE.search(s, max(0, st - 6), st):
            continue
        out.append(s[last:st])
        last = m.end()
    out.append(s[last:])
    return out


def _fast_key(text: str) -> Tuple[int, bytes]:
    if not text:
        return (0, b"")
    if getattr(_TLS, "fk_raw", None) == text and getattr(_TLS, "fk_val", None) is not None:
        return _TLS.fk_val
    val = (len(text), hashlib.blake2s(text.encode("utf-8", errors="surrogatepass"), digest_size=16).digest())
    if len(text) >= 32:
        _TLS.fk_raw, _TLS.fk_val = text, val
    return val


def strip_frontmatter(text: str) -> str:
    return FRONTMATTER_RE.sub("", text, count=1) if text.startswith("---") else text


def _bnl(m: re.Match[str]) -> str:
    s = m.group(0)
    return (" " * len(s)) if "\n" not in s else "\n".join(" " * len(p) for p in s.split("\n"))


def _nl_pos(s: str) -> Tuple[int, ...]:
    res: List[int] = []
    pos = s.find("\n")
    while pos != -1:
        res.append(pos)
        pos = s.find("\n", pos + 1)
    return tuple(res)


def mask_protected_spans(text: str) -> str:
    out = FRONTMATTER_RE.sub(_bnl, text) if text.startswith("---") else text
    if "```" in out or "~~~" in out:
        out = FENCED_CODE_RE.sub(_bnl, out)
    if "$$" in out or "\\[" in out or "\\begin{" in out:
        out = LATEX_BLOCK_RE.sub(_bnl, out)
    if "\n>" in out or out.startswith(">"):
        out = BLOCKQUOTE_RE.sub(_bnl, out)
    if "`" in out:
        out = INLINE_CODE_RE.sub(_bnl, out)
    if "$" in out or "\\" in out:
        out = LATEX_INLINE_RE.sub(_bnl, out)
    if "http" in out:
        out = URL_RE.sub(_bnl, out)
    if ":\\" in out:
        out = WIN_PATH_RE.sub(_bnl, out)
    return out


def _entropy_and_cnt(txt: str) -> Tuple[float, Counter[str]]:
    freq = Counter(txt)
    for w in " \t\n\r\f\v":
        freq.pop(w, None)
    if not (tot := float(sum(freq.values()))):
        return 0.0, freq
    l2, lt = math.log2, math.log2(tot)
    return round((lt * tot - sum(c * l2(c) for c in freq.values())) / tot, 3), freq


def _lex_density(hz: Sequence[str], lw: Sequence[str], hz_cnt: Optional[Counter[str]] = None) -> float:
    if len(hz) >= 20:
        cnt = hz_cnt if hz_cnt is not None else Counter(hz)
        return round((len(hz) - sum(cnt.get(c, 0) for c in _ZH_FN)) / len(hz), 3)
    if not lw:
        return 0.0
    cnt = Counter(w.lower() for w in lw)
    return round((len(lw) - sum(cnt.get(w, 0) for w in _EN_ST)) / len(lw), 3)


def _stats_sl(sl: Sequence[int]) -> Tuple[float, float, float, float]:
    n = len(sl)
    if n < 2:
        return (float(sl[0]) if sl else 0.0), 0.0, 0.0, 0.0
    ml = sum(sl) / n
    std = math.sqrt(sum((x - ml) ** 2 for x in sl) / (n - 1))
    return ml, std, round(std / (ml or 1.0), 3), round(sum(abs(b - a) for a, b in zip(sl, sl[1:])) / (n - 1), 2)


def _metrics_from_clean(cl: str, nh: Sequence[str], hz_len: Optional[int] = None, lw_len: Optional[int] = None) -> Dict[str, Any]:
    hc = hz_len if hz_len is not None else sum(map(len, HANZI_RUN_RE.findall(cl)))
    cc = len(cl) - cl.count(" ") - cl.count("\n") - cl.count("\t") - cl.count("\r")
    # WORD_RE consists of these two disjoint alternatives.
    wc = hc + (lw_len if lw_len is not None else LATIN_WORD_RE.subn("", cl)[1])
    dial = sum((len(s) - s.count(" ") - s.count("\n") - s.count("\t")) for m in DIALOGUE_SPAN_RE.finditer(cl) if (s := m.group(1) or m.group(2) or "")) if any(q in cl for q in ('"', '“', '”', '「', '」')) else 0
    sl = sentence_beat_lengths(cl) if hc >= wc * 0.4 else [n for s in _split_en_sents(cl) if len(s) >= 2 and (n := WORD_RE.subn("", s)[1]) >= 2]
    ml, std, cv, ad = _stats_sl(sl)
    pl = [len(p) - p.count(" ") - p.count("\t") for p in nh]
    cp = sum(1 for a, b in zip(sl, sl[1:]) if a >= 6 and abs(a - b) <= 2)
    return {"char_count": cc, "hanzi_count": hc, "word_count": wc, "dialogue_ratio": round(dial / max(1, cc), 3), "sentence_count": len(sl), "sentence_mean": round(ml, 2), "sentence_stdev": round(std, 2), "sentence_cv": cv, "adj_delta": ad, "max_sentence_len": max(sl) if sl else 0, "paragraph_count": len(nh), "long_mobile_paras": sum(1 for ln in nh if len(ln) > 130), "max_para_chars": max(pl) if pl else 0, "couplet_ratio": round(cp / max(1, len(sl) - 1), 3), "_sl": tuple(sl) if hc >= wc * 0.4 else None}


def compute_text_metrics(text: str) -> Dict[str, Any]:
    body = strip_frontmatter(text).strip()
    nh = [st for ln in body.splitlines() if (st := ln.strip()) and not st.startswith("#")]
    res = _metrics_from_clean("\n".join(nh), nh)
    res.pop("_sl", None)
    return res


def get_clean_sentence_lengths(ir: "DocumentIR", *, is_en: bool) -> Tuple[int, ...]:
    attr = "_sl_en" if is_en else "_sl_zh"
    cached = getattr(ir, attr, None)
    if cached is not None:
        return cached
    res = tuple(sentence_beat_lengths(ir.clean_body)) if not is_en else tuple(n for seg in _split_en_sents(ir.clean_body) if (n := LATIN_WORD_RE.subn("", seg)[1]) >= 3)
    object.__setattr__(ir, attr, res)
    return res


@dataclass(frozen=True)
class DocumentIR:
    raw: str; masked: str; _rnl: Optional[Tuple[int, ...]]; masked_body: str
    _paragraphs: Optional[Tuple[str, ...]] = None; _clean_body: Optional[str] = None; _cnl: Optional[Tuple[int, ...]] = None
    _non_dialogue_body: Optional[str] = None; _nnl: Optional[Tuple[int, ...]] = None
    _hanzi: Optional[str] = None; _latin_words: Optional[Tuple[str, ...]] = None; _metrics: Optional[Mapping[str, Any]] = None
    _ld: Optional[float] = None; _ce: Optional[float] = None; masked_low: str = ""
    _sl_zh: Optional[Tuple[int, ...]] = None; _sl_en: Optional[Tuple[int, ...]] = None

    def _lazy(self, attr: str, fn: Callable[[], Any]) -> Any:
        if (val := getattr(self, attr)) is None:
            val = fn()
            object.__setattr__(self, attr, val)
        return val

    @property
    def paragraphs(self) -> Tuple[str, ...]:
        return self._lazy("_paragraphs", lambda: tuple(st for ln in self.masked_body.splitlines() if (st := ln.strip()) and st[0] != "#"))
    @property
    def clean_body(self) -> str: return self._lazy("_clean_body", lambda: "\n".join(self.paragraphs))
    @property
    def non_dialogue_body(self) -> str:
        return self._lazy("_non_dialogue_body", lambda: self.masked if not any(q in self.masked for q in ('"', '“', '”', '「', '」', '『', '』')) else QUOTE_STRIP_RE.sub(_bnl, self.masked))
    @property
    def hanzi(self) -> str: return self._lazy("_hanzi", lambda: "".join(HANZI_RUN_RE.findall(self.clean_body)))
    @property
    def latin_words(self) -> Tuple[str, ...]: return self._lazy("_latin_words", lambda: tuple(LATIN_WORD_RE.findall(self.clean_body)))
    @property
    def metrics(self) -> Mapping[str, Any]:
        if self._metrics is None:
            if self.masked == self.raw:
                mets = _metrics_from_clean(self.clean_body, self.paragraphs)
                raw_sl = mets.pop("_sl", None)
                if raw_sl is not None and self._sl_zh is None:
                    object.__setattr__(self, "_sl_zh", raw_sl)
            else:
                nh = [st for ln in strip_frontmatter(self.raw).strip().splitlines() if (st := ln.strip()) and st[0] != "#"]
                mets = _metrics_from_clean("\n".join(nh), nh)
                mets.pop("_sl", None)
            object.__setattr__(self, "_metrics", MappingProxyType(mets))
        return self._metrics
    @property
    def raw_nl(self) -> Tuple[int, ...]: return self._lazy("_rnl", lambda: _nl_pos(self.raw))
    @property
    def clean_nl(self) -> Tuple[int, ...]: return self._lazy("_cnl", lambda: _nl_pos(self.clean_body))
    @property
    def non_diag_nl(self) -> Tuple[int, ...]:
        return self._lazy("_nnl", lambda: self.raw_nl if self.non_dialogue_body is self.masked else _nl_pos(self.non_dialogue_body))
    @property
    def lexical_density(self) -> float: return float(self._lazy("_ld", lambda: _lex_density(self.hanzi, self.latin_words, None)))

    @property
    def char_entropy(self) -> float:
        if self._ce is None:
            ent, cfreq = _entropy_and_cnt(self.clean_body)
            object.__setattr__(self, "_ce", ent)
            if self._ld is None:
                object.__setattr__(self, "_ld", _lex_density(self.hanzi, self.latin_words, cfreq))
        return float(self._ce)

    def line_at(self, pos: int, which: str = "raw") -> int:
        if which == "body":
            raw_offset = len(self.masked) - len(self.masked_body)
            return bisect.bisect_left(self.raw_nl, raw_offset + max(0, pos)) + 1
        nl = self.raw_nl if which in ("raw", "nondiag") else self.clean_nl
        return bisect.bisect_right(nl, max(0, pos)) + 1


def parse_doc(text: str, *, bypass_cache: bool = False) -> DocumentIR:
    no_c = bypass_cache or os.environ.get("WRITEHUB_NO_CACHE") == "1"
    if not no_c and getattr(_TLS, "epoch", 0) == _EPOCH and getattr(_TLS, "raw", None) == text and getattr(_TLS, "ir", None) is not None:
        return _TLS.ir
    if not no_c:
        key = _fast_key(text)
        with _LOCK:
            if (hit := _DOC_CACHE.get(key)) is not None and hit.raw == text:
                _DOC_CACHE.move_to_end(key)
                _TLS.epoch, _TLS.raw, _TLS.ir = _EPOCH, text, hit
                return hit
    mk = mask_protected_spans(text)
    mb = strip_frontmatter(mk)
    ir = DocumentIR(raw=text, masked=mk, _rnl=None, masked_body=mb, masked_low=mk.lower())
    if not no_c:
        _TLS.epoch, _TLS.raw, _TLS.ir = _EPOCH, text, ir
        with _LOCK:
            _DOC_CACHE[key] = ir
            if len(_DOC_CACHE) > 128:
                _DOC_CACHE.popitem(last=False)
    return ir


def get_ir(text: str, context: Optional[Mapping[str, Any]] = None) -> DocumentIR:
    if context is not None and (isinstance(context, dict) or isinstance(context, Mapping)):
        di = context.get("_doc_ir")
        if isinstance(di, DocumentIR) and di.raw == text:
            return di
    return parse_doc(text)


_SNAPSHOT_EPOCHS: set[Tuple[int, str]] = set()


def get_compiled_pack(path: Path) -> Dict[str, Any]:
    pdir = path.parent
    if pdir == (_REPO_ROOT / "packs") and os.environ.get("WRITEHUB_NO_CACHE") != "1":
        skey = (_EPOCH, str(pdir))
        if skey not in _SNAPSHOT_EPOCHS:
            with _LOCK:
                if skey not in _SNAPSHOT_EPOCHS:
                    snap = load_packs_snapshot(pdir)
                    for fp in pdir.glob("*.json"):
                        if fp.stem in snap:
                            st = fp.stat()
                            pk_p = os.path.normcase(os.path.abspath(str(fp)))
                            _PACK_CACHE[(_EPOCH, pk_p, int(st.st_mtime_ns), int(st.st_size))] = (b"", snap[fp.stem])
                    _SNAPSHOT_EPOCHS.add(skey)
    return load_pack_cached(path, _LOCK, _PACK_CACHE, lambda: _EPOCH)


def mk_fnd(rid: str, sev: str, line: int, msg: str, ex: str = "", sug: str = "", *, excerpt: Optional[str] = None, suggestion: Optional[str] = None, **extra: Any) -> Dict[str, Any]:
    return {"rule_id": rid, "severity": sev, "line": max(1, int(line)), "message": msg, "excerpt": (ex if excerpt is None else excerpt)[:120], "suggestion": sug if suggestion is None else suggestion, **extra}


def bump_cache_epoch() -> int:
    global _EPOCH
    with _LOCK:
        _EPOCH += 1
        _DOC_CACHE.clear()
        _CALL_CACHE.clear()
        _PACK_CACHE.clear()
        _SNAPSHOT_EPOCHS.clear()
        for cb in tuple(_EPOCH_CBS):
            cb()
        return _EPOCH


def get_cache_epoch() -> int:
    with _LOCK:
        return _EPOCH


def _freeze_cached(val: Any) -> Tuple[int, Any]:
    if hasattr(val, "_clone"):
        return 2, val._clone()
    if hasattr(val, "_marshal_tuple"):
        try:
            return 3, (type(val), marshal.dumps(val._marshal_tuple()))
        except Exception as exc:
            _ = exc
    if type(val) in (dict, list, tuple):
        try:
            return 4, marshal.dumps(val)
        except Exception as exc:
            _ = exc
    try:
        return 1, pickle.dumps(val, -1)
    except Exception as exc:
        _ = exc
        return 0, copy.deepcopy(val)


def _thaw_cached(ent: Tuple[int, Any]) -> Any:
    kd, pl = ent
    if kd == 2:
        return pl._clone()
    if kd == 3:
        return pl[0](*marshal.loads(pl[1]))
    if kd == 4:
        return marshal.loads(pl)
    return pickle.loads(pl) if kd == 1 else copy.deepcopy(pl)


def memoize_call(ns: str, key_parts: Tuple[Any, ...], builder: Callable[[], Any], *, bypass: bool = False) -> Any:
    if bypass or os.environ.get("WRITEHUB_NO_CACHE") == "1":
        return builder()
    with _LOCK:
        ep0 = _EPOCH
        fk = (ns, ep0, key_parts)
        if fk in _CALL_CACHE:
            _CALL_CACHE.move_to_end(fk)
            ent = _CALL_CACHE[fk]
        else:
            ent = None
    if ent is not None:
        return _thaw_cached(ent)
    val = builder()
    packed = _freeze_cached(val)
    with _LOCK:
        if _EPOCH == ep0:
            _CALL_CACHE[(ns, ep0, key_parts)] = packed
            if len(_CALL_CACHE) > 256:
                _CALL_CACHE.popitem(last=False)
    return val


__all__ = [
    "DocumentIR", "V2_BASELINE", "_EPOCH_CBS", "_auto_hints", "_fast_key", "bump_cache_epoch",
    "compile_trie_regex", "compute_text_metrics", "default_packs_dir", "extract_literal_terms",
    "get_cache_epoch", "get_clean_sentence_lengths", "get_compiled_pack",
    "get_ir", "mask_protected_spans", "measure_repo_bytes", "memoize_call", "mk_fnd",
    "parse_doc", "repo_root", "run_benchmark", "strip_frontmatter",
]
