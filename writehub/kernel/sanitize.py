"""Strict repository release sanitizer blocking personal paths, secrets, copyleft markers & middle dots."""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_SKIP_DIRS = frozenset({
    ".git", "__pycache__", ".venv", "venv", "node_modules", "local",
    "workspaces", "out", "dist", "build", "build_wheel_check",
    ".superpowers", ".pytest_cache", ".mypy_cache", ".ruff_cache",
})
_TEXT_EXTS = frozenset({
    ".py", ".json", ".md", ".txt", ".yml", ".yaml", ".toml", ".cmd",
    ".ps1", ".sh", ".bat", ".html", ".css", ".js", ".mjs", ".ts",
    ".tsx", ".jsx", ".svg", ".ini", ".cfg", "",
})
_ARCH_EXTS = frozenset({".pyz", ".zip"})
_STRICT_BAD = frozenset({
    ".db", ".sqlite", ".sqlite3", ".pyc", ".pyo", ".pem",
    ".key", ".pfx", ".p12", ".jks", ".kdbx",
})


def _build_rules() -> List[Tuple[str, re.Pattern[str], bool]]:
    wu = r"[A-Za-z]:(?:\\\\|\\)Users(?:\\\\|\\)(?!(?:example|user|runner|runneradmin|username)\b)[A-Za-z0-9_.-]+"
    uh = r"/(?:home|Users)/(?!(?:example|user|runner|runneradmin|username)\b)[A-Za-z0-9_.-]+"
    lm = r"(?:D:(?:\\\\|\\|/)(?:m" + r"oney|Apps(?:\\\\|\\|/)(?:WriteHub|CollabHub|WebSearchCrawl)|w" + r"orkspace(?:\\\\|\\|/))\b|/m" + r"nt/[a-z]/[^\s\"'`)\]]+)"
    sk = r"\bsk" + r"-[A-Za-z0-9]{16,}\b"
    gh = r"\b(?:gh" + r"p_[A-Za-z0-9]{20,}|github_" + r"pat_[A-Za-z0-9_]{20,})\b"
    pm = r"-----BEGIN\s+(?:RSA\s+|EC\s+|OPENSSH\s+)?PRIVATE\s+KEY-----"
    ck = r"(?:sid" + r"_tt|session" + r"id|od" + r"in_tt)\s*[:=]\s*[\"']?[A-Za-z0-9%_.-]{12,}"
    px = r"127\.0\.0\.1:83" + r"18\b"
    cg = r"\b10" + r"0\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b"
    cleft = r"\b(?:" + "AG" + "PL|" + "GNU" + r"\s+General\s+Public\s+License)\b"
    return [
        ("personal-user-path", re.compile(f"(?:{wu}|{uh})", re.I), False),
        ("local-private-drive-path", re.compile(lm, re.I), False),
        ("api-key-token", re.compile(f"(?:{sk}|{gh})"), False),
        ("private-key-block", re.compile(pm), False),
        ("cookie-secret", re.compile(ck, re.I), False),
        ("private-local-proxy", re.compile(px), False),
        ("private-tailnet-ip", re.compile(cg), False),
        ("forbidden-middle-dot", re.compile("[" + re.escape("\u00b7\u30fb") + "]"), False),
        ("copyleft-license-marker", re.compile(cleft, re.I), True),
    ]


_RULES = _build_rules()


def _scan_text(
    rel: str,
    text: str,
    is_code: bool,
    is_san_self: bool,
    deny: Sequence[str],
    findings: List[Dict[str, Any]],
) -> None:
    for code, pat, code_only in _RULES:
        if code_only and (not is_code or is_san_self):
            continue
        for m in pat.finditer(text):
            redacted = "[REDACTED]" if ("key" in code or "cookie" in code) else m.group(0)[:64]
            findings.append({
                "code": code,
                "severity": "blocking",
                "file": rel,
                "line": text[: m.start()].count("\n") + 1,
                "excerpt": redacted,
            })
    for term in deny:
        pos = 0
        while (idx := text.find(term, pos)) != -1:
            findings.append({
                "code": "denylist-term-leak",
                "severity": "blocking",
                "file": rel,
                "line": text[:idx].count("\n") + 1,
                "excerpt": term[:40],
            })
            pos = idx + max(1, len(term))


