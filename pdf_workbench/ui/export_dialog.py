"""Export / compress dialog, reused by all PDF output shortcuts."""

from __future__ import annotations

import datetime as _dt
import os
import re

from PySide6.QtCore import QSettings, QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..constants import ORG_NAME, SETTINGS_APP_NAME
from ..core.engine import PRESET_ORDER, PRESETS, PdfEngine
from ..models import ExportResult
from .icons import make_icon
from .theme import ACCENT_DARK
from .widgets import (
    ChoiceCard,
    ElidedLabel,
    FieldFrame,
    ModalBase,
    make_button,
)

_INVALID_NAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_NAMES = {
    "con",
    "prn",
    "aux",
    "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}


def format_bytes(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    if size < 1024 * 1024 * 1024:
        return f"{size / (1024 * 1024):.2f} MB"
    return f"{size / (1024 * 1024 * 1024):.2f} GB"


class ExportDialog(ModalBase):
    """One dialog for 导出 PDF, 压缩 PDF and 提取所选页面."""

    _MODES = {
        "export": {
            "icon": "doc",
            "title": "导出 PDF",
            "subtitle": "将页面池保存为一个 PDF 文件，工作区保持不变。",
            "verb": "导出",
            "confirm": "导出 PDF",
            "busy": "正在导出…",
            "success_title": "导出完成",
            "filename": "PDF工作台_{date}",
            "preset": "lossless",
        },
        "compress": {
            "icon": "compress",
            "title": "压缩 PDF",
            "subtitle": "将页面池另存为一个压缩后的 PDF，工作区保持不变。",
            "verb": "压缩",
            "confirm": "开始压缩",
            "busy": "正在压缩…",
            "success_title": "压缩完成",
            "filename": "PDF工作台_{date}_压缩",
            "preset": "recommended",
        },
        "extract": {
            "icon": "doc",
            "title": "提取所选页面",
            "subtitle": "将所选页面另存为一个 PDF 文件，工作区保持不变。",
            "verb": "导出",
            "confirm": "提取 PDF",
            "busy": "正在提取…",
            "success_title": "提取完成",
            "filename": "提取结果_{date}",
            "preset": "lossless",
        },
    }

    def __init__(
        self,
        host: QWidget,
        engine: PdfEngine,
        board,
        mode: str = "export",
        *,
        initial_scope: str | None = None,
        preset: str | None = None,
    ) -> None:
        super().__init__(host)
        if mode not in self._MODES:
            mode = "export"
        self.mode = mode
        self._config = self._MODES[mode]
        self.engine = engine
        self.board = board
        self.settings = getattr(host, "settings", None) or QSettings(
            ORG_NAME, SETTINGS_APP_NAME
        )
        self._total = board.page_count
        self._selected_total = board.selected_count
        self._scope = "all" if self._selected_total == 0 else (initial_scope or "selected")
        if self._scope not in ("all", "selected"):
            self._scope = "all"
        if self._scope == "selected" and self._selected_total == 0:
            self._scope = "all"
        self._preset = preset if preset in PRESETS else self._config["preset"]
        self._busy = False
        self._worker = None
        self._result: ExportResult | None = None
        self._folder = self._initial_folder()

        self._scope_cards: dict[str, ChoiceCard] = {}
        self._preset_cards: dict[str, ChoiceCard] = {}
        self._folder_field: FieldFrame | None = None
        self._folder_button = None
        self._name_field: FieldFrame | None = None
        self._error_label: QLabel | None = None
        self._save_note: QLabel | None = None
        self._compression_hint: QLabel | None = None
        self._scope_hint: QLabel | None = None
        self._cancel_button = None
        self._confirm_button = None

        self.set_card_width(640)
        self._build_form()
        self.show_modal()

    # ----- setup helpers ---------------------------------------------------------
    def _initial_folder(self) -> str:
        saved = self.settings.value("export_folder", "", type=str) if self.settings else ""
        if saved and os.path.isdir(saved):
            return saved
        documents = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation
        )
        if documents and os.path.isdir(documents):
            return documents
        return os.path.expanduser("~")

    def _default_filename(self) -> str:
        return self._config["filename"].format(date=_dt.date.today().strftime("%Y-%m-%d"))

    # ----- form ------------------------------------------------------------------
    def _build_form(self) -> None:
        self._clear_card()
        self._scope_cards = {}
        self._preset_cards = {}
        self._folder_button = None
        self._error_label = None
        self._save_note = None
        self._compression_hint = None
        self._scope_hint = None
        self._cancel_button = None
        self._confirm_button = None
        cfg = self._config

        header, close_button = self._build_header(
            cfg["icon"], cfg["title"], cfg["subtitle"]
        )
        self._card_layout.addLayout(header)
        self.add_divider(18, 18)

        # Scope -------------------------------------------------------------------
        scope_title = QLabel("导出范围", self.card)
        scope_title.setObjectName("sectionLabel")
        self._card_layout.addWidget(scope_title)
        self._card_layout.addSpacing(10)

        scope_row = QHBoxLayout()
        scope_row.setContentsMargins(0, 0, 0, 0)
        scope_row.setSpacing(14)
        all_card = ChoiceCard("全部页面", f"共 {self._total} 页", self.card)
        all_card.setFixedHeight(62)
        selected_card = ChoiceCard(
            "仅所选页面",
            f"已选 {self._selected_total} 页"
            if self._selected_total
            else "尚未选择页面",
            self.card,
        )
        selected_card.setFixedHeight(62)
        if self._selected_total == 0:
            selected_card.setEnabled(False)
        all_card.clicked.connect(lambda: self._select_scope("all"))
        selected_card.clicked.connect(lambda: self._select_scope("selected"))
        self._scope_cards = {"all": all_card, "selected": selected_card}
        scope_row.addWidget(all_card, 1)
        scope_row.addWidget(selected_card, 1)
        self._card_layout.addLayout(scope_row)
        self._card_layout.addSpacing(8)

        self._scope_hint = QLabel(
            f"可随时在上方切换范围；{cfg['verb']}不会改变工作区里的页面。",
            self.card,
        )
        self._scope_hint.setObjectName("hintLabel")
        self._scope_hint.setWordWrap(True)
        self._card_layout.addWidget(self._scope_hint)
        self._card_layout.addSpacing(18)

        # Compression -------------------------------------------------------------
        pressure_row = QHBoxLayout()
        pressure_row.setContentsMargins(0, 0, 0, 0)
        pressure_row.setSpacing(8)
        pressure_title = QLabel("压缩", self.card)
        pressure_title.setObjectName("sectionLabel")
        preset_count = QLabel("三档预设", self.card)
        preset_count.setObjectName("smallHintLabel")
        pressure_row.addWidget(pressure_title)
        pressure_row.addStretch(1)
        pressure_row.addWidget(preset_count)
        self._card_layout.addLayout(pressure_row)
        self._card_layout.addSpacing(10)

        preset_row = QHBoxLayout()
        preset_row.setContentsMargins(0, 0, 0, 0)
        preset_row.setSpacing(12)
        for key in PRESET_ORDER:
            info = PRESETS[key]
            card = ChoiceCard(info["label"], info["description"], self.card)
            card.setFixedHeight(82)
            card.clicked.connect(lambda key=key: self._select_preset(key))
            preset_row.addWidget(card, 1)
            self._preset_cards[key] = card
        self._card_layout.addLayout(preset_row)
        self._card_layout.addSpacing(10)

        self._compression_hint = QLabel(PRESETS[self._preset]["hint"], self.card)
        self._compression_hint.setObjectName("hintLabel")
        self._compression_hint.setWordWrap(True)
        self._card_layout.addWidget(self._compression_hint)
        self._card_layout.addSpacing(18)

        self.add_divider(0, 16)

        # Save settings -----------------------------------------------------------
        save_title = QLabel("保存设置", self.card)
        save_title.setObjectName("sectionLabel")
        self._card_layout.addWidget(save_title)
        self._card_layout.addSpacing(12)

        folder_row = QHBoxLayout()
        folder_row.setContentsMargins(0, 0, 0, 0)
        folder_row.setSpacing(10)
        folder_label = QLabel("保存到", self.card)
        folder_label.setObjectName("fieldLabel")
        folder_label.setFixedWidth(58)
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
        self._card_layout.addSpacing(10)

        name_row = QHBoxLayout()
        name_row.setContentsMargins(0, 0, 0, 0)
        name_row.setSpacing(10)
        name_label = QLabel("文件名", self.card)
        name_label.setObjectName("fieldLabel")
        name_label.setFixedWidth(58)
        self._name_field = FieldFrame(
            self._default_filename(), suffix=".pdf", parent=self.card
        )
        self._name_field.edit.textEdited.connect(self._on_text_edited)
        name_row.addWidget(name_label)
        name_row.addWidget(self._name_field, 1)
        self._card_layout.addLayout(name_row)
        self._card_layout.addSpacing(8)

        note_row = QHBoxLayout()
        note_row.setContentsMargins(0, 0, 0, 0)
        note_row.addSpacing(68)
        self._save_note = QLabel("", self.card)
        self._save_note.setObjectName("hintLabel")
        note_row.addWidget(self._save_note, 1)
        self._card_layout.addLayout(note_row)
        self._card_layout.addSpacing(14)

        self._error_label = QLabel("", self.card)
        self._error_label.setObjectName("errorLabel")
        self._error_label.setWordWrap(True)
        self._error_label.hide()
        self._card_layout.addWidget(self._error_label)
        self._card_layout.addSpacing(14)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(10)
        footer.addStretch(1)
        self._cancel_button = make_button("取消", "secondaryButton", height=40)
        self._cancel_button.clicked.connect(self._try_close)
        self._confirm_button = make_button(
            cfg["confirm"],
            "primaryButton",
            height=42,
            icon_name="doc" if self.mode != "compress" else "compress",
            icon_color="#FFFFFF",
            icon_size=16,
            disabled_color="#EEF3F0",
        )
        self._confirm_button.clicked.connect(self._start_export)
        footer.addWidget(self._cancel_button)
        footer.addWidget(self._confirm_button)
        self._card_layout.addLayout(footer)

        # Initial state
        for key, card in self._scope_cards.items():
            card.set_selected(key == self._scope)
        for key, card in self._preset_cards.items():
            card.set_selected(key == self._preset)
        self._update_note()
        self._close_button = close_button
        self._sync_enabled()
        self._refresh_geometry()

    def _update_note(self) -> None:
        count = self._total if self._scope == "all" else self._selected_total
        if self._save_note is not None:
            self._save_note.setText(f"将{self._config['verb']} {count} 个页面 · 生成 1 个 PDF 文件")

    def _on_text_edited(self, _text: str) -> None:
        self._hide_error()

    def _hide_error(self) -> None:
        if self._error_label is not None:
            self._error_label.hide()

    def _show_error(self, message: str) -> None:
        if self._error_label is not None:
            self._error_label.setText(message)
            self._error_label.show()
            self._refresh_geometry()

    def _select_scope(self, scope: str) -> None:
        if self._busy:
            return
        if scope == "selected" and self._selected_total == 0:
            return
        self._scope = scope
        for key, card in self._scope_cards.items():
            card.set_selected(key == scope)
        self._update_note()
        self._hide_error()

    def _select_preset(self, preset: str) -> None:
        if self._busy or preset not in PRESETS:
            return
        self._preset = preset
        for key, card in self._preset_cards.items():
            card.set_selected(key == preset)
        if self._compression_hint is not None:
            self._compression_hint.setText(PRESETS[preset]["hint"])
        self._hide_error()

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
            self._hide_error()

    # ----- busy state ------------------------------------------------------------
    def _sync_enabled(self) -> None:
        editable = not self._busy
        for widget in (
            self._folder_button,
            self._name_field,
            self._cancel_button,
        ):
            if widget is not None:
                widget.setEnabled(editable)
        if self._name_field is not None:
            self._name_field.edit.setEnabled(editable)
        if self._folder_field is not None:
            self._folder_field.setEnabled(editable)
        for key, card in self._scope_cards.items():
            card.setEnabled(editable and (key != "selected" or self._selected_total > 0))
        for card in self._preset_cards.values():
            card.setEnabled(editable)
        if self._close_button is not None:
            self._close_button.setEnabled(editable)
        if self._confirm_button is not None:
            self._confirm_button.setEnabled(editable)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        if self._confirm_button is not None:
            self._confirm_button.setText(
                self._config["busy"] if busy else self._config["confirm"]
            )
        self._sync_enabled()

    def can_close(self) -> bool:
        return not self._busy

    # ----- export ----------------------------------------------------------------
    def _validated_target(self) -> tuple[str, str, str] | None:
        if self._folder_field is None or self._name_field is None:
            return None
        folder = self._folder_field.text().strip()
        if not folder or not os.path.isdir(folder):
            self._show_error("保存文件夹不存在，请重新选择。")
            return None
        name = self._name_field.text().strip()
        if name.lower().endswith(".pdf"):
            name = name[:-4].strip()
            self._name_field.set_text(name)
        if not name:
            self._show_error("请输入文件名。")
            return None
        if _INVALID_NAME_CHARS.search(name):
            self._show_error('文件名不能包含 < > : " / \\ | ? * 等字符。')
            return None
        if name.endswith(".") or name.endswith(" "):
            self._show_error("文件名不能以空格或句点结尾。")
            return None
        if name.split(".")[0].lower() in _RESERVED_NAMES:
            self._show_error("这个文件名是 Windows 保留名称，请换一个。")
            return None
        return folder, name, os.path.join(folder, name + ".pdf")

    def _start_export(self) -> None:
        if self._busy:
            return
        target = self._validated_target()
        if target is None:
            return
        folder, name, output_path = target
        items = (
            self.board.selected_items()
            if self._scope == "selected"
            else self.board.pages
        )
        if not items:
            self._show_error("没有可导出的页面。")
            return
        self._folder = folder
        if self.settings is not None:
            self.settings.setValue("export_folder", folder)
        self._hide_error()
        self._set_busy(True)
        worker = ExportWorkerHost(
            self.engine, items, output_path, self._preset, parent=self
        )
        self._worker = worker
        worker.succeeded.connect(self._on_export_succeeded)
        worker.failed.connect(self._on_export_failed)
        worker.start()

    def _release_worker(self) -> None:
        worker = self._worker
        self._worker = None
        if worker is not None:
            worker.wait(800)
            worker.deleteLater()

    def _on_export_succeeded(self, result: ExportResult) -> None:
        self._release_worker()
        self._busy = False
        self._result = result
        callback = getattr(self.host, "_on_export_finished", None)
        if callable(callback):
            callback(result, self.mode)
        if self._active:
            self._show_success(result)

    def _on_export_failed(self, message: str) -> None:
        self._release_worker()
        self._busy = False
        self._set_busy(False)
        self._show_error(message)

    # ----- success page ----------------------------------------------------------
    def _show_success(self, result: ExportResult) -> None:
        if not self._active:
            return
        self.set_card_width(600)
        self._clear_card()
        header, close_button = self._build_header(
            "check", self._config["success_title"], "文件已保存到本地。"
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
        badge.setPixmap(make_icon("doc", ACCENT_DARK, 18).pixmap(18, 18))

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(4)
        filename = ElidedLabel(os.path.basename(result.path), panel, Qt.TextElideMode.ElideMiddle)
        filename.setObjectName("resultFileName")
        filename.setToolTip(result.path)
        meta = QLabel(
            f"{result.page_count} 页 · {format_bytes(result.output_bytes)} · {PRESETS[result.preset]['label']}",
            panel,
        )
        meta.setObjectName("resultMeta")
        folder = os.path.dirname(result.path)
        folder_label = ElidedLabel(folder, panel, Qt.TextElideMode.ElideMiddle)
        folder_label.setObjectName("resultPath")
        folder_label.setToolTip(folder)
        text_col.addWidget(filename)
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
            "打开所在文件夹", "secondaryButton", width=132, height=40, parent=self.card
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


# Imported late to avoid a circular import at module load time.
from .workers import ExportWorker as ExportWorkerHost  # noqa: E402
