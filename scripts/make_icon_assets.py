#!/usr/bin/env python
"""Render the application logo into PNG / ICO / ICNS build assets.

Needs Qt in offscreen mode for SVG rasterisation, e.g.:

    QT_QPA_PLATFORM=offscreen python scripts/make_icon_assets.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402
from PySide6.QtCore import QByteArray, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

from pdf_workbench.ui.icons import LOGO_SVG  # noqa: E402


def render_master(size: int = 1024) -> Image.Image:
    if QGuiApplication.instance() is None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        QGuiApplication([])
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    margin = round(size * 0.035)
    renderer = QSvgRenderer(QByteArray(LOGO_SVG.encode("utf-8")))
    renderer.render(
        painter,
        QRectF(margin, margin, size - 2 * margin, size - 2 * margin),
    )
    painter.end()
    raw = bytes(image.constBits())
    # QImage rows are padded to a 4-byte boundary; ARGB32_Premultiplied is BGRA.
    stride = image.bytesPerLine()
    rgba = Image.frombuffer("RGBA", (size, size), raw, "raw", "BGRA", stride, 1)
    return rgba.copy()


def main() -> int:
    assets = ROOT / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    image = render_master(1024)
    png_path = assets / "icon.png"
    image.save(png_path)

    ico = image.copy()
    ico.save(
        assets / "app.ico",
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print("wrote", png_path, assets / "app.ico")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