def audit_repo_sanitization(
    repo_root: Path,
    *,
    extra_denylist: Sequence[str] = (),
    max_files: int = 10000,
    strict: bool = False,
) -> Dict[str, Any]:
    """Scan repo files and embedded archives for personal paths, secrets, copyleft & middle dots."""
    root = Path(repo_root)
    if not root.is_dir():
        raise FileNotFoundError(f"Repository directory does not exist: {root}")
    findings: List[Dict[str, Any]] = []
    scanned = 0
    deny = [str(x).strip() for x in extra_denylist if str(x).strip()]

    class _Cap(Exception):
        pass

    _MAX_ARCHIVE_ENTRY_BYTES = 16 * 1024 * 1024
    _MAX_ARCHIVE_TOTAL_BYTES = 128 * 1024 * 1024
    archive_bytes_read = 0

    def _read_zip_bounded(zf: zipfile.ZipFile, zi: zipfile.ZipInfo, mpath: str) -> Optional[bytes]:
        nonlocal archive_bytes_read
        if zi.file_size > _MAX_ARCHIVE_ENTRY_BYTES or (archive_bytes_read + zi.file_size) > _MAX_ARCHIVE_TOTAL_BYTES:
            findings.append({
                "code": "archive-size-limit-exceeded",
                "severity": "blocking",
                "file": mpath,
                "line": 1,
                "excerpt": f"Archive member exceeds safe decompression budget ({zi.file_size} bytes)",
            })
            return None
        with zf.open(zi, "r") as stream:
            data = stream.read(_MAX_ARCHIVE_ENTRY_BYTES + 1)
        if len(data) > _MAX_ARCHIVE_ENTRY_BYTES or (archive_bytes_read + len(data)) > _MAX_ARCHIVE_TOTAL_BYTES:
            findings.append({
                "code": "archive-size-limit-exceeded",
                "severity": "blocking",
                "file": mpath,
                "line": 1,
                "excerpt": f"Decompressed stream exceeded safe limit ({len(data)} bytes)",
            })
            return None
        archive_bytes_read += len(data)
        return data

    def _scan_zip(zf: zipfile.ZipFile, pfx: str, depth: int) -> None:
        nonlocal scanned
        for zi in zf.infolist():
            if zi.is_dir():
                continue
            ip, isuf, mpath = Path(zi.filename), Path(zi.filename).suffix.lower(), f"{pfx}!/{zi.filename}"
            if isuf in _ARCH_EXTS:
                if depth >= 8:
                    findings.append({"code": "archive-depth-limit-exceeded", "severity": "blocking", "file": mpath, "line": 1, "excerpt": f"Nested archive depth >= 8 ({ip.name[:40]})"})
                    continue
                try:
                    raw_nested = _read_zip_bounded(zf, zi, mpath)
                    if raw_nested is None:
                        continue
                    with zipfile.ZipFile(io.BytesIO(raw_nested), "r") as nzf:
                        _scan_zip(nzf, mpath, depth + 1)
                except _Cap:
                    raise
                except Exception as exc:
                    findings.append({"code": "corrupt-archive", "severity": "blocking", "file": mpath, "line": 1, "excerpt": type(exc).__name__})
                continue
            if strict and isuf in _STRICT_BAD:
                findings.append({"code": "strict-unexpected-artifact", "severity": "blocking", "file": mpath, "line": 1, "excerpt": ip.name[:40]})
                continue
            if isuf not in _TEXT_EXTS and ip.name != "LICENSE":
                continue
            if scanned >= max_files:
                findings.append({"code": "max-files-exceeded", "severity": "blocking", "file": ".", "line": 1, "excerpt": f"Exceeded scan limit ({max_files})"})
                raise _Cap()
            scanned += 1
            try:
                raw_entry = _read_zip_bounded(zf, zi, mpath)
                if raw_entry is None:
                    continue
                txt = raw_entry.decode("utf-8-sig")
            except Exception as exc:
                findings.append({"code": "corrupt-archive", "severity": "blocking", "file": mpath, "line": 1, "excerpt": type(exc).__name__})
                continue
            is_code = isuf in (".py", ".toml", ".yml", ".yaml") or ip.name == "LICENSE"
            _scan_text(mpath, txt, is_code, ip.name == "sanitize.py", deny, findings)

    root_resolved = root.resolve()
    for p in sorted(root.rglob("*")):
        if p.is_symlink() or not p.is_file() or (set(p.relative_to(root).parts[:-1]) & _SKIP_DIRS):
            continue
        if root_resolved not in p.resolve().parents:
            continue
        suf = p.suffix.lower()
        rel = p.relative_to(root).as_posix()
        if suf in _ARCH_EXTS:
            try:
                with zipfile.ZipFile(p, "r") as zf:
                    _scan_zip(zf, rel, 0)
            except _Cap:
                return {"ok": False, "passed": False, "strict": bool(strict), "repo_root": str(root), "files_scanned": scanned, "findings_count": len(findings), "findings": findings}
            except Exception as exc:
                findings.append({"code": "corrupt-archive", "severity": "blocking", "file": rel, "line": 1, "excerpt": type(exc).__name__})
            continue
        if strict and suf in _STRICT_BAD:
            findings.append({"code": "strict-unexpected-artifact", "severity": "blocking", "file": rel, "line": 1, "excerpt": p.name[:40]})
            continue
        if suf not in _TEXT_EXTS and p.name != "LICENSE":
            continue
        if scanned >= max_files:
            findings.append({"code": "max-files-exceeded", "severity": "blocking", "file": ".", "line": 1, "excerpt": f"Exceeded scan limit ({max_files})"})
            break
        scanned += 1
        try:
            text = p.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        is_code = suf in (".py", ".toml", ".yml", ".yaml") or p.name == "LICENSE"
        _scan_text(rel, text, is_code, p.name == "sanitize.py", deny, findings)

    passed = len(findings) == 0
    return {
        "ok": passed,
        "passed": passed,
        "strict": bool(strict),
        "repo_root": str(root),
        "files_scanned": scanned,
        "findings_count": len(findings),
        "findings": findings,
    }


__all__ = ["audit_repo_sanitization"]
