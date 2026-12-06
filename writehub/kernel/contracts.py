"""Shared contracts, dataclasses, cached overlay loader & peer plugin discovery."""

from __future__ import annotations

import copy, importlib, json, os, sys, threading, time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple
from urllib.parse import urlparse

from . import fast_core
from .fast_core import default_packs_dir, repo_root
from .module_bus import is_module_enabled, override_state_signature, resolve_canonical_import

SCHEMA_VERSION = "writehub_v3"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 5292
DEFAULT_COLLABHUB_URL = "http://127.0.0.1:5290"

_PLUGIN_TEXT = """
stylometry_v2|track_09|Multi-register stylometry & cadence calibration|analyze_stylometry_v2
voice_dna|track_09|Voice DNA extractor & span guard|extract_voice_dna,audit_voice_dna
editorial_council|track_09|Four-persona cold-read panel & Elo ranker|run_editorial_council
compliance_guard|track_08|Ad-law, homophone diversion & QA leak blocker|check_compliance,audit_compliance
conversion_engine|track_08|Seven-Sweep CRO & spoken CPM stopwatch|score_conversion,analyze_conversion
span_lock|track_08|Parallel span-edit conflict lock|reconcile_span_edits
script_bridge|track_08|9:16 script linter & CanonIR bridge|lint_script_bridge
degeneration_guard|unified|Zero-width, trace leak, loop & meta guard|audit_degeneration
translationese_guard|unified|CJK/EN anti-translationese guard|audit_translationese
preference_learner|unified|PRELUDE/CIPHER edit-diff learner|audit_learned_preferences
copy_arena|unified|14-module copy funnel & Bradley-Terry arena|audit_funnel_completeness
revision_guard|unified|Deletion budget, cut-log & glossary guard|audit_revision_and_quirks
xray_engine|unified|Academic, patent, gov, l10n & X-Ray rewrites|analyze_readability_xray
dynamic_rubric|unified|Exemplar-calibrated dynamic standard & rubric engine|audit_dynamic_rubric
research_engine|unified|Autonomous similar-content recon & deep research dossier|audit_research_grounding
manuscript_engine|unified|Multi-file manuscript linker, terminology & RTM auditor|audit_manuscript_unit
""".strip().splitlines()

PEER_PLUGIN_SPECS: Tuple[Dict[str, Any], ...] = tuple(
    {"module": f"writehub.{r[0]}", "owner": r[1], "role": r[2], "fallback_funcs": tuple(r[3].split(","))}
    for ln in _PLUGIN_TEXT
    for r in (ln.split("|"),)
)


def default_data_dir() -> Path:
    if (e := os.environ.get("WRITEHUB_DATA_DIR", "").strip()):
        return Path(e)
    return (Path(h) / "data") if (h := os.environ.get("WRITEHUB_HOME", "").strip()) else Path.home() / ".writehub"


class _DictMixin:
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)  # type: ignore[arg-type]


@dataclass
class DomainProfile(_DictMixin):
    domain_id: str; display_name: str; language: str; register: str
    dialogue_min: float = 0.0; dialogue_max: float = 1.0
    recommended_length_min: int = 200; recommended_length_max: int = 5000
    default_packs: Tuple[str, ...] = (); forbidden_cross_domain_terms: Tuple[str, ...] = ()
    audience_rules: Tuple[str, ...] = (); lead_track: str = "unified"; family: str = "general"

@dataclass
class EvidenceFact(_DictMixin):
    fact_id: str; kind: str; raw_value: str; normalized: str; context: str; source_label: str = "brief"

@dataclass
class EvidenceLedger(_DictMixin):
    source_label: str; facts: List[EvidenceFact] = field(default_factory=list)
    numbers: List[str] = field(default_factory=list); currencies: List[str] = field(default_factory=list)
    percentages: List[str] = field(default_factory=list); versions: List[str] = field(default_factory=list)
    dates: List[str] = field(default_factory=list); urls: List[str] = field(default_factory=list)
    http_codes: List[str] = field(default_factory=list)

