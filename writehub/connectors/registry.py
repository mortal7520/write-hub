"""Fail-honest binary discovery & subprocess runner for real upstream MIT/Apache-2.0 writing OSS engines."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

_CMD_META_RE = re.compile(r'[&|<>^%\r\n"]')
_SAFE_OPT_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,39}$")


def validate_safe_token(value: str, *, default: str = "default") -> str:
    """Validate CLI option tokens (theme/highlight/dialect) against flag or shell injection."""
    s = (value or "").strip()
    if not s:
        return default
    if not _SAFE_OPT_RE.match(s):
        raise ValueError(f"Unsafe option token rejected: {value!r}")
    return s

from ..kernel.manifest import load_local_resources, resolve_home_dir

OSS_CATALOG: Sequence[Dict[str, str]] = (
    {"id": "harper", "bin": "harper-cli", "repo": "Automattic/harper", "license": "Apache-2.0", "role": "Rust English grammar/spelling linter"},
    {"id": "harper_ls", "bin": "harper-ls", "repo": "Automattic/harper", "license": "Apache-2.0", "role": "Native Rust Writing LSP"},
    {"id": "vale", "bin": "vale", "repo": "errata-ai/vale", "license": "MIT", "role": "AST-scoped prose linter (8 packs: Google/Microsoft/Readability/RedHat/ai-tells/alex/proselint/write-good + Vocab)"},
    {"id": "lychee", "bin": "lychee", "repo": "lycheeverse/lychee", "license": "MIT OR Apache-2.0", "role": "Rust async broken-link, anchor fragment, mail & local-file checker"},
    {"id": "autocorrect", "bin": "autocorrect", "repo": "huacnlee/autocorrect", "license": "MIT", "role": "Rust CJK-English typography linter & formatter"},
    {"id": "zhconv", "bin": "zhconv", "repo": "Gowee/zhconv-rs", "license": "Apache-2.0", "role": "Rust Simplified<->Traditional & CN/TW/HK regional converter"},
    {"id": "rumdl", "bin": "rumdl", "repo": "rvben/rumdl", "license": "MIT", "role": "Rust Markdown AST linter & formatter (60+ rules)"},
    {"id": "typos", "bin": "typos", "repo": "crate-ci/typos", "license": "MIT OR Apache-2.0", "role": "Rust zero-false-positive code & prose spell checker"},
    {"id": "weavon", "bin": "weavon", "repo": "weavon/weavon", "license": "MIT OR Apache-2.0", "role": "Rust Pandoc 3.14 drop-in (56 in / 83 out, built-in no-TeX PDF, semantic diff & redact)"},
    {"id": "typst", "bin": "typst", "repo": "typst/typst", "license": "Apache-2.0", "role": "Sub-second publication PDF/SVG typesetter"},
    {"id": "tinymist", "bin": "tinymist", "repo": "Myriad-Dreamin/tinymist", "license": "Apache-2.0", "role": "Rust Typst LSP, diagnostics & preview server"},
    {"id": "typlite", "bin": "typlite", "repo": "Myriad-Dreamin/tinymist", "license": "Apache-2.0", "role": "Rust Typst <-> Markdown converter"},
    {"id": "tylax", "bin": "t2l", "repo": "scipenai/tylax", "license": "Apache-2.0", "role": "Rust bi-directional Typst <-> LaTeX & TikZ <-> CeTZ converter"},
    {"id": "resvg", "bin": "resvg", "repo": "linebender/resvg", "license": "MIT OR Apache-2.0", "role": "Rust sub-50ms SVG -> PNG social card & page rasterizer"},
    {"id": "inklecate", "bin": "inklecate", "repo": "inkle/ink", "license": "MIT", "role": "Interactive narrative / branching fiction compiler (Ink -> JSON)"},
    {"id": "marp", "bin": "marp", "repo": "marp-team/marp-cli", "license": "MIT", "role": "Markdown -> HTML/PPTX/PDF slide compiler"},
    {"id": "wenyan", "bin": "wenyan", "repo": "caol64/wenyan-cli", "license": "Apache-2.0", "role": "WeChat Official Account renderer & draftbox"},
    {"id": "afterwriting", "bin": "afterwriting", "repo": "ifrost/afterwriting-labs", "license": "MIT", "role": "Fountain -> Hollywood screenplay PDF compiler"},
    {"id": "markitdown", "bin": "markitdown", "repo": "microsoft/markitdown", "license": "MIT", "role": "PDF/Office/HTML -> Markdown extractor"},
    {"id": "defuddle", "bin": "defuddle", "repo": "kepano/defuddle", "license": "MIT", "role": "Clean web article HTML -> Markdown"},
    {"id": "wsc", "bin": "wsc", "repo": "local/web-search-crawl", "license": "MIT", "role": "Public web & docs reader CLI"},
    {"id": "yt_dlp", "bin": "yt-dlp", "repo": "yt-dlp/yt-dlp", "license": "Unlicense", "role": "Video subtitle extractor"},
    {"id": "llama_server", "bin": "llama-server", "repo": "ggml-org/llama.cpp", "license": "MIT", "role": "Local GPU LLM server (Vulkan/CUDA)"},
    {"id": "llama_perplexity", "bin": "llama-perplexity", "repo": "ggml-org/llama.cpp", "license": "MIT", "role": "Local GPU perplexity scorer"},
    {"id": "ffmpeg", "bin": "ffmpeg", "repo": "FFmpeg/FFmpeg", "license": "external-cli-not-bundled", "role": "Local audio/video subtitle muxer"},
)


def _oss_disabled() -> bool:
    return os.environ.get("WRITEHUB_DISABLE_OSS_BINS", "").strip().lower() in ("1", "true", "yes")


def _search_dirs(extra_dirs: Sequence[str] = ()) -> List[str]:
    home = resolve_home_dir()
    hints = load_local_resources()
    env_dirs = [p.strip() for p in os.environ.get("WRITEHUB_EXTRA_BIN_DIRS", "").split(os.pathsep) if p.strip()]
    dirs = [
        str(home / "bin"),
        str(home / "tools" / "ink"),
        str(home / "tools" / "node_oss" / "node_modules" / ".bin"),
        *extra_dirs,
        *env_dirs,
        *(str(p).strip() for p in (hints.get("extra_bin_dirs") or ()) if str(p).strip()),
    ]
    return list(dict.fromkeys(d for d in dirs if d))


def find_binary(bin_name: str, extra_dirs: Sequence[str] = ()) -> Optional[str]:
    """Locate an installed OSS executable without ever hardcoding user paths in source."""
    if _oss_disabled():
        return None
    exts = (".exe", ".cmd", ".bat", "") if os.name == "nt" else ("",)
    for d in _search_dirs(extra_dirs):
        dp = Path(d)
        if not dp.is_dir():
            continue
        for ext in exts:
            cand = dp / f"{bin_name}{ext}"
            if cand.is_file():
                return str(cand)
    return shutil.which(bin_name)


def run_subprocess(
    cmd: Sequence[str],
    *,
    timeout_sec: float = 25.0,
    stdin_text: Optional[str] = None,
    cwd: Optional[Path] = None,
    env: Optional[Mapping[str, str]] = None,
) -> Dict[str, Any]:
    """Fail-honest subprocess runner guarding Windows .cmd shims against BatBadBut metacharacters."""
    argv = [str(c) for c in cmd]
    if os.name == "nt" and argv and argv[0].lower().endswith((".cmd", ".bat")):
        for arg in argv[1:]:
            if _CMD_META_RE.search(arg):
                return {"status": "error", "returncode": -1, "stdout": "", "stderr": "Rejected unsafe shell metacharacter for Windows .cmd shim."}
    eff_env = ({**os.environ, **{str(k): str(v) for k, v in env.items()}} if env else None)
    cflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    try:
        proc = subprocess.run(
            argv,
            input=stdin_text,
            stdin=subprocess.DEVNULL if stdin_text is None else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
            cwd=str(cwd) if cwd else None,
            env=eff_env,
            creationflags=cflags,
            check=False,
        )
        return {
            "status": "ok" if proc.returncode == 0 else "error",
            "returncode": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "status": "timeout",
            "returncode": -1,
            "stdout": str(exc.stdout or ""),
            "stderr": f"Command timed out after {timeout_sec}s",
        }
    except OSError as exc:
        return {
            "status": "error",
            "returncode": -1,
            "stdout": "",
            "stderr": f"{type(exc).__name__}: {exc}",
        }


def probe_engines() -> Dict[str, Any]:
    """Probe availability and SPDX metadata for all cataloged upstream OSS binaries."""
    out: Dict[str, Dict[str, Any]] = {}
    ready = 0
    for item in OSS_CATALOG:
        exe = find_binary(item["bin"])
        avail = bool(exe)
        if avail:
            ready += 1
        out[item["id"]] = {
            "available": avail,
            "binary": item["bin"],
            "upstream": item["repo"],
            "license": item["license"],
            "role": item["role"],
        }
    return {
        "ok": True,
        "oss_disabled_env": _oss_disabled(),
        "ready_count": ready,
        "total": len(OSS_CATALOG),
        "engines": out,
    }


__all__ = ["OSS_CATALOG", "find_binary", "probe_engines", "run_subprocess", "validate_safe_token"]
