"""Fail-honest local Vulkan GPU perplexity (llama-server/llama-perplexity), FCP-gated Pareto ranker & ffmpeg/SAPI media muxer."""

from __future__ import annotations

import json
import math
import os
import re
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..core.doc import parse_document, strip_frontmatter
from ..core.manifest import get_slot_provider, is_module_enabled, load_local_resources
from .registry import find_binary, run_subprocess

_NUM_RE = re.compile(r"\b\d+(?:[.,]\d+)?(?:\s*(?:%|ms|s|x|倍|万|亿|MB|GB|元))?")
_HANZI_RE = re.compile(r"[\u4e00-\u9fff]")
_LATIN_RE = re.compile(r"[A-Za-z0-9_'-]+")
_MAX_HTTP_READ = 2 * 1024 * 1024


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        raise urllib.error.HTTPError(newurl, code, "Redirects blocked by SSRF guard", headers, fp)


def _loopback_endpoint(server_url: str, suffix: str) -> str:
    p = urllib.parse.urlparse(server_url)
    host = (p.hostname or "").lower()
    if p.scheme != "http" or host not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("server_url must be loopback http:// only (SSRF guard).")
    if p.query or p.fragment or p.username or p.password or (p.path not in ("", "/")):
        raise ValueError("server_url must not contain path, query, fragment, or credentials (SSRF guard).")
    host_fmt = f"[{host}]" if ":" in host else host
    port_s = f":{p.port}" if p.port else ""
    return f"http://{host_fmt}{port_s}{suffix}"


def _post_loopback_json(endpoint: str, body_obj: Mapping[str, Any], timeout_sec: float) -> Dict[str, Any]:
    opener = urllib.request.build_opener(_NoRedirect())
    req = urllib.request.Request(endpoint, data=json.dumps(dict(body_obj)).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    with opener.open(req, timeout=timeout_sec) as resp:
        return json.loads(resp.read(_MAX_HTTP_READ).decode("utf-8"))


def score_gpu_perplexity(
    text: str,
    *,
    server_url: str = "",
    model_path: str = "",
    timeout_sec: float = 15.0,
) -> Dict[str, Any]:
    """Score real token perplexity on local Vulkan GPU via single-call llama-server or llama-perplexity CLI.

    Fail-honest: never fakes perplexity with a self-trained bigram counter when GPU/GGUF is offline.
    """
    if not is_module_enabled("engines.media_gpu") or get_slot_provider("local_llm_gpu") == "disabled":
        return {"ok": False, "status": "detached", "engine": "disabled"}

    hints = load_local_resources()
    url = (server_url or os.environ.get("WRITEHUB_LLAMA_SERVER_URL", "") or str(hints.get("llama_server_url") or "")).strip()
    mpath = (model_path or os.environ.get("WRITEHUB_LLAMA_MODEL", "") or str(hints.get("llama_model_path") or "")).strip()
    srv_bin = find_binary("llama-server")
    ppl_bin = find_binary("llama-perplexity")

    if url:
        try:
            endpoint = _loopback_endpoint(url, "/completion")
        except ValueError as exc:
            return {"ok": False, "status": "error", "engine": "llama-server", "error": str(exc)}
        try:
            data = _post_loopback_json(endpoint, {"prompt": (text or "")[:12000], "n_predict": 0, "n_probs": 1, "echo": True}, timeout_sec)
            probs = data.get("completion_probabilities") or data.get("probs") or []
            lps = [float(p["logprob"]) for p in probs if isinstance(p, Mapping) and p.get("logprob") is not None]
            if lps:
                ppl = round(math.exp(-sum(lps) / len(lps)), 3)
                return {"ok": True, "status": "ok", "engine": "llama-server", "tokens": len(lps), "perplexity": ppl}
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, OverflowError) as exc:
            return {"ok": False, "status": "error", "engine": "llama-server", "error": str(exc)}

    if ppl_bin and mpath and Path(mpath).is_file():
        with tempfile.TemporaryDirectory() as tmp:
            tf = Path(tmp) / "input.txt"
            tf.write_text(text or "", encoding="utf-8")
            res = run_subprocess([ppl_bin, "-m", mpath, "-f", str(tf), "--chunks", "1", "-ngl", "99"], timeout_sec=max(15.0, timeout_sec))
            m = re.search(r"Final estimate:\s*PPL\s*=\s*([0-9.]+)", res["stdout"] + "\n" + res["stderr"])
            if res["status"] == "ok" and m:
                return {"ok": True, "status": "ok", "engine": "llama-perplexity", "perplexity": round(float(m.group(1)), 3)}
            return {"ok": False, "status": res["status"], "engine": "llama-perplexity", "error": (res["stderr"] or res["stdout"])[:300]}

    return {
        "ok": False,
        "status": "unavailable",
        "engine": "none",
        "llama_server_bin_ready": bool(srv_bin),
        "llama_perplexity_bin_ready": bool(ppl_bin),
        "error": "No running llama-server URL and no .gguf model configured (set WRITEHUB_LLAMA_SERVER_URL or WRITEHUB_LLAMA_MODEL).",
    }


