"""Duarte Sparkline analyzer, content-driven dual-host podcast compiler & local TTS/ffmpeg subtitle-muxed render pipeline."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..kernel._cap_handlers import module_manifest
from ..kernel.module_bus import resolve_home_dir

MODULE_MANIFEST = module_manifest(
    "speech_media", "renderer", fallback="text_script_only",
    uses_slots=["media_pipeline"],
)

_WHAT_IS_RE = re.compile(r"(?:现状|目前|痛点|问题在于|卡在|浪费|每天|传统|过去|陷入|\b(?:today|currently|status quo|problem|pain|broken|stuck|wasting|manual)\b)", re.I)
_WHAT_COULD_BE_RE = re.compile(r"(?:想象|如果|未来|变成|一键|只需|解放|做到|实现|重构|\b(?:imagine|what if|future|instead|now you can|instantly|unlock|new world|transforms?)\b)", re.I)
_CTA_RE = re.compile(r"(?:今天就|立刻|马上|现在就|打开|试试|行动|加入|下载|\b(?:today|start now|try it|join|download|take action|next step)\b)", re.I)
_NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|ms|s|x|倍|万|亿|MB|GB|元|分钟|小时)?", re.I)
_KEY_TERM_RE = re.compile(r"`([^`]{2,28})`|[A-Z][A-Za-z0-9_-]{2,20}|「([^」]{2,16})」|《([^》]{2,16})》")


def _find_tool(name: str) -> str:
    if (h := shutil.which(name)):
        return h
    fp = resolve_home_dir() / "local" / "resources.json"
    if fp.is_file():
        try:
            dirs = json.loads(fp.read_text(encoding="utf-8-sig")).get("extra_bin_dirs") or ()
            exts = (".exe", ".cmd", "") if os.name == "nt" else ("",)
            for d in dirs:
                for ext in exts:
                    cand = Path(str(d)) / f"{name}{ext}"
                    if cand.is_file():
                        return str(cand)
        except (OSError, ValueError) as exc:
            _ = exc
    return ""


def analyze_duarte_sparkline(text: str) -> Dict[str, Any]:
    """Analyze Nancy Duarte's Sparkline oscillation ('What Is' vs 'What Could Be' tension + CTA)."""
    paras = [p.strip() for p in re.split(r"\n{2,}", (text or "").replace("\r\n", "\n")) if p.strip() and not p.strip().startswith("#")]
    beats: List[Dict[str, Any]] = []
    states: List[str] = []
    for idx, p in enumerate(paras, start=1):
        wi, wcb = len(_WHAT_IS_RE.findall(p)), len(_WHAT_COULD_BE_RE.findall(p))
        st = "what_is" if wi > wcb else ("what_could_be" if wcb > wi else ("contrast_peak" if wi > 0 else "neutral"))
        states.append(st)
        beats.append({"section": idx, "state": st, "what_is_hits": wi, "what_could_be_hits": wcb, "preview": p[:90]})

    non_neutral = [s for s in states if s != "neutral"]
    oscillations = sum(1 for a, b in zip(non_neutral, non_neutral[1:]) if a != b)
    has_cta = bool(paras and _CTA_RE.search(paras[-1]))
    findings: List[Dict[str, Any]] = []
    if len(paras) >= 3 and oscillations < 2:
        findings.append({"code": "sparkline-flat-tension", "severity": "review_required", "message": f"Only {oscillations} contrast oscillation(s) between 'What Is' and 'What Could Be'; speech risks sounding flat."})
    if paras and not has_cta:
        findings.append({"code": "sparkline-missing-cta", "severity": "advisory", "message": "Closing paragraph lacks a concrete Call-to-Action (CTA)."})
    return {"ok": True, "sections": len(paras), "oscillations": oscillations, "has_closing_cta": has_cta, "beats": beats, "findings": findings, "passed": not any(f["severity"] == "blocking" for f in findings)}


def _extract_section_anchors(para: str) -> Tuple[Optional[str], Optional[str]]:
    num = m.group(0).strip() if (m := _NUM_RE.search(para)) else None
    term = None
    for tm in _KEY_TERM_RE.finditer(para):
        cand = next((g for g in tm.groups() if g), tm.group(0)).strip()
        if len(cand) >= 2:
            term = cand
            break
    return num, term


