"""The local PDF processing engine.

Everything here is independent from Qt: files in, files and PNG bytes out.  It
runs comfortably on a worker thread and is exercised directly by the tests.
"""

from __future__ import annotations

import hashlib
import io
import math
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from dataclasses import replace
from pathlib import Path
from typing import Iterable, Sequence

import pymupdf
from PIL import Image, ImageOps, ImageSequence

from ..constants import (
    IMAGE_EXTENSIONS,
    OFFICE_EXTENSIONS,
    PDF_EXTENSIONS,
    SUPPORTED_EXTENSIONS,
)
from ..models import BatchResult, ExportResult, ImportResult, OutputFile, PageItem

# Human readable presets.  "lossless" only optimises the PDF structure; the
# other two recompress images and are therefore allowed to change their DPI.
PRESETS: dict[str, dict] = {
    "lossless": {
        "label": "无损",
        "description": "只清理冗余数据\n不降低图片质量",
        "hint": "“无损”不降低图片分辨率；推荐和强压缩会降低清晰度以换取更小体积。",
    },
    "recommended": {
        "label": "推荐",
        "description": "压缩图片体积\n适合大多数 PDF",
        "hint": "压缩图片至约 150 DPI，画质与体积较均衡。",
        "image_options": {
            "dpi_threshold": 200,
            "dpi_target": 150,
            "quality": 82,
        },
    },
    "strong": {
        "label": "强压缩",
        "description": "更小文件体积\n图片清晰度降低",
        "hint": "图片将压缩至约 96 DPI，文件更小，细节也会变模糊。",
        "image_options": {
            "dpi_threshold": 150,
            "dpi_target": 96,
            "quality": 58,
        },
    },
}

PRESET_ORDER = ("lossless", "recommended", "strong")

# Format conversion targets.  Image formats produce one file per page; the
# Word and PowerPoint targets put every page on its own page/slide as an image.
CONVERT_FORMATS: dict[str, dict] = {
    "png": {
        "label": "图片",
        "description": "每页导出一张图片：PNG 无损、JPG 体积更小。",
    },
    "jpg": {
        "label": "图片",
        "description": "每页导出一张图片：PNG 无损、JPG 体积更小。",
    },
    "docx": {
        "label": "Word（图片版）",
        "description": "每页作为一张图片放入 DOCX，保留原页面尺寸；文字不可编辑。",
    },
    "pptx": {
        "label": "PPT（图片版）",
        "description": "每页作为一张图片放入一页幻灯片，按 16:9 居中显示；文字不可编辑。",
    },
}
CONVERT_DPI_OPTIONS = (150, 300)
DOCX_DPI_DEFAULT = 150
PPTX_DPI_DEFAULT = 150
IMAGE_DPI_DEFAULT = 300

