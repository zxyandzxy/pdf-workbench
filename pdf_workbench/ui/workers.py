"""Background workers for imports, exports and page thumbnails."""

from __future__ import annotations

import queue
from dataclasses import replace

from PySide6.QtCore import QThread, Signal

from ..core.engine import EngineError, PdfEngine
from ..models import BatchResult, ExportResult, ImportResult, PageItem


class ThumbnailLoader(QThread):
    """Render page thumbnails one at a time, never blocking the UI thread."""

    ready = Signal(str, bytes)

    def __init__(self, engine: PdfEngine, parent=None) -> None:
        super().__init__(parent)
        self._engine = engine
        self._queue: queue.Queue[PageItem | None] = queue.Queue()

    def request(self, item: PageItem) -> None:
        if not self.isRunning():
            return
        try:
            self._queue.put_nowait(replace(item))
        except Exception:
            pass

    def run(self) -> None:  # noqa: D401
        while True:
            item = self._queue.get()
            if item is None:
                break
            try:
                png = self._engine.render_thumbnail(item)
            except Exception:
                png = b""
            self.ready.emit(item.uid, png)

    def stop(self) -> None:
        self._queue.put(None)
        if self.isRunning():
            self.wait(3000)


class ImportWorker(QThread):
    """Import files in order and report progress per file."""

    fileImported = Signal(object)  # ImportResult
    fileFailed = Signal(str, str)  # path, message
    progress = Signal(int, int)  # index (0-based), total
    finishedAll = Signal(int, int)  # ok files, failed files

    def __init__(self, engine: PdfEngine, paths: list[str], parent=None) -> None:
        super().__init__(parent)
        self._engine = engine
        self._paths = list(paths)

    def run(self) -> None:  # noqa: D401
        ok = 0
        failed = 0
        total = len(self._paths)
        for index, path in enumerate(self._paths):
            if self.isInterruptionRequested():
                break
            self.progress.emit(index, total)
            try:
                result: ImportResult = self._engine.import_file(path)
            except EngineError as exc:
                self.fileFailed.emit(path, str(exc))
                failed += 1
            except Exception as exc:  # keep the batch alive
                self.fileFailed.emit(path, f"处理文件时出错：{exc}")
                failed += 1
            else:
                self.fileImported.emit(result)
                ok += 1
        self.finishedAll.emit(ok, failed)


class ExportWorker(QThread):
    """Save the current page pool into one PDF."""

    succeeded = Signal(object)  # ExportResult
    failed = Signal(str)

    def __init__(
        self,
        engine: PdfEngine,
        items: list[PageItem],
        output_path: str,
        preset: str,
        protected_paths: tuple[str, ...] = (),
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._engine = engine
        self._items = [replace(item) for item in items]
        self._output_path = output_path
        self._preset = preset
        self._protected_paths = protected_paths

    def run(self) -> None:  # noqa: D401
        try:
            result: ExportResult = self._engine.export_pdf(
                self._items,
                self._output_path,
                self._preset,
                protected_paths=self._protected_paths,
            )
        except EngineError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"导出时出错：{exc}")
        else:
            self.succeeded.emit(result)


class SplitWorker(QThread):
    """Write one PDF per validated page range."""

    succeeded = Signal(object)  # BatchResult
    failed = Signal(str)

    def __init__(
        self,
        engine: PdfEngine,
        groups: list[tuple[str, list[PageItem]]],
        output_dir: str,
        filename_prefix: str,
        protected_paths: tuple[str, ...] = (),
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._engine = engine
        self._groups = [
            (label, [replace(item) for item in items]) for label, items in groups
        ]
        self._output_dir = output_dir
        self._filename_prefix = filename_prefix
        self._protected_paths = protected_paths

    def run(self) -> None:  # noqa: D401
        try:
            result: BatchResult = self._engine.split_pdf(
                self._groups,
                self._output_dir,
                self._filename_prefix,
                protected_paths=self._protected_paths,
            )
        except EngineError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"拆分时出错：{exc}")
        else:
            self.succeeded.emit(result)


class ConvertWorker(QThread):
    """Export pages as images, a Word document or a slide deck."""

    succeeded = Signal(object)  # BatchResult
    failed = Signal(str)

    def __init__(
        self,
        engine: PdfEngine,
        items: list[PageItem],
        output_format: str,
        dpi: int,
        output_dir: str,
        base_name: str,
        protected_paths: tuple[str, ...] = (),
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._engine = engine
        self._items = [replace(item) for item in items]
        self._output_format = output_format
        self._dpi = dpi
        self._output_dir = output_dir
        self._base_name = base_name
        self._protected_paths = protected_paths

    def run(self) -> None:  # noqa: D401
        try:
            result: BatchResult = self._engine.convert_pages(
                self._items,
                self._output_format,
                self._dpi,
                self._output_dir,
                self._base_name,
                protected_paths=self._protected_paths,
            )
        except EngineError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"转换时出错：{exc}")
        else:
            self.succeeded.emit(result)
