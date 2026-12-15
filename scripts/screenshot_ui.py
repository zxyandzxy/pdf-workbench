#!/usr/bin/env python
"""Render real UI screenshots with a populated local demo pool.

Usage:
    python scripts/screenshot_ui.py --offscreen          # docs screenshots (1440x920)
    python scripts/screenshot_ui.py --out .shots/real    # native Windows platform
Under the offscreen plugin the Windows fonts are loaded explicitly so CJK text renders.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QElapsedTimer, QThread  # noqa: E402
from PySide6.QtGui import QFontDatabase  # noqa: E402

from pdf_workbench.app import build_application  # noqa: E402
from pdf_workbench.ui.import_progress import ImportProgressDialog  # noqa: E402
from pdf_workbench.ui.main_window import MainWindow  # noqa: E402

SHOTS = ROOT / "docs" / "screenshots"
FONTS = (
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\segoeui.ttf",
)
ORDER = [
    ("季度报告.pdf", 1),
    ("合同扫描件.pdf", 1),
    ("产品手册.pdf", 1),
    ("参会名单.pdf", 1),
    ("季度报告.pdf", 2),
    ("项目方案.pdf", 1),
    ("产品手册.pdf", 2),
    ("项目方案.pdf", 2),
    ("季度报告.pdf", 3),
    ("合同扫描件.pdf", 2),
]
SELECTED = {("合同扫描件.pdf", 1), ("季度报告.pdf", 2)}


def wait_until(app, predicate, timeout=45.0):
    clock = QElapsedTimer()
    clock.start()
    while True:
        app.processEvents()
        if predicate():
            app.processEvents()
            return True
        if clock.elapsed() > timeout * 1000:
            return False
        QThread.msleep(25)


def settle(app, ms=350):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        app.processEvents()
        QThread.msleep(15)
    app.processEvents()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(SHOTS), help="folder for screenshots")
    parser.add_argument("--width", type=int, default=1440)
    parser.add_argument("--height", type=int, default=920)
    parser.add_argument(
        "--offscreen",
        action="store_true",
        help="also force QT_QPA_PLATFORM=offscreen (fonts must be loaded manually)",
    )
    args = parser.parse_args()
    if args.offscreen:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    output_dir = Path(args.out).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    app = build_application([])
    for font in FONTS:
        if os.path.exists(font):
            QFontDatabase.addApplicationFont(font)

    window = MainWindow()
    window.resize(args.width, args.height)
    window.show()
    settle(app)

    window.grab().save(str(output_dir / "main-empty.png"))
    print("saved main-empty.png")

    demo = ROOT / ".demo"
    files = [
        demo / "季度报告.pdf",
        demo / "合同扫描件.pdf",
        demo / "产品手册.pdf",
        demo / "参会名单.pdf",
        demo / "项目方案.pdf",
    ]
    missing = [str(path) for path in files if not path.exists()]
    if missing:
        print("missing demo files:", missing)
        print("run: python scripts/make_demo_files.py")
        return 1

    window._enqueue_imports([str(path) for path in files])
    if not wait_until(
        app,
        lambda: window._import_worker is None
        and not window._import_queue
        and window._modal is None,
        90.0,
    ):
        print("import did not finish; pages:", window.board.page_count)
        window._shutdown()
        return 1
    if window.board.page_count != 10:
        print("unexpected page count:", window.board.page_count)
        window._shutdown()
        return 1
    if window.board.thumbnails_pending:
        wait_until(app, lambda: not window.board.thumbnails_pending, 45.0)

    by_key = {
        (item.original_name, item.source_page_number): item.uid
        for item in window.board.pages
    }
    for target_index, key in enumerate(ORDER):
        uid = by_key[key]
        current_index = next(
            index for index, item in enumerate(window.board.pages) if item.uid == uid
        )
        if current_index != target_index:
            window.board.reorder_page(uid, target_index)
    window.board.set_selected_uids(
        [by_key[key] for key in ORDER if key in SELECTED]
    )
    settle(app, 600)
    window.grab().save(str(output_dir / "main-pages.png"))
    print("saved main-pages.png")

    # Blocking import progress card (representative in-flight state).
    progress = ImportProgressDialog(window, 10)
    progress.show_modal()
    progress.set_current(4, 10, "产品手册.pptx", "正在转换为 PDF 页面…")
    settle(app, 300)
    window.grab().save(str(output_dir / "dialog-import-progress.png"))
    print("saved dialog-import-progress.png")
    progress.dismiss()
    wait_until(app, lambda: window._modal is None, 5.0)
    settle(app, 150)

    # Large page preview: fit-to-window, then zoomed and paged.
    window._bar_preview.click()
    if wait_until(app, lambda: window._modal is not None, 5.0):
        dialog = window._modal
        settle(app, 500)
        window.grab().save(str(output_dir / "dialog-preview.png"))
        print("saved dialog-preview.png")
        dialog._zoom_in()
        dialog._zoom_in()
        dialog._go(1)
        settle(app, 400)
        window.grab().save(str(output_dir / "dialog-preview-zoom.png"))
        print("saved dialog-preview-zoom.png")
        dialog._try_close()
        wait_until(app, lambda: window._modal is None, 5.0)
        settle(app, 150)

    window._open_export_dialog("export")
    if wait_until(app, lambda: window._modal is not None, 5.0):
        settle(app, 400)
        window.grab().save(str(output_dir / "dialog-export.png"))
        print("saved dialog-export.png")
        window._modal._try_close()
        wait_until(app, lambda: window._modal is None, 5.0)
        settle(app, 150)

    window._open_export_dialog("compress")
    if wait_until(app, lambda: window._modal is not None, 5.0):
        settle(app, 400)
        window.grab().save(str(output_dir / "dialog-compress.png"))
        print("saved dialog-compress.png")
        window._modal._try_close()
        wait_until(app, lambda: window._modal is None, 5.0)
        settle(app, 150)

    # ----- stage two dialogs -------------------------------------------------------
    window._nav_crop.click()
    if wait_until(app, lambda: window._modal is not None, 5.0):
        dialog = window._modal
        for key, value in {
            "top": "30.0",
            "bottom": "30.0",
            "left": "20.0",
            "right": "20.0",
        }.items():
            dialog._fields[key].edit.setText(value)
        settle(app, 500)
        window.grab().save(str(output_dir / "dialog-crop.png"))
        print("saved dialog-crop.png")
        dialog._try_close()
        wait_until(app, lambda: window._modal is None, 5.0)
        settle(app, 150)

    window._nav_split.click()
    if wait_until(app, lambda: window._modal is not None, 5.0):
        dialog = window._modal
        dialog._scope_cards["all"].clicked.emit()
        app.processEvents()
        dialog._row_widgets[0]["end"].setValue(3)
        dialog._add_range()
        dialog._row_widgets[1]["end"].setValue(6)
        dialog._add_range()
        settle(app, 500)
        window.grab().save(str(output_dir / "dialog-split.png"))
        print("saved dialog-split.png")
        dialog._try_close()
        wait_until(app, lambda: window._modal is None, 5.0)
        settle(app, 150)

    window._nav_convert.click()
    if wait_until(app, lambda: window._modal is not None, 5.0):
        settle(app, 500)
        window.grab().save(str(output_dir / "dialog-convert.png"))
        print("saved dialog-convert.png")
        window._modal._try_close()
        wait_until(app, lambda: window._modal is None, 5.0)
        settle(app, 150)

    print(
        "done:",
        window.board.page_count,
        "pages,",
        window.board.selected_count,
        "selected",
    )
    window._shutdown()
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
