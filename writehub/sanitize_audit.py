"""Pre-GitHub-release sanitization auditor ensuring zero secret, personal path, middle-dot, or copyleft leaks."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_SKIP_DIRS = frozenset({
    ".git", "__pycache__", ".venv", "venv", "node_modules", "local", "workspaces", "out", "dist", "build",
})
_TEXT_EXTS = frozenset({
    ".py", ".json", ".md", ".txt", ".yml", ".yaml", ".toml", ".cmd", ".ps1", ".sh", ".bat",
    ".html", ".css", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".svg", ".ini", ".cfg", "",
})


def _build_rules() -> List[Tuple[str, re.Pattern[str], bool]]:
    # Build patterns dynamically so this file stays self-clean under scanning.
    win_user = r"[A-Za-z]:\\Users\\(?!(?:example|user|runner|runneradmin|username)\b)[A-Za-z0-9_.-]+"
    unix_home = r"/(?:home|Users)/(?!(?:example|user|runner|runneradmin|username)\b)[A-Za-z0-9_.-]+"
    local_money = r"D:(?:\\\\|\\|/)(?:m" + r"oney|Apps(?:\\\\|\\|/)(?:WriteHub|CollabHub|WebSearchCrawl))\b"
    sk_pat = r"\bsk" + r"-[A-Za-z0-9]{16,}\b"
    gh_pat = r"\b(?:gh" + r"p_[A-Za-z0-9]{20,}|github_" + r"pat_[A-Za-z0-9_]{20,})\b"
    pem_pat = r"-----BEGIN\s+(?:RSA\s+|EC\s+|OPENSSH\s+)?PRIVATE\s+KEY-----"
    cookie_pat = r"(?:sid" + r"_tt|session" + r"id|od" + r"in_tt)\s*[:=]\s*[\"']?[A-Za-z0-9%_.-]{12,}"
    proxy_pat = r"127\.0\.0\.1:83" + r"18\b"
    cgnat_pat = r"\b10" + r"0\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b"
    mid_dot = "\u00b7"
    kata_dot = "\u30fb"

    return [
        ("personal-user-path", re.compile(f"(?:{win_user}|{unix_home})", re.IGNORECASE), False),
        ("local-private-drive-path", re.compile(local_money, re.IGNORECASE), False),
        ("api-key-token", re.compile(f"(?:{sk_pat}|{gh_pat})"), False),
        ("private-key-block", re.compile(pem_pat), False),
        ("cookie-secret", re.compile(cookie_pat, re.IGNORECASE), False),
        ("private-local-proxy", re.compile(proxy_pat), False),
        ("private-tailnet-ip", re.compile(cgnat_pat), False),
        ("forbidden-middle-dot", re.compile(f"[{re.escape(mid_dot)}{re.escape(kata_dot)}]"), False),
        ("copyleft-license-marker", re.compile(r"\b(?:AGPL|GNU\s+General\s+Public\s+License)\b", re.IGNORECASE), True),
    ]


_RULES = _build_rules()


def audit_repo_sanitization(
    repo_root: Path,
    *,
    extra_denylist: Sequence[str] = (),
    max_files: int = 10000,
) -> Dict[str, Any]:
    """Scan a repository tree for leaks before publishing openly to GitHub."""
    root = Path(repo_root)
    if not root.is_dir():
        raise FileNotFoundError(f"Repository directory does not exist: {root}")

    findings: List[Dict[str, Any]] = []
    files_scanned = 0
    denylist = [str(x).strip() for x in extra_denylist if str(x).strip()]

    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel_parts = set(path.relative_to(root).parts[:-1])
        if rel_parts & _SKIP_DIRS:
            continue
        if path.suffix.lower() not in _TEXT_EXTS and path.name != "LICENSE":
            continue
        # Allow unit tests that intentionally construct synthetic leak strings inside tests/.
        is_test_file = "tests" in path.relative_to(root).parts
        if is_test_file:
            continue

        if files_scanned >= max_files:
            findings.append(
                {
                    "code": "max-files-exceeded",
                    "severity": "blocking",
                    "file": ".",
                    "line": 1,
                    "excerpt": f"Exceeded bounded scan limit ({max_files} files)",
                }
            )
            break

        files_scanned += 1
        try:
            text = path.read_text(encoding="utf-8-sig")
        except Exception:
            continue

        rel = str(path.relative_to(root)).replace("\\", "/")
        is_code_or_license = path.suffix.lower() in (".py", ".toml", ".yml", ".yaml") or path.name == "LICENSE"

        for code, pat, code_only in _RULES:
            if code_only and not is_code_or_license:
                continue
            if code_only and path.name == "sanitize_audit.py":
                continue
            for m in pat.finditer(text):
                line_no = text[: m.start()].count("\n") + 1
                findings.append(
                    {
                        "code": code,
                        "severity": "blocking",
                        "file": rel,
                        "line": line_no,
                        "excerpt": "[REDACTED]" if "key" in code or "cookie" in code else m.group(0)[:64],
                    }
                )
                break

        for term in denylist:
            idx = text.find(term)
            if idx != -1:
                line_no = text[:idx].count("\n") + 1
                findings.append(
                    {
                        "code": "denylist-term-leak",
                        "severity": "blocking",
                        "file": rel,
                        "line": line_no,
                        "excerpt": term[:40],
                    }
                )

    return {
        "passed": len(findings) == 0,
        "repo_root": str(root),
        "files_scanned": files_scanned,
        "findings_count": len(findings),
        "findings": findings,
    }
