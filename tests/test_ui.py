"""Offscreen UI flow tests for the PDF workbench."""

from __future__ import annotations

import os
import shutil
import time
import uuid
from pathlib import Path

import pymupdf
import pytest
from PySide6.QtCore import QElapsedTimer, QMimeData, QPointF, QSettings, Qt, QThread, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QProgressBar, QPushButton

from pdf_workbench.constants import PAGE_IDS_MIME
from pdf_workbench.core.engine import PdfEngine
from pdf_workbench.ui.import_progress import ImportProgressDialog
from pdf_workbench.ui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[1]
UI_TEST_BASE = ROOT / ".uitest"


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance() or QApplication([])
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    return app


@pytest.fixture()
def env(qapp):
    UI_TEST_BASE.mkdir(exist_ok=True)
    base = UI_TEST_BASE / uuid.uuid4().hex
    base.mkdir()
    settings_dir = base / "settings"
    settings_dir.mkdir()
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(settings_dir))
    engine = PdfEngine(cache_dir=base / "cache")
    files_dir = base / "files"
    files_dir.mkdir()
    yield base, engine, files_dir
    shutil.rmtree(base, ignore_errors=True)


@pytest.fixture()
def window(qapp, env):
    base, engine, _files_dir = env
    win = MainWindow(engine)
    win.resize(1400, 900)
    win.show()
    qapp.processEvents()
    yield win
    if win._modal is not None:
        win._modal.dismiss()
        qapp.processEvents()
    win._shutdown()
    win.close()
    qapp.processEvents()


def wait_until(app, predicate, timeout=30.0) -> bool:
    clock = QElapsedTimer()
    clock.start()
    while True:
        app.processEvents()
        if predicate():
            app.processEvents()
            return True
        if clock.elapsed() > timeout * 1000:
            return False
        QThread.msleep(15)


def settle(app, ms=120) -> None:
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        app.processEvents()
        QThread.msleep(10)
    app.processEvents()


def make_pdf(path: Path, pages: int) -> None:
    doc = pymupdf.open()
    for index in range(pages):
        page = doc.new_page(width=300, height=420)
        page.insert_text((30, 60), f"{path.stem} page {index + 1}", fontsize=14)
    doc.save(path)
    doc.close()


def import_files(app, win: MainWindow, paths: list[Path]) -> None:
    win._enqueue_imports([str(path) for path in paths])
    assert wait_until(
        app,
        lambda: win._import_worker is None
        and not win._import_queue
        and win._modal is None,
        40.0,
    )
    assert win.board.thumbnails_pending == 0 or wait_until(
        app, lambda: not win.board.thumbnails_pending, 20.0
    )


def button_with_text(parent, text: str) -> QPushButton:
    matches = [
        button
        for button in parent.findChildren(QPushButton)
        if button.text() == text
    ]
    assert matches, f"no button with text {text!r}"
    return matches[-1]


def test_empty_state_buttons(window, qapp):
    assert window.board.page_count == 0
    assert window._stack.currentIndex() == 0
    assert not window._export_button.isEnabled()
    assert not window._nav_rotate.isEnabled()
    assert not window._nav_delete.isEnabled()
    assert not window._nav_compress.isEnabled()
    assert not window._nav_crop.isEnabled()
    assert not window._nav_split.isEnabled()
    assert not window._nav_convert.isEnabled()
    assert not window._clear_title.isEnabled()
    assert not window._select_all_button.isEnabled()
    assert window._add_button.isEnabled()
    assert window._empty_choose.isEnabled()
    assert not window._selection_bar.isVisible()
    assert window._status_label.text().startswith("等待添加文件")
    assert window._status_count.text() == "0 页 · PDF 工作台"
    # The popup path is disabled, so triggering it should be harmless.
    window._nav_rotate.click()
    window._rotate_action()
    assert window.board.page_count == 0


