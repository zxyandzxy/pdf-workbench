"""Blocking progress overlay shown while files are being added."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QProgressBar

from .widgets import ElidedLabel, ModalBase


class ImportProgressDialog(ModalBase):
    """A modal card with a progress bar that blocks every other operation.

    The dialog cannot be dismissed with Escape, the close button, the scrim
    or Alt+F4: it disappears only when the import worker finishes.
    """

    def __init__(self, host, total: int, parent=None) -> None:
        super().__init__(host)
        self.set_card_width(520)
        self._total = max(1, int(total))
        self._completed = 0

        row, close_button = self._build_header(
            "doc",
            "正在添加文件",
            "文件只在本机处理，请稍候。",
        )
        close_button.hide()
        self._card_layout.addLayout(row)
        self.add_divider(16, 18)

        self._file_label = ElidedLabel("正在准备文件…", self, Qt.TextElideMode.ElideMiddle)
        self._file_label.setObjectName("progressFileName")
        self._phase_label = QLabel("正在准备页面…", self)
        self._phase_label.setObjectName("progressPhase")

        self._bar = QProgressBar(self)
        self._bar.setObjectName("importProgress")
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(10)
        self._bar.setRange(0, 0)

        self._count_label = QLabel("", self)
        self._count_label.setObjectName("progressCount")
        hint = QLabel("处理完成前暂时无法进行其他操作。", self)
        hint.setObjectName("progressHint")

        self._card_layout.addWidget(self._file_label)
        self._card_layout.addSpacing(4)
        self._card_layout.addWidget(self._phase_label)
        self._card_layout.addSpacing(14)
        self._card_layout.addWidget(self._bar)
        self._card_layout.addSpacing(9)
        self._card_layout.addWidget(self._count_label)
        self._card_layout.addSpacing(3)
        self._card_layout.addWidget(hint)
        self._refresh()

    # ----- state ----------------------------------------------------------------
    def can_close(self) -> bool:
        return False

    def set_current(
        self,
        index: int,
        total: int,
        filename: str = "",
        phase: str = "正在准备页面…",
    ) -> None:
        """Show the file currently being processed and completed-file count."""
        self._total = max(1, int(total))
        self._completed = max(0, min(int(index), self._total))
        if filename:
            self._file_label.setText(filename)
            self._file_label.setToolTip(filename)
        self._phase_label.setText(phase)
        self._refresh()

    def set_progress(self, completed: int, total: int | None = None) -> None:
        """Update the number of completely processed files."""
        if total is not None:
            self._total = max(1, int(total))
        self._completed = max(0, min(int(completed), self._total))
        self._refresh()

    def _refresh(self) -> None:
        active = self._completed < self._total
        if self._total <= 1 and active:
            # A single document (often an Office conversion) has no finer
            # progress signal, so show a busy animation until it is done.
            self._bar.setRange(0, 0)
        else:
            self._bar.setRange(0, self._total)
            self._bar.setValue(self._completed)
        self._count_label.setText(f"已完成 {self._completed} / {self._total} 个文件")