@dataclass
class RuleFinding(_DictMixin):
    rule_id: str; pack: str; severity: str; line: int; message: str
    excerpt: str = ""; suggestion: str = ""; protected_note: str = ""
    def to_dict(self) -> Dict[str, Any]:
        return {"rule_id": self.rule_id, "pack": self.pack, "severity": self.severity, "line": self.line, "message": self.message, "excerpt": self.excerpt, "suggestion": self.suggestion, "protected_note": self.protected_note}


@dataclass
class FactDriftFinding(_DictMixin):
    code: str
    severity: str
    message: str
    expected: str = ""
    observed: str = ""
    need_action: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {"code": self.code, "severity": self.severity, "message": self.message, "expected": self.expected, "observed": self.observed, "need_action": self.need_action}


@dataclass
class LintReport(_DictMixin):
    schema_version: str
    domain_id: str
    register: str
    passed: bool
    char_count: int
    hanzi_count: int
    word_count: int
    blocking_count: int
    review_required_count: int
    advisory_count: int
    packs_loaded: List[str] = field(default_factory=list)
    findings: List[RuleFinding] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        f_list = [f.to_dict() if hasattr(f, "to_dict") else dict(f) for f in self.findings]
        return {"schema_version": self.schema_version, "domain_id": self.domain_id, "register": self.register, "passed": self.passed, "char_count": self.char_count, "hanzi_count": self.hanzi_count, "word_count": self.word_count, "blocking_count": self.blocking_count, "review_required_count": self.review_required_count, "advisory_count": self.advisory_count, "packs_loaded": list(self.packs_loaded), "findings": f_list, "metrics": dict(self.metrics)}

    def _clone(self) -> "LintReport":
        cloned_f = [RuleFinding(f.rule_id, f.pack, f.severity, f.line, f.message, f.excerpt, f.suggestion, f.protected_note) for f in self.findings]
        return LintReport(self.schema_version, self.domain_id, self.register, self.passed, self.char_count, self.hanzi_count, self.word_count, self.blocking_count, self.review_required_count, self.advisory_count, list(self.packs_loaded), cloned_f, dict(self.metrics))


@dataclass
class DerivedArtifact(_DictMixin):
    target: str
    filename: str
    mime_type: str
    content: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)


@dataclass
class PluginCapability(_DictMixin):
    module: str
    owner: str
    role: str
    loaded: bool
    entrypoint: str = ""
    error: str = ""


@dataclass
class TerminalAuditReport(_DictMixin):
    schema_version: str
    domain_id: str
    passed: bool
    lint: Dict[str, Any]
    firewall: Dict[str, Any]
    evidence: Dict[str, Any]
    plugins: List[Dict[str, Any]] = field(default_factory=list)
    need_unlocks: List[str] = field(default_factory=list)
    blocking_reasons: List[str] = field(default_factory=list)
    claim_graph: Dict[str, Any] = field(default_factory=dict)
    writer_surgical_brief: List[Dict[str, Any]] = field(default_factory=list)
    defensive_count: int = 0
    module_receipts: List[Dict[str, Any]] = field(default_factory=list)
    span_rewrites: List[Dict[str, Any]] = field(default_factory=list)
    reader_check: Dict[str, Any] = field(default_factory=dict)

    def _marshal_tuple(self) -> Tuple[Any, ...]:
        return (self.schema_version, self.domain_id, self.passed, self.lint, self.firewall, self.evidence, self.plugins, self.need_unlocks, self.blocking_reasons, self.claim_graph, self.writer_surgical_brief, self.defensive_count, self.module_receipts, self.span_rewrites, self.reader_check)


_OV_LOCK = threading.RLock()
_OVERLAY_MEM: Dict[Tuple[Any, ...], Dict[str, Any]] = {}
_OV_TTL: Tuple[Any, float, Dict[str, Any]] = (None, 0.0, {})


