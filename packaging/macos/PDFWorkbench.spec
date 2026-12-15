# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the macOS .app bundle of PDF 工作台.

Build on macOS only.  The build script generates assets/icon.icns first.
"""

import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

spec_dir = Path(SPECPATH).resolve()
if spec_dir.is_file():
    spec_dir = spec_dir.parent
ROOT = spec_dir.parent.parent
VERSION = os.environ.get("PDF_WORKBENCH_VERSION", "0.2.0")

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

app = BUNDLE(
    coll,
    name="PDFWorkbench.app",
    icon=str(ROOT / "assets" / "icon.icns"),
    bundle_identifier="com.pdfworkbench.desktop",
    version=VERSION,
    info_plist={
        "CFBundleDisplayName": "PDF 工作台",
        "CFBundleName": "PDFWorkbench",
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "NSPrincipalClass": "NSApplication",
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "13.0",
        "LSApplicationCategoryType": "public.app-category.productivity",
        "NSRequiresAquaSystemAppearance": False,
    },
)
