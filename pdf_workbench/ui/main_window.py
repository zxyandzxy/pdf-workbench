"""Main window: paper-toned header, sidebar and the unified page pool."""

from __future__ import annotations

import os

from PySide6.QtCore import QEvent, QPoint, QRectF, QSettings, QSize, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..constants import (
    APP_TITLE,
    FILE_DIALOG_FILTER,
    IMAGE_EXTENSIONS,
    OFFICE_EXTENSIONS,
    ORG_NAME,
    PDF_EXTENSIONS,
    SETTINGS_APP_NAME,
    SUPPORTED_EXTENSIONS,
)
from ..core.engine import PdfEngine
from ..models import BatchResult, ExportResult, ImportResult, PageItem
from .convert_dialog import ConvertDialog
from .crop_dialog import CropDialog
from .export_dialog import ExportDialog, format_bytes
from .icons import logo_icon, logo_pixmap, make_icon
from .import_progress import ImportProgressDialog
from .page_board import PageBoard
from .preview_dialog import PreviewDialog
from .split_dialog import SplitDialog
from .theme import (
    ACCENT,
    ACCENT_DARK,
    INK,
    INK_SOFT,
    LINE,
    MUTED,
    SOFT_MUTED,
    SURFACE,
    FONT_FAMILY,
)
from .widgets import MessageDialog, ModalBase, make_button, set_property
from .workers import ImportWorker, ThumbnailLoader

WAITING_STATUS = "等待添加文件 · 所有处理仅在本机完成"
READY_STATUS = "已就绪 · 全部处理在本机完成，文件不会上传"


class Dot(QWidget):
    """Tiny anti-aliased status dot."""

    def __init__(self, color: str, size: int = 8, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = QColor(color)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._color)
        painter.drawEllipse(QRectF(0, 0, self.width(), self.height()))
        painter.end()


