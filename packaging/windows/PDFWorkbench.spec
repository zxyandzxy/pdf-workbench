# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the Windows one-folder build of PDF 工作台."""

import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

spec_dir = Path(SPECPATH).resolve()
if spec_dir.is_file():
    spec_dir = spec_dir.parent
ROOT = spec_dir.parent.parent
VERSION = os.environ.get("PDF_WORKBENCH_VERSION", "0.2.0")

# Local development may keep python-docx / python-pptx in an ignored vendor/
# folder; CI installs the regular requirements into site-packages instead.
vendor = ROOT / "vendor"
if vendor.is_dir() and str(vendor) not in sys.path:
    sys.path.insert(0, str(vendor))

datas = []
binaries = []
hiddenimports = []
for package in ("docx", "pptx", "lxml", "xlsxwriter", "pymupdf"):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

# QtSvg is loaded indirectly by icons.py; listing it keeps the hook explicit.
hiddenimports += ["PySide6.QtSvg"]

a = Analysis(
    [str(ROOT / "run.py")],
    pathex=[str(ROOT)] + ([str(vendor)] if vendor.is_dir() else []),
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "pytest"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PDFWorkbench",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "assets" / "app.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="PDFWorkbench",
)
