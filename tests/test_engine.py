"""Engine-level tests: no Qt needed here."""

from __future__ import annotations

import io
import os
import shutil
import tempfile
import uuid
from pathlib import Path

import pymupdf
import pytest
from PIL import Image, ImageDraw

from pdf_workbench.core.engine import (
    EngineError,
    PdfEngine,
    page_numbers_label,
    validate_output_stem,
)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def make_pdf(path: Path, count: int = 3) -> Path:
    doc = pymupdf.open()
    colors = [(0.18, 0.43, 0.37), (0.75, 0.46, 0.30), (0.35, 0.38, 0.55), (0.30, 0.30, 0.30)]
    for i in range(count):
        page = doc.new_page(width=420, height=595)
        page.draw_rect(page.rect, color=None, fill=colors[i % len(colors)])
        page.insert_text((48, 100), f"Page {i + 1}", fontsize=32, color=(1, 1, 1))
        page.insert_text((48, 140), "PDF Workbench test document", fontsize=12, color=(1, 1, 1))
    doc.save(str(path))
    doc.close()
    return path


def make_noisy_jpeg() -> bytes:
    """A large, detailed image that shrinks noticeably when recompressed."""
    w, h = 1600, 1200
    base = Image.new("RGB", (w, h), (240, 238, 228))
    draw = ImageDraw.Draw(base)
    # photo-like blocks and gradients plus deterministic noise
    for x in range(0, w, 100):
        for y in range(0, h, 100):
            c = ((x * 7 + y * 3) % 256, (x * 2 + y * 5) % 256, (x + y * 3) % 256)
            draw.rectangle((x, y, x + 95, y + 95), fill=c)
    noise = Image.effect_noise((w, h), 42).convert("RGB")
    img = Image.blend(base, noise, 0.22)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=96, subsampling=0)
    return buf.getvalue()


def make_compress_pdf(path: Path) -> Path:
    doc = pymupdf.open()
    page = doc.new_page(width=384, height=288)  # 4 x 3 inches
    page.insert_image(page.rect, stream=make_noisy_jpeg())
    page.insert_text((20, 34), "Compress me", fontsize=18, color=(0, 0, 0))
    page.insert_text((20, 58), "Text must stay selectable.", fontsize=10, color=(0, 0, 0))
    doc.save(str(path), garbage=1, deflate=True)
    doc.close()
    return path


@pytest.fixture()
def tmp_path():
    """A private temp folder.

    Overrides pytest's built-in fixture so the suite also works in sandboxed
    environments where pytest's own basetemp cleanup is not permitted.  Set
    PDF_WORKBENCH_TEST_TMP to choose the parent folder (it defaults to the
    system temp folder).
    """
    base_value = os.environ.get("PDF_WORKBENCH_TEST_TMP")
    if base_value:
        base = Path(base_value)
        base.mkdir(parents=True, exist_ok=True)
    else:
        base = Path(tempfile.gettempdir())
    # A plain mkdir (instead of mkdtemp) keeps the folder usable from child
    # processes on Windows as well.
    path = base / f"pdfwb-{uuid.uuid4().hex[:12]}"
    path.mkdir()
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


@pytest.fixture()
def engine(tmp_path: Path) -> PdfEngine:
    return PdfEngine(cache_dir=tmp_path / "cache")


# ---------------------------------------------------------------------------
# import / render
# ---------------------------------------------------------------------------
def test_import_pdf_and_render(engine: PdfEngine, tmp_path: Path):
    pdf = make_pdf(tmp_path / "sample.pdf", count=3)
    result = engine.import_file(pdf)
    assert result.path == str(pdf.resolve())
    assert [it.source_page for it in result.items] == [0, 1, 2]
    assert [it.source_page_number for it in result.items] == [1, 2, 3]
    assert all(it.original_name == "sample.pdf" for it in result.items)
    assert len({it.uid for it in result.items}) == 3
    png = engine.render_thumbnail(result.items[0])
    assert png.startswith(b"\x89PNG\r\n\x1a\n")


