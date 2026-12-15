"""Small, dependency-free line icons rendered from inline SVG."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .theme import ACCENT, INK, MUTED, SURFACE

ICON_SVG: dict[str, str] = {
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "doc": (
        '<path d="M7 3h7l5 5v12a1.5 1.5 0 0 1-1.5 1.5h-10A1.5 1.5 0 0 1 6 20V4.5A1.5 1.5 0 0 1 7.5 3z"/>'
        '<path d="M14 3v5h5M9 13h6M9 17h4"/>'
    ),
    "rotate": (
        '<path d="M20 11a8 8 0 1 0-2.3 6.2"/>'
        '<path d="M20 4v7h-7"/>'
    ),
    "crop": '<path d="M6 2v16h16M2 6h16v16"/>',
    "split": (
        '<rect x="4" y="4" width="16" height="16" rx="2"/>'
        '<path d="M12 5v14" stroke-dasharray="2.5 3"/>'
    ),
    "trash": (
        '<path d="M4 7h16M9.5 7V4h5v3M6 7l1 13h10l1-13"/>'
        '<path d="M10 11v5M14 11v5"/>'
    ),
    "compress": '<path d="M4 14h6v6M20 10h-6V4M4 14l6-6M20 10l-6 6"/>',
    "convert": (
        '<path d="M4 8h14M14 4l4 4-4 4"/>'
        '<path d="M20 16H6M10 12l-4 4 4 4"/>'
    ),
    "lock": (
        '<rect x="5" y="10.5" width="14" height="10" rx="2"/>'
        '<path d="M8 10.5V8a4 4 0 0 1 8 0v2.5M12 14.5v2.5"/>'
    ),
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    "check": '<path d="M5 12.5l4.2 4.2L19 7"/>',
    "folder": (
        '<path d="M3 7.5A1.5 1.5 0 0 1 4.5 6h4l2 2.2h7A1.5 1.5 0 0 1 19 9.7v8.8a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 3 18.5z"/>'
    ),
    "chevron-right": '<path d="M9 5l7 7-7 7"/>',
    "chevron-left": '<path d="M15 5l-7 7 7 7"/>',
    "chevron-down": '<path d="M5 9l7 7 7-7"/>',
    "chevron-up": '<path d="M5 15l7-7 7 7"/>',
    "grip": (
        '<circle cx="9" cy="6" r="1" fill="{color}" stroke="none"/>'
        '<circle cx="15" cy="6" r="1" fill="{color}" stroke="none"/>'
        '<circle cx="9" cy="12" r="1" fill="{color}" stroke="none"/>'
        '<circle cx="15" cy="12" r="1" fill="{color}" stroke="none"/>'
        '<circle cx="9" cy="18" r="1" fill="{color}" stroke="none"/>'
        '<circle cx="15" cy="18" r="1" fill="{color}" stroke="none"/>'
    ),
    "eye": (
        '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/>'
        '<circle cx="12" cy="12" r="3"/>'
    ),
    "zoom-in": (
        '<circle cx="11" cy="11" r="7"/>'
        '<path d="M21 21l-4.3-4.3M8 11h6M11 8v6"/>'
    ),
    "zoom-out": (
        '<circle cx="11" cy="11" r="7"/>'
        '<path d="M21 21l-4.3-4.3M8 11h6"/>'
    ),
    "fit": '<path d="M8 3H3v5M16 3h5v5M8 21H3v-5M21 16v5h-5"/>',
    "info": (
        '<circle cx="12" cy="12" r="9"/>'
        '<path d="M12 11v5M12 7.7v.3"/>'
    ),
    "warning": (
        '<path d="M12 3.5l9 16H3z"/>'
        '<path d="M12 9.5v4.5M12 17v.3"/>'
    ),
}

LOGO_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
  <rect x="2" y="2" width="44" height="44" rx="13" fill="#2E6F5E"/>
  <path d="M17 12.5h10.2L32 17.3V35a2 2 0 0 1-2 2H17a2 2 0 0 1-2-2V14.5a2 2 0 0 1 2-2z"
        fill="none" stroke="#FFFFFF" stroke-width="2.1" stroke-linejoin="round"/>
  <path d="M27 12.5v5h5" fill="none" stroke="#FFFFFF" stroke-width="2.1" stroke-linejoin="round"/>
  <path d="M19 24h10M19 29h6.5" fill="none" stroke="#FFFFFF" stroke-width="2.1" stroke-linecap="round"/>
  <circle cx="34.5" cy="34.5" r="6.6" fill="#2E6F5E" stroke="#FFFFFF" stroke-width="2"/>
  <path d="M34.5 31.5v6M31.5 34.5h6" fill="none" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round"/>
</svg>
""".strip()


def _svg_document(body: str, color: str) -> bytes:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round" '
        'stroke-linejoin="round">{body}</svg>'
    ).format(color=color, body=body.replace("{color}", color))
    return svg.encode("utf-8")


def _draw_svg(svg_bytes: bytes, size: float, scale: int = 2) -> QPixmap:
    renderer = QSvgRenderer(QByteArray(svg_bytes))
    px = max(1, int(round(size * scale)))
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    renderer.render(painter, QRectF(0, 0, px, px))
    painter.end()
    pm.setDevicePixelRatio(float(scale))
    return pm


@lru_cache(maxsize=64)
def logo_pixmap(size: int = 44, scale: int = 2) -> QPixmap:
    return _draw_svg(LOGO_SVG.encode("utf-8"), float(size), scale)


def logo_icon() -> QIcon:
    icon = QIcon()
    for s in (32, 44, 64, 128):
        icon.addPixmap(logo_pixmap(s))
    return icon


@lru_cache(maxsize=256)
def make_icon(
    name: str,
    color: str = INK,
    size: int = 18,
    disabled_color: str | None = None,
) -> QIcon:
    """Build a QIcon from a named SVG icon."""
    body = ICON_SVG.get(name)
    if body is None:
        raise KeyError(f"unknown icon: {name}")
    icon = QIcon()
    pm = _draw_svg(_svg_document(body, color), float(size))
    icon.addPixmap(pm, QIcon.Mode.Normal)
    icon.addPixmap(pm, QIcon.Mode.Active)
    # Selected/On state should keep the requested color.
    icon.addPixmap(pm, QIcon.Mode.Selected)
    if disabled_color:
        dpm = _draw_svg(_svg_document(body, disabled_color), float(size))
        icon.addPixmap(dpm, QIcon.Mode.Disabled)
    else:
        dpm = _draw_svg(_svg_document(body, MUTED), float(size))
        icon.addPixmap(dpm, QIcon.Mode.Disabled)
    return icon


def plain_icon(name: str, color: str, size: int = 18) -> QIcon:
    """An icon that does not auto-generate a separate disabled look."""
    return make_icon(name, color, size, disabled_color=color)


@lru_cache(maxsize=64)
def badge_pixmap(
    icon_name: str = "check",
    size: int = 22,
    bg: str = ACCENT,
    fg: str = SURFACE,
    scale: int = 2,
) -> QPixmap:
    """A small filled circle with a centered line icon (selection check etc.)."""
    body = ICON_SVG.get(icon_name, ICON_SVG["check"])
    px = size * scale
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(bg))
    painter.drawEllipse(0, 0, px, px)
    renderer = QSvgRenderer(QByteArray(_svg_document(body, fg)))
    inner = px * 0.62
    pad = (px - inner) / 2
    renderer.render(painter, QRectF(pad, pad, inner, inner))
    painter.end()
    pm.setDevicePixelRatio(float(scale))
    return pm
