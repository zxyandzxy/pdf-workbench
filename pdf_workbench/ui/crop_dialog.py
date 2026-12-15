"""Crop dialog: drag a crop frame or type margins (mm), then apply to pages."""

from __future__ import annotations

import os
from dataclasses import replace

from PySide6.QtCore import QLocale, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QDoubleValidator,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..core.engine import EngineError, PdfEngine
from ..models import PageItem
from .icons import make_icon
from .theme import ACCENT, ACCENT_DARK, INK, LINE, MUTED, SURFACE
from .widgets import (
    ElidedLabel,
    LabeledField,
    ModalBase,
    SegmentedControl,
    make_button,
)

_PT_TO_MM = 25.4 / 72.0


class CropCanvas(QWidget):
    """Paints a page preview and an interactive crop rectangle."""

    cropChanged = Signal(tuple)

    _HANDLES = (
        ("tl", 0.0, 0.0),
        ("tm", 0.5, 0.0),
        ("tr", 1.0, 0.0),
        ("rm", 1.0, 0.5),
        ("br", 1.0, 1.0),
        ("bm", 0.5, 1.0),
        ("bl", 0.0, 1.0),
        ("lm", 0.0, 0.5),
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self._crop: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
        self._drag: str | None = None
        self._last_pos = QPointF()
        self._placeholder = "正在准备预览…"
        self.setMinimumSize(320, 260)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setToolTip("拖动裁剪框或四角和边中点调整范围")

    # ----- data ------------------------------------------------------------------
    def set_page(self, pixmap: QPixmap | None, placeholder: str = "") -> None:
        self._pixmap = pixmap if pixmap is not None and not pixmap.isNull() else None
        if placeholder:
            self._placeholder = placeholder
        self._drag = None
        self.unsetCursor()
        self.update()

    def set_crop(self, crop: tuple[float, float, float, float]) -> None:
        self._crop = tuple(
            max(0.0, min(1.0, float(value))) for value in crop
        )  # type: ignore[assignment]
        self.update()

    def crop(self) -> tuple[float, float, float, float]:
        return self._crop

    # ----- geometry --------------------------------------------------------------
    def _page_rect(self) -> QRectF:
        if self._pixmap is None:
            return QRectF()
        available = QRectF(self.rect()).adjusted(24, 14, -24, -14)
        if available.width() <= 0 or available.height() <= 0:
            return QRectF()
        width = float(self._pixmap.width())
        height = float(self._pixmap.height())
        scale = min(available.width() / width, available.height() / height)
        page_w = width * scale
        page_h = height * scale
        return QRectF(
            available.center().x() - page_w / 2.0,
            available.center().y() - page_h / 2.0,
            page_w,
            page_h,
        )

    def _crop_rect(self) -> QRectF:
        page = self._page_rect()
        left, top, right, bottom = self._crop
        return QRectF(
            page.x() + page.width() * left,
            page.y() + page.height() * top,
            page.width() * max(0.0, 1.0 - left - right),
            page.height() * max(0.0, 1.0 - top - bottom),
        )

    def _handle_points(self) -> list[tuple[str, QPointF]]:
        rect = self._crop_rect()
        points = []
        for name, fx, fy in self._HANDLES:
            points.append(
                (name, QPointF(rect.x() + rect.width() * fx, rect.y() + rect.height() * fy))
            )
        return points

    def _hit_test(self, pos: QPointF) -> str | None:
        if self._pixmap is None:
            return None
        for name, point in self._handle_points():
            if abs(pos.x() - point.x()) <= 10 and abs(pos.y() - point.y()) <= 10:
                return name
        if self._crop_rect().contains(pos):
            return "move"
        return None

    @staticmethod
    def _cursor_for(mode: str | None) -> Qt.CursorShape:
        if mode == "move":
            return Qt.CursorShape.SizeAllCursor
        if mode in ("tl", "br"):
            return Qt.CursorShape.SizeFDiagCursor
        if mode in ("tr", "bl"):
            return Qt.CursorShape.SizeBDiagCursor
        if mode in ("lm", "rm"):
            return Qt.CursorShape.SizeHorCursor
        if mode in ("tm", "bm"):
            return Qt.CursorShape.SizeVerCursor
        return Qt.CursorShape.ArrowCursor

    # ----- painting --------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        if self._pixmap is None:
            painter.setPen(QColor(MUTED))
            painter.drawText(
                self.rect(), Qt.AlignmentFlag.AlignCenter, self._placeholder
            )
            painter.end()
            return

        page = self._page_rect()
        shadow_color = QColor(20, 25, 22, 30)
        shadow = QRectF(page.x() + 2, page.y() + 5, page.width(), page.height())
        shadow_path = QPainterPath()
        shadow_path.addRoundedRect(shadow, 5, 5)
        painter.fillPath(shadow_path, shadow_color)
        painter.drawPixmap(page.toRect(), self._pixmap)
        painter.setPen(QPen(QColor(LINE), 1))
        painter.drawRect(page.adjusted(0.5, 0.5, -0.5, -0.5))

        crop = self._crop_rect()
        dim = QColor(15, 20, 17, 120)
        # Outside-crop regions (inside the page).
        painter.fillRect(QRectF(page.x(), page.y(), page.width(), crop.y() - page.y()), dim)
        bottom_top = crop.y() + crop.height()
        painter.fillRect(
            QRectF(page.x(), bottom_top, page.width(), page.y() + page.height() - bottom_top),
            dim,
        )
        painter.fillRect(QRectF(page.x(), crop.y(), crop.x() - page.x(), crop.height()), dim)
        right_left = crop.x() + crop.width()
        painter.fillRect(
            QRectF(right_left, crop.y(), page.x() + page.width() - right_left, crop.height()),
            dim,
        )

        # Rule-of-thirds guides inside the crop area.
        guide_pen = QPen(QColor(255, 255, 255, 105), 1)
        painter.setPen(guide_pen)
        for fraction in (1.0 / 3.0, 2.0 / 3.0):
            x = crop.x() + crop.width() * fraction
            y = crop.y() + crop.height() * fraction
            painter.drawLine(QPointF(x, crop.y()), QPointF(x, crop.y() + crop.height()))
            painter.drawLine(QPointF(crop.x(), y), QPointF(crop.x() + crop.width(), y))

        painter.setPen(QPen(QColor(ACCENT), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(crop.adjusted(1, 1, -1, -1))

        painter.setPen(QPen(QColor(ACCENT), 1.5))
        painter.setBrush(QColor(SURFACE))
        for _, point in self._handle_points():
            painter.drawRoundedRect(
                QRectF(point.x() - 4.5, point.y() - 4.5, 9, 9), 1.5, 1.5
            )
        painter.end()

    # ----- interaction -----------------------------------------------------------
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._pixmap is not None:
            mode = self._hit_test(event.position())
            if mode is not None:
                self._drag = mode
                self._last_pos = QPointF(event.position())
                self.setCursor(self._cursor_for(mode))
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = QPointF(event.position())
        if self._drag is not None and self._pixmap is not None:
            page = self._page_rect()
            if page.width() > 0 and page.height() > 0:
                fx = max(0.0, min(1.0, (pos.x() - page.x()) / page.width()))
                fy = max(0.0, min(1.0, (pos.y() - page.y()) / page.height()))
                if self._drag == "move":
                    dx = fx - (self._last_pos.x() - page.x()) / page.width()
                    dy = fy - (self._last_pos.y() - page.y()) / page.height()
                    self._last_pos = pos
                    self._drag_move(dx, dy)
                else:
                    self._drag_handle(self._drag, fx, fy)
            event.accept()
            return
        if self._pixmap is not None:
            self.setCursor(self._cursor_for(self._hit_test(pos)))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._drag is not None:
            self._drag = None
            self.setCursor(self._cursor_for(self._hit_test(QPointF(event.position()))))
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._drag is None:
            self.unsetCursor()
        super().leaveEvent(event)

    # ----- crop math -------------------------------------------------------------
    def _drag_move(self, dx: float, dy: float) -> None:
        left, top, right, bottom = self._crop
        dx = max(-left, min(right, dx))
        dy = max(-top, min(bottom, dy))
        crop = (
            round(left + dx, 4),
            round(top + dy, 4),
            round(right - dx, 4),
            round(bottom - dy, 4),
        )
        if crop != self._crop:
            self._crop = crop
            self.update()
            self.cropChanged.emit(crop)

    def _drag_handle(self, mode: str, fx: float, fy: float) -> None:
        left, top, right, bottom = self._crop
        minimum = 0.08

        def clamp(value: float, low: float, high: float) -> float:
            return max(low, min(high, value))

        if "l" in mode:
            left = clamp(fx, 0.0, max(0.0, 1.0 - right - minimum))
        if "r" in mode:
            right = clamp(1.0 - fx, 0.0, max(0.0, 1.0 - left - minimum))
        if "t" in mode:
            top = clamp(fy, 0.0, max(0.0, 1.0 - bottom - minimum))
        if "b" in mode:
            bottom = clamp(1.0 - fy, 0.0, max(0.0, 1.0 - top - minimum))
        crop = (round(left, 4), round(top, 4), round(right, 4), round(bottom, 4))
        if crop != self._crop:
            self._crop = crop
            self.update()
            self.cropChanged.emit(crop)


class CropDialog(ModalBase):
    """Crop selected (or all) pages without enlarging the page itself."""

    def __init__(self, host: QWidget, engine: PdfEngine, board) -> None:
        super().__init__(host)
        self.engine = engine
        self.board = board
        self._all_pages = board.pages
        self._selected_uids = set(board.selected_uids())
        self._selected_total = len(self._selected_uids)
        self._scope = "selected" if self._selected_total else "all"
        self._targets: list[PageItem] = []
        self._index = 0
        self._current_crop: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
        self._full_mm: tuple[float, float] = (210.0, 297.0)
        self._preview_ok = False
        self._syncing = False
        self._fields: dict[str, LabeledField] = {}
        self._scope_control: SegmentedControl | None = None
        self._canvas: CropCanvas | None = None
        self._source_label: ElidedLabel | None = None
        self._page_label: QLabel | None = None
        self._prev_button = None
        self._next_button = None
        self._error_label: QLabel | None = None
        self._footer_label: QLabel | None = None

        self._resolve_targets()
        self.set_card_width(1000)
        self._build_form()
        self._load_preview()
        self.show_modal()

    # ----- setup -----------------------------------------------------------------
    def _resolve_targets(self) -> None:
        if self._scope == "selected":
            self._targets = [
                item for item in self._all_pages if item.uid in self._selected_uids
            ]
        else:
            self._targets = list(self._all_pages)
        self._index = 0

    def _build_form(self) -> None:
        self._clear_card()
        self._fields = {}
        self._error_label = None

        header, close_button = self._build_header(
            "crop",
            "裁剪页面",
            "拖动裁剪框或输入边距，裁剪只隐藏框外内容。",
        )
        self._card_layout.addLayout(header)
        self.add_divider(14, 12)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(22)
        body.addWidget(self._build_preview_panel())
        body.addLayout(self._build_controls(), 1)
        self._card_layout.addLayout(body)

        self.add_divider(12, 10)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(10)
        self._footer_label = QLabel("", self.card)
        self._footer_label.setObjectName("hintLabel")
        footer.addWidget(self._footer_label)
        footer.addStretch(1)
        cancel = make_button("取消", "secondaryButton", height=40, parent=self.card)
        cancel.clicked.connect(self._try_close)
        apply_button = make_button(
            "应用裁剪",
            "primaryButton",
            height=42,
            width=118,
            icon_name="crop",
            icon_color="#FFFFFF",
            icon_size=16,
            parent=self.card,
        )
        apply_button.clicked.connect(self._apply)
        footer.addWidget(cancel)
        footer.addWidget(apply_button)
        self._card_layout.addLayout(footer)
        self._close_button = close_button
        self._update_footer()
        self._refresh_geometry()

    def _build_preview_panel(self) -> QFrame:
        panel = QFrame(self.card)
        panel.setObjectName("cropPreviewPanel")
        panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        panel.setFixedWidth(574)
        panel.setFixedHeight(400)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 12, 18, 10)
        layout.setSpacing(6)

        self._canvas = CropCanvas(panel)
        self._canvas.cropChanged.connect(self._on_canvas_changed)
        layout.addWidget(self._canvas, 1)

        footer = QHBoxLayout()
        footer.setContentsMargins(2, 0, 2, 0)
        footer.setSpacing(6)
        self._source_label = ElidedLabel("", panel, Qt.TextElideMode.ElideMiddle)
        self._source_label.setObjectName("cropSourceLabel")
        footer.addWidget(self._source_label, 1)

        self._prev_button = make_button(
            "",
            "cropNavButton",
            icon_name="chevron-left",
            icon_color=ACCENT_DARK,
            icon_size=16,
            height=24,
            width=24,
            parent=panel,
        )
        self._prev_button.setToolTip("上一页")
        self._prev_button.clicked.connect(lambda: self._step(-1))
        self._page_label = QLabel("", panel)
        self._page_label.setObjectName("cropPageLabel")
        self._next_button = make_button(
            "",
            "cropNavButton",
            icon_name="chevron-right",
            icon_color=ACCENT_DARK,
            icon_size=16,
            height=24,
            width=24,
            parent=panel,
        )
        self._next_button.setToolTip("下一页")
        self._next_button.clicked.connect(lambda: self._step(1))
        footer.addWidget(self._prev_button)
        footer.addWidget(self._page_label)
        footer.addWidget(self._next_button)
        layout.addLayout(footer)
        return panel

    def _build_controls(self) -> QVBoxLayout:
        column = QVBoxLayout()
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)

        # Scope
        scope_head = QHBoxLayout()
        scope_head.setContentsMargins(0, 0, 0, 0)
        title = QLabel("应用到", self.card)
        title.setObjectName("sectionLabel")
        hint = QLabel("默认跟随所选", self.card)
        hint.setObjectName("smallHintLabel")
        scope_head.addWidget(title)
        scope_head.addStretch(1)
        scope_head.addWidget(hint)
        column.addLayout(scope_head)
        column.addSpacing(6)

        labels = [
            f"仅所选（{self._selected_total} 页）",
            f"全部（{len(self._all_pages)} 页）",
        ]
        current = 0 if self._scope == "selected" else 1
        self._scope_control = SegmentedControl(labels, current, self.card)
        if self._selected_total == 0:
            self._scope_control.set_button_enabled(0, False)
        self._scope_control.changed.connect(self._on_scope_changed)
        column.addWidget(self._scope_control)
        column.addSpacing(10)

        # Margins title
        margins_head = QHBoxLayout()
        margins_head.setContentsMargins(0, 0, 0, 0)
        margins_title = QLabel("边距（毫米）", self.card)
        margins_title.setObjectName("sectionLabel")
        reset = make_button("重置", "linkButton", height=22, parent=self.card)
        reset.clicked.connect(self._reset_crop)
        margins_head.addWidget(margins_title)
        margins_head.addStretch(1)
        margins_head.addWidget(reset)
        column.addLayout(margins_head)
        column.addSpacing(6)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        specs = (
            ("top", "上边距", 0, 0),
            ("bottom", "下边距", 0, 1),
            ("left", "左边距", 1, 0),
            ("right", "右边距", 1, 1),
        )
        validator = QDoubleValidator(0.0, 5000.0, 1, self)
        validator.setNotation(QDoubleValidator.Notation.StandardNotation)
        validator.setLocale(QLocale.c())
        for key, label, row, col in specs:
            field = LabeledField(label, "0.0", "mm", self.card)
            field.edit.setValidator(validator)
            field.edit.setAlignment(Qt.AlignmentFlag.AlignLeft)
            field.textChanged.connect(self._on_field_changed)
            field.edit.editingFinished.connect(self._normalise_fields)
            self._fields[key] = field
            grid.addWidget(field, row, col)
        column.addLayout(grid)
        column.addSpacing(6)

        helper = QLabel("多页裁剪时，按当前页比例套用到其他页面。", self.card)
        helper.setObjectName("hintLabel")
        helper.setWordWrap(True)
        column.addWidget(helper)
        column.addSpacing(8)

        info = QFrame(self.card)
        info.setObjectName("cropInfoCard")
        info.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        info_layout = QVBoxLayout(info)
        info_layout.setContentsMargins(12, 9, 12, 9)
        info_layout.setSpacing(3)
        info_title = QLabel("裁剪说明", info)
        info_title.setObjectName("cropInfoTitle")
        info_layout.addWidget(info_title)
        for text in (
            "• 拖动四角或边中点调整裁剪范围",
            "• 只隐藏框外内容，不放大页面",
            "• 原文件不会被修改，只影响工作区页面",
        ):
            bullet = QLabel(text, info)
            bullet.setObjectName("cropInfoBullet")
            bullet.setWordWrap(True)
            info_layout.addWidget(bullet)
        column.addWidget(info)
        column.addSpacing(8)

        self._error_label = QLabel("", self.card)
        self._error_label.setObjectName("errorLabel")
        self._error_label.setWordWrap(True)
        self._error_label.hide()
        column.addWidget(self._error_label)
        column.addStretch(1)
        return column

    # ----- preview ---------------------------------------------------------------
    def _step(self, delta: int) -> None:
        new_index = self._index + delta
        if 0 <= new_index < len(self._targets):
            self._index = new_index
            self._hide_error()
            self._load_preview()

    def _load_preview(self) -> None:
        self._syncing = True
        try:
            if not self._targets or self._canvas is None:
                return
            item = self._targets[self._index]
            try:
                base = replace(item, crop=None)
                png = self.engine.render_thumbnail(base, max_width=640, max_height=520)
                pixmap = QPixmap()
                if not png or not pixmap.loadFromData(png, "PNG"):
                    raise EngineError("无法生成这一页的预览。")
                width_pt, height_pt = self.engine.page_size_pt(item, apply_crop=False)
            except EngineError as exc:
                self._preview_ok = False
                self._canvas.set_page(None, f"无法预览这一页：{exc}")
                self._current_crop = item.crop or (0.0, 0.0, 0.0, 0.0)
                self._canvas.set_crop(self._current_crop)
                self._fill_fields(self._current_crop)
            except Exception as exc:
                self._preview_ok = False
                self._canvas.set_page(None, f"无法预览这一页：{exc}")
                self._current_crop = item.crop or (0.0, 0.0, 0.0, 0.0)
                self._canvas.set_crop(self._current_crop)
                self._fill_fields(self._current_crop)
            else:
                self._preview_ok = True
                self._full_mm = (width_pt * _PT_TO_MM, height_pt * _PT_TO_MM)
                self._canvas.set_page(pixmap)
                self._current_crop = item.crop or (0.0, 0.0, 0.0, 0.0)
                self._canvas.set_crop(self._current_crop)
                self._fill_fields(self._current_crop)
            self._source_label.setText(
                f"{item.original_name} · 原文件第 {item.source_page_number} 页"
            )
            self._page_label.setText(
                f"第 {self._index + 1} 页 / 共 {len(self._targets)} 页"
            )
            if self._prev_button is not None:
                self._prev_button.setEnabled(self._index > 0)
            if self._next_button is not None:
                self._next_button.setEnabled(self._index + 1 < len(self._targets))
            self._update_footer()
        finally:
            self._syncing = False

    # ----- crop conversion -------------------------------------------------------
    def _fill_fields(self, crop: tuple[float, float, float, float]) -> None:
        width_mm, height_mm = self._full_mm
        left, top, right, bottom = crop
        values = {
            "top": top * height_mm,
            "bottom": bottom * height_mm,
            "left": left * width_mm,
            "right": right * width_mm,
        }
        was_syncing = self._syncing
        self._syncing = True
        try:
            for key, field in self._fields.items():
                field.edit.setText(f"{values[key]:.1f}")
        finally:
            self._syncing = was_syncing

    def _parse_fields(self) -> tuple[float, float, float, float] | None:
        values: dict[str, float] = {}
        for key in ("top", "bottom", "left", "right"):
            text = self._fields[key].text().strip()
            try:
                value = float(text)
            except ValueError:
                return None
            if value < 0:
                return None
            values[key] = value
        return (
            values["left"] / self._full_mm[0],
            values["top"] / self._full_mm[1],
            values["right"] / self._full_mm[0],
            values["bottom"] / self._full_mm[1],
        )

    def _normalise_fields(self) -> None:
        if self._syncing or not self._preview_ok:
            return
        crop = self._parse_fields()
        if crop is None:
            return
        try:
            normalised = self.engine.normalize_crop(crop)
        except EngineError:
            return
        self._current_crop = normalised or (0.0, 0.0, 0.0, 0.0)
        if self._canvas is not None:
            self._canvas.set_crop(self._current_crop)
        self._fill_fields(self._current_crop)

    def _on_field_changed(self, _text: str) -> None:
        if self._syncing or not self._preview_ok:
            return
        crop = self._parse_fields()
        if crop is None:
            return
        try:
            normalised = self.engine.normalize_crop(crop)
        except EngineError as exc:
            self._show_error(str(exc))
            return
        self._hide_error()
        self._current_crop = normalised or (0.0, 0.0, 0.0, 0.0)
        if self._canvas is not None:
            self._canvas.set_crop(self._current_crop)

    def _on_canvas_changed(self, crop: tuple[float, float, float, float]) -> None:
        if self._syncing:
            return
        self._current_crop = tuple(crop)  # type: ignore[assignment]
        self._fill_fields(self._current_crop)
        self._hide_error()

    def _reset_crop(self) -> None:
        self._current_crop = (0.0, 0.0, 0.0, 0.0)
        if self._canvas is not None:
            self._canvas.set_crop(self._current_crop)
        self._fill_fields(self._current_crop)
        self._hide_error()

    def _on_scope_changed(self, index: int) -> None:
        self._scope = "selected" if index == 0 else "all"
        self._resolve_targets()
        self._hide_error()
        self._load_preview()

    # ----- errors / footer -------------------------------------------------------
    def _show_error(self, message: str) -> None:
        if self._error_label is not None:
            self._error_label.setText(message)
            self._error_label.show()
            self._refresh_geometry()

    def _hide_error(self) -> None:
        if self._error_label is not None and self._error_label.isVisible():
            self._error_label.hide()
            self._refresh_geometry()

    def _update_footer(self) -> None:
        if self._footer_label is not None:
            self._footer_label.setText(f"将裁剪 {len(self._targets)} 个页面")

    def _apply(self) -> None:
        if not self._targets:
            self._show_error("没有可裁剪的页面。")
            return
        raw = self._parse_fields()
        if raw is None:
            self._show_error("请输入有效的边距数值（不小于 0，最多一位小数）。")
            return
        try:
            normalised = self.engine.normalize_crop(raw)
        except EngineError as exc:
            self._show_error(str(exc))
            return
        updated = [replace(item, crop=normalised) for item in self._targets]
        callback = getattr(self.host, "_on_crop_applied", None)
        if callable(callback):
            callback(updated)
        self.dismiss()
