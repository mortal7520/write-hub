"""WriteHub v3.0 — Independent all-scenario omni-context writing & content engineering terminal."""

from __future__ import annotations

from pathlib import Path as _Path

__version__ = "3.0.0"
_pyz = _Path(__file__).with_name("plugins.pyz")
if _pyz.is_file() and str(_pyz / "writehub") not in __path__:
    __path__.append(str(_pyz / "writehub"))
__all__ = ["__version__"]
