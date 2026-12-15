"""ReSkateForge package.

The version has one home: ``pyproject.toml``. A source checkout (the normal way
this forge runs) reads it from there; an installed wheel falls back to the
package metadata.
"""

from __future__ import annotations

import re
from pathlib import Path


def _version() -> str:
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    try:
        match = re.search(r'(?m)^version\s*=\s*"([^"]+)"', pyproject.read_text(encoding="utf-8"))
        if match:
            return match.group(1)
    except OSError:
        pass
    try:
        from importlib.metadata import version
        return version("reskateforge")
    except Exception:
        return "0+unknown"


__version__ = _version()