def test_import_select_rotate_and_delete_flow(window, qapp, env):
    base, engine, files = env
    first = files / "first.pdf"
    second = files / "second.pdf"
    make_pdf(first, 2)
    make_pdf(second, 1)

    import_files(qapp, window, [first, second])
    assert window.board.page_count == 3
    assert window._stack.currentIndex() == 1
    assert window._status_count.text() == "3 页 · PDF 工作台"
    assert window._export_button.isEnabled()
    assert window._nav_rotate.isEnabled()
    assert window._nav_delete.isEnabled() is False
    assert window._nav_compress.isEnabled()
    assert window._nav_crop.isEnabled()
    assert window._nav_split.isEnabled()
    assert window._nav_convert.isEnabled()
    assert window._page_subtitle.text() == "共 3 页 · 已选 0 页 · 来自 2 个文件"
    assert window._select_all_button.text() == "全选"
    assert window._select_all_button.isEnabled()

    items = window.board.pages
    assert [item.source_page_number for item in items] == [1, 2, 1]
    assert [item.original_name for item in items] == ["first.pdf", "first.pdf", "second.pdf"]

    window.board.set_selected_uids([items[0].uid, items[2].uid])
    qapp.processEvents()
    assert window.board.selected_count == 2
    assert window._selection_bar.isVisible()
    assert window._selection_count.text() == "已选 2 页"
    assert window._nav_delete.isEnabled()
    assert window._page_subtitle.text() == "共 3 页 · 已选 2 页 · 来自 2 个文件"
    assert window._select_all_button.text() == "全选"

    window.board.select_all()
    qapp.processEvents()
    assert window._select_all_button.text() == "取消全选"
    window._select_all_clicked()
    assert window.board.selected_count == 0
    assert window._select_all_button.text() == "全选"
    assert window._selection_bar.isVisible() is False

    # Rotate with a selection only touches those pages.
    window.board.set_selected_uids([items[0].uid])
    window._rotate_action()
    qapp.processEvents()
    assert window.board.pages[0].rotation == 90
    assert window.board.pages[1].rotation == 0
    assert window._status_label.text() == "已旋转 1 个页面"
    assert window.board.selected_count == 1

    # With no selection, rotating applies to every page and keeps the pool unselected.
    window.board.clear_selection()
    window._rotate_action()
    qapp.processEvents()
    assert [item.rotation for item in window.board.pages] == [180, 90, 90]
    assert window.board.selected_count == 0

    # Delete goes through the in-window confirmation modal.
    window.board.set_selected_uids([items[1].uid])
    window._confirm_delete_selected()
    qapp.processEvents()
    assert window._modal is not None
    dialog = window._modal
    assert dialog.card.findChildren(type(window._status_label))
    remove = button_with_text(dialog, "移除所选页面")
    remove.click()
    assert wait_until(qapp, lambda: window._modal is None, 3.0)
    assert window.board.page_count == 2
    assert [item.original_name for item in window.board.pages] == ["first.pdf", "second.pdf"]
    assert window.board.selected_count == 0
    assert window._status_label.text() == "已移除 1 个页面"

    # The modal lock is released again after the dialog closes.
    assert window.centralWidget().isEnabled() is True
    assert window._export_button.isEnabled()


def test_modal_escape_and_shell_lock(window, qapp, env):
    base, engine, files = env
    sample = files / "sample.pdf"
    make_pdf(sample, 1)
    import_files(qapp, window, [sample])

    window._open_export_dialog("export")
    qapp.processEvents()
    dialog = window._modal
    assert dialog is not None
    assert window.centralWidget().isEnabled() is False
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert wait_until(qapp, lambda: window._modal is None, 3.0)
    assert window.centralWidget().isEnabled() is True
    assert window._export_button.isEnabled()

    # Invalid filename is rejected inline without closing the dialog.
    window._open_export_dialog("export")
    qapp.processEvents()
    dialog = window._modal
    assert dialog is not None
    dialog._name_field.set_text("bad:name")
    dialog._confirm_button.click()
    qapp.processEvents()
    assert dialog._error_label.isVisible()
    assert "文件名不能包含" in dialog._error_label.text()
    assert window._modal is dialog
    dialog.dismiss()
    assert wait_until(qapp, lambda: window._modal is None, 3.0)