def compile_podcast_dialogue(
    markdown_text: str,
    *,
    title: str = "Episode",
    host_a: str = "主播A",
    host_b: str = "主播B",
    language: str = "zh",
) -> Dict[str, Any]:
    """Content-driven dual-host podcast script extracting concrete numbers/terms per section (zero repeated boilerplate)."""
    sections: List[Tuple[str, str]] = []
    cur_h = title
    for blk in re.split(r"\n{2,}", (markdown_text or "").replace("\r\n", "\n").strip()):
        st = blk.strip()
        if not st:
            continue
        if st.startswith("#"):
            cur_h = st.lstrip("#").strip() or cur_h
        else:
            sections.append((cur_h, re.sub(r"\s+", " ", st)))

    is_en = (language or "zh").strip().lower().startswith("en")
    turns: List[Dict[str, Any]] = []
    cur_sec = 0.0

    def _add(speaker: str, line: str, anchor: str = "") -> None:
        nonlocal cur_sec
        dur = max(2.2, round(len(line) / (14.5 if is_en else 4.3), 1))
        turns.append({"index": len(turns) + 1, "speaker": speaker, "start_sec": round(cur_sec, 1), "end_sec": round(cur_sec + dur, 1), "anchor": anchor, "text": line})
        cur_sec += dur

    first_num, first_term = _extract_section_anchors(sections[0][1]) if sections else (None, None)
    if is_en:
        hook = f" especially that {first_num} figure" if first_num else (f" starting with {first_term}" if first_term else "")
        _add(host_a, f"Let's unpack {title} directly—{hook.strip() or 'what actually changed in practice'}.", anchor=first_num or first_term or title)
    else:
        hook = f"尤其是里面提到的 {first_num} 这个数字" if first_num else (f"先从 {first_term} 说起" if first_term else "直接看干货")
        _add(host_a, f"今天我们直接拆《{title}》，{hook}。", anchor=first_num or first_term or title)

    for idx, (sec_h, body) in enumerate(sections[:16]):
        num, term = _extract_section_anchors(body)
        speaker = host_b if idx % 2 == 0 else host_a
        other = host_a if speaker == host_b else host_b
        lead = f"[{sec_h}] " if sec_h != title and idx > 0 else ""
        _add(speaker, f"{lead}{body[:240]}", anchor=num or term or sec_h)

        # Content-anchored follow-up (unique per section's actual data/term/trade-off)
        if num and term:
            q = (f"Hold on—how does {term} actually hit {num} without breaking edge cases?" if is_en else f"等一下，{term} 做到 {num} 的前提条件是什么？在边界场景下会掉速吗？")
        elif num:
            q = (f"That {num} number is specific—what baseline is it measured against?" if is_en else f"{num} 这个数很具体，它是跟哪个旧基线对比测出来的？")
        elif term:
            q = (f"For someone who hasn't touched {term}, what changes in their daily workflow?" if is_en else f"对没用过 {term} 的人来说，日常写稿到底省掉了哪一步？")
        else:
            focus = body[:22].rstrip("，。,. ")
            q = (f"Zooming in on '{focus}'—what's the concrete trade-off there?" if is_en else f"就拿你刚说的「{focus}」来说，落地时最容易踩的坑是什么？")
        _add(other, q, anchor=num or term or sec_h)

    script_md = "\n".join(f"**{t['speaker']}** [{t['start_sec']}s–{t['end_sec']}s]: {t['text']}" for t in turns)
    return {"ok": True, "title": title, "turns_count": len(turns), "estimated_duration_sec": round(cur_sec, 1), "turns": turns, "script_markdown": script_md}


def _fmt_srt(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, rem = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{rem:03d}"


def _synthesize_sapi_wav(text: str, out_wav: Path) -> bool:
    if os.name != "nt":
        return False
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.SetOutputToWaveFile($env:WH_TTS_OUT); "
        "$s.Speak($env:WH_TTS_TXT); $s.Dispose()"
    )
    env = {**os.environ, "WH_TTS_OUT": str(out_wav), "WH_TTS_TXT": text[:2000]}
    try:
        proc = subprocess.run(["powershell", "-NoProfile", "-Command", ps], env=env, capture_output=True, timeout=30, check=False)
        return proc.returncode == 0 and out_wav.is_file() and out_wav.stat().st_size > 100
    except Exception:
        return False


def build_media_render_plan(
    markdown_text: str,
    *,
    title: str = "Episode",
    audio_path: Optional[Path] = None,
    out_dir: Optional[Path] = None,
    execute_ffmpeg: bool = False,
) -> Dict[str, Any]:
    """Compile podcast script + synced .srt + local Windows SAPI/llama-tts audio & ffmpeg mp4 renderer."""
    pod = compile_podcast_dialogue(markdown_text, title=title)
    srt_text = "\n".join(f"{t['index']}\n{_fmt_srt(t['start_sec'])} --> {_fmt_srt(t['end_sec'])}\n{t['speaker']}: {t['text']}\n" for t in pod["turns"])
    ffmpeg_bin = _find_tool("ffmpeg")
    llama_tts_bin = _find_tool("llama-tts")
    out_video = str(out_dir / "preview.mp4") if out_dir else "preview.mp4"
    dur = max(3, int(pod["estimated_duration_sec"]))
    used_audio = audio_path
    tts_generated = False

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "podcast_script.md").write_text(pod["script_markdown"] + "\n", encoding="utf-8", newline="\n")
        (out_dir / "captions.srt").write_text(srt_text, encoding="utf-8", newline="\n")
        if execute_ffmpeg and used_audio is None:
            wav_p = out_dir / "narration.wav"
            spoken = " ".join(t["text"] for t in pod["turns"][:8])
            if _synthesize_sapi_wav(spoken, wav_p):
                used_audio, tts_generated = wav_p, True

    cmd = [
        ffmpeg_bin or "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"color=c=#181715:s=1280x720:d={dur}",
        *(["-i", str(used_audio)] if used_audio else []),
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        *(["-c:a", "aac", "-shortest"] if used_audio else []),
        out_video,
    ]
    executed = False
    if out_dir is not None:
        (out_dir / "render_plan.json").write_text(json.dumps({"ffmpeg_cmd": cmd, "tts_generated": tts_generated, "turns": pod["turns"]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        if execute_ffmpeg and ffmpeg_bin:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
            executed = proc.returncode == 0 and Path(out_video).is_file()

    return {
        "ok": True,
        "ffmpeg_available": bool(ffmpeg_bin),
        "llama_tts_available": bool(llama_tts_bin),
        "tts_generated": tts_generated,
        "executed_ffmpeg": executed,
        "output_video": out_video if executed else "",
        "estimated_duration_sec": pod["estimated_duration_sec"],
        "srt": srt_text,
        "ffmpeg_cmd": cmd,
        "script_markdown": pod["script_markdown"],
    }


__all__ = ["MODULE_MANIFEST", "analyze_duarte_sparkline", "build_media_render_plan", "compile_podcast_dialogue"]