def _load_overlay_ref(overlay_path: Optional[Path] = None) -> Dict[str, Any]:
    global _OV_TTL
    env = os.environ
    env_ov, hd = env.get("WRITEHUB_OVERLAY_PATH", "").strip(), env.get("WRITEHUB_HOME", "").strip()
    cu = env.get("WRITEHUB_COLLABHUB_URL", DEFAULT_COLLABHUB_URL)
    no_c = env.get("WRITEHUB_NO_CACHE") == "1"
    qk = (fast_core._EPOCH, os.getcwd(), env_ov, hd, cu) if (overlay_path is None and not no_c) else None
    if qk is not None:
        with _OV_LOCK:
            ent = _OV_TTL
            if ent[0] == qk and time.monotonic() < ent[1]:
                return ent[2]
    if overlay_path is None and not env_ov and not hd and not os.path.isfile(".writehub.local.json"):
        res = {"loaded_from": [], "blacklist_rules": [], "workspaces": [], "extra_packs_dirs": [], "domain_overrides": {}, "collabhub_url": cu, "_ov_sig": ""}
        if qk is not None:
            _OV_TTL = (qk, time.monotonic() + 0.25, res)
        return res
    cwd = Path.cwd().resolve()
    cands: List[Tuple[Path, bool]] = ([(Path(overlay_path), False)] if overlay_path else []) + ([(Path(env_ov), False)] if env_ov else [])
    if hd:
        hp = Path(hd)
        cands.append((hp / "local" / "config.json", False))
        if (od := hp / "local" / "overlays").is_dir():
            cands.extend((p, False) for p in sorted(od.glob("*.json")))
    cands.append((cwd / ".writehub.local.json", True))
    sig: List[Tuple[str, int, int]] = []
    for p, ut in cands:
        if p.is_file():
            try:
                st = p.stat()
                sig.append((f"{p.resolve()}:{int(ut)}", int(st.st_mtime_ns), int(st.st_size)))
            except OSError as exc:
                _ = exc
    ck = (fast_core._EPOCH, cu, tuple(sig))
    if not no_c and ck in _OVERLAY_MEM:
        res = _OVERLAY_MEM[ck]
        if qk is not None:
            _OV_TTL = (qk, time.monotonic() + 0.25, res)
        return res
    merged: Dict[str, Any] = {"loaded_from": [], "blacklist_rules": [], "workspaces": [], "extra_packs_dirs": [], "domain_overrides": {}, "collabhub_url": cu, "_ov_sig": repr(sig)}
    seen: set[str] = set()
    for p, ut in cands:
        try:
            k = str(p.resolve())
        except OSError:
            k = str(p)
        if k in seen or not p.is_file():
            continue
        seen.add(k)
        try:
            data = json.loads(p.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            _ = exc
            continue
        if not isinstance(data, dict):
            continue
        merged["loaded_from"].append(str(p))
        if isinstance(data.get("blacklist_rules"), list):
            merged["blacklist_rules"].extend(data["blacklist_rules"])
        if not ut and isinstance(data.get("workspaces"), list):
            merged["workspaces"].extend(data["workspaces"])
        if isinstance(data.get("extra_packs_dirs"), list):
            for rd in data["extra_packs_dirs"]:
                cd = Path(str(rd))
                if ut:
                    try:
                        rp = (cwd / cd if not cd.is_absolute() else cd).resolve()
                        if rp != cwd and cwd not in rp.parents:
                            continue
                    except OSError:
                        continue
                merged["extra_packs_dirs"].append(str(rd))
        if isinstance(data.get("domain_overrides"), dict):
            merged["domain_overrides"].update(data["domain_overrides"])
        if isinstance(data.get("collabhub_url"), str) and (nurl := data["collabhub_url"].strip()):
            pu = urlparse(nurl)
            if not ut or (pu.scheme in ("http", "https") and (pu.hostname or "").lower() in ("127.0.0.1", "localhost", "::1")):
                merged["collabhub_url"] = nurl
    if not no_c:
        with _OV_LOCK:
            if _OVERLAY_MEM and ck not in _OVERLAY_MEM:
                ep = fast_core.bump_cache_epoch()
                ck = (ep, cu, tuple(sig))
                if qk is not None:
                    qk = (ep, os.getcwd(), env_ov, hd, cu)
            _OVERLAY_MEM.clear()
            _OVERLAY_MEM[ck] = merged
            if qk is not None:
                _OV_TTL = (qk, time.monotonic() + 0.25, merged)
    return merged


def load_local_overlay(overlay_path: Optional[Path] = None) -> Dict[str, Any]:
    return copy.deepcopy(_load_overlay_ref(overlay_path))


def _get_cached_plugin(spec: Mapping[str, Any]) -> Tuple[str, Optional[Callable[..., Any]]]:
    name = spec["module"]
    module_id = name.rsplit(".", 1)[-1]
    if not is_module_enabled(module_id):
        return "", None
    module = sys.modules.get(name)
    if module is None:
        module = importlib.import_module(resolve_canonical_import(module_id))
        sys.modules.setdefault(name, module)
    for entry in ("run_plugin_audit", *spec.get("fallback_funcs", ())):
        fn = getattr(module, entry, None)
        if callable(fn):
            return entry, fn
    return "", None


def discover_plugins() -> List[PluginCapability]:
    caps: List[PluginCapability] = []
    for sp in PEER_PLUGIN_SPECS:
        mn = sp["module"]
        short_id = mn.rsplit(".", 1)[-1]
        if not is_module_enabled(short_id):
            caps.append(PluginCapability(mn, sp["owner"], sp["role"], False, error="module_detached"))
            continue
        try:
            ep, fn = _get_cached_plugin(sp)
            caps.append(PluginCapability(mn, sp["owner"], sp["role"], fn is not None, entrypoint=ep, error="" if fn is not None else "module_detached"))
        except ModuleNotFoundError as exc:
            caps.append(PluginCapability(mn, sp["owner"], sp["role"], False, error="module_detached" if (exc.name and short_id in exc.name) else f"import_error:{exc}"))
        except Exception as exc:
            caps.append(PluginCapability(mn, sp["owner"], sp["role"], False, error=f"error:{exc}"))
    return caps


_DISPATCH_CACHE: Dict[Tuple[Any, ...], Tuple[Tuple[Tuple[Dict[str, Any], str, Any], ...], Tuple[Dict[str, Any], ...]]] = {}
_FAST_SKIP_MODS = frozenset({"voice_dna", "dynamic_rubric", "research_engine", "manuscript_engine", "preference_learner"})
_CONV_DOMS = frozenset({"ecommerce_listing", "overseas_en_copy", "xhs_cards", "short_video_script", "wechat_article", "open_source_launch", "email_newsletter_crm", "social_microblog"})
_XRAY_DOMS = frozenset({"academic_paper", "academic_thesis_zh", "grant_proposal", "peer_review_rebuttal", "patent_ip_spec", "gov_official", "medical_clinical", "news_journalism", "bilingual_localization"})


def _can_skip_plugin(sn: str, text: str, domain_id: str, reg_nm: str, ctx: Mapping[str, Any]) -> bool:
    return (
        (sn == "voice_dna" and "voice_profile" not in ctx and "reference_text" not in ctx)
        or (sn == "dynamic_rubric" and "calibration_spec" not in ctx and "exemplars" not in ctx)
        or (sn == "research_engine" and "dossier" not in ctx and "research_dossier" not in ctx)
        or (sn == "manuscript_engine" and "manuscript_files" not in ctx and "requirements" not in ctx)
        or (sn == "preference_learner" and "learned_rules" not in ctx and "before_text" not in ctx)
        or (sn == "copy_arena" and domain_id not in ("ecommerce_listing", "overseas_en_copy") and "variants" not in ctx)
        or (sn == "conversion_engine" and domain_id not in _CONV_DOMS)
        or (sn == "revision_guard" and reg_nm not in ("fiction_cold", "fiction_angst") and not any(k in ctx for k in ("before_text", "glossary", "cut_log")))
        or (sn == "span_lock" and "<<<<<<<" not in text and ">>>>>>>" not in text and "proposed_edits" not in ctx)
        or (sn == "editorial_council" and "[" not in text and "reviews" not in ctx and "panel" not in ctx)
        or (sn == "script_bridge" and domain_id not in ("drama_vertical", "short_video_script") and not any(k in text for k in ("[", "LOCK-", "△", "【听觉三拍")))
        or (sn == "xray_engine" and domain_id not in _XRAY_DOMS and "source_text" not in ctx and not any(k in text for k in ("\\", "参考文献", "## References", "Reviewer #")))
    )


def run_discovered_plugins(
    text: str, domain_id: str, context: Optional[Mapping[str, Any]] = None,
) -> Tuple[List[Dict[str, Any]], List[RuleFinding]]:
    sums, fnds = [], []
    ctx = context if isinstance(context, dict) else dict(context or {})
    fa = bool(ctx.get("_fast_audit"))
    if "_doc_ir" not in ctx:
        ctx = {**ctx, "_doc_ir": fast_core.parse_doc(text)}
    ov_sig = ctx.get("_ov_sig") or override_state_signature()
    mids = (fast_core.get_cache_epoch(), ov_sig, *(id(sys.modules.get(sp["module"])) for sp in PEER_PLUGIN_SPECS))
    with _OV_LOCK:
        cached = _DISPATCH_CACHE.get(mids)
    if cached is None:
        items, receipts = [], []
        for sp in PEER_PLUGIN_SPECS:
            short_id = sp["module"].rsplit(".", 1)[-1]
            try:
                ep, fn = _get_cached_plugin(sp)
            except Exception as exc:
                _ = exc
                receipts.append({"module_id": short_id, "status": "DETACHED"})
                continue
            if fn is not None:
                items.append((sp, ep, fn))
                receipts.append({"module_id": short_id, "status": "READY", "entrypoint": ep})
            else:
                receipts.append({"module_id": short_id, "status": "DETACHED"})
        cached = (tuple(items), tuple(receipts))
        with _OV_LOCK:
            if len(_DISPATCH_CACHE) > 32:
                _DISPATCH_CACHE.clear()
            _DISPATCH_CACHE[mids] = cached
    plan, rec_tpl = cached
    if isinstance(context, dict) and "_module_receipts" in context and isinstance(context["_module_receipts"], list):
        context["_module_receipts"].extend(dict(r) for r in rec_tpl)
    reg_nm = str(ctx.get("register") or "")
    for sp, ep, fn in plan:
        mn = sp["module"]
        sn = mn.rsplit(".", 1)[-1]
        if _can_skip_plugin(sn, text, domain_id, reg_nm, ctx):
            if not fa:
                sums.append({"module": mn, "owner": sp["owner"], "entrypoint": ep, "passed": True, "skipped": True, "findings_count": 0, "metrics": {}})
            continue
        try:
            res = fn(text, domain_id, ctx) if ep == "run_plugin_audit" else fn(text, domain_id=domain_id)
        except TypeError:
            try:
                res = fn(text)
            except Exception as exc:
                sums.append({"module": mn, "owner": sp["owner"], "passed": False, "error": str(exc)})
                continue
        except Exception as exc:
            sums.append({"module": mn, "owner": sp["owner"], "passed": False, "error": str(exc)})
            continue
        if isinstance(res, Mapping):
            lbl, nn = str(res.get("plugin", mn)), 0
            rfs = res.get("findings")
            if isinstance(rfs, Sequence) and not isinstance(rfs, str):
                for rf in rfs:
                    if isinstance(rf, Mapping):
                        sv = str(rf.get("severity", "review_required")).lower()
                        fnds.append(RuleFinding(
                            str(rf.get("rule_id", rf.get("code", "plugin-finding"))), lbl,
                            sv if sv in ("blocking", "review_required", "advisory") else "review_required",
                            int(rf.get("line", 1) or 1), str(rf.get("message", "")),
                            str(rf.get("excerpt", ""))[:120], str(rf.get("suggestion", "")),
                        ))
                        nn += 1
            if not fa or not bool(res.get("passed", True)):
                rms = res.get("metrics")
                sums.append({
                    "module": mn, "owner": sp["owner"], "entrypoint": ep,
                    "passed": bool(res.get("passed", True)), "findings_count": nn,
                    "metrics": dict(rms) if isinstance(rms, Mapping) else {},
                })
    return sums, fnds