def test_export_dialog_defaults_and_real_export(window, qapp, env):
    base, engine, files = env
    first = files / "export-source.pdf"
    second = files / "other.pdf"
    make_pdf(first, 2)
    make_pdf(second, 1)
    import_files(qapp, window, [first, second])

    items = window.board.pages
    window.board.set_selected_uids([items[0].uid, items[2].uid])
    qapp.processEvents()

    window._open_export_dialog("export")
    qapp.processEvents()
    dialog = window._modal
    assert dialog is not None
    assert dialog._scope == "selected"
    assert dialog._preset == "lossless"
    assert dialog._name_field.text().startswith("PDF工作台_")

    out_dir = base / "output"
    out_dir.mkdir()
    dialog._folder_field.set_text(str(out_dir))
    dialog._name_field.set_text("ui-export")
    dialog._confirm_button.click()
    assert wait_until(
        qapp,
        lambda: dialog._result is not None and not dialog._busy,
        40.0,
    )
    output = out_dir / "ui-export.pdf"
    assert output.exists()
    assert dialog._result.path == str(output)
    assert dialog._result.page_count == 2
    assert dialog._result.preset == "lossless"
    doc = pymupdf.open(output)
    assert doc.page_count == 2
    doc.close()
    assert window._status_label.text().startswith("已导出 ui-export.pdf")

    done = button_with_text(dialog, "完成")
    done.click()
    assert wait_until(qapp, lambda: window._modal is None, 3.0)
    assert window.centralWidget().isEnabled() is True

    # With nothing selected, scope falls back to all pages.
    window.board.clear_selection()
    window._open_export_dialog("export")
    qapp.processEvents()
    dialog = window._modal
    assert dialog._scope == "all"
    assert dialog._scope_cards["selected"].isEnabled() is False
    dialog.dismiss()
    assert wait_until(qapp, lambda: window._modal is None, 3.0)


def test_compress_dialog_defaults_and_real_compress(window, qapp, env):
    base, engine, files = env
    sample = files / "compress-source.pdf"
    make_pdf(sample, 2)
    import_files(qapp, window, [sample])

    window.board.set_selected_uids([window.board.pages[0].uid])
    qapp.processEvents()

    window._open_export_dialog("compress")
    qapp.processEvents()
    dialog = window._modal
    assert dialog is not None
    assert dialog._scope == "selected"
    assert dialog._preset == "recommended"
    assert dialog._name_field.text().endswith("_压缩")

    out_dir = base / "compressed"
    out_dir.mkdir()
    dialog._folder_field.set_text(str(out_dir))
    dialog._name_field.set_text("ui-compress")
    dialog._confirm_button.click()
    assert wait_until(
        qapp,
        lambda: dialog._result is not None and not dialog._busy,
        40.0,
    )
    output = out_dir / "ui-compress.pdf"
    assert output.exists()
    assert dialog._result.preset == "recommended"
    assert dialog._result.page_count == 1
    doc = pymupdf.open(output)
    assert doc.page_count == 1
    doc.close()
    assert window._status_label.text().startswith("已压缩 ui-compress.pdf")
    dialog.dismiss()
    assert wait_until(qapp, lambda: window._modal is None, 3.0)

    # Source pages are untouched by export/compress.
    assert window.board.page_count == 2
    assert window.board.selected_count == 1
    assert pymupdf.open(sample).page_count == 2