def test_rotate_and_export_in_new_order(engine: PdfEngine, tmp_path: Path):
    pdf = make_pdf(tmp_path / "sample.pdf", count=3)
    items = engine.import_file(pdf).items
    # page 3, page 1 (rotated 90), page 2
    selection = [items[2], items[0], items[1]]
    selection[1].rotation = 90
    out = tmp_path / "order.pdf"
    result = engine.export_pdf(selection, out, "lossless")
    assert result.path == str(out.resolve())
    assert result.page_count == 3
    assert result.output_bytes > 0

    with pymupdf.open(str(out)) as doc:
        assert doc.page_count == 3
        assert "Page 3" in doc[0].get_text()
        assert "Page 1" in doc[1].get_text()
        assert "Page 2" in doc[2].get_text()
        assert doc[1].rotation % 360 == 90
        # A rotated page has swapped dimensions.
        assert doc[1].rect.width > doc[1].rect.height


def test_export_never_overwrites_workspace_source(engine: PdfEngine, tmp_path: Path):
    pdf = make_pdf(tmp_path / "source.pdf", count=2)
    items = engine.import_file(pdf).items
    before = pdf.read_bytes()
    with pytest.raises(EngineError) as excinfo:
        engine.export_pdf(items, pdf, "lossless")
    assert "不能覆盖" in str(excinfo.value)
    assert pdf.read_bytes() == before


def test_protected_paths_are_checked_too(engine: PdfEngine, tmp_path: Path):
    pdf = make_pdf(tmp_path / "source.pdf", count=2)
    other = make_pdf(tmp_path / "other.pdf", count=1)
    items = engine.import_file(pdf).items
    with pytest.raises(EngineError):
        engine.export_pdf(items, other, "lossless", protected_paths=[other])


def test_export_output_can_be_overwritten_only_when_not_a_source(engine: PdfEngine, tmp_path: Path):
    pdf = make_pdf(tmp_path / "source.pdf", count=2)
    items = engine.import_file(pdf).items
    out = tmp_path / "result.pdf"
    out.write_bytes(b"old placeholder")
    result = engine.export_pdf(items, out, "lossless")
    assert result.output_bytes > 100
    with pymupdf.open(str(out)) as doc:
        assert doc.page_count == 2


def test_cache_reuses_converted_image(engine: PdfEngine, tmp_path: Path):
    jpg = tmp_path / "photo.jpg"
    Image.new("RGB", (800, 600), (40, 120, 90)).save(jpg, format="JPEG", dpi=(150, 150))
    first = engine.import_file(jpg)
    second = engine.import_file(jpg)
    assert first.items[0].source_pdf == second.items[0].source_pdf
    assert first.items[0].uid != second.items[0].uid
    assert first.items[0].source_page_number == 1
    assert first.items[0].original_name == "photo.jpg"
    with pymupdf.open(first.items[0].source_pdf) as doc:
        assert doc.page_count == 1
        # 800 x 600 px at 150 dpi -> 384 x 288 pt
        assert abs(doc[0].rect.width - 384) < 1.5
        assert abs(doc[0].rect.height - 288) < 1.5
    assert len(list((tmp_path / "cache" / "converted").glob("*.pdf"))) == 1


def test_png_with_alpha_imports(engine: PdfEngine, tmp_path: Path):
    png = tmp_path / "alpha.png"
    img = Image.new("RGBA", (400, 300), (200, 80, 60, 120))
    d = ImageDraw.Draw(img)
    d.rectangle((50, 50, 350, 250), fill=(20, 80, 70, 255))
    img.save(png, format="PNG")
    res = engine.import_file(png)
    assert len(res.items) == 1
    assert res.items[0].original_name == "alpha.png"


def test_unsupported_file_has_friendly_error(engine: PdfEngine, tmp_path: Path):
    f = tmp_path / "notes.xyz"
    f.write_text("hello", encoding="utf-8")
    with pytest.raises(EngineError) as excinfo:
        engine.import_file(f)
    assert "不支持" in str(excinfo.value)


