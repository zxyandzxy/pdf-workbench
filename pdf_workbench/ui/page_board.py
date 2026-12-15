"""The page pool: cards, thumbnails, selection, drag-to-reorder."""

from __future__ import annotations

import math

from PySide6.QtCore import QByteArray, QEvent, QMimeData, QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..constants import PAGE_IDS_MIME
from ..models import PageItem
from .icons import badge_pixmap
from .theme import ACCENT, ACCENT_DARK, LINE, MUTED, SURFACE, THUMB_BG
from .widgets import ElidedLabel, repolish

CARD_W = 184
CARD_H = 242
THUMB_H = 150
GAP_Y = 28
PAD_X = 20
PAD_TOP = 0
PAD_BOTTOM = 104
MIN_GAP = 32
MAX_GAP = 48


class ThumbView(QWidget):
    """Paints either a placeholder page or a real page thumbnail."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_pixmap(self, pixmap: QPixmap | None) -> None:
        self._pixmap = pixmap
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        rect = self.rect()

        if self._pixmap is None or self._pixmap.isNull():
            self._draw_placeholder(painter, rect)
            painter.end()
            return

        max_w = max(10, rect.width() - 14)
        max_h = max(10, rect.height() - 12)
        scaled = self._pixmap.scaled(
            max_w,
            max_h,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        x = rect.x() + (rect.width() - scaled.width()) // 2
        y = rect.y() + (rect.height() - scaled.height()) // 2

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(35, 30, 22, 34))
        painter.drawRoundedRect(QRectF(x + 2, y + 3, scaled.width(), scaled.height()), 2, 2)
        painter.drawPixmap(x, y, scaled)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#DCD5C8"), 1))
        painter.drawRect(QRectF(x + 0.5, y + 0.5, scaled.width() - 1, scaled.height() - 1))
        painter.end()

    @staticmethod
    def _draw_placeholder(painter: QPainter, rect) -> None:
        page_w = min(92, max(48, rect.width() - 48))
        page_h = min(114, max(60, rect.height() - 28))
        x = rect.x() + (rect.width() - page_w) // 2
        y = rect.y() + (rect.height() - page_h) // 2

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(35, 30, 22, 24))
        painter.drawRoundedRect(QRectF(x + 2, y + 3, page_w, page_h), 5, 5)
        painter.setBrush(QColor(SURFACE))
        painter.setPen(QPen(QColor(LINE), 1))
        painter.drawRoundedRect(QRectF(x + 0.5, y + 0.5, page_w - 1, page_h - 1), 5, 5)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(ACCENT_DARK))
        painter.drawRoundedRect(QRectF(x + 12, y + 14, page_w * 0.38, 5), 2.5, 2.5)
        painter.setBrush(QColor("#DCD6CA"))
        for index, fraction in enumerate((0.74, 0.86, 0.58, 0.8, 0.46)):
            bar_y = y + 29 + index * 10
            painter.drawRoundedRect(QRectF(x + 12, bar_y, (page_w - 24) * fraction, 4), 2, 2)
        painter.setBrush(QColor("#E6F0EB"))
        badge_w = 34
        painter.drawRoundedRect(
            QRectF(x + 12, y + page_h - 28, badge_w, 16), 4, 4
        )


class PageCard(QFrame):
    """One page card, drag source and click target."""

    clicked = Signal(str, object)
    previewRequested = Signal(str)

    def __init__(self, item: PageItem, board: "PageBoard") -> None:
        super().__init__(board)
        self.item = item
        self._board = board
        self._press_pos: QPoint | None = None
        self._dragging = False
        self.setObjectName("pageCard")
        self.setProperty("selected", False)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedSize(CARD_W, CARD_H)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(
            f"{item.original_name}\n原文件第 {item.source_page_number} 页\n"
            "拖动可调整顺序 · 双击可预览"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 10)
        layout.setSpacing(0)

        self.thumb_box = QFrame(self)
        self.thumb_box.setObjectName("thumbBox")
        self.thumb_box.setFixedSize(CARD_W - 24, THUMB_H)
        thumb_layout = QVBoxLayout(self.thumb_box)
        thumb_layout.setContentsMargins(3, 3, 3, 3)
        thumb_layout.setSpacing(0)
        self.thumb = ThumbView(self.thumb_box)
        thumb_layout.addWidget(self.thumb)
        layout.addWidget(self.thumb_box, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(8)

        name_row = QHBoxLayout()
        name_row.setContentsMargins(0, 0, 0, 0)
        name_row.setSpacing(4)
        self.number_label = QLabel(f"{item.source_page_number:02d}", self)
        self.number_label.setObjectName("cardNumber")
        # The card number is the page's position in the current pool, not its
        # original page number (which stays in the second line / tooltip).
        self.number_label.setFixedWidth(21)
        self.number_label.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.name_label = ElidedLabel(item.original_name, self, Qt.TextElideMode.ElideMiddle)
        self.name_label.setObjectName("cardName")
        name_row.addWidget(self.number_label, 0, Qt.AlignmentFlag.AlignVCenter)
        name_row.addWidget(self.name_label, 1, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(name_row)
        layout.addSpacing(2)

        source_row = QHBoxLayout()
        source_row.setContentsMargins(0, 0, 0, 0)
        source_row.setSpacing(4)
        source_row.addSpacing(25)
        self.source_label = ElidedLabel(
            f"原文件第 {item.source_page_number} 页",
            self,
            Qt.TextElideMode.ElideMiddle,
        )
        self.source_label.setObjectName("cardSource")
        source_row.addWidget(self.source_label, 1, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(source_row)
        layout.addStretch(1)

        self._check = QLabel(self)
        self._check.setFixedSize(22, 22)
        self._check.setPixmap(badge_pixmap("check", 22))
        self._check.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._check.hide()
        self._check.move(CARD_W - 32, 8)
        self._check.raise_()

        for label in (
            self.number_label,
            self.name_label,
            self.source_label,
        ):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_selected(self, selected: bool) -> None:
        if bool(self.property("selected")) == selected:
            return
        self.setProperty("selected", selected)
        self._check.setVisible(selected)
        repolish(self)

    def set_thumbnail(self, pixmap: QPixmap | None) -> None:
        self.thumb.set_pixmap(pixmap)

    def set_position(self, position: int) -> None:
        self.number_label.setText(f"{position:02d}")

    # ----- mouse / drag ----------------------------------------------------------
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
            self._dragging = False
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if (
            self._press_pos is None
            or self._dragging
            or not (event.buttons() & Qt.MouseButton.LeftButton)
        ):
            return
        if (
            event.position().toPoint() - self._press_pos
        ).manhattanLength() < 9:
            return
        self._dragging = True
        pixmap = self.grab()
        self._board.start_drag(self.item.uid)
        self._board.take_drag_pixmap(self, pixmap)
        self.hide()
        self._board.drag_active = True
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(PAGE_IDS_MIME, QByteArray(self.item.uid.encode("utf-8")))
        drag.setMimeData(mime)
        drag.setPixmap(pixmap)
        drag.setHotSpot(self._press_pos)
        drag.exec(Qt.DropAction.MoveAction)
        self._board.drag_active = False
        self.show()
        self._board.finish_drag()
        self._press_pos = None
        self._dragging = False
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            was_press = self._press_pos is not None and not self._dragging
            self._press_pos = None
            self._dragging = False
            if was_press and self.rect().contains(event.position().toPoint()):
                self.clicked.emit(self.item.uid, event.modifiers())
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = None
            self._dragging = False
            self._board.finish_drag()
            self.previewRequested.emit(self.item.uid)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class PageBoard(QWidget):
    """Owns the ordered page pool and its card widgets."""

    selectionChanged = Signal()
    pagesChanged = Signal()
    previewRequested = Signal(str)

    def __init__(self, loader, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("pageBoard")
        self.setAcceptDrops(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(0)
        self._loader = loader
        self._loader.ready.connect(self._on_thumbnail_ready)

        self._pages: list[PageItem] = []
        self._cards: dict[str, PageCard] = {}
        self._selected: set[str] = set()
        self._anchor_uid: str | None = None
        self._cols = 1
        self._gap = float(MIN_GAP)
        self._content_h = 0
        self._thumb_pending: set[str] = set()
        self._drag_uid: str | None = None
        self.drag_active = False
        self._drop_index: int | None = None
        self._drag_pixmap: QPixmap | None = None
        self._dragging_card: PageCard | None = None

    # ----- queries ---------------------------------------------------------------
    @property
    def pages(self) -> list[PageItem]:
        return list(self._pages)

    @property
    def page_count(self) -> int:
        return len(self._pages)

    @property
    def selected_count(self) -> int:
        return len(self._selected)

    @property
    def thumbnails_pending(self) -> int:
        return len(self._thumb_pending)

    def selected_uids(self) -> list[str]:
        return [item.uid for item in self._pages if item.uid in self._selected]

    def selected_items(self) -> list[PageItem]:
        return [item for item in self._pages if item.uid in self._selected]

    # ----- bulk updates ----------------------------------------------------------
    def set_pages(self, items: list[PageItem]) -> None:
        self._clear_cards()
        self._pages = list(items)
        self._selected.clear()
        self._anchor_uid = None
        self._drag_uid = None
        self._drop_index = None
        self._thumb_pending.clear()
        for item in self._pages:
            self._add_card(item)
        self._relayout()
        self.pagesChanged.emit()
        self.selectionChanged.emit()

    def append_pages(self, items: list[PageItem]) -> None:
        if not items:
            return
        for item in items:
            self._pages.append(item)
            self._add_card(item)
        self._relayout()
        self.pagesChanged.emit()

    def update_items(self, updates: list[PageItem]) -> None:
        """Replace item data in place (e.g. after cropping) and refresh thumbnails."""
        by_uid = {item.uid: item for item in updates}
        changed = False
        for index, item in enumerate(self._pages):
            new = by_uid.get(item.uid)
            if new is None:
                continue
            self._pages[index] = new
            card = self._cards.get(item.uid)
            if card is not None:
                card.item = new
                card.set_thumbnail(None)
                self._thumb_pending.discard(item.uid)
                self._request_thumbnail(new)
            changed = True
        if changed:
            self.pagesChanged.emit()

    def clear_all(self) -> None:
        self.set_pages([])

    def _add_card(self, item: PageItem) -> None:
        card = PageCard(item, self)
        card.clicked.connect(self._on_card_clicked)
        card.previewRequested.connect(self.previewRequested)
        card.show()
        self._cards[item.uid] = card
        self._request_thumbnail(item)

    def _clear_cards(self) -> None:
        for card in self._cards.values():
            card.hide()
            card.setParent(None)
            card.deleteLater()
        self._cards.clear()

    def _request_thumbnail(self, item: PageItem) -> None:
        if self._loader is None or not self._loader.isRunning():
            return
        self._thumb_pending.add(item.uid)
        self._loader.request(item)

    def _on_thumbnail_ready(self, uid: str, png: bytes) -> None:
        self._thumb_pending.discard(uid)
        card = self._cards.get(uid)
        if card is None or not png:
            return
        pixmap = QPixmap()
        if pixmap.loadFromData(png, "PNG"):
            card.set_thumbnail(pixmap)

    # ----- selection -------------------------------------------------------------
    def _on_card_clicked(self, uid: str, modifiers) -> None:
        order = [item.uid for item in self._pages]
        if uid not in self._cards:
            return
        shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        ctrl = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
        if shift and self._anchor_uid in order and uid in order:
            a = order.index(self._anchor_uid)
            b = order.index(uid)
            start, end = sorted((a, b))
            self._selected = set(order[start : end + 1])
        elif ctrl:
            if uid in self._selected:
                self._selected.remove(uid)
            else:
                self._selected.add(uid)
            self._anchor_uid = uid
        else:
            self._selected = {uid}
            self._anchor_uid = uid
        self._sync_selection()
        self.selectionChanged.emit()

    def set_selected_uids(self, uids, *, emit: bool = True) -> None:
        valid = [uid for uid in uids if uid in self._cards]
        self._selected = set(valid)
        self._anchor_uid = valid[0] if valid else None
        self._sync_selection()
        if emit:
            self.selectionChanged.emit()

    def clear_selection(self) -> None:
        if not self._selected:
            return
        self._selected.clear()
        self._anchor_uid = None
        self._sync_selection()
        self.selectionChanged.emit()

    def select_all(self) -> None:
        self._selected = {item.uid for item in self._pages}
        self._anchor_uid = self._pages[0].uid if self._pages else None
        self._sync_selection()
        self.selectionChanged.emit()

    def toggle_select_all(self) -> None:
        if self._pages and len(self._selected) == len(self._pages):
            self.clear_selection()
        elif self._pages:
            self.select_all()

    def _sync_selection(self) -> None:
        for uid, card in self._cards.items():
            card.set_selected(uid in self._selected)

    # ----- page operations -------------------------------------------------------
    def rotate_selected(self) -> int:
        changed = []
        for item in self._pages:
            if item.uid in self._selected:
                item.rotation = (item.rotation + 90) % 360
                self._request_thumbnail(item)
                changed.append(item)
        if changed:
            self.pagesChanged.emit()
        return len(changed)

    def delete_selected(self) -> int:
        if not self._selected:
            return 0
        removed = len(self._selected)
        self._pages = [item for item in self._pages if item.uid not in self._selected]
        for uid in list(self._selected):
            card = self._cards.pop(uid, None)
            if card is not None:
                card.hide()
                card.setParent(None)
                card.deleteLater()
            self._thumb_pending.discard(uid)
        self._selected.clear()
        self._anchor_uid = None
        self._relayout()
        self.pagesChanged.emit()
        self.selectionChanged.emit()
        return removed

    def reorder_page(self, uid: str, target_index: int) -> bool:
        """Move ``uid`` so it ends up before original index ``target_index``."""
        order = [item.uid for item in self._pages]
        if uid not in order:
            return False
        old_index = order.index(uid)
        target_index = max(0, min(target_index, len(order)))
        insert_at = target_index - 1 if target_index > old_index else target_index
        insert_at = max(0, min(insert_at, len(order) - 1))
        if insert_at == old_index:
            return False
        item = self._pages.pop(old_index)
        self._pages.insert(insert_at, item)
        self._relayout()
        self.pagesChanged.emit()
        return True

    # ----- internal drag and drop ------------------------------------------------
    def start_drag(self, uid: str) -> None:
        self._drag_uid = uid
        self._drop_index = None
        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def take_drag_pixmap(self, card: PageCard, pixmap: QPixmap) -> None:
        self._dragging_card = card
        self._drag_pixmap = pixmap

    def finish_drag(self) -> None:
        self._drag_uid = None
        self._drop_index = None
        self._dragging_card = None
        self._drag_pixmap = None
        self.unsetCursor()
        self.update()

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        mime = event.mimeData()
        if mime.hasFormat(PAGE_IDS_MIME):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        mime = event.mimeData()
        if not mime.hasFormat(PAGE_IDS_MIME) or not self._drag_uid:
            event.ignore()
            return
        index = self._drop_index_for(event.position().toPoint())
        if index != self._drop_index:
            self._drop_index = index
            self.update()
        event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self._drop_index = None
        self.update()
        event.accept()

    def dropEvent(self, event) -> None:  # noqa: N802
        mime = event.mimeData()
        if not mime.hasFormat(PAGE_IDS_MIME):
            event.ignore()
            return
        uid = bytes(mime.data(PAGE_IDS_MIME)).decode("utf-8", errors="ignore")
        target = self._drop_index_for(event.position().toPoint())
        self._drop_index = None
        self.update()
        if uid and self.reorder_page(uid, target):
            pass
        event.acceptProposedAction()
        self.finish_drag()

    def _drop_index_for(self, pos: QPoint) -> int:
        if not self._pages:
            return 0
        cards = [self._cards[item.uid] for item in self._pages if item.uid in self._cards]
        if not cards:
            return 0
        last_bottom = max(card.geometry().bottom() for card in cards)
        if pos.y() > last_bottom + GAP_Y:
            return len(cards)
        best_index = 0
        best_distance = float("inf")
        for index, card in enumerate(cards):
            center = card.geometry().center()
            distance = (pos.x() - center.x()) ** 2 + (pos.y() - center.y()) ** 2
            if distance < best_distance:
                best_distance = distance
                best_index = index
        target = cards[best_index].geometry()
        if pos.x() < target.center().x():
            return best_index
        return best_index + 1

    # ----- geometry --------------------------------------------------------------
    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(max(self.width(), 420), max(self._content_h, 1))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(320, max(self._content_h, 1))

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._relayout()

    def _relayout(self) -> None:
        width = max(self.width(), 300)
        inner = max(1, width - 2 * PAD_X)
        cols = max(1, int((inner + MIN_GAP) // (CARD_W + MIN_GAP)))
        self._cols = cols
        if cols <= 1:
            gap = float(MIN_GAP)
        else:
            gap = (inner - cols * CARD_W) / (cols - 1)
            gap = max(float(MIN_GAP), min(float(MAX_GAP), gap))
        self._gap = gap

        for index, item in enumerate(self._pages):
            card = self._cards.get(item.uid)
            if card is None:
                continue
            row = index // cols
            col = index % cols
            x = PAD_X + col * (CARD_W + gap)
            y = PAD_TOP + row * (CARD_H + GAP_Y)
            card.set_position(index + 1)
            card.setGeometry(round(x), round(y), card.width(), card.height())

        rows = math.ceil(len(self._pages) / cols) if self._pages else 0
        content_h = 0
        if rows:
            content_h = PAD_TOP + rows * CARD_H + (rows - 1) * GAP_Y + PAD_BOTTOM
        self._content_h = content_h
        if self.minimumHeight() != content_h:
            self.setMinimumHeight(content_h)
        self.updateGeometry()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        if self._drop_index is None or not self._drag_uid or not self.drag_active:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(ACCENT))
        cards = [self._cards[item.uid] for item in self._pages if item.uid in self._cards]
        if not cards:
            painter.end()
            return
        if self._drop_index < len(cards):
            target = cards[self._drop_index].geometry()
            x = target.left() - self._gap / 2 - 2
            y = target.top() + 6
        else:
            last = cards[-1].geometry()
            x = last.right() + self._gap / 2 - 2
            y = last.top() + 6
        painter.drawRoundedRect(QRectF(x, y, 4, CARD_H - 12), 2, 2)
        painter.end()