INVALID_NAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
RESERVED_NAMES = {
    "con",
    "prn",
    "aux",
    "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}
_SPLIT_LABEL_RE = re.compile(r"^[0-9]+(?:-[0-9]+)?(?:,[0-9]+(?:-[0-9]+)?)*$")


def validate_output_stem(name: str) -> str:
    """Validate a user supplied file name (without suffix) for Windows."""
    stem = name.strip()
    if not stem:
        raise EngineError("请输入文件名。")
    if INVALID_NAME_CHARS.search(stem):
        raise EngineError('文件名不能包含 < > : " / \\ | ? * 等字符。')
    if stem.endswith(".") or stem.endswith(" "):
        raise EngineError("文件名不能以空格或句点结尾。")
    if stem.split(".")[0].lower() in RESERVED_NAMES:
        raise EngineError("这个文件名是 Windows 保留名称，请换一个。")
    return stem


def page_numbers_label(numbers: Sequence[int]) -> str:
    """Compress page numbers into ``1-3,7`` style file-name labels."""
    values = sorted({int(n) for n in numbers})
    if not values:
        return ""
    parts: list[str] = []
    start = previous = values[0]
    for value in values[1:]:
        if value == previous + 1:
            previous = value
            continue
        parts.append(str(start) if start == previous else f"{start}-{previous}")
        start = previous = value
    parts.append(str(start) if start == previous else f"{start}-{previous}")
    return ",".join(parts)

# LibreOffice export filters per document family.  Plain "pdf" also works in
# recent versions, but naming the filter explicitly is more predictable.
_LO_FILTER_BY_EXT = {
    ".doc": "pdf:writer_pdf_Export",
    ".docx": "pdf:writer_pdf_Export",
    ".odt": "pdf:writer_pdf_Export",
    ".rtf": "pdf:writer_pdf_Export",
    ".txt": "pdf:writer_pdf_Export",
    ".xls": "pdf:calc_pdf_Export",
    ".xlsx": "pdf:calc_pdf_Export",
    ".ods": "pdf:calc_pdf_Export",
    ".ppt": "pdf:impress_pdf_Export",
    ".pptx": "pdf:impress_pdf_Export",
    ".odp": "pdf:impress_pdf_Export",
}


def _hidden_startupinfo() -> subprocess.STARTUPINFO | None:
    """Hide the helper console window without CREATE_NO_WINDOW.

    LibreOffice's soffice.com launcher fails to initialise when started with
    CREATE_NO_WINDOW on Windows (0xC0000142); a hidden STARTUPINFO works.
    """
    if os.name != "nt":
        return None
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = 0  # SW_HIDE
    return info


class EngineError(Exception):
    """An error whose message is safe and helpful to show in the interface."""


def default_cache_dir() -> Path:
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / "PDFWorkbench" / "cache"
    xdg = os.environ.get("XDG_CACHE_HOME")
    if xdg:
        return Path(xdg) / "pdf-workbench"
    return Path.home() / ".cache" / "pdf-workbench"


def _norm(path: str | os.PathLike) -> str:
    return os.path.normcase(os.path.abspath(os.fspath(path)))


def _is_image(path: Path) -> bool:
    return path.suffix.lower() in IMAGE_EXTENSIONS


def _is_office(path: Path) -> bool:
    return path.suffix.lower() in OFFICE_EXTENSIONS


class PdfEngine:
    def __init__(self, cache_dir: str | os.PathLike | None = None, soffice_path: str | None = None):
        self._soffice_path = soffice_path
        self._soffice_checked = False
        self._prepare_cache(cache_dir)

    def _prepare_cache(self, cache_dir: str | os.PathLike | None) -> None:
        """Pick the first usable cache directory.

        An explicit directory (or PDF_WORKBENCH_CACHE) is authoritative and
        raises when unusable.  Otherwise fall back from LOCALAPPDATA to the
        system temp directory and finally the working directory, so the app
        still starts in sandboxes and other restricted environments.
        """
        if cache_dir is not None:
            candidates = [Path(cache_dir)]
        else:
            env_dir = os.environ.get("PDF_WORKBENCH_CACHE")
            if env_dir:
                candidates = [Path(env_dir)]
            else:
                candidates = [
                    default_cache_dir(),
                    Path(tempfile.gettempdir()) / "PDFWorkbench" / "cache",
                    Path.cwd() / ".pdf-workbench-cache",
                    Path.home() / ".pdf-workbench-cache",
                ]
        seen: set[str] = set()
        for candidate in candidates:
            key = _norm(candidate)
            if key in seen:
                continue
            seen.add(key)
            try:
                converted = candidate / "converted"
                tmp = candidate / "tmp"
                converted.mkdir(parents=True, exist_ok=True)
                tmp.mkdir(parents=True, exist_ok=True)
                probe = tmp / f".write-test-{uuid.uuid4().hex}"
                probe.write_bytes(b"")
                probe.unlink()
            except OSError:
                continue
            self.cache_dir = candidate
            self.converted_dir = converted
            self.tmp_dir = tmp
            return
        raise EngineError("无法创建本地缓存目录，请检查磁盘权限或设置 PDF_WORKBENCH_CACHE。")

    # ------------------------------------------------------------------
    # LibreOffice discovery / Office conversion
    # ------------------------------------------------------------------
    def find_soffice(self) -> str | None:
        if self._soffice_checked:
            return self._soffice_path or None
        self._soffice_checked = True
        self._soffice_path = self._discover_soffice()
        if not self._soffice_path:
            self._soffice_checked = False  # allow a retry after installing it
        return self._soffice_path

    @staticmethod
    def _discover_soffice() -> str | None:
        env = os.environ.get("PDF_WORKBENCH_SOFFICE")
        if env and Path(env).is_file():
            return env
        names = ["soffice.com", "soffice.exe", "soffice", "libreoffice"]
        for name in names:
            found = shutil.which(name)
            if found:
                return found
        candidates: list[Path] = []
        if os.name == "nt":
            for base in (
                os.environ.get("ProgramFiles", r"C:\Program Files"),
                os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
            ):
                if base:
                    root = Path(base) / "LibreOffice" / "program"
                    candidates += [root / "soffice.com", root / "soffice.exe"]
        elif os.name == "darwin":
            candidates += [
                Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"),
                Path("/opt/homebrew/bin/soffice"),
            ]
        else:
            candidates += [Path("/usr/bin/soffice"), Path("/usr/bin/libreoffice"), Path("/usr/local/bin/soffice")]
        for candidate in candidates:
            if candidate.is_file():
                return str(candidate)
        return None

    def soffice_version(self) -> str | None:
        soffice = self.find_soffice()
        if not soffice:
            return None
        log_path = self.tmp_dir / f"soffice_version_{uuid.uuid4().hex}.txt"
        try:
            # Redirect to a file instead of PIPE: works in restricted sandboxes
            # where creating subprocess pipes is not allowed.
            with open(log_path, "wb") as log_file:
                subprocess.run(
                    [soffice, "--version"],
                    stdin=subprocess.DEVNULL,
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                    timeout=20,
                    startupinfo=_hidden_startupinfo(),
                )
            text = log_path.read_text(encoding="utf-8", errors="replace").strip().splitlines()
            return text[0] if text else None
        except Exception:
            return None
        finally:
            try:
                log_path.unlink(missing_ok=True)
            except OSError:
                pass

    def _convert_office(self, source: Path) -> Path:
        soffice = self.find_soffice()
        if not soffice:
            raise EngineError(
                "未找到 LibreOffice，无法转换 Office 文档。\n"
                "请安装 LibreOffice 后重试，或在环境变量 PDF_WORKBENCH_SOFFICE 中指定 soffice 可执行文件路径。"
            )
        cache_pdf = self.converted_dir / f"office_{self._cache_key(source)}.pdf"
        if cache_pdf.is_file():
            return cache_pdf

        filter_spec = _LO_FILTER_BY_EXT.get(source.suffix.lower(), "pdf")
        stamp = uuid.uuid4().hex
        out_dir = self.tmp_dir / f"office_src_{stamp}"
        profile_dir = self.tmp_dir / f"office_profile_{stamp}"
        out_dir.mkdir(parents=True, exist_ok=True)
        profile_dir.mkdir(parents=True, exist_ok=True)
        log_path = self.tmp_dir / f"office_log_{stamp}.txt"
        partial = cache_pdf.with_suffix(f".part.{uuid.uuid4().hex}.pdf")
        try:
            cmd = [
                soffice,
                "--headless",
                "--norestore",
                "--nolockcheck",
                "--nodefault",
                f"-env:UserInstallation={profile_dir.resolve().as_uri()}",
                "--convert-to",
                filter_spec,
                "--outdir",
                str(out_dir),
                str(source.resolve()),
            ]
            try:
                with open(log_path, "wb") as log_file:
                    proc = subprocess.run(
                        cmd,
                        stdin=subprocess.DEVNULL,
                        stdout=log_file,
                        stderr=subprocess.STDOUT,
                        timeout=180,
                        startupinfo=_hidden_startupinfo(),
                    )
            except subprocess.TimeoutExpired as exc:
                raise EngineError(f"LibreOffice 转换超时：{source.name}") from exc
            # LibreOffice may choose a different name only in rare cases, so
            # look for any produced PDF before giving up.
            produced = sorted(out_dir.glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)
            if not produced:
                detail = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
                detail = " ".join(detail.split())
                if len(detail) > 240:
                    detail = "…" + detail[-240:]
                message = f"LibreOffice 无法转换“{source.name}”。"
                if detail:
                    message += f"\n{detail}"
                elif proc.returncode:
                    message += f"\nLibreOffice 退出码：{proc.returncode}"
                raise EngineError(message)
            shutil.move(str(produced[0]), str(partial))
            self._verify_pdf(partial, source)
            os.replace(partial, cache_pdf)
            return cache_pdf
        finally:
            shutil.rmtree(out_dir, ignore_errors=True)
            shutil.rmtree(profile_dir, ignore_errors=True)
            try:
                log_path.unlink(missing_ok=True)
            except OSError:
                pass
            if partial.exists():
                try:
                    partial.unlink()
                except OSError:
                    pass

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    def import_file(self, path: str | os.PathLike) -> ImportResult:
        source = Path(path).expanduser()
        if not source.is_file():
            raise EngineError(f"文件不存在或无法读取：{source}")
        ext = source.suffix.lower()
        if ext in PDF_EXTENSIONS:
            return ImportResult(str(source.resolve()), self._build_items(source, source, source.name))
        if ext in IMAGE_EXTENSIONS:
            cache_pdf = self._convert_image(source)
            return ImportResult(str(source.resolve()), self._build_items(cache_pdf, source, source.name))
        if ext in OFFICE_EXTENSIONS:
            cache_pdf = self._convert_office(source)
            return ImportResult(str(source.resolve()), self._build_items(cache_pdf, source, source.name))
        raise EngineError(f"不支持的文件类型：{source.suffix or '未知类型'}\n支持 PDF、Word、Excel、PowerPoint、常见图片等文件。")

    def _build_items(self, pdf_path: Path, original_path: Path, display_name: str) -> list[PageItem]:
        try:
            doc = pymupdf.open(str(pdf_path))
        except Exception as exc:
            raise EngineError(f"无法打开 PDF 文件：{original_path.name}\n{exc}") from exc
        try:
            if doc.needs_pass:
                raise EngineError(f"“{display_name}”受密码保护，当前版本暂不支持打开加密 PDF。")
            page_count = doc.page_count
            if page_count < 1:
                raise EngineError(f"“{display_name}”中没有可显示的页面。")
        finally:
            doc.close()

        source_pdf = str(pdf_path.resolve())
        original = str(original_path.resolve())
        return [
            PageItem(
                uid=uuid.uuid4().hex,
                source_pdf=source_pdf,
                source_page=i,
                original_name=display_name,
                original_path=original,
                source_page_number=i + 1,
            )
            for i in range(page_count)
        ]

    def _cache_key(self, source: Path) -> str:
        stat = source.stat()
        raw = f"v3|{_norm(source)}|{stat.st_size}|{stat.st_mtime_ns}"
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:24]

    def _convert_image(self, source: Path) -> Path:
        cache_pdf = self.converted_dir / f"image_{self._cache_key(source)}.pdf"
        if cache_pdf.is_file():
            return cache_pdf
        partial = cache_pdf.with_suffix(f".{uuid.uuid4().hex}.part.pdf")
        try:
            out = pymupdf.open()
            frames: list[Image.Image] = []
            try:
                with Image.open(source) as im:
                    # Multi-frame TIFFs become one page per frame.
                    if (im.format or "").upper() in {"TIFF", "TIF"} and getattr(im, "n_frames", 1) > 1:
                        for frame in ImageSequence.Iterator(im):
                            frames.append(ImageOps.exif_transpose(frame.copy()))
                    else:
                        frames.append(ImageOps.exif_transpose(im.copy()))
            except Exception as exc:
                raise EngineError(f"无法读取图片：{source.name}\n{exc}") from exc

            for frame in frames:
                self._append_image_page(out, frame, source.suffix.lower())
            if out.page_count < 1:
                raise EngineError(f"图片“{source.name}”中没有可显示的图像。")
            out.save(str(partial), garbage=3, deflate=True)
            out.close()
            self._verify_pdf(partial, source)
            os.replace(partial, cache_pdf)
            return cache_pdf
        finally:
            if partial.exists():
                try:
                    partial.unlink()
                except OSError:
                    pass

    @staticmethod
    def _append_image_page(out: pymupdf.Document, frame: Image.Image, suffix: str) -> None:
        """Add one image frame to ``out`` with a sensible page size."""
        page_w_px, page_h_px = frame.size
        if page_w_px <= 0 or page_h_px <= 0:
            raise EngineError("图片尺寸无效。")
        dpi = frame.info.get("dpi") or (96, 96)
        try:
            dpi_x = float(dpi[0]) if dpi and float(dpi[0]) > 1 else 96.0
            dpi_y = float(dpi[1]) if dpi and float(dpi[1]) > 1 else 96.0
        except (TypeError, ValueError, IndexError):
            dpi_x = dpi_y = 96.0
        page_w = page_w_px * 72.0 / dpi_x
        page_h = page_h_px * 72.0 / dpi_y

        buf = io.BytesIO()
        if suffix in {".jpg", ".jpeg"} and frame.mode in {"RGB", "L"}:
            frame.save(buf, format="JPEG", quality=95, subsampling=0, optimize=True)
        else:
            if frame.mode in {"RGBA", "LA"} or (frame.mode == "P" and "transparency" in frame.info):
                rgba = frame.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.getchannel("A"))
                frame = background
            elif frame.mode not in {"RGB", "L"}:
                frame = frame.convert("RGB")
            frame.save(buf, format="PNG", optimize=True)

        page = out.new_page(width=page_w, height=page_h)
        page.insert_image(page.rect, stream=buf.getvalue())

    def _verify_pdf(self, pdf_path: Path, source: Path) -> None:
        try:
            check = pymupdf.open(str(pdf_path))
            try:
                count = check.page_count
            finally:
                check.close()
        except Exception as exc:
            raise EngineError(f"“{source.name}”转换后的文件无法打开，转换可能已失败。") from exc
        if count < 1:
            raise EngineError(f"“{source.name}”转换后没有任何页面。")

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    @staticmethod
    def normalize_crop(crop: Sequence[float] | None) -> tuple[float, float, float, float] | None:
        """Validate crop margins as fractions (left, top, right, bottom)."""
        if crop is None:
            return None
        try:
            values = tuple(float(value) for value in crop)
        except (TypeError, ValueError) as exc:
            raise EngineError("裁剪范围无效。") from exc
        if len(values) != 4 or not all(math.isfinite(value) for value in values):
            raise EngineError("裁剪范围无效。")
        left, top, right, bottom = values
        if min(values) < 0 or left + right >= 1 or top + bottom >= 1:
            raise EngineError("裁剪范围必须位于页面内，并保留至少一部分内容。")
        if left == 0 and top == 0 and right == 0 and bottom == 0:
            return None
        return left, top, right, bottom

    def _apply_crop(self, page: pymupdf.Page, crop: Sequence[float] | None) -> None:
        """Crop a page using margins relative to its rotated, visible rect.

        PyMuPDF stores CropBox in unrotated page coordinates, so the visible
        rectangle has to be mapped through the derotation matrix first.  This
        correctly handles rotated pages and pages with an existing CropBox.
        """
        values = self.normalize_crop(crop)
        if values is None:
            return
        left, top, right, bottom = values
        visible = page.rect
        crop_rect = pymupdf.Rect(
            visible.x0 + visible.width * left,
            visible.y0 + visible.height * top,
            visible.x1 - visible.width * right,
            visible.y1 - visible.height * bottom,
        )
        if crop_rect.width < 1 or crop_rect.height < 1:
            raise EngineError("裁剪范围过小，无法生成页面。")
        try:
            first = pymupdf.Point(crop_rect.x0, crop_rect.y0) * page.derotation_matrix
            second = pymupdf.Point(crop_rect.x1, crop_rect.y1) * page.derotation_matrix
            box = pymupdf.Rect(
                min(first.x, second.x),
                min(first.y, second.y),
                max(first.x, second.x),
                max(first.y, second.y),
            )
            page.set_cropbox(box)
        except Exception as exc:
            raise EngineError(f"裁剪页面失败：{exc}") from exc

    def compose_document(self, items: Sequence[PageItem]) -> pymupdf.Document:
        """Build a fresh PDF containing exactly the given cards in order."""
        out = pymupdf.open()
        try:
            for item in items:
                with pymupdf.open(item.source_pdf) as src:
                    if item.source_page < 0 or item.source_page >= src.page_count:
                        raise EngineError(f"页面不存在：{item.original_name} 第 {item.source_page_number} 页")
                    out.insert_pdf(src, from_page=item.source_page, to_page=item.source_page)
                page = out[-1]
                page.set_rotation((page.rotation + item.rotation) % 360)
                if item.crop is not None:
                    self._apply_crop(page, item.crop)
            return out
        except Exception:
            out.close()
            raise

    def page_size_pt(self, item: PageItem, *, apply_crop: bool = True) -> tuple[float, float]:
        """Return the visible page size in points, optionally ignoring crops."""
        probe = item if apply_crop else replace(item, crop=None)
        doc = self.compose_document([probe])
        try:
            rect = doc[0].rect
            return float(rect.width), float(rect.height)
        finally:
            doc.close()

    def render_thumbnail(self, item: PageItem, max_width: int = 360, max_height: int = 380) -> bytes:
        """Return a PNG preview of the page, honouring its current rotation."""
        return self._render_page_png(item, max_width, max_height)

    def render_preview(self, item: PageItem, max_width: int = 1700, max_height: int = 2400) -> bytes:
        """Return a high-resolution PNG for the large page preview dialog.

        The long side is capped so even very large pages stay responsive while
        keeping enough detail for zooming. Rotation and crop state are applied
        by ``compose_document`` exactly as they are for export.
        """
        return self._render_page_png(item, max_width, max_height)

    def _render_page_png(self, item: PageItem, max_width: float, max_height: float) -> bytes:
        doc = self.compose_document([item])
        try:
            page = doc[0]
            rect = page.rect
            if rect.width <= 0 or rect.height <= 0:
                raise EngineError("页面尺寸无效。")
            scale = min(max_width / rect.width, max_height / rect.height)
            scale = max(0.05, scale)
            pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
            return pix.tobytes("png")
        finally:
            doc.close()

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------
    def export_pdf(
        self,
        items: Sequence[PageItem],
        output_path: str | os.PathLike,
        preset: str = "lossless",
        protected_paths: Iterable[str] = (),
    ) -> ExportResult:
        if not items:
            raise EngineError("没有可导出的页面。")
        if preset not in PRESETS:
            raise EngineError(f"未知的压缩档位：{preset}")
        out_path = Path(output_path).expanduser()
        if out_path.suffix.lower() != ".pdf":
            raise EngineError("导出文件名必须以 .pdf 结尾。")
        parent = out_path.parent
        if not parent.is_dir():
            raise EngineError(f"保存文件夹不存在：{parent}")
        # Never overwrite a source file that is part of the page pool.
        protected = {_norm(p) for p in protected_paths if p}
        for item in items:
            protected.add(_norm(item.source_pdf))
            protected.add(_norm(item.original_path))
        if _norm(out_path) in protected:
            raise EngineError("不能覆盖工作区里的源文件，请更换文件名或保存文件夹。")

        tmp_path = parent / f".{out_path.stem}.{uuid.uuid4().hex}.tmp.pdf"
        doc = self.compose_document(items)
        try:
            if preset != "lossless":
                opts = PRESETS[preset]["image_options"]
                try:
                    doc.rewrite_images(
                        dpi_threshold=int(opts["dpi_threshold"]),
                        dpi_target=int(opts["dpi_target"]),
                        quality=int(opts["quality"]),
                        lossy=True,
                        lossless=True,
                        bitonal=True,
                        color=True,
                        gray=True,
                        set_to_gray=False,
                    )
                except Exception as exc:
                    raise EngineError(f"压缩 PDF 图片时失败：{exc}") from exc
            try:
                doc.save(str(tmp_path), garbage=4, deflate=True, clean=True)
            except Exception as exc:
                raise EngineError(f"保存 PDF 失败：{exc}") from exc
            doc.close()
            doc = None
            self._verify_pdf(tmp_path, out_path)
            try:
                os.replace(tmp_path, out_path)
            except PermissionError as exc:
                raise EngineError(f"无法写入“{out_path.name}”，文件可能正被其他程序占用。") from exc
            except OSError as exc:
                raise EngineError(f"无法保存到“{out_path}”：{exc}") from exc
            return ExportResult(
                path=str(out_path.resolve()),
                page_count=len(items),
                output_bytes=out_path.stat().st_size,
                preset=preset,
            )
        finally:
            if doc is not None:
                doc.close()
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    # ------------------------------------------------------------------
    # Split
    # ------------------------------------------------------------------
    @staticmethod
    def _protected_paths(
        items: Iterable[PageItem], extra: Iterable[str] = ()
    ) -> set[str]:
        protected = {_norm(p) for p in extra if p}
        for item in items:
            protected.add(_norm(item.source_pdf))
            protected.add(_norm(item.original_path))
        return protected

    @staticmethod
    def _write_bytes_atomic(target: Path, data: bytes) -> None:
        tmp = target.parent / f".{target.name}.{uuid.uuid4().hex}.part"
        try:
            tmp.write_bytes(data)
            os.replace(tmp, target)
        except PermissionError as exc:
            raise EngineError(f"无法写入“{target.name}”，文件可能正被其他程序占用。") from exc
        except OSError as exc:
            raise EngineError(f"无法保存到“{target}”：{exc}") from exc
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass

    def split_pdf(
        self,
        groups: Sequence[tuple[str, Sequence[PageItem]]],
        output_dir: str | os.PathLike,
        filename_prefix: str,
        protected_paths: Iterable[str] = (),
    ) -> BatchResult:
        """Write each ``(label, items)`` group as its own PDF.

        ``label`` is a compact page-number label such as ``"1-3"`` or
        ``"2,5"``.  The resulting file name is ``prefix_第{label}页.pdf``.
        """
        group_list = [(str(label).strip(), list(items)) for label, items in groups]
        if not group_list:
            raise EngineError("没有可拆分的页面。")
        folder = Path(output_dir).expanduser()
        if not folder.is_dir():
            raise EngineError(f"保存文件夹不存在：{folder}")
        prefix = validate_output_stem(filename_prefix)
        all_items = [item for _label, items in group_list for item in items]
        if not all_items:
            raise EngineError("没有可拆分的页面。")
        protected = self._protected_paths(all_items, protected_paths)

        outputs: list[OutputFile] = []
        seen_labels: set[str] = set()
        for label, items in group_list:
            if not items:
                raise EngineError("存在空的拆分范围。")
            if not _SPLIT_LABEL_RE.fullmatch(label):
                raise EngineError("拆分范围的页码格式无效。")
            if label in seen_labels:
                raise EngineError(f"拆分范围重复：{label}")
            seen_labels.add(label)
            target = folder / f"{prefix}_第{label}页.pdf"
            if _norm(target) in protected:
                raise EngineError("不能覆盖工作区里的源文件，请更换文件名或保存文件夹。")
            tmp_path = target.parent / f".{target.stem}.{uuid.uuid4().hex}.tmp.pdf"
            doc = self.compose_document(items)
            try:
                try:
                    doc.save(str(tmp_path), garbage=4, deflate=True, clean=True)
                except Exception as exc:
                    raise EngineError(f"保存拆分文件“{target.name}”失败：{exc}") from exc
                finally:
                    doc.close()
                self._verify_pdf(tmp_path, target)
                try:
                    os.replace(tmp_path, target)
                except PermissionError as exc:
                    raise EngineError(
                        f"无法写入“{target.name}”，文件可能正被其他程序占用。"
                    ) from exc
                except OSError as exc:
                    raise EngineError(f"无法保存到“{target}”：{exc}") from exc
            finally:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass
            outputs.append(
                OutputFile(
                    path=str(target.resolve()),
                    page_count=len(items),
                    output_bytes=target.stat().st_size,
                )
            )
        total_bytes = sum(file.output_bytes for file in outputs)
        return BatchResult(
            files=outputs,
            page_count=sum(file.page_count for file in outputs),
            total_bytes=total_bytes,
            label="split",
        )

    # ------------------------------------------------------------------
    # Format conversion (image, image-based DOCX and PPTX)
    # ------------------------------------------------------------------
    def convert_pages(
        self,
        items: Sequence[PageItem],
        output_format: str,
        dpi: int,
        output_dir: str | os.PathLike,
        base_name: str,
        protected_paths: Iterable[str] = (),
    ) -> BatchResult:
        """Convert pages to PNG/JPG files or an image-based DOCX/PPTX."""
        items = list(items)
        if not items:
            raise EngineError("没有可转换的页面。")
        fmt = str(output_format).lower()
        if fmt not in {"png", "jpg", "docx", "pptx"}:
            raise EngineError(f"不支持的输出格式：{output_format}")
        try:
            dpi_int = int(dpi)
        except (TypeError, ValueError) as exc:
            raise EngineError("清晰度参数无效。") from exc
        if dpi_int < 72 or dpi_int > 600:
            raise EngineError("清晰度参数必须在 72 到 600 DPI 之间。")
        folder = Path(output_dir).expanduser()
        if not folder.is_dir():
            raise EngineError(f"保存文件夹不存在：{folder}")
        base = validate_output_stem(base_name)
        protected = self._protected_paths(items, protected_paths)

        doc = self.compose_document(items)
        try:
            if fmt in {"png", "jpg"}:
                outputs: list[OutputFile] = []
                for index, page in enumerate(doc):
                    target = folder / f"{base}_{index + 1:02d}.{fmt}"
                    if _norm(target) in protected:
                        raise EngineError("不能覆盖工作区里的源文件，请更换文件名或保存文件夹。")
                    try:
                        matrix = pymupdf.Matrix(dpi_int / 72.0, dpi_int / 72.0)
                        pix = page.get_pixmap(matrix=matrix, alpha=False)
                        data = (
                            pix.tobytes("jpg", jpg_quality=92)
                            if fmt == "jpg"
                            else pix.tobytes("png")
                        )
                    except Exception as exc:
                        raise EngineError(f"转换第 {index + 1} 页失败：{exc}") from exc
                    self._write_bytes_atomic(target, data)
                    outputs.append(
                        OutputFile(
                            path=str(target.resolve()),
                            page_count=1,
                            output_bytes=target.stat().st_size,
                        )
                    )
                total_bytes = sum(file.output_bytes for file in outputs)
                return BatchResult(
                    files=outputs,
                    page_count=len(outputs),
                    total_bytes=total_bytes,
                    label=fmt,
                )

            target = folder / f"{base}.{fmt}"
            if _norm(target) in protected:
                raise EngineError("不能覆盖工作区里的源文件，请更换文件名或保存文件夹。")
            tmp_path = folder / f".{base}.{uuid.uuid4().hex}.part.{fmt}"
            try:
                if fmt == "docx":
                    self._write_docx(doc, tmp_path, dpi_int)
                else:
                    self._write_pptx(doc, tmp_path, dpi_int)
                try:
                    os.replace(tmp_path, target)
                except PermissionError as exc:
                    raise EngineError(
                        f"无法写入“{target.name}”，文件可能正被其他程序占用。"
                    ) from exc
                except OSError as exc:
                    raise EngineError(f"无法保存到“{target}”：{exc}") from exc
            except EngineError:
                raise
            except Exception as exc:
                raise EngineError(f"生成 {fmt.upper()} 文件失败：{exc}") from exc
            finally:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass
            size = target.stat().st_size
            return BatchResult(
                files=[OutputFile(str(target.resolve()), len(items), size)],
                page_count=len(items),
                total_bytes=size,
                label=fmt,
            )
        finally:
            doc.close()

    def _page_image_png(self, page: pymupdf.Page, dpi: int) -> bytes:
        matrix = pymupdf.Matrix(dpi / 72.0, dpi / 72.0)
        pix = page.get_pixmap(matrix=matrix, alpha=False)
        return pix.tobytes("png")

    @staticmethod
    def _minimize_break_paragraph(paragraph) -> None:
        """Shrink a Word section-break paragraph to a single point.

        python-docx stores a section break in an extra paragraph.  Without
        this, an image that fills the page can push that paragraph onto a new
        page and produce a blank page.
        """
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Pt

        fmt = paragraph.paragraph_format
        fmt.space_before = Pt(0)
        fmt.space_after = Pt(0)
        fmt.line_spacing = Pt(1)
        p_pr = paragraph._p.get_or_add_pPr()
        r_pr = p_pr.find(qn("w:rPr"))
        if r_pr is None:
            r_pr = OxmlElement("w:rPr")
            p_pr.append(r_pr)
        for tag in ("w:sz", "w:szCs"):
            node = r_pr.find(qn(tag))
            if node is None:
                node = OxmlElement(tag)
                r_pr.append(node)
            node.set(qn("w:val"), "2")

    def _write_docx(self, pdf_doc: pymupdf.Document, target: Path, dpi: int) -> None:
        """Write one image per page, preserving each page's size/orientation."""
        try:
            from docx import Document
            from docx.enum.section import WD_ORIENT, WD_SECTION
            from docx.enum.text import WD_ALIGN_PARAGRAPH
            from docx.shared import Inches, Pt
        except ImportError as exc:
            raise EngineError("缺少 python-docx 依赖，无法导出 Word 文件。") from exc

        doc = Document()
        normal = doc.styles["Normal"]
        normal.paragraph_format.space_before = Pt(0)
        normal.paragraph_format.space_after = Pt(0)
        pages = len(pdf_doc)
        for index in range(pages):
            page = pdf_doc[index]
            width_pt, height_pt = page.rect.width, page.rect.height
            if width_pt <= 0 or height_pt <= 0:
                raise EngineError("页面尺寸无效。")
            width_in, height_in = width_pt / 72.0, height_pt / 72.0
            if index == 0:
                section = doc.sections[0]
                paragraph = doc.paragraphs[0] if doc.paragraphs else doc.add_paragraph()
            else:
                section = doc.add_section(WD_SECTION.NEW_PAGE)
                # add_section() puts the previous section's sectPr into an
                # extra paragraph at the end of the body.
                self._minimize_break_paragraph(doc.paragraphs[-1])
                paragraph = doc.add_paragraph()

            section.orientation = (
                WD_ORIENT.LANDSCAPE if width_in > height_in else WD_ORIENT.PORTRAIT
            )
            section.page_width = Inches(width_in)
            section.page_height = Inches(height_in)
            section.left_margin = Inches(0)
            section.right_margin = Inches(0)
            section.top_margin = Inches(0)
            section.bottom_margin = Inches(0)
            section.header_distance = Inches(0)
            section.footer_distance = Inches(0)

            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.space_before = Pt(0)
            paragraph.paragraph_format.space_after = Pt(0)
            paragraph.paragraph_format.line_spacing = 1.0

            png = self._page_image_png(page, dpi)
            # Leave a tiny slack so the inline picture plus its paragraph mark
            # never spills onto a blank page.
            fit_width = max(0.05, width_in - 0.05)
            fit_height = max(0.05, height_in - 0.05)
            scale = min(fit_width / width_in, fit_height / height_in)
            run = paragraph.add_run()
            run.add_picture(
                io.BytesIO(png),
                width=Inches(width_in * scale),
                height=Inches(height_in * scale),
            )
        doc.save(str(target))

    def _write_pptx(self, pdf_doc: pymupdf.Document, target: Path, dpi: int) -> None:
        """Write one centered image per 16:9 slide."""
        try:
            from pptx import Presentation
            from pptx.util import Inches
        except ImportError as exc:
            raise EngineError("缺少 python-pptx 依赖，无法导出 PPT 文件。") from exc

        prs = Presentation()
        prs.slide_width = Inches(13.333)
        prs.slide_height = Inches(7.5)
        blank_layout = prs.slide_layouts[6]
        margin_x = Inches(0.35)
        margin_y = Inches(0.35)
        max_width = prs.slide_width - 2 * margin_x
        max_height = prs.slide_height - 2 * margin_y
        for index in range(len(pdf_doc)):
            page = pdf_doc[index]
            page_width, page_height = page.rect.width, page.rect.height
            if page_width <= 0 or page_height <= 0:
                raise EngineError("页面尺寸无效。")
            slide = prs.slides.add_slide(blank_layout)
            aspect = page_width / page_height
            box_aspect = max_width / max_height
            if aspect >= box_aspect:
                width = max_width
                height = int(max_width / aspect)
            else:
                height = max_height
                width = int(max_height * aspect)
            left = int((prs.slide_width - width) / 2)
            top = int((prs.slide_height - height) / 2)
            png = self._page_image_png(page, dpi)
            slide.shapes.add_picture(
                io.BytesIO(png), left, top, width=int(width), height=int(height)
            )
        prs.save(str(target))

    # ------------------------------------------------------------------
    # Misc helpers
    # ------------------------------------------------------------------
    @staticmethod
    def is_supported(path: str | os.PathLike) -> bool:
        return Path(path).suffix.lower() in SUPPORTED_EXTENSIONS

    @staticmethod
    def file_summary(path: str | os.PathLike) -> str:
        p = Path(path)
        if not p.exists():
            return "不存在"
        if p.suffix.lower() in PDF_EXTENSIONS:
            try:
                with pymupdf.open(str(p)) as doc:
                    return f"{doc.page_count} 页"
            except Exception:
                return "无法读取"
        return p.suffix.lower().lstrip(".").upper() or "文件"
