"""Restored zero-dependency interactive terminal REPL (`wh tui`) for quick everyday & craft workflows."""

from __future__ import annotations

import json
import sys
from typing import Optional

from .. import __version__
from .facade import WriteHubService


def run_tui(*, service: Optional[WriteHubService] = None) -> int:
    """Run lightweight interactive CLI REPL (lint, audit, polish, everyday, recipes, kb, doctor, quit)."""
    svc = service if service is not None else WriteHubService(with_store=True)
    print(f"WriteHub v{__version__} TUI — commands: lint <text> | polish <text> | everyday <intent> | recipes | kb <query> | doctor | quit")
    while True:
        try:
            line = input("wh> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not line:
            continue
        parts = line.split(" ", 1)
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""
        if cmd in ("quit", "exit", "q"):
            return 0
        if cmd == "help":
            print("Commands: lint <text> | polish <text> | everyday <email|reply|decline|apology|update|x_thread> | recipes | kb <query> | doctor | quit")
            continue
        try:
            if cmd == "lint":
                res = svc.lint(arg, use_oss=False)
            elif cmd == "polish":
                res = svc.polish(arg, use_oss=False)
            elif cmd == "everyday":
                res = svc.intake("everyday", intent=arg or "reply")
            elif cmd == "recipes":
                res = svc.intake("recipes", domain_id=arg)
            elif cmd == "kb":
                res = svc.kb("query", query=arg)
            elif cmd == "doctor":
                res = svc.doctor()
            else:
                print(f"Unknown command: {cmd} (type 'help')")
                continue
            print(json.dumps(res, ensure_ascii=False, indent=2))
        except Exception as exc:
            print(f"Error: {type(exc).__name__}: {exc}", file=sys.stderr)


__all__ = ["run_tui"]
