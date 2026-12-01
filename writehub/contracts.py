"""Shared contracts, schemas, runtime overlay loader, and peer plugin discovery."""

from __future__ import annotations

import importlib
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

SCHEMA_VERSION = "writehub_v2"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 5292
DEFAULT_COLLABHUB_URL = "http://127.0.0.1:5290"

PEER_PLUGIN_SPECS: Tuple[Dict[str, Any], ...] = (
    {
        "module": "writehub.stylometry_v2",
        "owner": "track_09",
        "role": "Multi-register stylometry, generate-vs-edit separation, QUD checks, and model calibration",
        "fallback_funcs": ("analyze_stylometry_v2",),
    },
    {
        "module": "writehub.voice_dna",
        "owner": "track_09",
        "role": "Brand/persona voice DNA extractor and Voice-Dissolver protected span guard",
        "fallback_funcs": ("extract_voice_dna", "audit_voice_dna"),
    },
    {
        "module": "writehub.editorial_council",
        "owner": "track_09",
        "role": "Four-persona cold-read panel, E/C/O separation verdict, and Elo ranking",
        "fallback_funcs": ("run_editorial_council",),
    },
    {
        "module": "writehub.compliance_guard",
        "owner": "track_08",
        "role": "Ad-law, homophone escape, AIGC disclosure, and internal-disclaimer leak blocker",
        "fallback_funcs": ("check_compliance", "audit_compliance"),
    },
    {
        "module": "writehub.conversion_engine",
        "owner": "track_08",
        "role": "Seven-Sweep conversion passes, 125-char fold window, CPM stopwatch, and visual copy anchors",
        "fallback_funcs": ("score_conversion", "analyze_conversion"),
    },
    {
        "module": "writehub.span_lock",
        "owner": "track_08",
        "role": "Deterministic finding freeze and parallel line/structural edit span lock",
        "fallback_funcs": ("reconcile_span_edits",),
    },
    {
        "module": "writehub.script_bridge",
        "owner": "track_08",
        "role": "Audiovisual 9:16 script linter and unidirectional canon manifest bridge",
        "fallback_funcs": ("lint_script_bridge",),
    },
    {
        "module": "writehub.degeneration_guard",
        "owner": "unified",
        "role": "Zero-width char, reasoning-trace, verbatim loop, truncation, censored-pinyin, and meta leakage guard",
        "fallback_funcs": ("audit_degeneration",),
    },
    {
        "module": "writehub.translationese_guard",
        "owner": "unified",
        "role": "CJK/EN anti-translationese and over-defensive hedging detector with formal exemptions",
        "fallback_funcs": ("audit_translationese",),
    },
    {
        "module": "writehub.preference_learner",
        "owner": "unified",
        "role": "PRELUDE/CIPHER/PROSE user edit-diff preference learner and AnchorWheel ingestor",
        "fallback_funcs": ("audit_learned_preferences",),
    },
    {
        "module": "writehub.copy_arena",
        "owner": "unified",
        "role": "14-module copywriting funnel compiler, 5-slide visual deck, and Bradley-Terry variant ranker",
        "fallback_funcs": ("audit_funnel_completeness",),
    },
)


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def default_packs_dir() -> Path:
    env_dir = os.environ.get("WRITEHUB_PACKS_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    return repo_root() / "packs"


def default_data_dir() -> Path:
    env_dir = os.environ.get("WRITEHUB_DATA_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    home_dir = os.environ.get("WRITEHUB_HOME", "").strip()
    if home_dir:
        return Path(home_dir) / "data"
    return Path.home() / ".writehub"


@dataclass
class DomainProfile:
    domain_id: str
    display_name: str
    language: str
    register: str
    dialogue_min: float = 0.0
    dialogue_max: float = 1.0
    recommended_length_min: int = 200
    recommended_length_max: int = 5000
    default_packs: Tuple[str, ...] = ()
    forbidden_cross_domain_terms: Tuple[str, ...] = ()
    audience_rules: Tuple[str, ...] = ()
    lead_track: str = "unified"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class EvidenceFact:
    fact_id: str
    kind: str
    raw_value: str
    normalized: str
    context: str
    source_label: str = "brief"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class EvidenceLedger:
    source_label: str
    facts: List[EvidenceFact] = field(default_factory=list)
    numbers: List[str] = field(default_factory=list)
    currencies: List[str] = field(default_factory=list)
    percentages: List[str] = field(default_factory=list)
    versions: List[str] = field(default_factory=list)
    dates: List[str] = field(default_factory=list)
    urls: List[str] = field(default_factory=list)
    http_codes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RuleFinding:
    rule_id: str
    pack: str
    severity: str
    line: int
    message: str
    excerpt: str = ""
    suggestion: str = ""
    protected_note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class FactDriftFinding:
    code: str
    severity: str
    message: str
    expected: str = ""
    observed: str = ""
    need_action: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class LintReport:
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
        return asdict(self)


@dataclass
class DerivedArtifact:
    target: str
    filename: str
    mime_type: str
    content: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PluginCapability:
    module: str
    owner: str
    role: str
    loaded: bool
    entrypoint: str = ""
    error: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TerminalAuditReport:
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

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _read_json_safe(path: Path) -> Dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    return raw if isinstance(raw, dict) else {}


def load_local_overlay(overlay_path: Optional[Path] = None) -> Dict[str, Any]:
    """Load optional machine-local overlay from runtime env or WRITEHUB_HOME, never hardcoded in core."""
    merged: Dict[str, Any] = {
        "loaded_from": [],
        "blacklist_rules": [],
        "workspaces": [],
        "extra_packs_dirs": [],
        "domain_overrides": {},
        "collabhub_url": os.environ.get("WRITEHUB_COLLABHUB_URL", DEFAULT_COLLABHUB_URL),
    }
    candidates: List[Path] = []
    if overlay_path is not None:
        candidates.append(Path(overlay_path))
    env_overlay = os.environ.get("WRITEHUB_OVERLAY_PATH", "").strip()
    if env_overlay:
        candidates.append(Path(env_overlay))
    home_dir = os.environ.get("WRITEHUB_HOME", "").strip()
    if home_dir:
        home_p = Path(home_dir)
        cfg = home_p / "local" / "config.json"
        if cfg.is_file():
            candidates.append(cfg)
        ov_dir = home_p / "local" / "overlays"
        if ov_dir.is_dir():
            candidates.extend(sorted(ov_dir.glob("*.json")))
    cwd_local = Path.cwd() / ".writehub.local.json"
    if cwd_local.is_file():
        candidates.append(cwd_local)

    seen: set[str] = set()
    for path in candidates:
        try:
            key = str(path.resolve())
        except OSError:
            key = str(path)
        if key in seen or not path.is_file():
            continue
        seen.add(key)
        try:
            data = _read_json_safe(path)
        except Exception:
            continue
        merged["loaded_from"].append(str(path))
        if isinstance(data.get("blacklist_rules"), list):
            merged["blacklist_rules"].extend(data["blacklist_rules"])
        if isinstance(data.get("workspaces"), list):
            merged["workspaces"].extend(data["workspaces"])
        if isinstance(data.get("extra_packs_dirs"), list):
            merged["extra_packs_dirs"].extend(data["extra_packs_dirs"])
        if isinstance(data.get("domain_overrides"), dict):
            merged["domain_overrides"].update(data["domain_overrides"])
        if isinstance(data.get("collabhub_url"), str) and data["collabhub_url"].strip():
            merged["collabhub_url"] = data["collabhub_url"].strip()
    return merged


def _select_entrypoint(mod: Any, fallback_funcs: Sequence[str]) -> Tuple[str, Optional[Callable[..., Any]]]:
    if hasattr(mod, "run_plugin_audit") and callable(getattr(mod, "run_plugin_audit")):
        return "run_plugin_audit", getattr(mod, "run_plugin_audit")
    for name in fallback_funcs:
        fn = getattr(mod, name, None)
        if callable(fn):
            return name, fn
    return "", None


def discover_plugins() -> List[PluginCapability]:
    """Discover optional peer modules contributed by Track 09 and Track 08."""
    caps: List[PluginCapability] = []
    for spec in PEER_PLUGIN_SPECS:
        mod_name = spec["module"]
        try:
            mod = importlib.import_module(mod_name)
            ep_name, fn = _select_entrypoint(mod, spec["fallback_funcs"])
            caps.append(
                PluginCapability(
                    module=mod_name,
                    owner=spec["owner"],
                    role=spec["role"],
                    loaded=fn is not None,
                    entrypoint=ep_name,
                )
            )
        except ModuleNotFoundError as exc:
            # Missing optional peer module is expected before 09/08 merge their files.
            if exc.name and mod_name.startswith(exc.name):
                caps.append(
                    PluginCapability(
                        module=mod_name,
                        owner=spec["owner"],
                        role=spec["role"],
                        loaded=False,
                        entrypoint="",
                        error="not_installed",
                    )
                )
            else:
                caps.append(
                    PluginCapability(
                        module=mod_name,
                        owner=spec["owner"],
                        role=spec["role"],
                        loaded=False,
                        error=f"import_error:{exc}",
                    )
                )
        except Exception as exc:
            caps.append(
                PluginCapability(
                    module=mod_name,
                    owner=spec["owner"],
                    role=spec["role"],
                    loaded=False,
                    error=f"error:{exc}",
                )
            )
    return caps


def run_discovered_plugins(
    text: str,
    domain_id: str,
    context: Optional[Mapping[str, Any]] = None,
) -> Tuple[List[Dict[str, Any]], List[RuleFinding]]:
    """Invoke loaded peer plugins and normalize findings into core RuleFinding objects."""
    summaries: List[Dict[str, Any]] = []
    findings: List[RuleFinding] = []
    ctx = dict(context or {})
    for spec in PEER_PLUGIN_SPECS:
        mod_name = spec["module"]
        try:
            mod = importlib.import_module(mod_name)
        except Exception:
            continue
        ep_name, fn = _select_entrypoint(mod, spec["fallback_funcs"])
        if fn is None:
            continue
        try:
            res = fn(text, domain_id, ctx) if ep_name == "run_plugin_audit" else fn(text, domain_id=domain_id)
        except TypeError:
            try:
                res = fn(text)
            except Exception as exc:
                summaries.append({"module": mod_name, "owner": spec["owner"], "passed": False, "error": str(exc)})
                continue
        except Exception as exc:
            summaries.append({"module": mod_name, "owner": spec["owner"], "passed": False, "error": str(exc)})
            continue

        if isinstance(res, Mapping):
            passed = bool(res.get("passed", True))
            raw_findings = res.get("findings", [])
            plugin_label = str(res.get("plugin", mod_name))
            norm_count = 0
            if isinstance(raw_findings, Sequence):
                for rf in raw_findings:
                    if isinstance(rf, Mapping):
                        sev = str(rf.get("severity", "review_required")).lower()
                        if sev not in ("blocking", "review_required", "advisory"):
                            sev = "review_required"
                        findings.append(
                            RuleFinding(
                                rule_id=str(rf.get("rule_id", rf.get("code", "plugin-finding"))),
                                pack=plugin_label,
                                severity=sev,
                                line=int(rf.get("line", 1) or 1),
                                message=str(rf.get("message", "")),
                                excerpt=str(rf.get("excerpt", ""))[:120],
                                suggestion=str(rf.get("suggestion", "")),
                            )
                        )
                        norm_count += 1
            summaries.append(
                {
                    "module": mod_name,
                    "owner": spec["owner"],
                    "entrypoint": ep_name,
                    "passed": passed,
                    "findings_count": norm_count,
                    "metrics": dict(res.get("metrics", {})) if isinstance(res.get("metrics"), Mapping) else {},
                }
            )
    return summaries, findings
