"""Application entry point for PDF 工作台."""

from __future__ import annotations

import ctypes
import os
import sys

from PySide6.QtWidgets import QApplication

from .constants import APP_NAME, APP_TITLE, ORG_NAME
from .core.engine import PdfEngine
from .ui.icons import logo_icon
from .ui.main_window import MainWindow
from .ui.theme import app_stylesheet


def build_application(argv: list[str] | None = None) -> QApplication:
    existing = QApplication.instance()
    if existing is not None:
        return existing  # type: ignore[return-value]

    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_TITLE)
    app.setOrganizationName(ORG_NAME)
    app.setStyle("Fusion")
    app.setWindowIcon(logo_icon())
    app.setStyleSheet(app_stylesheet())
    return app


def _set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "PDFWorkbench.PDFWorkbench"
        )
    except Exception:
        pass


def main(argv: list[str] | None = None) -> int:
    """Start the app.

    ``--smoke-shot PATH`` is a packaging/CI helper: it starts the normal
    window, saves a screenshot to PATH after the first paint and exits.
    """
    _set_windows_app_id()
    args = list(sys.argv if argv is None else argv)
    smoke_shot: str | None = None
    if "--smoke-shot" in args:
        index = args.index("--smoke-shot")
        if index + 1 >= len(args):
            raise SystemExit("--smoke-shot requires an output PNG path")
        smoke_shot = args[index + 1]
        del args[index : index + 2]

    app = build_application(args)
    engine = PdfEngine()
    window = MainWindow(engine)
    if smoke_shot:
        from PySide6.QtCore import QTimer

        def _capture() -> None:
            saved = window.grab().save(smoke_shot)
            # Skip Qt/thread teardown: the offscreen platform plugin can crash
            # while shutting down, which would make CI smoke checks flaky.
            os._exit(0 if saved else 1)

        QTimer.singleShot(1800, _capture)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
