#!/usr/bin/env python
"""Launch PDF 工作台 from a source checkout: python run.py"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pdf_workbench.app import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
