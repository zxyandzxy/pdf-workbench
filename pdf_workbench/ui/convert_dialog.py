"""Convert dialog: export pages to images, image-based Word or image-based slides."""

from __future__ import annotations

import os

from PySide6.QtCore import QSettings, QStandardPaths, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from ..constants import ORG_NAME, SETTINGS_APP_NAME
from ..core.engine import (
    CONVERT_DPI_OPTIONS,
    CONVERT_FORMATS,
    DOCX_DPI_DEFAULT,
    IMAGE_DPI_DEFAULT,
    PPTX_DPI_DEFAULT,
    EngineError,
    PdfEngine,
    validate_output_stem,
)
from ..models import BatchResult
from .export_dialog import format_bytes
from .icons import make_icon
from .theme import ACCENT_DARK
from .widgets import (
    ChoiceCard,
    ElidedLabel,
    FieldFrame,
    ModalBase,
    SegmentedControl,
    make_button,
    set_property,
)
from .workers import ConvertWorker

_FORMAT_SPECS = (
    ("image", "图片", CONVERT_FORMATS["png"]["description"]),
    ("docx", CONVERT_FORMATS["docx"]["label"], CONVERT_FORMATS["docx"]["description"]),
    ("pptx", CONVERT_FORMATS["pptx"]["label"], CONVERT_FORMATS["pptx"]["description"]),
)


class _FormatRow(QFrame):
    activated = Signal()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self.activated.emit()
        super().mousePressEvent(event)


