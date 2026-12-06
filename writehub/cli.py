"""Canonical module entrypoint preserving `python -m writehub.cli`, `wh`, `start.ps1`, and hooks."""

from __future__ import annotations

from .app.cli import main

__all__ = ["main"]

if __name__ == "__main__":
    raise SystemExit(main())
