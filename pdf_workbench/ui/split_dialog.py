"""Split dialog: numeric page-range panes, or chunks of N pages."""

from __future__ import annotations

import os

from PySide6.QtCore import QSettings, QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..constants import ORG_NAME, SETTINGS_APP_NAME
from ..core.engine import (
    EngineError,
    PdfEngine,
    page_numbers_label,
    validate_output_stem,
)
from ..models import BatchResult, PageItem
from .export_dialog import format_bytes
from .icons import make_icon
from .theme import ACCENT_DARK, MUTED
from .widgets import (
    ChoiceCard,
    ElidedLabel,
    FieldFrame,
    ModalBase,
    SegmentedControl,
    make_button,
)
from .workers import SplitWorker

_RANGE_STACK_HEIGHT = 142
_PREVIEW_HEIGHT = 98


class SplitDialog(ModalBase):
    """Split the current page pool into several PDFs without changing it."""

    def __init__(self, host: QWidget, engine: PdfEngine, board) -> None:
        super().__init__(host)
        self.engine = engine
        self.board = board
        self.settings = getattr(host, "settings", None) or QSettings(
            ORG_NAME, SETTINGS_APP_NAME
        )
        self._all_pages = board.pages
        self._total = len(self._all_pages)
        self._selected_uids = set(board.selected_uids())
        self._selected_total = len(self._selected_uids)
        self._scope = "selected" if self._selected_total else "all"
        self._mode = "ranges"
        self._chunk_size = 2
        self._rows: list[list[int]] = []
        self._row_widgets: list[dict] = []
        self._busy = False
        self._worker: SplitWorker | None = None
        self._updating = False
        self._folder = self._initial_folder()

        self._scope_cards: dict[str, ChoiceCard] = {}
        self._mode_control: SegmentedControl | None = None
        self._stack: QStackedWidget | None = None
        self._chunk_spin: QSpinBox | None = None
        self._rows_layout: QVBoxLayout | None = None
        self._add_button = None
        self._folder_field: FieldFrame | None = None
        self._folder_button = None
        self._prefix_field: FieldFrame | None = None
        self._preview_title: QLabel | None = None
        self._preview_meta: QLabel | None = None
        self._preview_stack: QStackedWidget | None = None
        self._preview_files_layout: QVBoxLayout | None = None
        self._preview_error: QLabel | None = None
        self._cancel_button = None
        self._confirm_button = None

        self._rows = self._default_rows()
        self.set_card_width(640)
        self._build_form()
        self._refresh_preview()
        self.show_modal()

    # ----- scope data ------------------------------------------------------------
    def _allowed_positions(self) -> list[int]:
        if self._scope == "selected":
            return [
                index + 1
                for index, item in enumerate(self._all_pages)
                if item.uid in self._selected_uids
            ]
        return list(range(1, self._total + 1))

    def _item_at(self, position: int) -> PageItem:
        return self._all_pages[position - 1]

    def _default_rows(self) -> list[list[int]]:
        positions = self._allowed_positions()
        if not positions:
            return [[1, 1]]
        runs: list[list[int]] = []
        start = previous = positions[0]
        for position in positions[1:]:
            if position == previous + 1:
                previous = position
                continue
            runs.append([start, previous])
            start = previous = position
        runs.append([start, previous])
        return runs

    def _initial_folder(self) -> str:
        for key in ("split_folder", "export_folder"):
            saved = self.settings.value(key, "", type=str) if self.settings else ""
            if saved and os.path.isdir(saved):
                return saved
        documents = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation
        )
        if documents and os.path.isdir(documents):
            return documents
        return os.path.expanduser("~")

    # ----- form ------------------------------------------------------------------
    def _build_form(self) -> None:
        self._clear_card()
        self._scope_cards = {}
        self._row_widgets = []
        self._folder_button = None
        self._add_button = None
        self._cancel_button = None
        self._confirm_button = None

        header, close_button = self._build_header(
            "split",
            "拆分文档",
            "把当前页面池拆成多个 PDF 文件，工作区保持不变。",
        )
        self._card_layout.addLayout(header)
        self.add_divider(14, 12)

        # Scope -------------------------------------------------------------------
        scope_title = QLabel("拆分范围", self.card)
        scope_title.setObjectName("sectionLabel")
        self._card_layout.addWidget(scope_title)
        self._card_layout.addSpacing(6)

        scope_row = QHBoxLayout()
        scope_row.setContentsMargins(0, 0, 0, 0)
        scope_row.setSpacing(12)
        all_card = ChoiceCard("全部页面", f"共 {self._total} 页", self.card, compact=True)
        all_card.setFixedHeight(48)
        selected_card = ChoiceCard(
            "仅所选页面",
            f"已选 {self._selected_total} 页"
            if self._selected_total
            else "尚未选择页面",
            self.card,
            compact=True,
        )
        selected_card.setFixedHeight(48)
        if self._selected_total == 0:
            selected_card.setEnabled(False)
        all_card.clicked.connect(lambda: self._select_scope("all"))
        selected_card.clicked.connect(lambda: self._select_scope("selected"))
        self._scope_cards = {"all": all_card, "selected": selected_card}
        scope_row.addWidget(all_card, 1)
        scope_row.addWidget(selected_card, 1)
        self._card_layout.addLayout(scope_row)
        self._card_layout.addSpacing(10)

        # Mode --------------------------------------------------------------------
        mode_title = QLabel("拆分方式", self.card)
        mode_title.setObjectName("sectionLabel")
        self._card_layout.addWidget(mode_title)
        self._card_layout.addSpacing(6)
        self._mode_control = SegmentedControl(
            ["按页码范围", "每 N 页"], 0, self.card
        )
        self._mode_control.changed.connect(self._on_mode_changed)
        self._card_layout.addWidget(self._mode_control)
        self._card_layout.addSpacing(8)

        # Range / chunk editor ----------------------------------------------------
        self._stack = QStackedWidget(self.card)
        self._stack.setFixedHeight(_RANGE_STACK_HEIGHT)
        self._stack.addWidget(self._build_ranges_page())
        self._stack.addWidget(self._build_chunks_page())
        self._card_layout.addWidget(self._stack)
        self._card_layout.addSpacing(8)

        self.add_divider(0, 10)

        # Save settings -----------------------------------------------------------
        save_title = QLabel("保存设置", self.card)
        save_title.setObjectName("sectionLabel")
        self._card_layout.addWidget(save_title)
        self._card_layout.addSpacing(6)

        folder_row = QHBoxLayout()
        folder_row.setContentsMargins(0, 0, 0, 0)
        folder_row.setSpacing(10)
        folder_label = QLabel("保存到", self.card)
        folder_label.setObjectName("fieldLabel")
        folder_label.setFixedWidth(62)
        self._folder_field = FieldFrame(self._folder, read_only=True, parent=self.card)
        self._folder_field.edit.setToolTip(self._folder)
        self._folder_button = make_button(
            "选择文件夹",
            "chooseFolderButton",
            width=100,
            height=40,
            parent=self.card,
        )
        self._folder_button.clicked.connect(self._choose_folder)
        folder_row.addWidget(folder_label)
        folder_row.addWidget(self._folder_field, 1)
        folder_row.addWidget(self._folder_button)
        self._card_layout.addLayout(folder_row)
        self._card_layout.addSpacing(6)

        prefix_row = QHBoxLayout()
        prefix_row.setContentsMargins(0, 0, 0, 0)
        prefix_row.setSpacing(10)
        prefix_label = QLabel("文件名前缀", self.card)
        prefix_label.setObjectName("fieldLabel")
        prefix_label.setFixedWidth(62)
        self._prefix_field = FieldFrame("拆分结果", parent=self.card)
        self._prefix_field.edit.textEdited.connect(self._on_prefix_edited)
        prefix_row.addWidget(prefix_label)
        prefix_row.addWidget(self._prefix_field, 1)
        self._card_layout.addLayout(prefix_row)
        self._card_layout.addSpacing(8)

        # Preview panel -----------------------------------------------------------
        preview = QFrame(self.card)
        preview.setObjectName("previewPanel")
        preview.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        preview.setFixedHeight(_PREVIEW_HEIGHT)
        preview_layout = QVBoxLayout(preview)
        preview_layout.setContentsMargins(12, 7, 12, 7)
        preview_layout.setSpacing(4)

        preview_head = QHBoxLayout()
        preview_head.setContentsMargins(0, 0, 0, 0)
        preview_head.setSpacing(8)
        self._preview_title = QLabel("", preview)
        self._preview_title.setObjectName("previewTitle")
        self._preview_meta = QLabel("", preview)
        self._preview_meta.setObjectName("previewMeta")
        preview_head.addWidget(self._preview_title)
        preview_head.addStretch(1)
        preview_head.addWidget(self._preview_meta)
        preview_layout.addLayout(preview_head)

        self._preview_stack = QStackedWidget(preview)
        self._preview_stack.setFixedHeight(60)
        files_page = QWidget(self._preview_stack)
        files_layout = QVBoxLayout(files_page)
        files_layout.setContentsMargins(0, 0, 0, 0)
        files_layout.setSpacing(0)
        scroll = QScrollArea(files_page)
        scroll.setObjectName("previewScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget(scroll)
        content.setObjectName("previewFilesContent")
        self._preview_files_layout = QVBoxLayout(content)
        self._preview_files_layout.setContentsMargins(0, 0, 4, 0)
        self._preview_files_layout.setSpacing(0)
        scroll.setWidget(content)
        files_layout.addWidget(scroll)
        self._preview_stack.addWidget(files_page)

        error_page = QWidget(self._preview_stack)
        error_layout = QVBoxLayout(error_page)
        error_layout.setContentsMargins(0, 0, 0, 0)
        self._preview_error = QLabel("", error_page)
        self._preview_error.setObjectName("previewError")
        self._preview_error.setWordWrap(True)
        self._preview_error.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        error_layout.addWidget(self._preview_error)
        self._preview_stack.addWidget(error_page)
        preview_layout.addWidget(self._preview_stack)
        self._card_layout.addWidget(preview)
        self._card_layout.addSpacing(6)

        # Footer ------------------------------------------------------------------
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(10)
        footer.addStretch(1)
        self._cancel_button = make_button(
            "取消", "secondaryButton", height=40, parent=self.card
        )
        self._cancel_button.clicked.connect(self._try_close)
        self._confirm_button = make_button(
            "开始拆分",
            "primaryButton",
            height=42,
            width=118,
            icon_name="split",
            icon_color="#FFFFFF",
            icon_size=16,
            disabled_color="#EEF3F0",
            parent=self.card,
        )
        self._confirm_button.clicked.connect(self._start_split)
        footer.addWidget(self._cancel_button)
        footer.addWidget(self._confirm_button)
        self._card_layout.addLayout(footer)

        for key, card in self._scope_cards.items():
            card.set_selected(key == self._scope)
        self._close_button = close_button
        self._populate_rows()
        self._sync_enabled()
        self._refresh_geometry()

    def _build_ranges_page(self) -> QWidget:
        page = QWidget(self.card)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        panel = QFrame(page)
        panel.setObjectName("rangeListPanel")
        panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        panel.setFixedHeight(116)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(4, 4, 4, 4)
        panel_layout.setSpacing(0)

        scroll = QScrollArea(panel)
        scroll.setObjectName("rangeScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget(scroll)
        content.setObjectName("rangeListContent")
        self._rows_layout = QVBoxLayout(content)
        self._rows_layout.setContentsMargins(0, 0, 3, 0)
        self._rows_layout.setSpacing(4)
        scroll.setWidget(content)
        panel_layout.addWidget(scroll)
        layout.addWidget(panel)

        add_row = QHBoxLayout()
        add_row.setContentsMargins(0, 0, 0, 0)
        add_row.setSpacing(0)
        self._add_button = make_button(
            "添加范围",
            "addRangeButton",
            icon_name="plus",
            icon_color=ACCENT_DARK,
            icon_size=14,
            height=22,
            parent=page,
        )
        self._add_button.clicked.connect(self._add_range)
        add_row.addWidget(self._add_button)
        add_row.addStretch(1)
        layout.addLayout(add_row)
        return page

    def _build_chunks_page(self) -> QWidget:
        page = QFrame(self.card)
        page.setObjectName("rangeListPanel")
        page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 12)
        layout.setSpacing(8)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        lead = QLabel("每", page)
        lead.setObjectName("hintLabel")
        self._chunk_spin = QSpinBox(page)
        self._chunk_spin.setObjectName("pageSpin")
        self._chunk_spin.setRange(1, max(1, self._total))
        self._chunk_spin.setValue(min(self._chunk_size, max(1, self._total)))
        self._chunk_spin.setFixedWidth(76)
        self._chunk_spin.setFixedHeight(32)
        self._chunk_spin.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self._chunk_spin.valueChanged.connect(self._on_chunk_changed)
        tail = QLabel("页输出一个 PDF", page)
        tail.setObjectName("hintLabel")
        row.addWidget(lead)
        row.addWidget(self._chunk_spin)
        row.addWidget(tail)
        row.addStretch(1)
        layout.addLayout(row)

        helper = QLabel(
            "按当前范围顺序分组，例如 4 页、每 2 页 → 2 个文件。\n拆分只读取页面，不会改动工作区。",
            page,
        )
        helper.setObjectName("hintLabel")
        helper.setWordWrap(True)
        layout.addWidget(helper)
        layout.addStretch(1)
        return page

    # ----- range rows ------------------------------------------------------------
    def _populate_rows(self) -> None:
        if self._rows_layout is None:
            return
        while self._rows_layout.count():
            item = self._rows_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self._row_widgets = []
        if not self._rows:
            self._rows = self._default_rows()
        for index, (start, end) in enumerate(self._rows):
            info = self._build_range_row(index, start, end)
            self._row_widgets.append(info)
            self._rows_layout.addWidget(info["frame"])
            self._update_row_labels(index)
        self._rows_layout.addStretch(1)

    def _build_range_row(self, index: int, start: int, end: int) -> dict:
        row = QFrame(self._rows_layout.parentWidget())
        row.setObjectName("rangeRow")
        row.setFixedHeight(32)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)

        start_spin = QSpinBox(row)
        start_spin.setObjectName("pageSpin")
        start_spin.setRange(1, max(1, self._total))
        start_spin.setValue(start)
        start_spin.setFixedSize(72, 32)
        start_spin.setAlignment(Qt.AlignmentFlag.AlignLeft)
        arrow = QLabel("→", row)
        arrow.setObjectName("smallHintLabel")
        arrow.setAlignment(Qt.AlignmentFlag.AlignCenter)
        end_spin = QSpinBox(row)
        end_spin.setObjectName("pageSpin")
        end_spin.setRange(1, max(1, self._total))
        end_spin.setValue(end)
        end_spin.setFixedSize(72, 32)
        end_spin.setAlignment(Qt.AlignmentFlag.AlignLeft)

        icon = QLabel(row)
        icon.setFixedSize(14, 14)
        icon.setPixmap(make_icon("doc", ACCENT_DARK, 13).pixmap(13, 13))
        name = ElidedLabel("", row, Qt.TextElideMode.ElideMiddle)
        name.setObjectName("previewFileName")
        count = QLabel("", row)
        count.setObjectName("previewPageCount")
        count.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        count.setFixedWidth(34)

        remove = make_button(
            "",
            "rowRemoveButton",
            icon_name="close",
            icon_color=MUTED,
            icon_size=13,
            height=22,
            width=22,
            parent=row,
        )
        remove.setToolTip("移除此范围")
        remove.clicked.connect(lambda _=False, i=index: self._remove_range(i))

        layout.addWidget(start_spin)
        layout.addWidget(arrow)
        layout.addWidget(end_spin)
        layout.addSpacing(2)
        layout.addWidget(icon)
        layout.addWidget(name, 1)
        layout.addWidget(count)
        layout.addWidget(remove)

        start_spin.valueChanged.connect(
            lambda value, i=index: self._on_spin_changed(i, "start", value)
        )
        end_spin.valueChanged.connect(
            lambda value, i=index: self._on_spin_changed(i, "end", value)
        )
        info = {
            "frame": row,
            "start": start_spin,
            "end": end_spin,
            "name": name,
            "count": count,
            "remove": remove,
        }
        self._update_row_labels(index)
        return info

    def _row_label(self, start: int, end: int) -> str:
        return page_numbers_label(range(start, end + 1))

    def _current_prefix(self) -> str:
        if self._prefix_field is None:
            return "拆分结果"
        return self._prefix_field.text().strip()

    def _update_row_labels(self, index: int) -> None:
        if not (0 <= index < len(self._rows) and index < len(self._row_widgets)):
            return
        start, end = self._rows[index]
        info = self._row_widgets[index]
        prefix = self._current_prefix() or "（未填写前缀）"
        info["name"].setText(f"{prefix}_第{self._row_label(start, end)}页.pdf")
        info["count"].setText(f"{max(0, end - start + 1)} 页")

    def _on_spin_changed(self, index: int, which: str, value: int) -> None:
        if self._updating or not (0 <= index < len(self._rows)):
            return
        start, end = self._rows[index]
        if which == "start":
            start = value
            if start > end:
                end = start
        else:
            end = value
            if end < start:
                start = end
        self._rows[index] = [start, end]
        self._updating = True
        try:
            info = self._row_widgets[index]
            other = info["end"] if which == "start" else info["start"]
            if other.value() != (end if which == "start" else start):
                other.blockSignals(True)
                other.setValue(end if which == "start" else start)
                other.blockSignals(False)
        finally:
            self._updating = False
        self._update_row_labels(index)
        self._refresh_preview()

    def _add_range(self) -> None:
        if self._busy:
            return
        if self._mode != "ranges":
            return
        allowed = self._allowed_positions()
        covered: set[int] = set()
        for start, end in self._rows:
            covered.update(range(start, end + 1))
        uncovered = [p for p in allowed if p not in covered]
        if not uncovered:
            self._show_preview_error("所有页面都已包含在范围中，无需再添加。")
            return
        run_start = previous = uncovered[0]
        for position in uncovered[1:]:
            if position == previous + 1:
                previous = position
                continue
            break
        self._rows.append([run_start, previous])
        self._populate_rows()
        self._refresh_preview()

    def _remove_range(self, index: int) -> None:
        if self._busy:
            return
        if len(self._rows) <= 1:
            self._show_preview_error("至少保留一个范围。")
            return
        if 0 <= index < len(self._rows):
            del self._rows[index]
            self._populate_rows()
            self._refresh_preview()

    # ----- mode / scope ----------------------------------------------------------
    def _on_mode_changed(self, index: int) -> None:
        if self._busy:
            return
        self._mode = "ranges" if index == 0 else "chunks"
        if self._stack is not None:
            self._stack.setCurrentIndex(index)
        self._refresh_preview()

    def _on_chunk_changed(self, value: int) -> None:
        self._chunk_size = max(1, value)
        if self._mode == "chunks":
            self._refresh_preview()

    def _select_scope(self, scope: str) -> None:
        if self._busy or scope == self._scope:
            return
        if scope == "selected" and self._selected_total == 0:
            return
        self._scope = scope
        for key, card in self._scope_cards.items():
            card.set_selected(key == scope)
        self._rows = self._default_rows()
        if self._mode == "ranges":
            self._populate_rows()
        self._refresh_preview()

    # ----- grouping / validation -------------------------------------------------
    def _collect_groups(self) -> tuple[list[tuple[str, list[PageItem]]] | None, str | None]:
        allowed = self._allowed_positions()
        if not allowed:
            return None, "没有可拆分的页面。"
        if self._mode == "chunks":
            size = max(1, self._chunk_size)
            groups: list[tuple[str, list[PageItem]]] = []
            for offset in range(0, len(allowed), size):
                chunk = allowed[offset : offset + size]
                groups.append(
                    (page_numbers_label(chunk), [self._item_at(p) for p in chunk])
                )
            return groups, None

        allowed_set = set(allowed)
        seen: set[int] = set()
        groups = []
        for index, (start, end) in enumerate(self._rows):
            if start > end:
                return None, f"第 {index + 1} 个范围的起始页码大于结束页码。"
            numbers = list(range(start, end + 1))
            outside = sorted(set(numbers) - allowed_set)
            if outside:
                return (
                    None,
                    f"第 {index + 1} 个范围包含不在当前范围中的页面：{page_numbers_label(outside)}。",
                )
            overlap = sorted(set(numbers) & seen)
            if overlap:
                return (
                    None,
                    f"第 {index + 1} 个范围与前面的范围重叠：第 {page_numbers_label(overlap)} 页。",
                )
            seen.update(numbers)
            groups.append(
                (page_numbers_label(numbers), [self._item_at(p) for p in numbers])
            )
        missing = sorted(allowed_set - seen)
        if missing:
            return None, f"还有页面没有包含在范围内：{page_numbers_label(missing)}。"
        return groups, None

    # ----- preview ---------------------------------------------------------------
    def _refresh_preview(self) -> None:
        groups, error = self._collect_groups()
        if error is not None or groups is None:
            self._show_preview_error(error or "拆分范围无效。")
            return
        assert self._preview_title is not None
        assert self._preview_meta is not None
        assert self._preview_stack is not None
        assert self._preview_files_layout is not None
        self._preview_title.setText(f"将生成 {len(groups)} 个 PDF")
        self._preview_meta.setText(
            "数字为卡片序号 · 范围需完整且不重叠"
            if self._mode == "ranges"
            else "按当前顺序分组 · 不改动工作区"
        )
        self._clear_preview_files()
        prefix = self._current_prefix() or "（未填写前缀）"
        for label, items in groups:
            row = QWidget(self._preview_stack)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(6)
            icon = QLabel(row)
            icon.setFixedSize(13, 13)
            icon.setPixmap(make_icon("doc", ACCENT_DARK, 12).pixmap(12, 12))
            name = ElidedLabel(
                f"{prefix}_第{label}页.pdf", row, Qt.TextElideMode.ElideMiddle
            )
            name.setObjectName("previewFileName")
            count = QLabel(f"{len(items)} 页", row)
            count.setObjectName("previewPageCount")
            count.setFixedWidth(34)
            count.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row_layout.addWidget(icon)
            row_layout.addWidget(name, 1)
            row_layout.addWidget(count)
            row.setFixedHeight(20)
            self._preview_files_layout.addWidget(row)
        self._preview_files_layout.addStretch(1)
        self._preview_stack.setCurrentIndex(0)

    def _clear_preview_files(self) -> None:
        if self._preview_files_layout is None:
            return
        while self._preview_files_layout.count():
            item = self._preview_files_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def _show_preview_error(self, message: str, title: str = "范围需要调整") -> None:
        if self._preview_title is not None:
            self._preview_title.setText(title)
        if self._preview_meta is not None:
            self._preview_meta.setText("请修改后再试")
        if self._preview_error is not None:
            self._preview_error.setText(message)
            self._preview_error.setToolTip(message)
        if self._preview_stack is not None:
            self._preview_stack.setCurrentIndex(1)

    # ----- save settings ---------------------------------------------------------
    def _choose_folder(self) -> None:
        if self._busy or self._folder_field is None:
            return
        chosen = QFileDialog.getExistingDirectory(
            self.host, "选择保存文件夹", self._folder
        )
        if chosen:
            self._folder = chosen
            self._folder_field.set_text(chosen)
            self._folder_field.edit.setToolTip(chosen)

    def _on_prefix_edited(self, _text: str) -> None:
        if self._prefix_field is None:
            return
        for index in range(len(self._rows)):
            self._update_row_labels(index)
        self._refresh_preview()

    # ----- busy state ------------------------------------------------------------
    def _sync_enabled(self) -> None:
        editable = not self._busy
        for key, card in self._scope_cards.items():
            card.setEnabled(
                editable and (key != "selected" or self._selected_total > 0)
            )
        if self._mode_control is not None:
            self._mode_control.setEnabled(editable)
        if self._chunk_spin is not None:
            self._chunk_spin.setEnabled(editable)
        if self._add_button is not None:
            self._add_button.setEnabled(editable)
        for info in self._row_widgets:
            for key in ("start", "end", "remove"):
                info[key].setEnabled(editable)
        for widget in (
            self._folder_button,
            self._folder_field,
            self._prefix_field,
            self._cancel_button,
            self._confirm_button,
        ):
            if widget is not None:
                widget.setEnabled(editable)
        if self._prefix_field is not None:
            self._prefix_field.edit.setEnabled(editable)
        if self._close_button is not None:
            self._close_button.setEnabled(editable)
        if self._confirm_button is not None:
            self._confirm_button.setText("正在拆分…" if self._busy else "开始拆分")

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._sync_enabled()

    def can_close(self) -> bool:
        return not self._busy

    def _release_worker(self) -> None:
        worker = self._worker
        self._worker = None
        if worker is not None:
            worker.wait(800)
            worker.deleteLater()

    # ----- split -----------------------------------------------------------------
    def _protected_paths(self) -> tuple[str, ...]:
        paths: set[str] = set()
        for item in self._all_pages:
            for value in (item.source_pdf, item.original_path):
                if value:
                    paths.add(str(value))
        return tuple(sorted(paths))

    def _start_split(self) -> None:
        if self._busy:
            return
        groups, error = self._collect_groups()
        if error is not None or groups is None:
            self._show_preview_error(error or "拆分范围无效。")
            return
        assert self._folder_field is not None
        assert self._prefix_field is not None
        folder = self._folder_field.text().strip()
        if not folder or not os.path.isdir(folder):
            self._show_preview_error("保存文件夹不存在，请重新选择。", "请检查保存位置")
            return
        try:
            prefix = validate_output_stem(self._prefix_field.text().strip())
        except EngineError as exc:
            self._show_preview_error(str(exc), "请检查文件名前缀")
            self._prefix_field.edit.setFocus()
            return
        self._folder = folder
        if self.settings is not None:
            self.settings.setValue("split_folder", folder)
        self._set_busy(True)
        worker = SplitWorker(
            self.engine,
            groups,
            folder,
            prefix,
            protected_paths=self._protected_paths(),
            parent=self,
        )
        self._worker = worker
        worker.succeeded.connect(self._on_split_succeeded)
        worker.failed.connect(self._on_split_failed)
        worker.start()

    def _on_split_succeeded(self, result: BatchResult) -> None:
        self._release_worker()
        self._set_busy(False)
        callback = getattr(self.host, "_on_batch_finished", None)
        if callable(callback):
            callback(result, "split")
        if self._active:
            self._show_success(result)

    def _on_split_failed(self, message: str) -> None:
        self._release_worker()
        self._set_busy(False)
        self._show_preview_error(message, "拆分失败")

    # ----- success page ----------------------------------------------------------
    def _show_success(self, result: BatchResult) -> None:
        if not self._active:
            return
        self.set_card_width(600)
        self._clear_card()
        header, close_button = self._build_header(
            "check", "拆分完成", "文件已保存到本地。"
        )
        self._card_layout.addLayout(header)
        self.add_divider(18, 18)

        panel = QFrame(self.card)
        panel.setObjectName("resultPanel")
        panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        panel_layout = QHBoxLayout(panel)
        panel_layout.setContentsMargins(18, 16, 18, 16)
        panel_layout.setSpacing(12)

        badge = QLabel(panel)
        badge.setObjectName("dialogBadge")
        badge.setFixedSize(38, 38)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setPixmap(make_icon("split", ACCENT_DARK, 18).pixmap(18, 18))

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(4)
        files = result.files
        if len(files) == 1:
            title_text = os.path.basename(files[0].path)
        else:
            title_text = f"已生成 {len(files)} 个 PDF 文件"
        file_label = ElidedLabel(title_text, panel, Qt.TextElideMode.ElideMiddle)
        file_label.setObjectName("resultFileName")
        if files:
            file_label.setToolTip(files[0].path)
        meta = QLabel(
            f"{result.page_count} 页 · {len(files)} 个文件 · {format_bytes(result.total_bytes)}",
            panel,
        )
        meta.setObjectName("resultMeta")
        folder = os.path.dirname(files[0].path) if files else self._folder
        folder_label = ElidedLabel(folder, panel, Qt.TextElideMode.ElideMiddle)
        folder_label.setObjectName("resultPath")
        folder_label.setToolTip(folder)
        text_col.addWidget(file_label)
        text_col.addWidget(meta)
        text_col.addSpacing(2)
        text_col.addWidget(folder_label)

        panel_layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        panel_layout.addLayout(text_col, 1)
        self._card_layout.addWidget(panel)
        self._card_layout.addSpacing(18)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(10)
        footer.addStretch(1)
        open_button = make_button(
            "打开所在文件夹",
            "secondaryButton",
            width=132,
            height=40,
            parent=self.card,
        )
        open_button.clicked.connect(lambda: self._open_folder(folder))
        done_button = make_button(
            "完成", "primaryButton", width=92, height=42, parent=self.card
        )
        done_button.clicked.connect(self.dismiss)
        footer.addWidget(open_button)
        footer.addWidget(done_button)
        self._card_layout.addLayout(footer)

        self._close_button = close_button
        self._refresh_geometry()

    def _open_folder(self, folder: str) -> None:
        if folder and os.path.isdir(folder):
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
