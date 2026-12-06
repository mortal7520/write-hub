"""Detachable local resource probe, summary fidelity check, WAL telemetry ratchet & authorship trail."""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from ..kernel._cap_handlers import module_manifest
from ..kernel.module_bus import resolve_home_dir

MODULE_MANIFEST = module_manifest(
    "local_resources", "adapter", fallback="offline_minimal",
    uses_slots=["local_llm_probe", "notebooklm_bridge", "media_pipeline", "draftbox_publisher"],
)

_PROBE_BINS: Sequence[tuple[str, str]] = (
    ("llama-server", "local_llm_probe"),
    ("llama-perplexity", "local_llm_probe"),
    ("ffmpeg", "media_pipeline"),
    ("notebooklm", "notebooklm_bridge"),
    ("wsc", "search_crawl"),
    ("crawl", "search_crawl"),
    ("agent-reach", "search_crawl"),
    ("collab-hub", "council_orchestrator"),
    ("ego-browser", "draftbox_publisher"),
    ("gmail", "draftbox_publisher"),
    ("cf", "draftbox_publisher"),
    ("typst", "pdf_typesetter"),
    ("yt-dlp", "media_pipeline"),
    ("markitdown", "search_crawl"),
    ("flow", "media_pipeline"),
    ("rclone", "media_pipeline"),
)

_NUM_TOK_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|％|倍|x|ms|s|万|亿|GB|MB|元|美元)?", re.I)
_CAVEAT_RE = re.compile(
    r"(?:但(?:是)?|不过|前提是|仅限于?|尚未(?:测试|验证|评估)|不适用于?|例外|"
    r"\b(?:however|but|except|unless|only\s+when|not\s+yet\s+(?:tested|verified|evaluated)|caveat|limitation)\b)",
    re.I,
)
_NEG_RE = re.compile(r"(?:没有|并非|不是|未能|不可|禁止|尚未|\b(?:not|never|no|cannot|failed\s+to|does\s+not|without)\b)", re.I)


def _load_local_resource_hints(home_dir: Optional[Path] = None) -> Dict[str, Any]:
    hdir = resolve_home_dir(home_dir)
    cfg_path = hdir / "local" / "resources.json"
    if not cfg_path.is_file():
        return {}
    try:
        parsed = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        return parsed if isinstance(parsed, dict) else {}
    except Exception as exc:
        _ = exc
        return {}


def _which_with_dirs(name: str, extra_dirs: Sequence[str]) -> Optional[str]:
    hit = shutil.which(name)
    if hit:
        return hit
    if extra_dirs:
        search_path = os.pathsep.join(d for d in extra_dirs if d and Path(d).is_dir())
        if search_path:
            return shutil.which(name, path=search_path)
    return None


def probe_local_resources(
    *,
    home_dir: Optional[Path] = None,
    extra_bin_dirs: Sequence[str] = (),
    check_gpu: bool = True,
) -> Dict[str, Any]:
    """Secret-free, non-mutating discovery of local hardware & installed CLI slots."""
    hints = _load_local_resource_hints(home_dir)
    env_dirs = [p.strip() for p in os.environ.get("WRITEHUB_EXTRA_BIN_DIRS", "").split(os.pathsep) if p.strip()]
    hint_dirs = [str(p) for p in (hints.get("extra_bin_dirs") or ()) if str(p).strip()]
    all_dirs = list(dict.fromkeys([*extra_bin_dirs, *env_dirs, *hint_dirs]))
    explicit_bins = dict(hints.get("binaries") or {})

    tools: Dict[str, Dict[str, Any]] = {}
    slots_ready: Dict[str, List[str]] = {}
    for bin_name, slot in _PROBE_BINS:
        found = None
        if bin_name in explicit_bins and Path(str(explicit_bins[bin_name])).is_file():
            found = str(explicit_bins[bin_name])
        else:
            found = _which_with_dirs(bin_name, all_dirs)
        avail = bool(found)
        tools[bin_name] = {"available": avail, "slot": slot, "resolved": bool(found)}
        if avail:
            slots_ready.setdefault(slot, []).append(bin_name)

    gpu_info: Optional[Dict[str, Any]] = None
    if check_gpu and shutil.which("nvidia-smi"):
        try:
            proc = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader"],
                capture_output=True, text=True, timeout=1.5, check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                parts = [p.strip() for p in proc.stdout.strip().splitlines()[0].split(",")]
                if len(parts) >= 3:
                    gpu_info = {"name": parts[0], "memory_total": parts[1], "memory_free": parts[2]}
        except Exception as exc:
            _ = exc

    return {
        "ok": True,
        "gpu": gpu_info,
        "available_count": sum(1 for v in tools.values() if v["available"]),
        "total_checked": len(tools),
        "slots_ready": slots_ready,
        "tools": tools,
        "media_policy": hints.get("media_policy") or {"zero_cu_idle_default": True, "draftbox_human_gate": True},
    }


