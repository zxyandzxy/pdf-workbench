"""Application-wide constants."""

from __future__ import annotations

APP_NAME = "PDF 工作台"
APP_TITLE = "PDF 工作台"
ORG_NAME = "PDFWorkbench"
SETTINGS_APP_NAME = "PDFWorkbench"
VERSION = "0.2.0"

CONTENT_MIME = "application/x-pdf-workbench-pages"
PAGE_IDS_MIME = "application/x-pdf-workbench-page-ids"

PDF_EXTENSIONS = {".pdf"}
OFFICE_EXTENSIONS = {
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".odt",
    ".ods",
    ".odp",
    ".rtf",
    ".txt",
}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}
SUPPORTED_EXTENSIONS = PDF_EXTENSIONS | OFFICE_EXTENSIONS | IMAGE_EXTENSIONS

FILE_DIALOG_FILTER = (
    "所有支持的文件 (*.pdf *.doc *.docx *.xls *.xlsx *.ppt *.pptx *.odt *.ods *.odp *.rtf *.txt "
    "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp);;"
    "PDF 文件 (*.pdf);;"
    "Office 文档 (*.doc *.docx *.xls *.xlsx *.ppt *.pptx *.odt *.ods *.odp *.rtf *.txt);;"
    "图片 (*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp);;"
    "所有文件 (*)"
)