# ---------------------------------------------------------------------------
# compression presets
# ---------------------------------------------------------------------------
def test_compression_presets_shrink_more_and_keep_text(engine: PdfEngine, tmp_path: Path):
    pdf = make_compress_pdf(tmp_path / "heavy.pdf")
    items = engine.import_file(pdf).items

    lossless = engine.export_pdf(items, tmp_path / "lossless.pdf", "lossless")
    recommended = engine.export_pdf(items, tmp_path / "recommended.pdf", "recommended")
    strong = engine.export_pdf(items, tmp_path / "strong.pdf", "strong")

    assert strong.output_bytes < recommended.output_bytes < lossless.output_bytes, (
        lossless.output_bytes,
        recommended.output_bytes,
        strong.output_bytes,
    )
    for preset_result in (lossless, recommended, strong):
        with pymupdf.open(preset_result.path) as doc:
            text = doc[0].get_text()
            assert "Compress me" in text
            assert "Text must stay selectable." in text


def test_export_empty_selection_is_rejected(engine: PdfEngine, tmp_path: Path):
    with pytest.raises(EngineError):
        engine.export_pdf([], tmp_path / "none.pdf", "lossless")


def test_export_rejects_missing_folder(engine: PdfEngine, tmp_path: Path):
    pdf = make_pdf(tmp_path / "source.pdf", count=1)
    items = engine.import_file(pdf).items
    with pytest.raises(EngineError):
        engine.export_pdf(items, tmp_path / "nope" / "x.pdf", "lossless")


# ---------------------------------------------------------------------------
# Office via LibreOffice (skipped if not installed)
# ---------------------------------------------------------------------------
def test_office_txt_conversion_when_libreoffice_available(engine: PdfEngine, tmp_path: Path):
    if not engine.find_soffice():
        pytest.skip("LibreOffice is not installed")
    src = tmp_path / "office-note.txt"
    src.write_text("PDF Workbench 办公文档转换测试\nSecond line", encoding="utf-8")
    result = engine.import_file(src)
    assert len(result.items) >= 1
    assert result.items[0].original_name == "office-note.txt"
    assert result.items[0].source_pdf != str(src.resolve())
    png = engine.render_thumbnail(result.items[0])
    assert png.startswith(b"\x89PNG\r\n\x1a\n")


def test_office_word_excel_ppt_import_when_libreoffice_available(
    engine: PdfEngine, tmp_path: Path
):
    if not engine.find_soffice():
        pytest.skip("LibreOffice is not installed")
    from docx import Document
    from pptx import Presentation
    import xlsxwriter

    doc = Document()
    doc.add_paragraph("PDF Workbench Word import")
    doc.add_page_break()
    doc.add_paragraph("Second page")
    doc.save(str(tmp_path / "report.docx"))

    workbook = xlsxwriter.Workbook(str(tmp_path / "table.xlsx"))
    sheet = workbook.add_worksheet("数据")
    sheet.write("A1", "项目")
    sheet.write("B1", 42)
    workbook.close()

    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[5])
    slide.shapes.title.text = "PDF Workbench PPT import"
    presentation.save(str(tmp_path / "deck.pptx"))

    names = ("report.docx", "table.xlsx", "deck.pptx")
    results = {name: engine.import_file(tmp_path / name) for name in names}
    for name, result in results.items():
        assert result.items, name
        assert all(item.original_name == name for item in result.items)
        assert all(item.source_pdf != str((tmp_path / name).resolve()) for item in result.items)
        assert engine.render_thumbnail(result.items[0]).startswith(b"\x89PNG\r\n\x1a\n")
    assert len(results["report.docx"].items) >= 2


# ---------------------------------------------------------------------------
# stage two: cropping
# ---------------------------------------------------------------------------
def make_quadrant_pdf(path: Path) -> Path:
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=600)
    page.draw_rect(pymupdf.Rect(0, 0, 200, 300), color=None, fill=(1, 0, 0))
    page.draw_rect(pymupdf.Rect(200, 0, 400, 300), color=None, fill=(0, 1, 0))
    page.draw_rect(pymupdf.Rect(0, 300, 200, 600), color=None, fill=(0, 0, 1))
    page.draw_rect(pymupdf.Rect(200, 300, 400, 600), color=None, fill=(1, 1, 0))
    doc.save(str(path))
    doc.close()
    return path


