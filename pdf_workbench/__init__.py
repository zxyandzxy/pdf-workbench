"""PDF 工作台 — a local, friendly PDF workspace."""

from __future__ import annotations

import sys
from pathlib import Path

from .constants import VERSION

# Word / PowerPoint export is optional functionality.  Its pure-Python
# dependencies are shipped in the project's ``vendor`` folder so that the app
# keeps working with the plain conda interpreter.
_VENDOR = Path(__file__).resolve().parent.parent / "vendor"
if _VENDOR.is_dir() and str(_VENDOR) not in sys.path:
    sys.path.append(str(_VENDOR))

__all__ = ["VERSION"]
