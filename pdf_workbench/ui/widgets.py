"""Reusable widgets: modal overlay, message dialog, fields, labels and buttons."""

from __future__ import annotations

from typing import Callable, Sequence

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .icons import badge_pixmap, make_icon
from .theme import ACCENT, ACCENT_DARK, INK, LINE, MUTED, SURFACE, SURFACE_SOFT


def repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def set_property(widget: QWidget, name: str, value: object) -> None:
    if widget.property(name) == value:
        return
    widget.setProperty(name, value)
    repolish(widget)


def make_button(
    text: str,
    object_name: str = "secondaryButton",
    *,
    icon_name: str | None = None,
    icon_color: str = INK,
    icon_size: int = 18,
    disabled_color: str | None = None,
    height: int = 40,
    width: int | None = None,
    parent: QWidget | None = None,
) -> QPushButton:
    button = QPushButton(text, parent)
    button.setObjectName(object_name)
    button.setFixedHeight(height)
    if width is not None:
        button.setFixedWidth(width)
    if icon_name:
        button.setIcon(make_icon(icon_name, icon_color, icon_size, disabled_color))
        button.setIconSize(QSize(icon_size, icon_size))
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


class ElidedLabel(QLabel):
    """A label that elides long text instead of widening its parent."""

    def __init__(
        self,
        text: str = "",
        parent: QWidget | None = None,
        mode: Qt.TextElideMode = Qt.TextElideMode.ElideRight,
    ) -> None:
        super().__init__(parent)
        self._full_text = text
        self._mode = mode
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        self._apply_text()

    def setText(self, text: str) -> None:  # noqa: N802 (Qt naming)
        self._full_text = text
        self._apply_text()

    def fullText(self) -> str:  # noqa: N802
        return self._full_text

    def sizeHint(self) -> QSize:  # noqa: N802
        metrics = QFontMetrics(self.font())
        return QSize(min(metrics.horizontalAdvance(self._full_text), 380), metrics.height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(0, super().minimumSizeHint().height())

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._apply_text()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange:
            self._apply_text()

    def _apply_text(self) -> None:
        metrics = QFontMetrics(self.font())
        width = max(0, self.width() - 2)
        super().setText(metrics.elidedText(self._full_text, self._mode, width))


class ChoiceCard(QFrame):
    """Selectable card used for scopes, compression presets and formats."""

    clicked = Signal()

    def __init__(
        self,
        title: str,
        subtitle: str = "",
        parent: QWidget | None = None,
        *,
        compact: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("choiceCard")
        self.setProperty("selected", False)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QVBoxLayout(self)
        if compact:
            layout.setContentsMargins(14, 5, 12, 4)
            layout.setSpacing(1)
        else:
            layout.setContentsMargins(16, 11, 14, 10)
            layout.setSpacing(3)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(6)
        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("choiceTitle")
        self.subtitle_label = QLabel(subtitle, self)
        self.subtitle_label.setObjectName("choiceSubtitle")
        self.subtitle_label.setWordWrap(False)
        self.check_label = QLabel(self)
        self.check_label.setFixedSize(22, 22)
        self.check_label.setPixmap(badge_pixmap("check", 22))
        self.check_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.check_label.hide()
        for label in (self.title_label, self.subtitle_label, self.check_label):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        top.addWidget(self.title_label, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addStretch(1)
        top.addWidget(self.check_label, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(top)
        layout.addWidget(self.subtitle_label)
        layout.addStretch(1)

    def set_subtitle(self, text: str) -> None:
        self.subtitle_label.setText(text)

    def set_selected(self, selected: bool) -> None:
        if bool(self.property("selected")) == selected:
            return
        self.setProperty("selected", selected)
        self.check_label.setVisible(selected)
        repolish(self)

    def is_selected(self) -> bool:
        return bool(self.property("selected"))

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.isEnabled()
            and self.rect().contains(event.position().toPoint())
        ):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class FieldFrame(QFrame):
    """Rounded input shell: a frameless line edit plus an optional suffix."""

    def __init__(
        self,
        text: str = "",
        *,
        suffix: str | None = None,
        read_only: bool = False,
        placeholder: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("fieldFrame")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(40)
        self.setProperty("focused", False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.edit = QLineEdit(self)
        self.edit.setObjectName("textField")
        self.edit.setText(text)
        self.edit.setReadOnly(read_only)
        self.edit.setPlaceholderText(placeholder)
        self.edit.installEventFilter(self)
        layout.addWidget(self.edit, 1)

        self.suffix_label: QLabel | None = None
        if suffix:
            self.suffix_label = QLabel(suffix, self)
            self.suffix_label.setObjectName("suffixLabel")
            layout.addWidget(self.suffix_label, 0, Qt.AlignmentFlag.AlignVCenter)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if watched is self.edit and event.type() in (
            QEvent.Type.FocusIn,
            QEvent.Type.FocusOut,
        ):
            set_property(self, "focused", event.type() == QEvent.Type.FocusIn)
        return super().eventFilter(watched, event)

    def text(self) -> str:
        return self.edit.text()

    def set_text(self, text: str) -> None:
        self.edit.setText(text)


class LabeledField(QFrame):
    """Compact stacked field: a small caption above an inline value and unit."""

    textChanged = Signal(str)

    def __init__(
        self,
        label: str,
        text: str = "",
        suffix: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("labeledField")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(52)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 5, 10, 4)
        layout.setSpacing(0)

        caption = QLabel(label, self)
        caption.setObjectName("fieldCaption")
        layout.addWidget(caption)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self.edit = QLineEdit(text, self)
        self.edit.setObjectName("inlineField")
        row.addWidget(self.edit, 1)
        self.suffix_label: QLabel | None = None
        if suffix:
            self.suffix_label = QLabel(suffix, self)
            self.suffix_label.setObjectName("inlineSuffix")
            row.addWidget(self.suffix_label, 0, Qt.AlignmentFlag.AlignBottom)
        layout.addLayout(row)
        self.edit.textChanged.connect(self.textChanged)

    def text(self) -> str:
        return self.edit.text()

    def set_text(self, text: str) -> None:
        self.edit.setText(text)


class SegmentedControl(QFrame):
    """A pill-style exclusive selector used for mode and DPI choices."""

    changed = Signal(int)

    def __init__(
        self,
        labels: Sequence[str],
        current: int = 0,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("segmentedControl")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(34)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(3, 3, 3, 3)
        self._layout.setSpacing(2)
        self._buttons: list[QPushButton] = []
        for index, label in enumerate(labels):
            button = QPushButton(label, self)
            button.setObjectName("segmentButton")
            button.setCheckable(True)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumHeight(28)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.clicked.connect(lambda _=False, i=index: self._choose(i, True))
            self._layout.addWidget(button, 1)
            self._buttons.append(button)
        self._current = -1
        self.set_current(current)

    def _choose(self, index: int, emit: bool) -> None:
        if not self._buttons[index].isEnabled():
            return
        self.set_current(index, emit=emit)

    def set_current(self, index: int, *, emit: bool = False) -> None:
        index = max(0, min(index, len(self._buttons) - 1))
        changed = index != self._current
        self._current = index
        for i, button in enumerate(self._buttons):
            button.setChecked(i == index)
        if emit and changed:
            self.changed.emit(index)

    def current(self) -> int:
        return max(0, self._current)

    def set_button_text(self, index: int, text: str) -> None:
        self._buttons[index].setText(text)

    def set_button_enabled(self, index: int, enabled: bool) -> None:
        self._buttons[index].setEnabled(enabled)


class ModalBase(QWidget):
    """In-window modal: translucent scrim + centered rounded card."""

    def __init__(self, host: QWidget) -> None:
        super().__init__(host)
        self.host = host
        self._active = False
        self.setObjectName("modalOverlay")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 28, 28, 28)
        outer.setSpacing(0)

        self.card = QFrame(self)
        self.card.setObjectName("dialogCard")
        self.card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.card.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Maximum)
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(64)
        shadow.setOffset(0, 16)
        shadow.setColor(QColor(18, 22, 19, 95))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card, 0, Qt.AlignmentFlag.AlignCenter)

        self._card_layout = QVBoxLayout(self.card)
        self._card_layout.setContentsMargins(38, 28, 38, 28)
        self._card_layout.setSpacing(0)

    # ----- shared building blocks -------------------------------------------------
    def set_card_width(self, width: int) -> None:
        self.card.setFixedWidth(width)

    def _build_header(
        self, icon_name: str, title: str, subtitle: str = ""
    ) -> tuple[QHBoxLayout, QPushButton]:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)

        badge = QLabel(self)
        badge.setObjectName("dialogBadge")
        badge.setFixedSize(36, 36)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setPixmap(make_icon(icon_name, ACCENT_DARK, 18).pixmap(18, 18))
        badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(3)
        title_label = QLabel(title, self)
        title_label.setObjectName("dialogTitle")
        title_label.setWordWrap(True)
        text_col.addWidget(title_label)
        if subtitle:
            subtitle_label = QLabel(subtitle, self)
            subtitle_label.setObjectName("dialogSubtitle")
            subtitle_label.setWordWrap(True)
            text_col.addWidget(subtitle_label)

        close_button = QPushButton(self)
        close_button.setObjectName("iconButton")
        close_button.setFixedSize(30, 30)
        close_button.setIcon(make_icon("close", MUTED, 16))
        close_button.setIconSize(QSize(16, 16))
        close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        close_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        close_button.setToolTip("关闭")
        close_button.clicked.connect(self._try_close)

        row.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        row.addLayout(text_col, 1)
        row.addWidget(close_button, 0, Qt.AlignmentFlag.AlignTop)
        self._close_button = close_button
        return row, close_button

    def add_divider(self, top: int = 16, bottom: int = 16) -> None:
        self._card_layout.addSpacing(top)
        divider = QFrame(self.card)
        divider.setObjectName("divider")
        divider.setFixedHeight(1)
        self._card_layout.addWidget(divider)
        self._card_layout.addSpacing(bottom)

    def _clear_card(self) -> None:
        layout = self._card_layout
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())
        self._close_button = None  # type: ignore[assignment]

    @staticmethod
    def _clear_layout(layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
            elif item.layout() is not None:
                ModalBase._clear_layout(item.layout())

    # ----- modal lifecycle -------------------------------------------------------
    def show_modal(self) -> None:
        if self._active:
            return
        self._active = True
        self.setGeometry(self.host.rect())
        self.host._modal_opened(self)
        self.show()
        self.raise_()
        self.setFocus()
        self._refresh_geometry()

    def _refresh_geometry(self) -> None:
        if not self._active:
            return
        self.card.layout().activate()
        self.card.adjustSize()
        self.layout().activate()

    def on_host_resized(self) -> None:
        self.setGeometry(self.host.rect())
        self._refresh_geometry()

    def can_close(self) -> bool:
        return True

    def _try_close(self) -> None:
        if self.can_close():
            self.dismiss()

    def dismiss(self) -> None:
        if not self._active:
            return
        self._active = False
        self.hide()
        self.host._modal_closed(self)
        self.deleteLater()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(24, 28, 25, 108))
        painter.end()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if not self.card.geometry().contains(event.position().toPoint()):
            self._try_close()
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self._try_close()
            event.accept()
            return
        super().keyPressEvent(event)


class MessageDialog(ModalBase):
    """Simple warning / confirmation dialog in the same visual language."""

    def __init__(
        self,
        host: QWidget,
        title: str,
        message: str,
        *,
        icon_name: str = "info",
        buttons: Sequence[tuple[str, str, Callable[[], None] | None]] | None = None,
        width: int = 560,
    ) -> None:
        super().__init__(host)
        self.set_card_width(width)
        row, _ = self._build_header(icon_name, title)
        self._card_layout.addLayout(row)
        self.add_divider(16, 16)

        body = QLabel(message, self)
        body.setObjectName("noticeBody")
        body.setWordWrap(True)
        body.setTextFormat(Qt.TextFormat.PlainText)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._card_layout.addWidget(body)

        if buttons:
            self._card_layout.addSpacing(22)
            footer = QHBoxLayout()
            footer.setContentsMargins(0, 0, 0, 0)
            footer.setSpacing(10)
            footer.addStretch(1)
            for label, variant, callback in buttons:
                object_name = {
                    "primary": "primaryButton",
                    "danger": "dangerButton",
                }.get(variant, "secondaryButton")
                button = make_button(label, object_name, height=40)
                if variant == "primary":
                    button.setMinimumWidth(104)
                button.clicked.connect(
                    lambda _checked=False, cb=callback: self._choose(cb)
                )
                footer.addWidget(button)
            self._card_layout.addLayout(footer)

        self.show_modal()

    def _choose(self, callback: Callable[[], None] | None) -> None:
        self.dismiss()
        if callback is not None:
            QTimer.singleShot(0, callback)