class ConvertDialog(ModalBase):
    """Convert the page pool to PNG/JPG files, an image-based DOCX or PPTX."""

    def __init__(self, host: QWidget, engine: PdfEngine, board) -> None:
        super().__init__(host)
        self.engine = engine
        self.board = board
        self.settings = getattr(host, "settings", None) or QSettings(
            ORG_NAME, SETTINGS_APP_NAME
        )
        self._all_items = board.pages
        self._total = len(self._all_items)
        self._selected_uids = set(board.selected_uids())
        self._selected_total = len(self._selected_uids)
        self._scope = "selected" if self._selected_total else "all"
        self._format = "docx"
        self._image_type = "png"
        self._dpi_values = {
            "image": IMAGE_DPI_DEFAULT,
            "docx": DOCX_DPI_DEFAULT,
            "pptx": PPTX_DPI_DEFAULT,
        }
        self._busy = False
        self._worker: ConvertWorker | None = None
        self._folder = self._initial_folder()
        self._scope_cards: dict[str, ChoiceCard] = {}
        self._rows: dict[str, dict] = {}
        self._folder_field: FieldFrame | None = None
        self._folder_button = None
        self._name_field: FieldFrame | None = None
        self._hint_label: QLabel | None = None
        self._error_label: QLabel | None = None
        self._cancel_button = None
        self._confirm_button = None

        self.set_card_width(700)
        self._build_form()
        self.show_modal()

    # ----- settings helpers -------------------------------------------------------
    def _initial_folder(self) -> str:
        for key in ("convert_folder", "export_folder"):
            saved = self.settings.value(key, "", type=str) if self.settings else ""
            if saved and os.path.isdir(saved):
                return saved
        documents = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation
        )
        if documents and os.path.isdir(documents):
            return documents
        return os.path.expanduser("~")

    def _selected_items(self):
        if self._scope == "selected":
            return [item for item in self._all_items if item.uid in self._selected_uids]
        return list(self._all_items)

    def _output_format(self) -> str:
        return self._image_type if self._format == "image" else self._format

    def _suffix(self) -> str:
        return f".{self._output_format()}"

    def _dpi(self) -> int:
        return self._dpi_values[self._format]

    # ----- form ------------------------------------------------------------------
    def _build_form(self) -> None:
        self._clear_card()
        self._scope_cards = {}
        self._rows = {}
        self._folder_button = None
        self._name_field = None
        self._error_label = None
        self._cancel_button = None
        self._confirm_button = None

        header, close_button = self._build_header(
            "convert",
            "格式转换",
            "将页面导出为图片、Word 或 PPT，工作区保持不变。",
        )
        self._card_layout.addLayout(header)
        self.add_divider(14, 12)

        # Output format -----------------------------------------------------------
        section_row = QHBoxLayout()
        section_row.setContentsMargins(0, 0, 0, 0)
        section_row.setSpacing(8)
        format_title = QLabel("输出格式", self.card)
        format_title.setObjectName("sectionLabel")
        format_note = QLabel("选择一种格式，其他格式的设置也会保留", self.card)
        format_note.setObjectName("smallHintLabel")
        section_row.addWidget(format_title)
        section_row.addStretch(1)
        section_row.addWidget(format_note)
        self._card_layout.addLayout(section_row)
        self._card_layout.addSpacing(6)

        for key, label, description in _FORMAT_SPECS:
            row = _FormatRow(self.card)
            row.setObjectName("formatRow")
            row.setProperty("selected", False)
            row.setFixedHeight(68)
            row_layout = QVBoxLayout(row)
            row_layout.setContentsMargins(14, 7, 14, 7)
            row_layout.setSpacing(3)

            top = QHBoxLayout()
            top.setContentsMargins(0, 0, 0, 0)
            top.setSpacing(8)
            radio = QRadioButton(label, row)
            radio.setObjectName("formatRadio")
            radio.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            radio.setCursor(Qt.CursorShape.PointingHandCursor)
            radio.clicked.connect(lambda _=False, k=key: self._select_format(k))
            top.addWidget(radio, 0, Qt.AlignmentFlag.AlignVCenter)
            top.addStretch(1)

            controls: dict = {}
            if key == "image":
                type_caption = QLabel("格式", row)
                type_caption.setObjectName("inlineCaption")
                type_segment = SegmentedControl(["PNG", "JPG"], 0, row)
                type_segment.setFixedWidth(108)
                type_segment.changed.connect(self._on_image_type_changed)
                top.addWidget(type_caption)
                top.addWidget(type_segment)
                top.addSpacing(2)
                controls["type_segment"] = type_segment

            dpi_caption = QLabel("清晰度", row)
            dpi_caption.setObjectName("inlineCaption")
            dpi_index = 1 if self._dpi_values[key] >= 300 else 0
            dpi_segment = SegmentedControl(["150 DPI", "300 DPI"], dpi_index, row)
            dpi_segment.setFixedWidth(170)
            dpi_segment.changed.connect(
                lambda index, k=key: self._on_dpi_changed(k, index)
            )
            top.addWidget(dpi_caption)
            top.addWidget(dpi_segment)
            controls["dpi_segment"] = dpi_segment

            description_label = QLabel(description, row)
            description_label.setObjectName("formatDescription")
            description_label.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
            )
            row_layout.addLayout(top)
            row_layout.addWidget(description_label)

            row.activated.connect(lambda k=key: self._select_format(k))
            self._rows[key] = {
                "row": row,
                "radio": radio,
                "description": description_label,
                "controls": controls,
            }
            self._card_layout.addWidget(row)
            self._card_layout.addSpacing(8)

        # Scope -------------------------------------------------------------------
        scope_title = QLabel("转换范围", self.card)
        scope_title.setObjectName("sectionLabel")
        self._card_layout.addSpacing(1)
        self._card_layout.addWidget(scope_title)
        self._card_layout.addSpacing(6)
        scope_row = QHBoxLayout()
        scope_row.setContentsMargins(0, 0, 0, 0)
        scope_row.setSpacing(12)
        all_card = ChoiceCard("全部页面", f"共 {self._total} 页", self.card)
        all_card.setFixedHeight(58)
        selected_card = ChoiceCard(
            "仅所选页面",
            f"已选 {self._selected_total} 页"
            if self._selected_total
            else "尚未选择页面",
            self.card,
        )
        selected_card.setFixedHeight(58)
        if self._selected_total == 0:
            selected_card.setEnabled(False)
        all_card.clicked.connect(lambda: self._select_scope("all"))
        selected_card.clicked.connect(lambda: self._select_scope("selected"))
        self._scope_cards = {"all": all_card, "selected": selected_card}
        scope_row.addWidget(all_card, 1)
        scope_row.addWidget(selected_card, 1)
        self._card_layout.addLayout(scope_row)
        self._card_layout.addSpacing(10)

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

        name_row = QHBoxLayout()
        name_row.setContentsMargins(0, 0, 0, 0)
        name_row.setSpacing(10)
        name_label = QLabel("文件名", self.card)
        name_label.setObjectName("fieldLabel")
        name_label.setFixedWidth(62)
        self._name_field = FieldFrame(
            "转换结果", suffix=".docx", parent=self.card
        )
        self._name_field.edit.setPlaceholderText("请输入文件名前缀")
        name_row.addWidget(name_label)
        name_row.addWidget(self._name_field, 1)
        self._card_layout.addLayout(name_row)
        self._card_layout.addSpacing(4)

        self._hint_label = QLabel("", self.card)
        self._hint_label.setObjectName("smallHintLabel")
        hint_row = QHBoxLayout()
        hint_row.setContentsMargins(72, 0, 0, 0)
        hint_row.setSpacing(0)
        hint_row.addWidget(self._hint_label, 1)
        self._card_layout.addLayout(hint_row)
        self._card_layout.addSpacing(4)

        self._error_label = QLabel("", self.card)
        self._error_label.setObjectName("errorLabel")
        self._error_label.setWordWrap(True)
        self._error_label.hide()
        self._card_layout.addWidget(self._error_label)
        self._card_layout.addSpacing(8)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(10)
        footer.addStretch(1)
        self._cancel_button = make_button(
            "取消", "secondaryButton", height=40, parent=self.card
        )
        self._cancel_button.clicked.connect(self._try_close)
        self._confirm_button = make_button(
            "开始转换",
            "primaryButton",
            height=42,
            width=118,
            icon_name="convert",
            icon_color="#FFFFFF",
            icon_size=16,
            disabled_color="#EEF3F0",
            parent=self.card,
        )
        self._confirm_button.clicked.connect(self._start_convert)
        footer.addWidget(self._cancel_button)
        footer.addWidget(self._confirm_button)
        self._card_layout.addLayout(footer)

        self._close_button = close_button
        self._apply_format_state()
        self._apply_scope_state()
        self._update_hint()
        self._refresh_geometry()

    # ----- format / scope state ---------------------------------------------------
    def _apply_format_state(self) -> None:
        for key, parts in self._rows.items():
            selected = key == self._format
            set_property(parts["row"], "selected", selected)
            parts["radio"].setChecked(selected)
        if self._name_field is not None and self._name_field.suffix_label is not None:
            self._name_field.suffix_label.setText(self._suffix())
        self._update_hint()

    def _apply_scope_state(self) -> None:
        for key, card in self._scope_cards.items():
            card.set_selected(key == self._scope)
            card.setEnabled(
                (not self._busy)
                and (key != "selected" or self._selected_total > 0)
            )

    def _update_hint(self) -> None:
        if self._hint_label is None:
            return
        count = len(self._selected_items())
        if self._format == "image":
            text = (
                f"将生成 {count} 张图片（{self._image_type.upper()}）；"
                "每页一个文件。"
            )
        elif self._format == "docx":
            text = (
                f"将生成 1 个 Word 文件（{count} 页）；"
                "图片格式会按每页一个文件保存。"
            )
        else:
            text = (
                f"将生成 1 个 PPT 文件（{count} 页）；"
                "每页作为一张幻灯片图片。"
            )
        self._hint_label.setText(text)

    def _clear_error(self) -> None:
        if self._error_label is not None and self._error_label.isVisible():
            self._error_label.hide()
            self._refresh_geometry()

    def _show_error(self, message: str) -> None:
        if self._error_label is None:
            return
        self._error_label.setText(message)
        self._error_label.setToolTip(message)
        self._error_label.show()
        self._refresh_geometry()

    def _select_format(self, key: str) -> None:
        if self._busy or key not in self._rows or key == self._format:
            return
        self._format = key
        self._clear_error()
        self._apply_format_state()

    def _on_image_type_changed(self, index: int) -> None:
        if self._busy:
            return
        self._image_type = "png" if index == 0 else "jpg"
        if self._format == "image":
            if self._name_field is not None and self._name_field.suffix_label is not None:
                self._name_field.suffix_label.setText(self._suffix())
            self._update_hint()

    def _on_dpi_changed(self, key: str, index: int) -> None:
        if self._busy:
            return
        self._dpi_values[key] = CONVERT_DPI_OPTIONS[max(0, min(index, len(CONVERT_DPI_OPTIONS) - 1))]

    def _select_scope(self, scope: str) -> None:
        if self._busy or scope == self._scope:
            return
        if scope == "selected" and self._selected_total == 0:
            return
        self._scope = scope
        self._clear_error()
        self._apply_scope_state()
        self._update_hint()

    # ----- folder / busy ----------------------------------------------------------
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

    def can_close(self) -> bool:
        return not self._busy

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        editable = not busy
        for key, card in self._scope_cards.items():
            card.setEnabled(
                editable and (key != "selected" or self._selected_total > 0)
            )
        for parts in self._rows.values():
            parts["radio"].setEnabled(editable)
            parts["row"].setEnabled(editable)
            for control in parts["controls"].values():
                control.setEnabled(editable)
        for widget in (
            self._folder_field,
            self._folder_button,
            self._name_field,
            self._cancel_button,
            self._confirm_button,
            self._close_button,
        ):
            if widget is not None:
                widget.setEnabled(editable)
        if self._name_field is not None:
            self._name_field.edit.setEnabled(editable)
        if self._confirm_button is not None:
            self._confirm_button.setText("正在转换…" if busy else "开始转换")

    def _release_worker(self) -> None:
        worker = self._worker
        self._worker = None
        if worker is not None:
            worker.wait(800)
            worker.deleteLater()

    def _protected_paths(self) -> tuple[str, ...]:
        paths: set[str] = set()
        for item in self._all_items:
            for value in (item.source_pdf, item.original_path):
                if value:
                    paths.add(str(value))
        return tuple(sorted(paths))

    # ----- convert ----------------------------------------------------------------
    def _start_convert(self) -> None:
        if self._busy or self._folder_field is None or self._name_field is None:
            return
        items = self._selected_items()
        if not items:
            self._show_error("没有可转换的页面，请先选择页面。")
            return
        folder = self._folder_field.text().strip()
        if not folder or not os.path.isdir(folder):
            self._show_error("保存文件夹不存在，请重新选择。")
            return
        try:
            base_name = validate_output_stem(self._name_field.text().strip())
        except EngineError as exc:
            self._show_error(str(exc))
            self._name_field.edit.setFocus()
            return
        folder = os.path.abspath(folder)
        self._folder = folder
        if self.settings is not None:
            self.settings.setValue("convert_folder", folder)
        self._clear_error()
        self._set_busy(True)
        worker = ConvertWorker(
            self.engine,
            items,
            self._output_format(),
            self._dpi(),
            folder,
            base_name,
            protected_paths=self._protected_paths(),
            parent=self,
        )
        self._worker = worker
        worker.succeeded.connect(self._on_convert_succeeded)
        worker.failed.connect(self._on_convert_failed)
        worker.start()

    def _on_convert_succeeded(self, result: BatchResult) -> None:
        self._release_worker()
        self._set_busy(False)
        callback = getattr(self.host, "_on_batch_finished", None)
        if callable(callback):
            callback(result, "convert")
        if self._active:
            self._show_success(result)

    def _on_convert_failed(self, message: str) -> None:
        self._release_worker()
        self._set_busy(False)
        self._show_error(message)

    # ----- success page -----------------------------------------------------------
    def _show_success(self, result: BatchResult) -> None:
        if not self._active:
            return
        self.set_card_width(600)
        self._clear_card()
        header, close_button = self._build_header(
            "check", "转换完成", "文件已保存到本地。"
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
        badge.setPixmap(make_icon("convert", ACCENT_DARK, 18).pixmap(18, 18))

        text_column = QVBoxLayout()
        text_column.setContentsMargins(0, 0, 0, 0)
        text_column.setSpacing(4)
        files = result.files
        if len(files) == 1:
            title_text = os.path.basename(files[0].path)
        else:
            title_text = f"已生成 {len(files)} 个 {self._output_format().upper()} 文件"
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
        text_column.addWidget(file_label)
        text_column.addWidget(meta)
        text_column.addSpacing(2)
        text_column.addWidget(folder_label)

        panel_layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        panel_layout.addLayout(text_column, 1)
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