def test_crop_is_applied_in_visible_coordinates_on_rotated_page(
    engine: PdfEngine, tmp_path: Path
):
    pdf = make_quadrant_pdf(tmp_path / "quadrants.pdf")
    item = engine.import_file(pdf).items[0]
    item.rotation = 90
    item.crop = (0.1, 0.2, 0.1, 0.2)  # left, top, right, bottom (as fractions)
    out = tmp_path / "cropped.pdf"
    engine.export_pdf([item], out, "lossless")

    # Visible page after rotation is 600 x 400; the crop keeps 80% x 60%.
    assert engine.page_size_pt(item) == pytest.approx((480.0, 240.0), abs=0.05)
    with pymupdf.open(str(out)) as doc:
        page = doc[0]
        assert page.rotation % 360 == 90
        assert (page.rect.width, page.rect.height) == pytest.approx((480.0, 240.0), abs=0.05)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(1, 1), alpha=False)
        assert (pix.width, pix.height) == (480, 240)

        def rgb(x: int, y: int) -> tuple[int, int, int]:
            return tuple(pix.pixel(x, y)[:3])

        # The four quadrants rotate to blue/red/yellow/green at the visible corners.
        tl, tr = rgb(6, 6), rgb(pix.width - 7, 6)
        bl, br = rgb(6, pix.height - 7), rgb(pix.width - 7, pix.height - 7)
        assert tl[2] > 200 and tl[0] < 40 and tl[1] < 40, tl
        assert tr[0] > 200 and tr[1] < 40 and tr[2] < 40, tr
        assert bl[0] > 200 and bl[1] > 200 and bl[2] < 40, bl
        assert br[1] > 200 and br[0] < 40 and br[2] < 40, br


def test_normalize_crop_accepts_empty_and_rejects_bad_values(engine: PdfEngine):
    assert engine.normalize_crop(None) is None
    assert engine.normalize_crop((0, 0, 0, 0)) is None
    assert engine.normalize_crop((0.1, 0.2, 0.3, 0.4)) == (0.1, 0.2, 0.3, 0.4)
    for bad in [
        (0.1, 0.2, 0.1),
        (-0.1, 0, 0, 0),
        (0.5, 0, 0.5, 0),
        (0, 0.6, 0, 0.4),
        (float("nan"), 0, 0, 0),
        (float("inf"), 0, 0, 0),
    ]:
        with pytest.raises(EngineError):
            engine.normalize_crop(bad)


# ---------------------------------------------------------------------------
# stage two: split output
# ---------------------------------------------------------------------------
def test_split_pdf_writes_named_ranges(engine: PdfEngine, tmp_path: Path):
    pdf = make_pdf(tmp_path / "book.pdf", count=5)
    items = engine.import_file(pdf).items
    items[1].rotation = 90
    out = tmp_path / "split"
    out.mkdir()

    result = engine.split_pdf(
        [("1-2", items[0:2]), ("3-5", items[2:5])], out, "拆分结果"
    )

    assert [Path(f.path).name for f in result.files] == [
        "拆分结果_第1-2页.pdf",
        "拆分结果_第3-5页.pdf",
    ]
    assert [f.page_count for f in result.files] == [2, 3]
    assert result.page_count == 5
    assert result.total_bytes == sum(f.output_bytes for f in result.files)
    with pymupdf.open(result.files[0].path) as doc:
        assert doc.page_count == 2
        assert doc[0].get_text().strip().startswith("Page 1")
        assert doc[1].rotation % 360 == 90
    with pymupdf.open(result.files[1].path) as doc:
        assert doc.page_count == 3
        assert "Page 5" in doc[2].get_text()


def test_split_pdf_rejects_source_overwrite_and_bad_labels(
    engine: PdfEngine, tmp_path: Path
):
    out = tmp_path / "out"
    out.mkdir()
    source = make_pdf(out / "结果_第1-2页.pdf", count=2)
    items = engine.import_file(source).items
    before = source.read_bytes()
    with pytest.raises(EngineError):
        engine.split_pdf([("1-2", items)], out, "结果")
    assert source.read_bytes() == before

    for label in ("1-2-3", "a", "1,,2", ""):
        with pytest.raises(EngineError):
            engine.split_pdf([(label, items)], out, "别的名字")
    with pytest.raises(EngineError):
        engine.split_pdf([("1", items[:1]), ("1", items[1:])], out, "别的名字")