def _dominates(a: Mapping[str, float], b: Mapping[str, float], axes: Sequence[str]) -> bool:
    return all(a[k] >= b[k] for k in axes) and any(a[k] > b[k] for k in axes)


def pareto_rank_candidates(
    candidates: Sequence[Mapping[str, Any] | str],
    *,
    evidence_text: str = "",
    reference_voice: str = "",
    lint_fn: Any = None,
) -> Dict[str, Any]:
    """FCP-gated Pareto ranker (arXiv:2606.03361 + pairwise cycle detection arXiv:2510.15514).

    Prerequisite gate: any candidate with blocking lint errors or <90% numeric preservation cannot outrank compliant candidates.
    """
    if not candidates:
        raise ValueError("Provide at least 1 candidate to rank.")
    base_nums = set(_NUM_RE.findall(evidence_text or ""))
    ref_ir = parse_document(reference_voice or "")
    ref_sl = float(ref_ir.metrics.get("sentence_mean") or 18.0)

    evaluated: List[Dict[str, Any]] = []
    for idx, item in enumerate(candidates):
        if isinstance(item, Mapping):
            label = str(item.get("label") or f"cand_{idx}")
            text = str(item.get("text") or "")
            explicit_scores = item.get("scores") if isinstance(item.get("scores"), Mapping) else None
        else:
            label, text, explicit_scores = f"cand_{idx}", str(item), None

        ir = parse_document(text)
        c_nums = set(_NUM_RE.findall(text))
        if base_nums:
            kept = len(base_nums & c_nums) / len(base_nums)
            invented = len(c_nums - base_nums)
            fact_s = max(0.0, round(100.0 * kept - 25.0 * invented, 1))
        else:
            fact_s = 100.0

        blocking = 0
        clean_s = 100.0
        if lint_fn is not None:
            lres = lint_fn(text)
            blocking = int(lres.get("blocking_count", 0))
            clean_s = max(0.0, round(100.0 - 35.0 * blocking - 10.0 * int(lres.get("review_count", 0)), 1))

        sl = float(ir.metrics.get("sentence_mean") or 18.0)
        cv = float(ir.metrics.get("sentence_cv") or 0.35)
        voice_s = round(max(0.0, min(100.0, 100.0 - 45.0 * min(1.0, abs(sl - ref_sl) / max(8.0, ref_sl)) + min(12.0, cv * 20.0))), 1)
        scores = {
            "fact_preservation": float(explicit_scores.get("fact_preservation", fact_s)) if explicit_scores else fact_s,
            "rule_cleanliness": float(explicit_scores.get("rule_cleanliness", clean_s)) if explicit_scores else clean_s,
            "voice_fidelity": float(explicit_scores.get("voice_fidelity", voice_s)) if explicit_scores else voice_s,
        }
        gate_passed = blocking == 0 and scores["fact_preservation"] >= 90.0
        evaluated.append({
            "index": idx,
            "label": label,
            "preview": text.strip()[:140],
            "gate_passed": gate_passed,
            "blocking_count": blocking,
            "scores": scores,
            "pareto_optimal": True,
            "dominated_by": [],
        })

    axes = ("fact_preservation", "rule_cleanliness", "voice_fidelity")
    pool = [e for e in evaluated if e["gate_passed"]] or evaluated
    for a in pool:
        for b in pool:
            if a["index"] != b["index"] and _dominates(b["scores"], a["scores"], axes):
                a["pareto_optimal"] = False
                a["dominated_by"].append(b["index"])
    for e in evaluated:
        if e not in pool:
            e["pareto_optimal"] = False

    # Pairwise majority preference cycle detection (Condorcet sanity check across 3 axes).
    wins: Dict[int, set[int]] = {e["index"]: set() for e in pool}
    for i, a in enumerate(pool):
        for b in pool[i + 1 :]:
            a_votes = sum(1 for k in axes if a["scores"][k] > b["scores"][k])
            b_votes = sum(1 for k in axes if b["scores"][k] > a["scores"][k])
            if a_votes > b_votes:
                wins[a["index"]].add(b["index"])
            elif b_votes > a_votes:
                wins[b["index"]].add(a["index"])
    has_cycle = any(c in wins[b] and a in wins[c] for a in wins for b in wins[a] for c in wins[b])

    frontier = [e for e in pool if e["pareto_optimal"]]
    frontier.sort(key=lambda e: (-e["scores"]["fact_preservation"], -e["scores"]["rule_cleanliness"], -e["scores"]["voice_fidelity"]))
    best = frontier[0] if frontier else pool[0]
    return {
        "ok": True,
        "fcp_gating_applied": bool(lint_fn is not None or base_nums),
        "all_candidates_failed_gate": not any(e["gate_passed"] for e in evaluated),
        "pairwise_cycle_detected": has_cycle,
        "recommended_index": best["index"],
        "recommended_label": best["label"],
        "pareto_frontier_indices": [e["index"] for e in frontier],
        "candidates": evaluated,
    }


