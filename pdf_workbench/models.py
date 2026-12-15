"""Plain data objects shared by the engine and the interface."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class PageItem:
    """One card in the page pool.

    ``source_pdf`` is always a real PDF on disk. PDFs are referenced directly;
    images and Office documents point at a converted copy in the cache.
    ``source_page`` is the zero-based index inside that source PDF, while
    ``source_page_number`` is what the user sees on the card.
    """

    uid: str
    source_pdf: str
    source_page: int
    original_name: str
    original_path: str
    source_page_number: int
    rotation: int = 0
    # Fractions (left, top, right, bottom) relative to the visible page, or
    # None when the whole page is shown.  Used by the crop stage.
    crop: tuple[float, float, float, float] | None = None


@dataclass
class ImportResult:
    path: str
    items: list[PageItem]


@dataclass
class ExportResult:
    path: str
    page_count: int
    output_bytes: int
    preset: str


@dataclass
class ExportOptions:
    """Values collected by the export / compress dialog."""

    folder: str
    filename: str  # without the .pdf suffix
    scope: str  # "all" | "selected"
    preset: str  # "lossless" | "recommended" | "strong"
    extra: dict = field(default_factory=dict)


@dataclass
class OutputFile:
    """One file produced by split or format conversion."""

    path: str
    page_count: int
    output_bytes: int


@dataclass
class BatchResult:
    """Result of an operation that writes one or more files."""

    files: list[OutputFile]
    page_count: int
    total_bytes: int
    label: str = ""
