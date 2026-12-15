"""Large page-preview modal with zoom and page navigation."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..models import PageItem
from .icons import make_icon
from .theme import INK_SOFT, SOFT_MUTED
from .widgets import ElidedLabel, ModalBase, make_button, repolish

MIN_ZOOM = 0.10
MAX_ZOOM = 3.0
ZOOM_STEP = 1.25


class PreviewDialog(ModalBase):
    """Shows one page of the current page pool at a comfortably large size."""

    def __init__(self, host, engine, items: list[PageItem], index: int = 0) -> None:
        super().__init__(host)
        if not items:
            raise ValueError("preview requires at least one page")
        self.engine = engine
        self._items = list(items)
        self._index = max(0, min(index, len(self._items) - 1))
        self._fit_mode = True
        self._zoom = 1.0
        self._original = QPixmap()

        self.set_card_width(1060)
        self._build()
        self.show_modal()
        self._sync_stage_height()
        self._refresh_geometry()
        self._load_current()

    # ----- construction ----------------------------------------------------------
    def _build(self) -> None:
        header, _ = self._build_header(
            "eye",
            "预览页面",
            "查看当前页面细节，支持缩放与翻页。",
        )
        self._card_layout.addLayout(header)
        self.add_divider(14, 12)

        self._source_label = ElidedLabel("", self, Qt.TextElideMode.ElideMiddle)
        self._source_label.setObjectName("previewSource")
        self._card_layout.addWidget(self._source_label)
        self._card_layout.addSpacing(8)

        self._stage = QFrame(self)
        self._stage.setObjectName("previewStage")
        self._stage.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._stage.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            self._stage.sizePolicy().verticalPolicy(),
        )
        self._stage.setFixedHeight(600)
        stage_layout = QVBoxLayout(self._stage)
        stage_layout.setContentsMargins(0, 0, 0, 0)
        stage_layout.setSpacing(0)

        self._scroll = QScrollArea(self._stage)
        self._scroll.setObjectName("previewScroll")
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setWidgetResizable(True)
        self._scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll.viewport().setAutoFillBackground(False)
        self._scroll.setStyleSheet(
            "QScrollArea { background: transparent; }"
            "QScrollArea > QWidget > QWidget { background: transparent; }"
        )

        canvas = QWidget(self._scroll)
        canvas.setObjectName("previewCanvas")
        canvas_layout = QVBoxLayout(canvas)
        canvas_layout.setContentsMargins(20, 20, 20, 20)
        canvas_layout.setSpacing(0)
        canvas_layout.addStretch(1)
        self._image_label = QLabel("正在加载预览…", canvas)
        self._image_label.setObjectName("previewLoading")
        self._image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        canvas_layout.addWidget(self._image_label, 0, Qt.AlignmentFlag.AlignCenter)
        canvas_layout.addStretch(1)
        self._scroll.setWidget(canvas)
        self._canvas = canvas
        stage_layout.addWidget(self._scroll)
        self._scroll.viewport().installEventFilter(self)
        self._card_layout.addWidget(self._stage)
        self._card_layout.addSpacing(14)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(6)
        self._prev_button = self._pager_button("chevron-left", "上一页")
        self._next_button = self._pager_button("chevron-right", "下一页")
        self._prev_button.clicked.connect(lambda: self._go(-1))
        self._next_button.clicked.connect(lambda: self._go(1))
        self._page_label = QLabel("", self)
        self._page_label.setObjectName("previewPageInfo")
        self._page_label.setMinimumWidth(112)
        self._page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer.addWidget(self._prev_button)
        footer.addWidget(self._page_label)
        footer.addWidget(self._next_button)
        footer.addStretch(1)

        self._zoom_out_button = self._pager_button("zoom-out", "缩小")
        self._zoom_in_button = self._pager_button("zoom-in", "放大")
        self._zoom_out_button.clicked.connect(self._zoom_out)
        self._zoom_in_button.clicked.connect(self._zoom_in)
        self._zoom_label = QLabel("100%", self)
        self._zoom_label.setObjectName("previewZoomLabel")
        self._zoom_label.setMinimumWidth(48)
        self._zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._fit_button = make_button("适合", "linkButton", height=30, parent=self)
        self._fit_button.setToolTip("适合窗口")
        self._fit_button.clicked.connect(self._fit_zoom)
        self._actual_button = make_button("100%", "linkButton", height=30, parent=self)
        self._actual_button.setToolTip("原始大小")
        self._actual_button.clicked.connect(self._actual_zoom)
        footer.addWidget(self._zoom_out_button)
        footer.addWidget(self._zoom_label)
        footer.addWidget(self._zoom_in_button)
        footer.addSpacing(8)
        footer.addWidget(self._fit_button)
        footer.addSpacing(4)
        footer.addWidget(self._actual_button)
        self._card_layout.addLayout(footer)

    def _pager_button(self, icon_name: str, tooltip: str) -> QPushButton:
        button = QPushButton(self)
        button.setObjectName("pagerButton")
        button.setFixedSize(32, 32)
        button.setIcon(make_icon(icon_name, INK_SOFT, 16, disabled_color=SOFT_MUTED))
        button.setIconSize(QSize(16, 16))
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolTip(tooltip)
        return button

    def _sync_stage_height(self) -> None:
        available = max(250, min(610, self.height() - 320))
        if self._stage.height() != available:
            self._stage.setFixedHeight(available)

    # ----- page loading ----------------------------------------------------------
    def _load_current(self, keep_zoom: bool = False) -> None:
        item = self._items[self._index]
        source = f"{item.original_name} · 原文件第 {item.source_page_number} 页"
        self._source_label.setText(source)
        self._source_label.setToolTip(source)
        self._page_label.setText(f"第 {self._index + 1} 页 / 共 {len(self._items)} 页")
        self._prev_button.setEnabled(self._index > 0)
        self._next_button.setEnabled(self._index < len(self._items) - 1)

        self._original = QPixmap()
        self._image_label.setPixmap(QPixmap())
        self._image_label.setObjectName("previewLoading")
        self._image_label.setText("正在加载预览…")
        repolish(self._image_label)
        try:
            png = self.engine.render_preview(item)
            pixmap = QPixmap()
            if not pixmap.loadFromData(png, "PNG"):
                raise ValueError("无法解码预览图像")
        except Exception as exc:  # keep the dialog usable and explain the failure
            self._show_error(f"无法加载预览：{exc}")
            return

        self._original = pixmap
        self._image_label.setText("")
        self._image_label.setObjectName("previewImage")
        repolish(self._image_label)
        if not keep_zoom:
            self._fit_mode = True
        self._apply_zoom()
        QTimer.singleShot(0, self._apply_zoom)

    def _show_error(self, message: str) -> None:
        self._image_label.setPixmap(QPixmap())
        self._image_label.setObjectName("previewError")
        self._image_label.setText(message)
        self._image_label.setWordWrap(True)
        repolish(self._image_label)
        self._zoom_label.setText("—")
        for button in (
            self._zoom_in_button,
            self._zoom_out_button,
            self._fit_button,
            self._actual_button,
        ):
            button.setEnabled(False)

    # ----- zoom ------------------------------------------------------------------
    def _fit_factor(self) -> float:
        width = self._original.width()
        height = self._original.height()
        if width <= 0 or height <= 0:
            return 1.0
        viewport = self._scroll.viewport().size()
        usable_w = max(60, viewport.width() - 44)
        usable_h = max(60, viewport.height() - 44)
        return max(MIN_ZOOM, min(usable_w / width, usable_h / height, 1.0))

    def _apply_zoom(self) -> None:
        if self._original.isNull():
            return
        if self._fit_mode:
            self._zoom = self._fit_factor()
        self._zoom = max(MIN_ZOOM, min(MAX_ZOOM, self._zoom))
        target_w = max(1, int(round(self._original.width() * self._zoom)))
        target_h = max(1, int(round(self._original.height() * self._zoom)))
        scaled = self._original.scaled(
            target_w,
            target_h,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._image_label.setPixmap(scaled)
        self._image_label.adjustSize()
        self._zoom_label.setText(f"{int(round(self._zoom * 100))}%")
        for button in (
            self._zoom_in_button,
            self._zoom_out_button,
            self._fit_button,
            self._actual_button,
        ):
            button.setEnabled(True)

    def _zoom_in(self) -> None:
        if self._original.isNull():
            return
        if self._fit_mode:
            self._zoom = self._fit_factor()
        self._fit_mode = False
        self._zoom = min(MAX_ZOOM, self._zoom * ZOOM_STEP)
        self._apply_zoom()

    def _zoom_out(self) -> None:
        if self._original.isNull():
            return
        if self._fit_mode:
            self._zoom = self._fit_factor()
        self._fit_mode = False
        self._zoom = max(MIN_ZOOM, self._zoom / ZOOM_STEP)
        self._apply_zoom()

    def _fit_zoom(self) -> None:
        if self._original.isNull():
            return
        self._fit_mode = True
        self._apply_zoom()

    def _actual_zoom(self) -> None:
        if self._original.isNull():
            return
        self._fit_mode = False
        self._zoom = 1.0
        self._apply_zoom()

    # ----- navigation / events ----------------------------------------------------
    def _go(self, delta: int) -> None:
        target = self._index + delta
        if target < 0 or target >= len(self._items):
            return
        self._index = target
        # Paging keeps the current zoom level; "fit" adapts to the new page.
        self._load_current(keep_zoom=True)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if (
            watched is self._scroll.viewport()
            and event.type() == QEvent.Type.Resize
            and self._fit_mode
            and not self._original.isNull()
        ):
            QTimer.singleShot(0, self._apply_zoom)
        return super().eventFilter(watched, event)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_stage_height()
        if self._fit_mode and not self._original.isNull():
            QTimer.singleShot(0, self._apply_zoom)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        if key == Qt.Key.Key_Left:
            self._go(-1)
            event.accept()
            return
        if key == Qt.Key.Key_Right:
            self._go(1)
            event.accept()
            return
        if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self._zoom_in()
            event.accept()
            return
        if key == Qt.Key.Key_Minus:
            self._zoom_out()
            event.accept()
            return
        if key == Qt.Key.Key_0:
            self._fit_zoom()
            event.accept()
            return
        if key == Qt.Key.Key_1:
            self._actual_zoom()
            event.accept()
            return
        super().keyPressEvent(event)