def _fmt_srt(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, rem = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{rem:03d}"


def _fmt_ass(sec: float) -> str:
    cs = int(round(max(0.0, sec) * 100))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, rem = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{rem:02d}"


def build_av_timeline(
    markdown_text: str,
    *,
    title: str = "Segment",
    out_dir: Optional[Path] = None,
    execute_ffmpeg: bool = False,
    audio_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Compile canonical AV beat sheet + synced SRT/ASS + optional Windows SAPI TTS & ffmpeg MP4 mux."""
    clean = strip_frontmatter(markdown_text or "").strip()
    segments: List[Dict[str, Any]] = []
    cur_h, cur_t = title, 0.0
    for blk in re.split(r"\n\s*\n+", clean):
        st = blk.strip()
        if not st or st.startswith("```"):
            continue
        if (hm := re.match(r"^#{1,3}\s+(.+)$", st)):
            cur_h = hm.group(1).strip()
            continue
        spoken = re.sub(r"[*_`#>]+", "", st).strip()
        if not spoken:
            continue
        dur = max(1.8, round((len(_HANZI_RE.findall(spoken)) / 220.0 + len(_LATIN_RE.findall(spoken)) / 150.0) * 60.0, 2))
        t0, t1 = round(cur_t, 2), round(cur_t + dur, 2)
        cur_t = t1
        segments.append({"id": f"SEG-{len(segments) + 1:03d}", "section": cur_h, "spoken_text": spoken, "start_sec": t0, "end_sec": t1, "duration_sec": dur})

    srt = "\n".join(f"{i}\n{_fmt_srt(s['start_sec'])} --> {_fmt_srt(s['end_sec'])}\n{s['spoken_text'].replace('-->', '->')}\n" for i, s in enumerate(segments, 1))
    ass_hdr = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, BackColour, Bold, Italic, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,Arial,44,&H00FFFFFF,&H80000000,0,0,2,40,40,60,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Text\n"
    )
    ass = ass_hdr + "\n".join(
        "Dialogue: 0," + _fmt_ass(s["start_sec"]) + "," + _fmt_ass(s["end_sec"]) + ",Default," + s["spoken_text"].replace("{", "(").replace("}", ")").replace("\n", " ")
        for s in segments
    ) + "\n"

    ffmpeg_bin = find_binary("ffmpeg")
    used_audio = audio_path
    tts_ok = False
    executed = False
    out_mp4 = str(out_dir / "preview.mp4") if out_dir else "preview.mp4"

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "captions.srt").write_text(srt, encoding="utf-8", newline="\n")
        (out_dir / "captions.ass").write_text(ass, encoding="utf-8", newline="\n")
        if execute_ffmpeg and used_audio is None and os.name == "nt" and segments:
            wav_p = out_dir / "narration.wav"
            ps = "Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.SetOutputToWaveFile($env:WH_TTS_OUT); $s.Speak($env:WH_TTS_TXT); $s.Dispose()"
            r = run_subprocess(
                ["powershell", "-NoProfile", "-Command", ps],
                env={"WH_TTS_OUT": str(wav_p), "WH_TTS_TXT": " ".join(s["spoken_text"] for s in segments[:8])[:1800]},
                timeout_sec=30.0,
            )
            if r["status"] == "ok" and wav_p.is_file() and wav_p.stat().st_size > 100:
                used_audio, tts_ok = wav_p, True

    dur_int = max(2, int(round(cur_t)))
    cmd = [
        ffmpeg_bin or "ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=#181715:s=1280x720:d={dur_int}",
        *(["-i", str(used_audio)] if used_audio else []),
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        *(["-c:a", "aac", "-shortest"] if used_audio else []),
        out_mp4,
    ]
    if out_dir is not None and execute_ffmpeg and ffmpeg_bin and get_slot_provider("media_muxer") != "plan-only":
        r = run_subprocess(cmd, timeout_sec=60.0)
        executed = r["status"] == "ok" and Path(out_mp4).is_file()

    return {
        "ok": True,
        "segments_count": len(segments),
        "total_duration_sec": round(cur_t, 2),
        "ffmpeg_available": bool(ffmpeg_bin),
        "tts_generated": tts_ok,
        "executed_ffmpeg": executed,
        "output_video": out_mp4 if executed else "",
        "segments": segments,
        "srt": srt,
        "ass": ass,
        "ffmpeg_cmd": cmd,
    }


def call_local_llm(
    prompt: str,
    *,
    system: str = "You are a precise technical editor.",
    server_url: str = "",
    model: str = "local",
    max_tokens: int = 512,
    timeout_sec: float = 25.0,
) -> Dict[str, Any]:
    """Call loopback-only OpenAI-compatible local llama-server (/v1/chat/completions) for semantic NLI/review."""
    if not is_module_enabled("engines.media_gpu") or get_slot_provider("local_llm_gpu") == "disabled":
        return {"ok": False, "status": "detached", "mode": "deterministic"}
    hints = load_local_resources()
    url = (server_url or os.environ.get("WRITEHUB_LLAMA_SERVER_URL", "") or str(hints.get("llama_server_url") or "")).strip()
    if not url:
        return {"ok": False, "status": "unavailable", "mode": "deterministic", "error": "No WRITEHUB_LLAMA_SERVER_URL configured."}
    try:
        endpoint = _loopback_endpoint(url, "/v1/chat/completions")
    except ValueError as exc:
        return {"ok": False, "status": "error", "mode": "deterministic", "error": str(exc)}
    try:
        data = _post_loopback_json(endpoint, {
            "model": model or "local",
            "temperature": 0.1,
            "max_tokens": max(32, min(2048, int(max_tokens))),
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": (prompt or "")[:14000]}],
        }, timeout_sec)
        choices = data.get("choices") or []
        content = str(((choices[0].get("message") or {}).get("content") or "") if choices else "").strip()
        return {"ok": bool(content), "status": "ok" if content else "empty", "mode": "local_llm", "model": str(data.get("model") or model), "content": content}
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return {"ok": False, "status": "error", "mode": "deterministic", "error": str(exc)}


def read_aloud_proof(
    text: str,
    *,
    out_wav: Optional[Path] = None,
    execute_tts: bool = False,
) -> Dict[str, Any]:
    """Ear-proofing cadence audit: flag breathless run-on sentences (exact source line coords) & optional SAPI WAV."""
    ir = parse_document(text or "")
    body_start_line = ir.offset_to_line(ir.body_start) if ir.body_start > 0 else 1
    clean = ir.body_text
    breath_flags: List[Dict[str, Any]] = []
    for idx, ln in enumerate(clean.splitlines(), body_start_line):
        for sent in re.split(r"(?<=[。！？!?])|(?<=\.)\s+", ln.strip()):
            s = sent.strip()
            if not s or s.startswith(("```", "#")):
                continue
            hz = len(_HANZI_RE.findall(s))
            en = len(_LATIN_RE.findall(s))
            if hz > 65 or en > 38:
                breath_flags.append({"line": idx, "hanzi": hz, "words": en, "excerpt": s[:90], "message": f"Run-on sentence ({hz} Hanzi / {en} words) strains breath when read aloud."})
    tts_generated = False
    wav_path = str(out_wav) if out_wav else ""
    if execute_tts and out_wav is not None and os.name == "nt" and clean:
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        ps = "Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.SetOutputToWaveFile($env:WH_TTS_OUT); $s.Speak($env:WH_TTS_TXT); $s.Dispose()"
        r = run_subprocess(["powershell", "-NoProfile", "-Command", ps], env={"WH_TTS_OUT": str(out_wav), "WH_TTS_TXT": clean[:2400]}, timeout_sec=35.0)
        tts_generated = r["status"] == "ok" and out_wav.is_file() and out_wav.stat().st_size > 100
    return {"ok": True, "passed": len(breath_flags) == 0, "breath_flags_count": len(breath_flags), "breath_flags": breath_flags[:40], "tts_generated": tts_generated, "wav_path": wav_path if tts_generated else ""}


__all__ = ["build_av_timeline", "call_local_llm", "pareto_rank_candidates", "read_aloud_proof", "score_gpu_perplexity"]