# ---------------------------------------------------------------------------
# stage two: format conversion
# ---------------------------------------------------------------------------
def test_convert_pages_to_png_and_jpg(engine: PdfEngine, tmp_path: Path):
    items = engine.import_file(make_pdf(tmp_path / "pages.pdf", count=2)).items
    items[0].rotation = 90
    items[0].crop = (0.1, 0.1, 0.1, 0.1)
    png_dir = tmp_path / "png"
    png_dir.mkdir()
    result = engine.convert_pages(items, "png", 150, png_dir, "页面")
    assert [Path(f.path).name for f in result.files] == ["页面_01.png", "页面_02.png"]
    assert result.page_count == 2
    assert all(f.page_count == 1 for f in result.files)

    # Rotated page is 595 x 420 pt; cropping keeps 80% x 80%; at 150 DPI
    # that is about 992 x 700 pixels.
    with Image.open(result.files[0].path) as img:
        assert abs(img.width - 992) <= 2
        assert abs(img.height - 700) <= 2

    jpg_dir = tmp_path / "jpg"
    jpg_dir.mkdir()
    jpg_result = engine.convert_pages(items, "jpg", 150, jpg_dir, "页面")
    assert [Path(f.path).name for f in jpg_result.files] == ["页面_01.jpg", "页面_02.jpg"]
    assert all(Path(f.path).stat().st_size > 0 for f in jpg_result.files)


def test_convert_pages_to_image_based_docx_and_pptx(engine: PdfEngine, tmp_path: Path):
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from pptx import Presentation

    items = engine.import_file(make_pdf(tmp_path / "pages.pdf", count=2)).items
    out = tmp_path / "office"
    out.mkdir()

    docx_result = engine.convert_pages(items, "docx", 150, out, "转换结果")
    assert len(docx_result.files) == 1
    assert Path(docx_result.files[0].path).name == "转换结果.docx"
    assert docx_result.page_count == 2
    document = Document(docx_result.files[0].path)
    assert len(document.sections) == 2
    assert len(document.inline_shapes) == 2
    assert document.sections[0].orientation == WD_ORIENT.PORTRAIT
    assert abs(document.sections[0].page_width.inches - 420 / 72) < 0.05
    assert abs(document.sections[0].page_height.inches - 595 / 72) < 0.05

    pptx_result = engine.convert_pages(items, "pptx", 150, out, "演示结果")
    assert len(pptx_result.files) == 1
    assert Path(pptx_result.files[0].path).name == "演示结果.pptx"
    presentation = Presentation(pptx_result.files[0].path)
    assert len(presentation.slides) == 2
    assert abs(presentation.slide_width.inches - 13.333) < 0.02
    assert abs(presentation.slide_height.inches - 7.5) < 0.02
    for slide in presentation.slides:
        pictures = [shape for shape in slide.shapes if shape.shape_type == 13]
        assert len(pictures) == 1
    texts = [
        shape.text_frame.text
        for slide in presentation.slides
        for shape in slide.shapes
        if getattr(shape, "has_text_frame", False)
    ]
    assert all(not text.strip() for text in texts), "Word/PPT output must be image-based"


def test_conversion_validation(engine: PdfEngine, tmp_path: Path):
    items = engine.import_file(make_pdf(tmp_path / "source.pdf", count=1)).items
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(EngineError):
        engine.convert_pages(items, "gif", 150, out, "x")
    with pytest.raises(EngineError):
        engine.convert_pages(items, "png", 50, out, "x")
    with pytest.raises(EngineError):
        engine.convert_pages([], "png", 150, out, "x")
    with pytest.raises(EngineError):
        engine.convert_pages(items, "png", 150, tmp_path / "missing", "x")


def test_filename_and_range_label_helpers():
    assert validate_output_stem("  报告 2026 ") == "报告 2026"
    for bad in ("", "a/b", "bad:name", "CON", "con.txt", "ends."):
        with pytest.raises(EngineError):
            validate_output_stem(bad)
    assert page_numbers_label([3, 1, 2, 5, 7, 6, 6]) == "1-3,5-7"
    assert page_numbers_label([]) == ""