def test_internal_drop_moves_page_after_target_card(window, qapp, env):
    base, engine, files = env
    sample = files / "order.pdf"
    make_pdf(sample, 4)
    import_files(qapp, window, [sample])
    settle(qapp)
    board = window.board
    items = board.pages

    target = board._cards[items[2].uid].geometry()
    # Keep the QMimeData alive for the lifetime of the synthetic event.
    mime = _page_mime(items[0].uid)
    drop = QDropEvent(
        QPointF(target.center().x() + 12, target.center().y()),
        Qt.DropAction.MoveAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    board.start_drag(items[0].uid)
    board.dropEvent(drop)
    qapp.processEvents()

    # Dragging the first page onto the right half of the third card puts it
    # after that card: A B C D -> B C A D.
    assert [item.uid for item in board.pages] == [
        items[1].uid,
        items[2].uid,
        items[0].uid,
        items[3].uid,
    ]
    assert board._drag_uid is None
    # Selection follows the underlying page identity, not its slot number.
    assert [item.uid for item in board.selected_items()] == []


def test_window_imports_pdf_dropped_from_explorer(window, qapp, env):
    base, engine, files = env
    sample = files / "dropped.pdf"
    make_pdf(sample, 2)

    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(sample))])
    drop = QDropEvent(
        QPointF(40, 40),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    window.dropEvent(drop)
    assert wait_until(
        qapp,
        lambda: window._import_worker is None and not window._import_queue,
        40.0,
    )
    assert window.board.page_count == 2
    assert [item.original_name for item in window.board.pages] == [
        "dropped.pdf",
        "dropped.pdf",
    ]


def _page_mime(uid: str) -> QMimeData:
    mime = QMimeData()
    mime.setData(PAGE_IDS_MIME, uid.encode("utf-8"))
    return mime


def test_crop_dialog_updates_selected_pages(window, qapp, env):
    base, engine, files = env
    make_pdf(files / "first.pdf", 2)
    make_pdf(files / "second.pdf", 1)
    import_files(qapp, window, [files / "first.pdf", files / "second.pdf"])
    window.resize(1283, 780)
    qapp.processEvents()

    items = window.board.pages
    window.board.set_selected_uids([items[0].uid, items[2].uid])
    qapp.processEvents()
    window._nav_crop.click()
    qapp.processEvents()
    dialog = window._modal
    assert dialog is not None
    assert type(dialog).__name__ == "CropDialog"
    assert dialog._scope == "selected"
    assert [item.uid for item in dialog._targets] == [items[0].uid, items[2].uid]
    assert dialog.card.height() <= window.height() - 56 + 1

    # The scope segment switches the preview to every page and back.
    dialog._scope_control.set_current(1, emit=True)
    qapp.processEvents()
    assert dialog._scope == "all"
    assert len(dialog._targets) == 3
    dialog._scope_control.set_current(0, emit=True)
    qapp.processEvents()
    assert dialog._scope == "selected"
    assert len(dialog._targets) == 2

    # Enter the same 10 mm margins on all sides for the selected pages.
    for key in ("top", "bottom", "left", "right"):
        dialog._fields[key].edit.setText("10.0")
        qapp.processEvents()
    assert not dialog._error_label.isVisible()
    button_with_text(dialog, "应用裁剪").click()
    assert wait_until(qapp, lambda: window._modal is None, 3.0)

    pages = window.board.pages
    assert pages[1].crop is None  # the unselected page was not touched
    assert pages[0].crop is not None and pages[2].crop is not None
    assert pages[0].crop == pytest.approx(pages[2].crop)
    width, height = engine.page_size_pt(pages[0])
    assert (width, height) == pytest.approx((243.3, 363.3), abs=0.8)
    assert window._status_label.text() == "已裁剪 2 个页面"
    assert window.board.page_count == 3
    assert window.board.selected_count == 2
    assert window.centralWidget().isEnabled() is True


def test_split_dialog_numeric_ranges_chunks_and_real_split(window, qapp, env):
    base, engine, files = env
    source = files / "split.pdf"
    make_pdf(source, 5)
    import_files(qapp, window, [source])
    window.resize(1283, 780)
    qapp.processEvents()
    window.board.select_all()
    qapp.processEvents()

    window._nav_split.click()
    qapp.processEvents()
    dialog = window._modal
    assert dialog is not None
    assert type(dialog).__name__ == "SplitDialog"
    assert dialog._scope == "selected"
    assert dialog._mode == "ranges"
    assert dialog._rows == [[1, 5]]
    assert dialog._preview_title.text() == "将生成 1 个 PDF"
    assert dialog.card.height() <= window.height() - 56 + 1

    # Shrinking the first range leaves page 4-5 uncovered and shows the error.
    dialog._row_widgets[0]["end"].setValue(3)
    qapp.processEvents()
    assert dialog._rows == [[1, 3]]
    assert dialog._preview_title.text() == "范围需要调整"
    assert "4-5" in dialog._preview_error.text()

    # Adding a range fills the first uncovered run: 4-5.
    dialog._add_range()
    qapp.processEvents()
    assert dialog._rows == [[1, 3], [4, 5]]
    assert dialog._preview_title.text() == "将生成 2 个 PDF"

    # An overlapping range is reported before anything is written.
    dialog._row_widgets[1]["start"].setValue(3)
    qapp.processEvents()
    assert "重叠" in dialog._preview_error.text()
    dialog._row_widgets[1]["start"].setValue(4)
    qapp.processEvents()
    assert dialog._preview_title.text() == "将生成 2 个 PDF"

    # Chunk mode groups the current order into 2 / 2 / 1 pages.
    dialog._mode_control.set_current(1, emit=True)
    qapp.processEvents()
    dialog._chunk_spin.setValue(2)
    qapp.processEvents()
    assert dialog._preview_title.text() == "将生成 3 个 PDF"

    edit = dialog._prefix_field.edit
    edit.setFocus()
    edit.selectAll()
    QTest.keyClicks(edit, "split-test")
    qapp.processEvents()

    out_dir = base / "split-out"
    out_dir.mkdir()
    dialog._folder_field.set_text(str(out_dir))
    dialog._confirm_button.click()
    assert wait_until(
        qapp,
        lambda: dialog._worker is None and not dialog._busy,
        40.0,
    )
    assert dialog._active is True
    outputs = sorted(out_dir.glob("*.pdf"))
    assert [path.name for path in outputs] == [
        "split-test_第1-2页.pdf",
        "split-test_第3-4页.pdf",
        "split-test_第5页.pdf",
    ]
    page_counts = []
    for path in outputs:
        with pymupdf.open(path) as doc:
            page_counts.append(doc.page_count)
    assert page_counts == [2, 2, 1]
    assert window._status_label.text() == "已拆分为 3 个 PDF · 共 5 页"
    assert window.board.page_count == 5
    assert window.board.selected_count == 5
    with pymupdf.open(source) as doc:
        assert doc.page_count == 5

    button_with_text(dialog, "完成").click()
    assert wait_until(qapp, lambda: window._modal is None, 3.0)


def test_convert_dialog_formats_scope_and_real_conversion(window, qapp, env):
    from PIL import Image
    from pptx import Presentation

    base, engine, files = env
    make_pdf(files / "first.pdf", 2)
    make_pdf(files / "second.pdf", 1)
    import_files(qapp, window, [files / "first.pdf", files / "second.pdf"])
    window.resize(1283, 780)
    qapp.processEvents()

    items = window.board.pages
    window.board.set_selected_uids([items[0].uid, items[2].uid])
    qapp.processEvents()
    window._nav_convert.click()
    qapp.processEvents()
    dialog = window._modal
    assert dialog is not None
    assert type(dialog).__name__ == "ConvertDialog"
    assert dialog._scope == "selected"
    assert dialog._format == "docx"
    assert dialog._suffix() == ".docx"
    assert dialog._name_field.text() == "转换结果"
    assert "Word" in dialog._hint_label.text()
    assert "2 页" in dialog._hint_label.text()
    assert dialog.card.height() <= window.height() - 56 + 1

    # Scope cards switch the preview count.
    dialog._scope_cards["all"].clicked.emit()
    qapp.processEvents()
    assert dialog._scope == "all"
    assert "3 页" in dialog._hint_label.text()
    dialog._scope_cards["selected"].clicked.emit()
    qapp.processEvents()
    assert dialog._scope == "selected"

    # Image format, JPG type and a lower DPI can be selected independently.
    dialog._rows["image"]["radio"].click()
    qapp.processEvents()
    assert dialog._format == "image"
    assert dialog._suffix() == ".png"
    assert "PNG" in dialog._hint_label.text()
    dialog._rows["image"]["controls"]["type_segment"].set_current(1, emit=True)
    dialog._rows["image"]["controls"]["dpi_segment"].set_current(0, emit=True)
    qapp.processEvents()
    assert dialog._suffix() == ".jpg"
    assert dialog._dpi() == 150
    assert dialog._dpi_values["docx"] == 150  # per-format settings are kept

    # Invalid names are refused inline and the dialog stays open.
    dialog._name_field.set_text("bad:name")
    dialog._confirm_button.click()
    qapp.processEvents()
    assert dialog._error_label.isVisible()
    assert "文件名不能包含" in dialog._error_label.text()
    assert dialog._worker is None
    assert window._modal is dialog

    out_dir = base / "convert-out"
    out_dir.mkdir()
    dialog._folder_field.set_text(str(out_dir))
    dialog._name_field.set_text("convert-test")
    dialog._confirm_button.click()
    assert wait_until(
        qapp,
        lambda: dialog._worker is None and not dialog._busy,
        40.0,
    )
    images = sorted(out_dir.glob("*.jpg"))
    assert [path.name for path in images] == ["convert-test_01.jpg", "convert-test_02.jpg"]
    with Image.open(images[0]) as image:
        assert image.width == pytest.approx(625, abs=2)
        assert image.height == pytest.approx(875, abs=2)
    assert window._status_label.text().startswith("已转换 2 个 JPG 文件 · 2 页")
    assert window.board.page_count == 3
    assert window.board.selected_count == 2
    button_with_text(dialog, "完成").click()
    assert wait_until(qapp, lambda: window._modal is None, 3.0)

    # A second pass: every page -> one image-based PowerPoint presentation.
    window._nav_convert.click()
    qapp.processEvents()
    dialog = window._modal
    assert dialog is not None
    dialog._rows["pptx"]["radio"].click()
    dialog._scope_cards["all"].clicked.emit()
    qapp.processEvents()
    assert dialog._format == "pptx"
    assert dialog._suffix() == ".pptx"
    slides_path = out_dir / "slides.pptx"
    dialog._folder_field.set_text(str(out_dir))
    dialog._name_field.set_text("slides")
    dialog._confirm_button.click()
    assert wait_until(
        qapp,
        lambda: dialog._worker is None and not dialog._busy,
        40.0,
    )
    assert slides_path.exists()
    assert len(Presentation(slides_path).slides) == 3
    assert window._status_label.text().startswith("已转换 slides.pptx · 3 页")
    button_with_text(dialog, "完成").click()
    assert wait_until(qapp, lambda: window._modal is None, 3.0)


def test_import_progress_dialog_values(window, qapp):
    dialog = ImportProgressDialog(window, 4)
    dialog.show_modal()
    qapp.processEvents()
    assert window._modal is dialog
    assert dialog.can_close() is False
    assert window.centralWidget().isEnabled() is False
    bar = dialog.findChild(QProgressBar, "importProgress")
    assert bar is not None

    dialog.set_current(2, 4, "sample.docx", "正在转换为 PDF 页面…")
    assert bar.minimum() == 0 and bar.maximum() == 4 and bar.value() == 2
    assert dialog._count_label.text() == "已完成 2 / 4 个文件"
    assert dialog._file_label.text() == "sample.docx"
    assert dialog._phase_label.text() == "正在转换为 PDF 页面…"

    # A single Office file has no finer-grained progress signal: busy bar.
    dialog.set_current(0, 1, "large.pptx", "正在转换为 PDF 页面…")
    assert bar.minimum() == 0 and bar.maximum() == 0
    assert dialog._count_label.text() == "已完成 0 / 1 个文件"

    dialog.set_progress(4, 4)
    assert bar.maximum() == 4 and bar.value() == 4
    dialog._try_close()
    qapp.processEvents()
    assert window._modal is dialog
    dialog.dismiss()
    assert wait_until(qapp, lambda: window._modal is None, 3.0)
    assert window.centralWidget().isEnabled() is True


def test_file_import_shows_blocking_progress_until_done(window, qapp, env):
    base, engine, files = env
    first = files / "import-first.pdf"
    second = files / "import-second.pdf"
    make_pdf(first, 2)
    make_pdf(second, 1)

    window._enqueue_imports([str(first), str(second)])
    # No event loop was run yet, so the queued worker signals cannot have
    # completed the import: the blocking progress card must already be up.
    dialog = window._modal
    assert isinstance(dialog, ImportProgressDialog)
    assert window._import_progress is dialog
    assert window.centralWidget().isEnabled() is False
    assert window._export_button.isEnabled() is False

    # Escape, close-button clicks and scrim clicks cannot dismiss it.
    dialog._try_close()
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    qapp.processEvents()
    assert window._modal is dialog

    # Other actions are refused while the progress card is open.
    window._enqueue_imports([str(first)])
    assert window._modal is dialog
    window._open_export_dialog("export")
    assert window._modal is dialog

    assert wait_until(
        qapp,
        lambda: window._import_worker is None
        and not window._import_queue
        and window._modal is None,
        40.0,
    )
    assert window._import_progress is None
    assert window.centralWidget().isEnabled() is True
    assert window._export_button.isEnabled() is True
    assert window._import_total == 2
    assert window._import_completed == 2
    assert window.board.page_count == 3
    assert [item.original_name for item in window.board.pages] == [
        "import-first.pdf",
        "import-first.pdf",
        "import-second.pdf",
    ]


def test_page_preview_opens_zooms_and_pages(window, qapp, env):
    base, engine, files = env
    first = files / "preview-first.pdf"
    second = files / "preview-second.pdf"
    make_pdf(first, 2)
    make_pdf(second, 1)
    import_files(qapp, window, [first, second])
    items = window.board.pages
    window.board.set_selected_uids([items[0].uid, items[2].uid])
    qapp.processEvents()

    window._bar_preview.click()
    qapp.processEvents()
    dialog = window._modal
    assert dialog is not None
    assert type(dialog).__name__ == "PreviewDialog"
    assert window.centralWidget().isEnabled() is False
    assert not dialog._original.isNull()
    assert dialog._page_label.text() == "第 1 页 / 共 2 页"
    assert dialog._source_label.text() == "preview-first.pdf · 原文件第 1 页"
    assert dialog._fit_mode is True
    assert dialog._prev_button.isEnabled() is False
    assert dialog._next_button.isEnabled() is True
    fit_zoom = dialog._zoom

    dialog._zoom_in()
    qapp.processEvents()
    assert dialog._fit_mode is False
    assert dialog._zoom > fit_zoom
    dialog._actual_zoom()
    qapp.processEvents()
    assert dialog._zoom == pytest.approx(1.0)
    assert dialog._zoom_label.text() == "100%"
    dialog._fit_zoom()
    qapp.processEvents()
    assert dialog._fit_mode is True

    dialog._go(1)
    qapp.processEvents()
    assert dialog._page_label.text() == "第 2 页 / 共 2 页"
    assert dialog._source_label.text() == "preview-second.pdf · 原文件第 1 页"
    assert dialog._prev_button.isEnabled() is True
    assert dialog._next_button.isEnabled() is False

    # Zooming in, then paging, keeps the zoom level on the next page.
    dialog._zoom_in()
    qapp.processEvents()
    zoomed = dialog._zoom
    assert dialog._fit_mode is False
    dialog._go(-1)
    qapp.processEvents()
    assert dialog._page_label.text() == "第 1 页 / 共 2 页"
    assert dialog._fit_mode is False
    assert dialog._zoom == pytest.approx(zoomed)
    dialog._go(1)
    qapp.processEvents()
    assert dialog._page_label.text() == "第 2 页 / 共 2 页"
    assert dialog._zoom == pytest.approx(zoomed)
    QTest.keyClick(dialog, Qt.Key.Key_Left)
    qapp.processEvents()
    assert dialog._page_label.text() == "第 1 页 / 共 2 页"

    # On a shorter screen the preview card keeps fitting inside the host.
    window.resize(1283, 780)
    qapp.processEvents()
    settle(qapp, 120)
    assert dialog.card.height() <= window.height() - 56 + 1
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert wait_until(qapp, lambda: window._modal is None, 3.0)
    assert window.centralWidget().isEnabled() is True

    # Double-clicking a card opens the same preview for that single page.
    window.board.clear_selection()
    qapp.processEvents()
    card = window.board._cards[items[1].uid]
    QTest.mouseDClick(card, Qt.MouseButton.LeftButton)
    assert wait_until(qapp, lambda: window._modal is not None, 3.0)
    dialog = window._modal
    assert type(dialog).__name__ == "PreviewDialog"
    assert dialog._page_label.text() == "第 1 页 / 共 1 页"
    assert dialog._source_label.text() == "preview-first.pdf · 原文件第 2 页"
    dialog._try_close()
    assert wait_until(qapp, lambda: window._modal is None, 3.0)