class EmptyIllustration(QWidget):
    """The stacked-papers illustration on the empty state."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(220, 164)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#E9E0D1"))
        painter.drawRoundedRect(QRectF(36, 24, 114, 118), 12, 12)
        painter.setBrush(QColor("#F3EDE2"))
        painter.drawRoundedRect(QRectF(46, 18, 116, 120), 12, 12)

        painter.setBrush(QColor(35, 30, 22, 24))
        painter.drawRoundedRect(QRectF(60, 14, 116, 124), 11, 11)
        painter.setBrush(QColor("#FFFDF9"))
        painter.setPen(QPen(QColor(LINE), 1))
        painter.drawRoundedRect(QRectF(56, 10, 116, 124), 10, 10)
        painter.setPen(Qt.PenStyle.NoPen)

        painter.setBrush(QColor(ACCENT_DARK))
        painter.drawRoundedRect(QRectF(70, 27, 52, 7), 3.5, 3.5)
        painter.setBrush(QColor("#DDD6C9"))
        for index, width in enumerate((84, 72, 80, 66)):
            painter.drawRoundedRect(QRectF(70, 45 + index * 13, width, 5), 2.5, 2.5)

        painter.setBrush(QColor("#E6F0EB"))
        painter.drawRoundedRect(QRectF(70, 100, 40, 20), 5, 5)
        font = QFont(FONT_FAMILY)
        font.setPixelSize(9)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QPen(QColor(ACCENT_DARK)))
        painter.drawText(QRectF(70, 100, 40, 20), Qt.AlignmentFlag.AlignCenter, "PDF")

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(ACCENT))
        painter.drawEllipse(QRectF(152, 4, 38, 38))
        pen = QPen(QColor("#FFFFFF"), 2.4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawLine(159, 23, 183, 23)
        painter.drawLine(171, 11, 171, 35)
        painter.end()


def _make_step_card(number: int, title: str, description: str, parent: QWidget) -> QFrame:
    card = QFrame(parent)
    card.setObjectName("stepCard")
    card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    card.setFixedSize(232, 78)

    layout = QHBoxLayout(card)
    layout.setContentsMargins(16, 12, 12, 12)
    layout.setSpacing(12)

    number_label = QLabel(str(number), card)
    number_label.setObjectName("stepNumber")
    number_label.setFixedSize(26, 26)
    number_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

    text_col = QVBoxLayout()
    text_col.setContentsMargins(0, 0, 0, 0)
    text_col.setSpacing(3)
    title_label = QLabel(title, card)
    title_label.setObjectName("stepTitle")
    desc_label = QLabel(description, card)
    desc_label.setObjectName("stepDesc")
    text_col.addWidget(title_label)
    text_col.addWidget(desc_label)

    layout.addWidget(number_label, 0, Qt.AlignmentFlag.AlignTop)
    layout.addLayout(text_col, 1)
    return card


class MainWindow(QMainWindow):
    """The application shell. All dialogs are in-window modals over this host."""

    def __init__(self, engine: PdfEngine | None = None) -> None:
        super().__init__()
        self.engine = engine or PdfEngine()
        self.settings = QSettings(ORG_NAME, SETTINGS_APP_NAME)
        self._modal: ModalBase | None = None
        self._force_close = False

        self._import_worker: ImportWorker | None = None
        self._import_progress: ImportProgressDialog | None = None
        self._import_queue: list[str] = []
        self._current_import_batch: list[str] = []
        self._import_total = 0
        self._import_completed = 0
        self._import_ok = 0
        self._import_failures: list[tuple[str, str]] = []
        self._pending_import_failures: list[tuple[str, str]] = []

        self.setWindowTitle(APP_TITLE)
        self.setWindowIcon(logo_icon())
        self.setMinimumSize(1160, 760)
        self.resize(1440, 920)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(self._on_status_timeout)

        self._loader = ThumbnailLoader(self.engine, self)
        self._loader.start()

        self.board = PageBoard(self._loader)

        self._build_ui()
        self._build_order_shortcuts()

        self.board.pagesChanged.connect(self._on_pages_changed)
        self.board.selectionChanged.connect(self._on_selection_changed)
        self.board.previewRequested.connect(self._preview_page)
        self._pages_page.installEventFilter(self)

        geometry = self.settings.value("geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)
        self._update_ui()
        self.setFocus()

    # ----- construction ----------------------------------------------------------
    def _build_ui(self) -> None:
        root = QWidget(self)
        root.setObjectName("root")
        root.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCentralWidget(root)

        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._header = self._build_header()
        layout.addWidget(self._header)

        body = QWidget(root)
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        self._sidebar = self._build_sidebar(body)
        body_layout.addWidget(self._sidebar)

        self._main_column = QWidget(body)
        main_layout = QVBoxLayout(self._main_column)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self._stack = QStackedWidget(self._main_column)
        self._empty_page = self._build_empty_page(self._stack)
        self._pages_page = self._build_pages_page(self._stack)
        self._stack.addWidget(self._empty_page)
        self._stack.addWidget(self._pages_page)
        main_layout.addWidget(self._stack)
        body_layout.addWidget(self._main_column, 1)
        layout.addWidget(body, 1)

        self._status_bar = self._build_status_bar(root)
        layout.addWidget(self._status_bar)

    def _build_header(self) -> QWidget:
        header = QWidget(self)
        header.setObjectName("headerBar")
        header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        header.setFixedHeight(86)

        layout = QHBoxLayout(header)
        layout.setContentsMargins(26, 0, 40, 0)
        layout.setSpacing(0)

        logo = QLabel(header)
        logo.setFixedSize(44, 44)
        logo.setPixmap(logo_pixmap(44))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(logo)

        layout.addSpacing(14)
        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(2)
        title = QLabel("PDF 工作台", header)
        title.setObjectName("headerTitle")
        subtitle = QLabel("本地处理 · 文件不上传", header)
        subtitle.setObjectName("headerSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        layout.addLayout(title_col)
        layout.addStretch(1)

        pill = QFrame(header)
        pill.setObjectName("localPill")
        pill.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        pill.setFixedHeight(30)
        pill_layout = QHBoxLayout(pill)
        pill_layout.setContentsMargins(12, 0, 13, 0)
        pill_layout.setSpacing(7)
        pill_layout.addWidget(Dot(ACCENT, 8, pill))
        pill_text = QLabel("全程本地 · 无需登录", pill)
        pill_text.setObjectName("localPillText")
        pill_layout.addWidget(pill_text)
        layout.addWidget(pill)
        layout.addSpacing(18)

        self._add_button = make_button(
            "添加文件",
            "addButton",
            icon_name="plus",
            icon_color=INK,
            icon_size=18,
            height=44,
            width=126,
            parent=header,
        )
        self._add_button.clicked.connect(self._pick_files)
        layout.addWidget(self._add_button)
        layout.addSpacing(12)

        self._export_button = make_button(
            "导出 PDF",
            "exportButton",
            icon_name="doc",
            icon_color="#FFFFFF",
            disabled_color="#B4B7AF",
            icon_size=18,
            height=44,
            width=126,
            parent=header,
        )
        self._export_button.clicked.connect(lambda: self._open_export_dialog("export"))
        layout.addWidget(self._export_button)
        self._header = header
        return header

    def _make_nav(
        self,
        parent: QWidget,
        text: str,
        icon_name: str,
        slot=None,
        *,
        active: bool = False,
    ) -> QPushButton:
        button = make_button(
            text,
            "navButton",
            icon_name=icon_name,
            icon_color=INK_SOFT,
            icon_size=18,
            height=40,
            parent=parent,
        )
        if active:
            button.setProperty("active", True)
        if slot is not None:
            button.clicked.connect(slot)
        return button

    def _build_sidebar(self, parent: QWidget) -> QWidget:
        sidebar = QWidget(parent)
        sidebar.setObjectName("sidebar")
        sidebar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sidebar.setFixedWidth(236)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 26, 14, 18)
        layout.setSpacing(0)

        def group_label(text: str) -> QLabel:
            label = QLabel(text, sidebar)
            label.setObjectName("groupLabel")
            label.setFixedHeight(22)
            return label

        nav_font = QFont(sidebar.font())

        layout.addWidget(group_label("工作区"))
        layout.addSpacing(4)
        self._nav_workbench = self._make_nav(
            sidebar, "页面工作台", "doc", active=True
        )
        layout.addWidget(self._nav_workbench)
        self._nav_add = self._make_nav(sidebar, "添加文件", "plus", self._pick_files)
        layout.addWidget(self._nav_add)

        layout.addSpacing(18)
        layout.addWidget(group_label("页面操作"))
        layout.addSpacing(4)
        self._nav_rotate = self._make_nav(
            sidebar, "旋转页面", "rotate", self._rotate_action
        )
        self._nav_rotate.setToolTip("旋转所选页面；没有选中时旋转全部页面")
        self._nav_crop = self._make_nav(
            sidebar, "裁剪页面", "crop", self._open_crop_dialog
        )
        self._nav_crop.setToolTip("裁剪所选页面；没有选中时裁剪全部页面")
        self._nav_split = self._make_nav(
            sidebar, "拆分文档", "split", self._open_split_dialog
        )
        self._nav_split.setToolTip("把页面池拆分成多个 PDF；不会改动工作区")
        self._nav_delete = self._make_nav(
            sidebar, "删除所选", "trash", self._confirm_delete_selected
        )
        layout.addWidget(self._nav_rotate)
        layout.addWidget(self._nav_crop)
        layout.addWidget(self._nav_split)
        layout.addWidget(self._nav_delete)

        layout.addSpacing(18)
        layout.addWidget(group_label("文件工具"))
        layout.addSpacing(4)
        self._nav_compress = self._make_nav(
            sidebar, "压缩 PDF", "compress", lambda: self._open_export_dialog("compress")
        )
        self._nav_convert = self._make_nav(
            sidebar, "格式转换", "convert", self._open_convert_dialog
        )
        self._nav_convert.setToolTip("导出为图片、Word 或 PPT；不会改动工作区")
        layout.addWidget(self._nav_compress)
        layout.addWidget(self._nav_convert)

        layout.addStretch(1)

        clear_box = QWidget(sidebar)
        clear_layout = QVBoxLayout(clear_box)
        clear_layout.setContentsMargins(10, 0, 0, 0)
        clear_layout.setSpacing(0)
        self._clear_title = QPushButton("清空工作区", clear_box)
        self._clear_title.setObjectName("clearTitle")
        self._clear_title.setFixedHeight(22)
        self._clear_title.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._clear_title.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_title.clicked.connect(self._confirm_clear_workspace)
        self._clear_sub = QPushButton("移除全部页面", clear_box)
        self._clear_sub.setObjectName("clearSub")
        self._clear_sub.setIcon(make_icon("trash", SOFT_MUTED, 13, disabled_color="#D0CFC9"))
        self._clear_sub.setIconSize(QSize(13, 13))
        self._clear_sub.setFixedHeight(22)
        self._clear_sub.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._clear_sub.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_sub.clicked.connect(self._confirm_clear_workspace)
        clear_layout.addWidget(self._clear_title)
        clear_layout.addWidget(self._clear_sub)
        layout.addWidget(clear_box)
        layout.addSpacing(12)

        info = QFrame(sidebar)
        info.setObjectName("infoCard")
        info.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        info.setFixedHeight(102)
        info_layout = QHBoxLayout(info)
        info_layout.setContentsMargins(14, 12, 12, 12)
        info_layout.setSpacing(10)
        lock = QLabel(info)
        lock.setFixedSize(18, 18)
        lock.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lock.setPixmap(make_icon("lock", ACCENT_DARK, 16).pixmap(16, 16))
        info_layout.addWidget(lock, 0, Qt.AlignmentFlag.AlignTop)
        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(4)
        info_title = QLabel("文件只在本机处理", info)
        info_title.setObjectName("infoTitle")
        info_desc = QLabel(
            "不会上传到云端，也不依赖网络。\nOffice 转换由本机\nLibreOffice 完成。",
            info,
        )
        info_desc.setObjectName("infoDesc")
        info_desc.setWordWrap(True)
        text_col.addWidget(info_title)
        text_col.addWidget(info_desc)
        info_layout.addLayout(text_col, 1)
        layout.addWidget(info)
        self._sidebar = sidebar
        return sidebar

    def _build_empty_page(self, parent: QWidget) -> QWidget:
        page = QWidget(parent)
        page.setObjectName("emptyPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(36, 26, 36, 34)
        layout.setSpacing(0)

        panel = QFrame(page)
        panel.setObjectName("emptyPanel")
        panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(40, 30, 40, 36)
        panel_layout.setSpacing(0)
        panel_layout.addStretch(1)

        illustration = EmptyIllustration(panel)
        panel_layout.addWidget(illustration, 0, Qt.AlignmentFlag.AlignHCenter)
        panel_layout.addSpacing(8)

        title = QLabel("把文件拖到这里，\n开始整理你的页面", panel)
        title.setObjectName("emptyTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        panel_layout.addWidget(title)
        panel_layout.addSpacing(10)

        subtitle = QLabel(
            "支持 PDF、Word、Excel、PPT 与图片；Office 文件会自动转换为 PDF 页面。",
            panel,
        )
        subtitle.setObjectName("emptySubtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        panel_layout.addWidget(subtitle)
        panel_layout.addSpacing(20)

        self._empty_choose = make_button(
            "选择文件",
            "primaryButton",
            icon_name="plus",
            icon_color="#FFFFFF",
            disabled_color="#E7F1ED",
            icon_size=17,
            height=44,
            width=150,
            parent=panel,
        )
        self._empty_choose.clicked.connect(self._pick_files)
        panel_layout.addWidget(self._empty_choose, 0, Qt.AlignmentFlag.AlignHCenter)
        panel_layout.addSpacing(30)

        steps_row = QHBoxLayout()
        steps_row.setContentsMargins(0, 0, 0, 0)
        steps_row.setSpacing(16)
        steps_row.addStretch(1)
        steps_row.addWidget(_make_step_card(1, "添加文件", "PDF / Office / 图片自动转页面", panel))
        steps_row.addWidget(_make_step_card(2, "整理页面", "拖拽排序、拆分、裁剪、旋转", panel))
        steps_row.addWidget(_make_step_card(3, "压缩并导出", "选择全部或部分页面导出 PDF", panel))
        steps_row.addStretch(1)
        panel_layout.addLayout(steps_row)
        panel_layout.addStretch(1)

        layout.addWidget(panel, 1)
        self._empty_page = page
        return page

    def _build_pages_page(self, parent: QWidget) -> QWidget:
        page = QWidget(parent)
        page.setObjectName("pagesPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 26, 16, 0)
        layout.setSpacing(0)

        title_row = QHBoxLayout()
        title_row.setContentsMargins(20, 0, 20, 0)
        title_row.setSpacing(0)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(4)
        self._page_title = QLabel("页面", page)
        self._page_title.setObjectName("pageTitle")
        self._page_subtitle = QLabel("共 0 页 · 已选 0 页 · 来自 0 个文件", page)
        self._page_subtitle.setObjectName("pageSubtitle")
        title_col.addWidget(self._page_title)
        title_col.addWidget(self._page_subtitle)
        title_row.addLayout(title_col)
        title_row.addStretch(1)

        order_hint = QFrame(page)
        order_hint.setObjectName("orderHint")
        order_hint.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        order_hint.setFixedHeight(26)
        hint_layout = QHBoxLayout(order_hint)
        hint_layout.setContentsMargins(12, 0, 12, 0)
        hint_layout.setSpacing(6)
        grip = QLabel(order_hint)
        grip.setFixedSize(14, 14)
        grip.setPixmap(make_icon("grip", SOFT_MUTED, 14).pixmap(14, 14))
        hint_text = QLabel("拖动可排序 · 双击卡片可预览", order_hint)
        hint_text.setObjectName("orderHintText")
        hint_layout.addWidget(grip)
        hint_layout.addWidget(hint_text)
        title_row.addWidget(order_hint, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addSpacing(18)

        self._select_all_button = make_button(
            "全选", "linkButton", height=28, parent=page
        )
        self._select_all_button.setMinimumWidth(52)
        self._select_all_button.clicked.connect(self._select_all_clicked)
        title_row.addWidget(self._select_all_button, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(title_row)
        layout.addSpacing(18)

        scroll = QScrollArea(page)
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.viewport().setAutoFillBackground(False)
        scroll.setStyleSheet("background: transparent;")

        content = QWidget(scroll)
        content.setObjectName("pageScrollContent")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        content_layout.addWidget(self.board, 1)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)
        self._page_scroll = scroll

        # Floating selection bar, positioned in resizeEvent()/eventFilter().
        self._selection_bar = self._build_selection_bar(page)
        self._selection_bar.hide()
        self._pages_page = page
        return page

    def _build_selection_bar(self, parent: QWidget) -> QFrame:
        bar = QFrame(parent)
        bar.setObjectName("selectionBar")
        bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        bar.setFixedHeight(44)

        layout = QHBoxLayout(bar)
        layout.setContentsMargins(18, 0, 8, 0)
        layout.setSpacing(2)
        self._selection_count = QLabel("已选 0 页", bar)
        self._selection_count.setObjectName("selectionBarCount")
        layout.addWidget(self._selection_count)
        layout.addSpacing(8)

        divider = QFrame(bar)
        divider.setObjectName("selectionBarDivider")
        divider.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        divider.setFixedSize(1, 20)
        layout.addWidget(divider)
        layout.addSpacing(8)

        def bar_button(text: str, icon_name: str, slot) -> QPushButton:
            button = make_button(
                text,
                "selectionBarButton",
                icon_name=icon_name,
                icon_color="#FFFFFF",
                disabled_color="#6C8A7F",
                icon_size=15,
                height=30,
                parent=bar,
            )
            button.setMinimumWidth(60)
            button.clicked.connect(slot)
            return button

        self._bar_preview = bar_button("预览", "eye", self._preview_selected)
        self._bar_preview.setToolTip("放大预览所选页面（也可以直接双击卡片）")
        self._bar_rotate = bar_button("旋转", "rotate", self._rotate_action)
        self._bar_crop = bar_button("裁剪", "crop", self._open_crop_dialog)
        self._bar_crop.setToolTip("裁剪所选页面")
        self._bar_extract = bar_button(
            "提取",
            "doc",
            lambda: self._open_export_dialog("extract", initial_scope="selected"),
        )
        self._bar_delete = bar_button("删除", "trash", self._confirm_delete_selected)
        for button in (
            self._bar_preview,
            self._bar_rotate,
            self._bar_crop,
            self._bar_extract,
            self._bar_delete,
        ):
            layout.addWidget(button)
        bar.adjustSize()
        return bar

    def _build_status_bar(self, parent: QWidget) -> QWidget:
        bar = QWidget(parent)
        bar.setObjectName("statusBar")
        bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        bar.setFixedHeight(40)

        layout = QHBoxLayout(bar)
        layout.setContentsMargins(26, 0, 40, 0)
        layout.setSpacing(8)
        layout.addWidget(Dot(ACCENT, 8, bar))
        self._status_label = QLabel(WAITING_STATUS, bar)
        self._status_label.setObjectName("statusText")
        layout.addWidget(self._status_label)
        layout.addStretch(1)
        self._status_count = QLabel("0 页 · PDF 工作台", bar)
        self._status_count.setObjectName("statusCount")
        layout.addWidget(self._status_count)
        self._status_bar = bar
        return bar

    def _build_order_shortcuts(self) -> None:
        # Keyboard handling lives in keyPressEvent so modal line edits keep
        # their normal Delete / Ctrl+A behaviour.
        self._shortcut_hint = None

    # ----- state & layout --------------------------------------------------------
    def _is_importing(self) -> bool:
        return self._import_worker is not None or bool(self._import_queue)

    def _position_selection_bar(self) -> None:
        bar = self._selection_bar
        bar.adjustSize()
        x = (self._pages_page.width() - bar.width()) // 2
        y = self._pages_page.height() - bar.height() - 22
        bar.move(max(0, x), max(0, y))
        bar.raise_()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if watched is self._pages_page and event.type() == QEvent.Type.Resize:
            self._position_selection_bar()
        return super().eventFilter(watched, event)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._modal is not None:
            self._modal.on_host_resized()
        if hasattr(self, "_selection_bar"):
            self._position_selection_bar()

    def _set_status(self, text: str, *, transient: bool = False) -> None:
        self._status_label.setText(text)
        if transient:
            self._status_timer.start(4500)
        else:
            self._status_timer.stop()

    def _ready_message(self) -> str:
        if self.board.page_count > 0:
            return READY_STATUS
        return WAITING_STATUS

    def _on_status_timeout(self) -> None:
        if self._is_importing():
            return
        self._status_label.setText(self._ready_message())

    def _update_ui(self) -> None:
        count = self.board.page_count
        selected = self.board.selected_count
        files = {item.original_path for item in self.board.pages}

        self._stack.setCurrentIndex(1 if count else 0)
        self._page_subtitle.setText(
            f"共 {count} 页 · 已选 {selected} 页 · 来自 {len(files)} 个文件"
        )
        self._select_all_button.setText(
            "取消全选" if count and selected == count else "全选"
        )
        self._select_all_button.setEnabled(count > 0)
        self._export_button.setEnabled(count > 0)
        self._nav_rotate.setEnabled(count > 0)
        self._nav_delete.setEnabled(selected > 0)
        self._nav_compress.setEnabled(count > 0)
        self._nav_crop.setEnabled(count > 0)
        self._nav_split.setEnabled(count > 0)
        self._nav_convert.setEnabled(count > 0)
        self._clear_title.setEnabled(count > 0)
        self._clear_sub.setEnabled(count > 0)

        self._selection_count.setText(f"已选 {selected} 页")
        self._selection_bar.setVisible(selected > 0)
        self._position_selection_bar()
        self._status_count.setText(f"{count} 页 · PDF 工作台")

        current = self._status_label.text()
        if count == 0 and not self._is_importing():
            self._set_status(WAITING_STATUS)
        elif count > 0 and not self._is_importing() and current in (
            WAITING_STATUS,
            READY_STATUS,
        ):
            self._set_status(READY_STATUS)

    def _on_pages_changed(self) -> None:
        self._update_ui()

    def _on_selection_changed(self) -> None:
        self._update_ui()

    # ----- modal host hooks ------------------------------------------------------
    def _modal_opened(self, modal: ModalBase) -> None:
        self._modal = modal
        central = self.centralWidget()
        if central is not None:
            central.setEnabled(False)

    def _modal_closed(self, modal: ModalBase) -> None:
        if self._modal is modal:
            self._modal = None
        central = self.centralWidget()
        if central is not None:
            central.setEnabled(True)
        self._update_ui()
        self.setFocus()
        if self._modal is None:
            self._maybe_report_import_failures()

    # ----- page preview ----------------------------------------------------------
    def _preview_selected(self) -> None:
        if self._modal is not None or self.board.selected_count == 0:
            return
        self._show_preview(self.board.selected_items(), 0)

    def _preview_page(self, uid: str) -> None:
        """Open the preview for a double-clicked card, paging through the selection."""
        if self._modal is not None:
            return
        pages = self.board.pages
        if not pages or uid not in {item.uid for item in pages}:
            return
        if uid in self.board.selected_uids():
            items = self.board.selected_items()
            index = [item.uid for item in items].index(uid)
        else:
            items = [item for item in pages if item.uid == uid]
            index = 0
        self._show_preview(items, index)

    def _show_preview(self, items: list[PageItem], index: int) -> None:
        if not items:
            return
        dialog = PreviewDialog(self, self.engine, items, index)
        dialog.setFocus()

    # ----- stage-two tools -------------------------------------------------------
    def _open_crop_dialog(self) -> None:
        if self._modal is not None or self.board.page_count == 0:
            return
        dialog = CropDialog(self, self.engine, self.board)
        dialog.setFocus()

    def _open_split_dialog(self) -> None:
        if self._modal is not None or self.board.page_count == 0:
            return
        dialog = SplitDialog(self, self.engine, self.board)
        dialog.setFocus()

    def _open_convert_dialog(self) -> None:
        if self._modal is not None or self.board.page_count == 0:
            return
        dialog = ConvertDialog(self, self.engine, self.board)
        dialog.setFocus()

    def _on_crop_applied(self, updated: list[PageItem]) -> None:
        self.board.update_items(updated)
        self._set_status(f"已裁剪 {len(updated)} 个页面", transient=True)

    def _on_batch_finished(self, result: BatchResult, kind: str) -> None:
        if kind == "split":
            self._set_status(
                f"已拆分为 {len(result.files)} 个 PDF · 共 {result.page_count} 页",
                transient=True,
            )
            return
        if len(result.files) == 1:
            name = os.path.basename(result.files[0].path)
        else:
            name = f"{len(result.files)} 个 {result.label.upper()} 文件"
        self._set_status(
            f"已转换 {name} · {result.page_count} 页 · {format_bytes(result.total_bytes)}",
            transient=True,
        )

    # ----- page actions ----------------------------------------------------------
    def _select_all_clicked(self) -> None:
        if self.board.page_count == 0:
            return
        if self.board.selected_count == self.board.page_count:
            self.board.clear_selection()
        else:
            self.board.select_all()

    def _rotate_action(self) -> None:
        if self.board.page_count == 0:
            return
        if self.board.selected_count:
            changed = self.board.rotate_selected()
        else:
            uids = [item.uid for item in self.board.pages]
            self.board.set_selected_uids(uids, emit=False)
            try:
                changed = self.board.rotate_selected()
            finally:
                self.board.clear_selection()
        if changed:
            self._set_status(f"已旋转 {changed} 个页面", transient=True)

    def _confirm_delete_selected(self) -> None:
        if self._modal is not None or self.board.selected_count == 0:
            return
        selected = self.board.selected_count
        total = self.board.page_count
        if selected == total:
            title = "清空工作区"
            message = (
                f"将从工作区移除全部 {total} 个页面。\n"
                "只影响当前工作区，不会修改你的原始文件。"
            )
            label = "移除全部页面"
        else:
            title = "删除所选页面"
            message = (
                f"将从工作区移除所选的 {selected} 个页面（共 {total} 页）。\n"
                "只影响当前工作区，不会修改你的原始文件。"
            )
            label = "移除所选页面"
        MessageDialog(
            self,
            title,
            message,
            icon_name="warning",
            buttons=[
                ("取消", "secondary", None),
                (label, "danger", self._do_delete_selected),
            ],
            width=520,
        )

    def _do_delete_selected(self) -> None:
        removed = self.board.delete_selected()
        if removed:
            self._set_status(f"已移除 {removed} 个页面", transient=True)

    def _confirm_clear_workspace(self) -> None:
        if self._modal is not None or self.board.page_count == 0:
            return
        total = self.board.page_count
        MessageDialog(
            self,
            "清空工作区",
            (
                f"将移除工作区中的全部 {total} 个页面。\n"
                "只影响当前工作区，不会修改你的原始文件。"
            ),
            icon_name="warning",
            buttons=[
                ("取消", "secondary", None),
                ("清空工作区", "danger", self._do_clear_workspace),
            ],
            width=500,
        )

    def _do_clear_workspace(self) -> None:
        self.board.clear_all()
        self._set_status("已清空工作区", transient=True)

    # ----- export / compress -----------------------------------------------------
    def _open_export_dialog(
        self,
        mode: str,
        *,
        initial_scope: str | None = None,
        preset: str | None = None,
    ) -> None:
        if self._modal is not None:
            return
        if self.board.page_count == 0:
            return
        if mode == "extract" and self.board.selected_count == 0:
            return
        dialog = ExportDialog(
            self,
            self.engine,
            self.board,
            mode=mode,
            initial_scope=initial_scope,
            preset=preset,
        )
        dialog.setFocus()

    def _on_export_finished(self, result: ExportResult, mode: str = "export") -> None:
        verb = {"compress": "压缩", "extract": "提取"}.get(mode, "导出")
        name = os.path.basename(result.path)
        self._set_status(
            f"已{verb} {name} · {result.page_count} 页 · {format_bytes(result.output_bytes)}",
            transient=True,
        )

    # ----- file import -----------------------------------------------------------
    def _last_dir(self) -> str:
        saved = str(self.settings.value("last_dir", "") or "")
        if saved and os.path.isdir(saved):
            return saved
        documents = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation
        )
        if documents and os.path.isdir(documents):
            return documents
        return os.path.expanduser("~")

    def _pick_files(self) -> None:
        if self._modal is not None:
            return
        paths, _selected_filter = QFileDialog.getOpenFileNames(
            self, "添加文件", self._last_dir(), FILE_DIALOG_FILTER
        )
        if paths:
            self.settings.setValue("last_dir", os.path.dirname(paths[0]))
            self._enqueue_imports(paths)

    def _local_paths_from_mime(self, mime) -> list[str]:
        if mime is None or not mime.hasUrls():
            return []
        paths: list[str] = []
        for url in mime.urls():
            if url.isLocalFile():
                local = url.toLocalFile()
                if os.path.exists(local):
                    paths.append(local)
        return paths

    def _expand_paths(self, paths: list[str]) -> list[str]:
        expanded: list[str] = []
        for path in paths:
            if os.path.isdir(path):
                try:
                    names = sorted(os.listdir(path))
                except OSError:
                    continue
                for name in names:
                    full = os.path.join(path, name)
                    if (
                        os.path.isfile(full)
                        and os.path.splitext(full)[1].lower() in SUPPORTED_EXTENSIONS
                    ):
                        expanded.append(full)
            elif os.path.isfile(path):
                expanded.append(path)
        return expanded

    def _import_phase_for(self, path: str) -> str:
        ext = os.path.splitext(path)[1].lower()
        if ext in PDF_EXTENSIONS:
            return "正在读取 PDF 页面…"
        if ext in IMAGE_EXTENSIONS:
            return "正在载入图片…"
        if ext in OFFICE_EXTENSIONS:
            return "正在转换为 PDF 页面…"
        return "正在准备页面…"

    def _enqueue_imports(self, paths: list[str]) -> None:
        if self._modal is not None:
            return
        cleaned = self._expand_paths(paths)
        if not cleaned:
            self._set_status(
                "没有可添加的文件 · 支持 PDF、Office 与图片", transient=True
            )
            return
        was_idle = not self._is_importing()
        if was_idle:
            self._import_ok = 0
            self._import_failures = []
            self._pending_import_failures = []
            self.settings.setValue("last_dir", os.path.dirname(cleaned[0]))
            self._import_total = len(cleaned)
            self._import_completed = 0
            self._current_import_batch = []
            self._import_queue.extend(cleaned)
            progress = ImportProgressDialog(self, self._import_total)
            self._import_progress = progress
            progress.show_modal()
            progress.set_progress(0, self._import_total)
            self._start_next_import_batch()
        else:
            self._import_queue.extend(cleaned)
            self._import_total += len(cleaned)
            if self._import_progress is not None:
                self._import_progress.set_progress(
                    self._import_completed, self._import_total
                )

    def _start_next_import_batch(self) -> None:
        if not self._import_queue:
            return
        batch = self._import_queue
        self._import_queue = []
        self._current_import_batch = list(batch)
        worker = ImportWorker(self.engine, batch, self)
        self._import_worker = worker
        worker.progress.connect(self._on_import_progress)
        worker.fileImported.connect(self._on_file_imported)
        worker.fileFailed.connect(self._on_file_failed)
        worker.finishedAll.connect(self._on_import_finished)
        self._set_status(
            f"正在添加文件（{self._import_completed}/{self._import_total}）…"
        )
        if self._import_progress is not None and batch:
            self._import_progress.set_current(
                self._import_completed,
                self._import_total,
                os.path.basename(batch[0]),
                self._import_phase_for(batch[0]),
            )
        worker.start()

    def _on_import_progress(self, index: int, total: int) -> None:
        # _import_completed already counts the files finished earlier in this
        # batch, so it is exactly the number of completed files right now.
        completed_before = self._import_completed
        self._set_status(
            f"正在添加文件（{completed_before + 1}/{self._import_total}）…"
        )
        progress = self._import_progress
        if progress is not None:
            batch = self._current_import_batch
            path = batch[index] if 0 <= index < len(batch) else ""
            progress.set_current(
                completed_before,
                self._import_total,
                os.path.basename(path),
                self._import_phase_for(path),
            )

    def _advance_import_progress(self) -> None:
        self._import_completed = min(
            self._import_total, self._import_completed + 1
        )
        progress = self._import_progress
        if progress is not None:
            progress.set_progress(self._import_completed, self._import_total)

    def _on_file_imported(self, result: ImportResult) -> None:
        self._import_ok += 1
        self.board.append_pages(result.items)
        self._advance_import_progress()
        self._update_ui()

    def _on_file_failed(self, path: str, message: str) -> None:
        self._import_failures.append((os.path.basename(path), message))
        self._advance_import_progress()

    def _release_import_worker(self) -> None:
        worker = self._import_worker
        self._import_worker = None
        if worker is not None:
            worker.wait(2000)
            worker.deleteLater()

    def _on_import_finished(self, ok: int, failed: int) -> None:
        self._release_import_worker()
        if self._import_queue:
            self._start_next_import_batch()
            return
        progress = self._import_progress
        self._import_progress = None
        self._current_import_batch = []
        if self._import_failures:
            self._pending_import_failures = list(self._import_failures)
        self._set_status(self._ready_message())
        self._update_ui()
        if progress is not None and self._modal is progress:
            # _modal_closed() reports any pending failures after the blocking
            # progress card has gone away.
            progress.dismiss()
        else:
            self._maybe_report_import_failures()

    def _maybe_report_import_failures(self) -> None:
        if (
            self._pending_import_failures
            and self._modal is None
            and not self._is_importing()
        ):
            self._import_failures = self._pending_import_failures
            self._pending_import_failures = []
            self._show_import_failures()

    def _show_import_failures(self) -> None:
        if not self._import_failures:
            return
        failures = self._import_failures
        self._import_failures = []
        failed_count = len(failures)
        lines = [f"{name}：{message}" for name, message in failures[:6]]
        if failed_count > 6:
            lines.append(f"…还有 {failed_count - 6} 个文件未能添加")
        title = "部分文件未能添加" if self.board.page_count > 0 else "文件未能添加"
        message = (
            f"以下 {failed_count} 个文件没有加入工作区：\n\n"
            + "\n".join(f"• {line}" for line in lines)
        )
        self._set_status(
            f"已就绪 · {failed_count} 个文件未能添加"
            if self.board.page_count > 0
            else "文件未能添加",
            transient=True,
        )
        MessageDialog(
            self,
            title,
            message,
            icon_name="warning",
            buttons=[("知道了", "primary", None)],
            width=560,
        )

    # ----- drag & drop whole files onto the window -------------------------------
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if self._modal is not None:
            event.ignore()
            return
        if self._local_paths_from_mime(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        if self._modal is not None:
            event.ignore()
            return
        if self._local_paths_from_mime(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        if self._modal is not None:
            event.ignore()
            return
        paths = self._local_paths_from_mime(event.mimeData())
        if not paths:
            event.ignore()
            return
        event.acceptProposedAction()
        self._enqueue_imports(paths)

    # ----- keyboard --------------------------------------------------------------
    def keyPressEvent(self, event) -> None:  # noqa: N802
        if self._modal is not None:
            super().keyPressEvent(event)
            return
        key = event.key()
        modifiers = event.modifiers()
        if key == Qt.Key.Key_Delete and self.board.selected_count:
            self._confirm_delete_selected()
            event.accept()
            return
        if (
            key == Qt.Key.Key_A
            and modifiers & Qt.KeyboardModifier.ControlModifier
            and self.board.page_count
        ):
            self.board.select_all()
            event.accept()
            return
        if key == Qt.Key.Key_O and modifiers & Qt.KeyboardModifier.ControlModifier:
            self._pick_files()
            event.accept()
            return
        if key == Qt.Key.Key_Escape and self.board.selected_count:
            self.board.clear_selection()
            event.accept()
            return
        super().keyPressEvent(event)

    # ----- shutdown --------------------------------------------------------------
    def closeEvent(self, event) -> None:  # noqa: N802
        if self._modal is not None:
            event.ignore()
            self._modal._try_close()
            return
        if self._is_importing() and not self._force_close:
            event.ignore()
            MessageDialog(
                self,
                "文件还在处理中",
                "现在退出会中断正在进行的添加或转换。",
                icon_name="warning",
                buttons=[
                    ("继续处理", "secondary", None),
                    ("停止并退出", "danger", self._force_close_now),
                ],
                width=500,
            )
            return
        self._shutdown()
        event.accept()

    def _force_close_now(self) -> None:
        self._force_close = True
        self.close()

    def _shutdown(self) -> None:
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.sync()
        worker = self._import_worker
        if worker is not None and worker.isRunning():
            worker.requestInterruption()
            worker.wait(5000)
        self._loader.stop()