def summary_fidelity_check(source_text: str, summaries: Sequence[str]) -> Dict[str, Any]:
    """Multi-compressor disagreement audit: detect dropped caveats, numbers, or polarity flips."""
    src = source_text or ""
    src_nums = sorted({m.group(0).strip() for m in _NUM_TOK_RE.finditer(src) if any(ch.isdigit() for ch in m.group(0))})
    src_has_caveat = bool(_CAVEAT_RE.search(src))
    src_has_neg = bool(_NEG_RE.search(src))
    findings: List[Dict[str, Any]] = []
    per_summary: List[Dict[str, Any]] = []

    for idx, summ in enumerate(summaries, start=1):
        s = summ or ""
        kept_nums = [n for n in src_nums if n in s]
        dropped_nums = [n for n in src_nums if n not in s]
        kept_caveat = bool(_CAVEAT_RE.search(s))
        kept_neg = bool(_NEG_RE.search(s))
        issues: List[str] = []
        if src_has_caveat and not kept_caveat:
            issues.append("dropped-caveat")
            findings.append({"code": "summary-dropped-caveat", "severity": "review_required", "summary_index": idx, "message": f"Summary #{idx} dropped qualifying caveats from source (risk of decision flip)."})
        if src_has_neg and not kept_neg and not kept_caveat:
            issues.append("polarity-flip-risk")
            findings.append({"code": "summary-polarity-flip-risk", "severity": "blocking", "summary_index": idx, "message": f"Summary #{idx} lost negation present in source — high risk of thesis inversion."})
        if src_nums and not kept_nums:
            issues.append("dropped-all-numbers")
            findings.append({"code": "summary-dropped-numbers", "severity": "advisory", "summary_index": idx, "message": f"Summary #{idx} omitted all numeric anchors ({', '.join(dropped_nums[:4])})."})
        per_summary.append({"summary_index": idx, "kept_numbers": kept_nums, "kept_caveat": kept_caveat, "issues": issues})

    return {
        "ok": True,
        "passed": not any(f["severity"] == "blocking" for f in findings),
        "source_has_caveat": src_has_caveat,
        "source_numbers": src_nums[:12],
        "summaries_checked": len(summaries),
        "per_summary": per_summary,
        "findings": findings,
    }


class TelemetryWAL:
    """Append-only Write-Ahead Log turning post-publish outcomes & human edits into reusable lessons."""

    def __init__(self, data_dir: Path) -> None:
        self.path = Path(data_dir) / "telemetry_wal.jsonl"

    def record_outcome(
        self,
        *,
        piece_id: str,
        domain_id: str,
        channel: str,
        verdict: str = "keep",
        metrics: Optional[Mapping[str, Any]] = None,
        lesson: str = "",
    ) -> Dict[str, Any]:
        v = verdict.strip().lower()
        if v not in ("keep", "avoid", "test_next"):
            v = "test_next"
        entry = {
            "timestamp": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "piece_id": str(piece_id).strip(),
            "domain_id": str(domain_id).strip(),
            "channel": str(channel).strip(),
            "verdict": v,
            "metrics": dict(metrics or {}),
            "lesson": str(lesson).strip(),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def summarize(self, *, domain_id: Optional[str] = None, limit: int = 12) -> Dict[str, Any]:
        rows: List[Dict[str, Any]] = []
        if self.path.is_file():
            for ln in self.path.read_text(encoding="utf-8", errors="replace").splitlines():
                if not ln.strip():
                    continue
                try:
                    rec = json.loads(ln)
                    if not domain_id or rec.get("domain_id") == domain_id:
                        rows.append(rec)
                except Exception as exc:
                    _ = exc
        buckets: Dict[str, List[Dict[str, Any]]] = {"keep": [], "avoid": [], "test_next": []}
        for r in rows[-max(1, limit * 3) :]:
            v = str(r.get("verdict", "test_next"))
            if v in buckets:
                buckets[v].append(r)
        return {"ok": True, "total_entries": len(rows), "keep": buckets["keep"][-limit:], "avoid": buckets["avoid"][-limit:], "test_next": buckets["test_next"][-limit:]}


class AuthorshipTrail:
    """Hash-chained local human drafting & revision ledger (honest craft provenance without AI-detector bias)."""

    def __init__(self, data_dir: Path) -> None:
        self.path = Path(data_dir) / "authorship_trail.jsonl"

    def _read_all(self) -> List[Dict[str, Any]]:
        if not self.path.is_file():
            return []
        out: List[Dict[str, Any]] = []
        for ln in self.path.read_text(encoding="utf-8", errors="replace").splitlines():
            if ln.strip():
                try:
                    out.append(json.loads(ln))
                except Exception as exc:
                    _ = exc
        return out

    def record_event(self, *, doc_id: str, actor: str, text_snapshot: str, note: str = "") -> Dict[str, Any]:
        rows = [r for r in self._read_all() if r.get("doc_id") == doc_id]
        prev_hash = str(rows[-1]["chain_sha256"]) if rows else ("0" * 64)
        body = {
            "seq": len(rows) + 1,
            "timestamp": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "doc_id": str(doc_id),
            "actor": str(actor),
            "chars": len(text_snapshot or ""),
            "text_sha256": hashlib.sha256((text_snapshot or "").encode("utf-8")).hexdigest(),
            "note": str(note),
            "prev_sha256": prev_hash,
        }
        body["chain_sha256"] = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(body, ensure_ascii=False) + "\n")
        return body

    def verify_chain(self, doc_id: str) -> Dict[str, Any]:
        rows = [r for r in self._read_all() if r.get("doc_id") == doc_id]
        prev = "0" * 64
        human_events = 0
        for r in rows:
            if r.get("prev_sha256") != prev:
                return {"ok": False, "verified": False, "doc_id": doc_id, "reason": f"chain break at seq {r.get('seq')}"}
            check = {k: v for k, v in r.items() if k != "chain_sha256"}
            expected = hashlib.sha256(json.dumps(check, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
            if r.get("chain_sha256") != expected:
                return {"ok": False, "verified": False, "doc_id": doc_id, "reason": f"tampered hash at seq {r.get('seq')}"}
            if str(r.get("actor", "")).startswith("human"):
                human_events += 1
            prev = expected
        return {"ok": True, "verified": True, "doc_id": doc_id, "events_count": len(rows), "human_events_count": human_events, "head_sha256": prev}


__all__ = [
    "AuthorshipTrail",
    "MODULE_MANIFEST",
    "TelemetryWAL",
    "probe_local_resources",
    "summary_fidelity_check",
]
