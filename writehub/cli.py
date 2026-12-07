"""Top-level CLI entry shim forwarding to writehub.surfaces.cli:main."""

from __future__ import annotations

from .surfaces.cli import main

__all__ = ["main"]

if __name__ == "__main__":
    raise SystemExit(main())
