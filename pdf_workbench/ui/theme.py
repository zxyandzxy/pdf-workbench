"""Palette, fonts and Qt stylesheet for the warm, paper-like visual language."""

from __future__ import annotations

BG = "#F4F1EA"
SURFACE = "#FFFFFF"
SURFACE_SOFT = "#FCFAF6"
SIDEBAR = "#FCFAF4"
INK = "#232723"
INK_SOFT = "#4C514A"
MUTED = "#8A8F86"
SOFT_MUTED = "#A7ABA3"
LINE = "#E5DFD3"
LINE_STRONG = "#D6CFC2"
ACCENT = "#2E6F5E"
ACCENT_DARK = "#24594B"
ACCENT_HOVER = "#276252"
ACCENT_SOFT = "#E6F0EB"
ACCENT_SOFT_HOVER = "#DCEAE2"
THUMB_BG = "#F3EFE7"
DANGER = "#B14B3A"
DANGER_SOFT = "#FBEFEC"
SELECTION_BAR = "#1F3B33"

FONT_FAMILY = "Microsoft YaHei UI"
FONT_FALLBACKS = '"Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif'


def app_stylesheet() -> str:
    return f"""
* {{
    font-family: {FONT_FALLBACKS};
    font-size: 13px;
    color: {INK};
}}
QWidget {{
    outline: none;
}}
QWidget#root {{
    background: {BG};
}}
QWidget#headerBar {{
    background: {BG};
    border-bottom: 1px solid {LINE};
}}
QLabel#headerTitle {{
    font-size: 23px;
    font-weight: 700;
    color: {INK};
}}
QLabel#headerSubtitle {{
    font-size: 12px;
    color: {MUTED};
}}
QFrame#localPill {{
    background: {ACCENT_SOFT};
    border-radius: 15px;
}}
QLabel#localPillText {{
    color: {ACCENT_DARK};
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#addButton {{
    background: {SURFACE};
    border: 1px solid {LINE_STRONG};
    border-radius: 12px;
    padding: 0 16px 0 12px;
    color: {INK};
    font-size: 13.5px;
    font-weight: 600;
    min-height: 42px;
}}
QPushButton#addButton:hover {{
    background: #FBF9F5;
    border-color: #C8C0B2;
}}
QPushButton#addButton:pressed {{
    background: #F3EFE7;
}}
QPushButton#addButton:disabled {{
    background: #EFEBE2;
    border-color: #E7E1D4;
    color: {SOFT_MUTED};
}}
QPushButton#exportButton {{
    background: {ACCENT};
    border: none;
    border-radius: 12px;
    padding: 0 16px 0 12px;
    color: #FFFFFF;
    font-size: 13.5px;
    font-weight: 600;
    min-height: 42px;
}}
QPushButton#exportButton:hover {{
    background: {ACCENT_HOVER};
}}
QPushButton#exportButton:pressed {{
    background: {ACCENT_DARK};
}}
QPushButton#exportButton:disabled {{
    background: #EDE9E0;
    color: #B4B7AF;
}}
QWidget#sidebar {{
    background: {SIDEBAR};
    border-right: 1px solid {LINE};
}}
QLabel#groupLabel {{
    color: {MUTED};
    font-size: 12px;
    padding-left: 10px;
}}
QPushButton#navButton {{
    background: transparent;
    border: none;
    border-radius: 10px;
    text-align: left;
    padding: 0 12px;
    height: 40px;
    color: {INK};
    font-size: 13.5px;
    font-weight: 500;
}}
QPushButton#navButton:hover {{
    background: #F4F1E8;
}}
QPushButton#navButton[active="true"] {{
    background: #EEF6F1;
    color: {ACCENT_DARK};
    font-weight: 700;
}}
QPushButton#navButton:disabled {{
    color: #B9BBB4;
}}
QFrame#infoCard {{
    background: #FFFFFF;
    border: 1px solid {LINE};
    border-radius: 14px;
}}
QLabel#infoTitle {{
    font-size: 12.5px;
    font-weight: 700;
    color: {INK};
}}
QLabel#infoDesc {{
    font-size: 10px;
    color: {MUTED};
}}
QFrame#emptyPanel {{
    background: {SURFACE_SOFT};
    border: 1px solid {LINE};
    border-radius: 22px;
}}
QLabel#emptyTitle {{
    font-size: 25px;
    font-weight: 700;
    color: {INK};
}}
QLabel#emptySubtitle {{
    font-size: 12.5px;
    color: {MUTED};
}}
QFrame#stepCard {{
    background: #FFFFFF;
    border: 1px solid #E8E2D6;
    border-radius: 14px;
}}
QLabel#stepNumber {{
    background: {ACCENT_SOFT};
    color: {ACCENT_DARK};
    border-radius: 13px;
    font-size: 12px;
    font-weight: 700;
}}
QLabel#stepTitle {{
    font-size: 13px;
    font-weight: 700;
    color: {INK};
}}
QLabel#stepDesc {{
    font-size: 11px;
    color: {MUTED};
}}
QPushButton#primaryButton {{
    background: {ACCENT};
    border: none;
    border-radius: 11px;
    color: #FFFFFF;
    font-size: 13.5px;
    font-weight: 600;
    padding: 0 20px;
    min-height: 42px;
}}
QPushButton#primaryButton:hover {{
    background: {ACCENT_HOVER};
}}
QPushButton#primaryButton:pressed {{
    background: {ACCENT_DARK};
}}
QPushButton#primaryButton:disabled {{
    background: #C6D6CE;
    color: #F3F5F3;
}}
QPushButton#secondaryButton {{
    background: {SURFACE};
    border: 1px solid #D8D2C6;
    border-radius: 9px;
    color: {INK};
    font-size: 13px;
    font-weight: 600;
    min-height: 40px;
    padding: 0 14px;
}}
QPushButton#secondaryButton:hover {{
    background: #FAF8F4;
    border-color: #C8C1B4;
}}
QPushButton#secondaryButton:pressed {{
    background: #F1EDE5;
}}
QPushButton#secondaryButton:disabled {{
    color: {SOFT_MUTED};
    background: #F5F2EC;
}}
QPushButton#iconButton {{
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 4px;
}}
QPushButton#iconButton:hover {{
    background: #F0ECE3;
}}
QPushButton#linkButton {{
    background: transparent;
    border: none;
    color: {ACCENT_DARK};
    font-size: 12.5px;
    font-weight: 700;
    padding: 4px 6px;
}}
QPushButton#linkButton:hover {{
    color: {ACCENT};
}}
QLabel#pageTitle {{
    font-size: 23px;
    font-weight: 700;
    color: {INK};
}}
QLabel#pageSubtitle {{
    font-size: 12.5px;
    color: {MUTED};
}}
QFrame#orderHint {{
    background: #EEEBE3;
    border-radius: 12px;
}}
QLabel#orderHintText {{
    color: #8F948C;
    font-size: 11.5px;
}}
QListView#pageList {{
    background: transparent;
    border: none;
    padding: 0px;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 9px;
    margin: 2px 0 2px 0;
}}
QScrollBar::handle:vertical {{
    background: #D8D1C4;
    border-radius: 4px;
    min-height: 36px;
}}
QScrollBar::handle:vertical:hover {{
    background: #C5BDAE;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
    background: transparent;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QFrame#selectionBar {{
    background: {SELECTION_BAR};
    border-radius: 12px;
}}
QLabel#selectionBarCount {{
    color: #FFFFFF;
    font-size: 13px;
    font-weight: 600;
}}
QFrame#selectionBarDivider {{
    background: rgba(255, 255, 255, 0.22);
    max-width: 1px;
    min-width: 1px;
}}
QPushButton#selectionBarButton {{
    background: transparent;
    border: none;
    color: #F5F7F5;
    font-size: 12.5px;
    font-weight: 500;
    padding: 6px 9px;
    border-radius: 7px;
}}
QPushButton#selectionBarButton:hover {{
    background: rgba(255, 255, 255, 0.12);
    color: #FFFFFF;
}}
QPushButton#selectionBarButton:disabled {{
    color: rgba(255, 255, 255, 0.38);
}}
QWidget#statusBar {{
    background: {BG};
    border-top: 1px solid {LINE};
}}
QLabel#statusText {{
    font-size: 12px;
    color: {INK_SOFT};
}}
QLabel#statusCount {{
    font-size: 12px;
    color: {MUTED};
}}
QFrame#dialogCard {{
    background: {SURFACE_SOFT};
    border: 1px solid #E3DCCF;
    border-radius: 20px;
}}
QLabel#dialogTitle {{
    font-size: 20px;
    font-weight: 700;
    color: {INK};
}}
QLabel#dialogSubtitle {{
    font-size: 12px;
    color: {MUTED};
}}
QLabel#dialogBadge {{
    background: {ACCENT_SOFT};
    border-radius: 10px;
}}
QFrame#divider {{
    background: {LINE};
    max-height: 1px;
    min-height: 1px;
    border: none;
}}
QLabel#sectionLabel {{
    font-size: 13px;
    font-weight: 700;
    color: {INK};
}}
QLabel#hintLabel {{
    font-size: 11.5px;
    color: {MUTED};
}}
QLabel#smallHintLabel {{
    font-size: 11px;
    color: {SOFT_MUTED};
}}
QLabel#errorLabel {{
    font-size: 12px;
    color: {DANGER};
    background: {DANGER_SOFT};
    border: 1px solid #F1D5CE;
    border-radius: 8px;
    padding: 8px 10px;
}}
QLabel#fieldLabel {{
    font-size: 12.5px;
    color: {MUTED};
}}
QFrame#fieldFrame {{
    background: {SURFACE_SOFT};
    border: 1px solid {LINE_STRONG};
    border-radius: 8px;
    min-height: 40px;
}}
QFrame#fieldFrame[focused="true"] {{
    border: 1px solid {ACCENT};
    background: #FFFFFF;
}}
QLineEdit#textField {{
    background: transparent;
    border: none;
    padding: 0 2px 0 11px;
    font-size: 12.5px;
    color: {INK};
    selection-background-color: {ACCENT};
    selection-color: #FFFFFF;
}}
QLineEdit#textField:read-only {{
    color: {INK};
}}
QLabel#suffixLabel {{
    color: {MUTED};
    font-size: 12.5px;
    font-weight: 600;
    padding-right: 12px;
}}
QPushButton#chooseFolderButton {{
    background: {SURFACE};
    border: 1px solid #D8D2C6;
    border-radius: 9px;
    color: {INK};
    font-size: 12.5px;
    font-weight: 600;
    min-height: 40px;
    padding: 0 12px;
}}
QPushButton#chooseFolderButton:hover {{
    background: #FAF8F4;
}}
QGraphicsView {{
    background: transparent;
    border: none;
}}
QScrollArea#pageScroll {{
    background: transparent;
    border: none;
}}
QScrollArea#pageScroll > QWidget > QWidget {{
    background: transparent;
}}
QWidget#pageScrollContent, QWidget#pageBoard {{
    background: transparent;
}}
QFrame#pageCard {{
    background: {SURFACE};
    border: 1px solid {LINE};
    border-radius: 16px;
}}
QFrame#pageCard:hover {{
    border-color: {LINE_STRONG};
}}
QFrame#pageCard[selected="true"] {{
    border: 2px solid {ACCENT};
}}
QFrame#thumbBox {{
    background: {THUMB_BG};
    border: none;
    border-radius: 10px;
}}
QLabel#cardNumber {{
    color: {INK};
    font-size: 12.5px;
    font-weight: 700;
}}
QLabel#cardName {{
    color: {INK};
    font-size: 12.5px;
    font-weight: 700;
}}
QLabel#cardSource {{
    color: {MUTED};
    font-size: 10.5px;
}}
QFrame#choiceCard {{
    background: #FBF9F5;
    border: 1px solid {LINE_STRONG};
    border-radius: 12px;
}}
QFrame#choiceCard:hover {{
    background: #FFFDF9;
    border-color: #C8C0B2;
}}
QFrame#choiceCard[selected="true"] {{
    background: #F3F9F5;
    border: 1.5px solid {ACCENT};
}}
QFrame#choiceCard:disabled {{
    background: #F5F2EC;
    border-color: #ECE6DA;
}}
QLabel#choiceTitle {{
    color: {INK};
    font-size: 13px;
    font-weight: 700;
    background: transparent;
}}
QLabel#choiceSubtitle {{
    color: {MUTED};
    font-size: 11px;
    background: transparent;
}}
QFrame#choiceCard:disabled QLabel#choiceTitle {{
    color: {SOFT_MUTED};
}}
QPushButton#clearTitle {{
    background: transparent;
    border: none;
    color: #7F857D;
    font-size: 12px;
    text-align: left;
    padding: 0;
    min-height: 20px;
}}
QPushButton#clearTitle:hover {{
    color: {INK};
}}
QPushButton#clearSub {{
    background: transparent;
    border: none;
    color: #9EA299;
    font-size: 11px;
    text-align: left;
    padding: 0;
    min-height: 20px;
}}
QPushButton#clearSub:hover {{
    color: {INK_SOFT};
}}
QPushButton#clearTitle:disabled, QPushButton#clearSub:disabled {{
    color: #C4C5BE;
}}
QPushButton#dangerButton {{
    background: {DANGER};
    border: none;
    border-radius: 10px;
    color: #FFFFFF;
    font-size: 13px;
    font-weight: 600;
    min-height: 40px;
    padding: 0 16px;
}}
QPushButton#dangerButton:hover {{
    background: #9C4031;
}}
QLabel#noticeBody {{
    color: {INK_SOFT};
    font-size: 12.5px;
    background: transparent;
}}
QFrame#segmentedControl {{
    background: #EAE4D8;
    border: none;
    border-radius: 10px;
}}
QPushButton#segmentButton {{
    background: transparent;
    border: none;
    border-radius: 8px;
    color: {MUTED};
    font-size: 12px;
    font-weight: 600;
    padding: 0 8px;
    min-height: 28px;
}}
QPushButton#segmentButton:hover {{
    color: {INK_SOFT};
}}
QPushButton#segmentButton:checked {{
    background: {SURFACE};
    color: {INK};
}}
QPushButton#segmentButton:disabled {{
    color: #B8B7B0;
}}
QFrame#labeledField {{
    background: {SURFACE_SOFT};
    border: 1px solid {LINE_STRONG};
    border-radius: 9px;
}}
QLabel#fieldCaption {{
    color: {MUTED};
    font-size: 10.5px;
    background: transparent;
}}
QLineEdit#inlineField {{
    background: transparent;
    border: none;
    padding: 0;
    margin: 0;
    color: {INK};
    font-size: 13px;
    font-weight: 700;
    selection-background-color: {ACCENT};
    selection-color: #FFFFFF;
}}
QLabel#inlineSuffix {{
    color: {MUTED};
    font-size: 10.5px;
    padding-bottom: 1px;
    background: transparent;
}}
QFrame#formatRow {{
    background: #FBF9F5;
    border: 1px solid {LINE_STRONG};
    border-radius: 12px;
}}
QFrame#formatRow:hover {{
    background: #FFFDF9;
    border-color: #C8C0B2;
}}
QFrame#formatRow[selected="true"] {{
    background: #F3F9F5;
    border: 1.5px solid {ACCENT};
}}
QRadioButton#formatRadio {{
    color: {INK};
    font-size: 13px;
    font-weight: 700;
    spacing: 8px;
    background: transparent;
}}
QRadioButton#formatRadio::indicator {{
    width: 14px;
    height: 14px;
    border-radius: 8px;
    border: 1px solid #C8C0B2;
    background: #FFFFFF;
}}
QRadioButton#formatRadio::indicator:hover {{
    border-color: {ACCENT};
}}
QRadioButton#formatRadio::indicator:checked {{
    border: 4px solid {ACCENT};
    background: #FFFFFF;
}}
QLabel#formatDescription {{
    color: {MUTED};
    font-size: 11.5px;
    background: transparent;
}}
QLabel#inlineCaption {{
    color: {MUTED};
    font-size: 11px;
    background: transparent;
}}
QFrame#rangeListPanel, QFrame#previewPanel {{
    background: {SURFACE_SOFT};
    border: 1px solid {LINE};
    border-radius: 12px;
}}
QScrollArea#rangeScroll, QScrollArea#previewScroll {{
    background: transparent;
    border: none;
}}
QScrollArea#rangeScroll > QWidget > QWidget, QScrollArea#previewScroll > QWidget > QWidget {{
    background: transparent;
}}
QSpinBox#pageSpin {{
    background: #FBF9F5;
    border: 1px solid {LINE_STRONG};
    border-radius: 8px;
    color: {INK};
    font-size: 12.5px;
    font-weight: 700;
    padding-left: 8px;
    padding-right: 20px;
    min-height: 30px;
    selection-background-color: {ACCENT};
    selection-color: #FFFFFF;
}}
QSpinBox#pageSpin:focus {{
    border-color: {ACCENT};
    background: #FFFFFF;
}}
QSpinBox#pageSpin:disabled {{
    color: {SOFT_MUTED};
    background: #F3F0E9;
}}
QPushButton#addRangeButton {{
    background: transparent;
    border: none;
    color: {ACCENT_DARK};
    font-size: 12px;
    font-weight: 700;
    text-align: left;
    padding: 0 2px;
    min-height: 22px;
}}
QPushButton#addRangeButton:hover {{
    color: {ACCENT};
}}
QPushButton#rowRemoveButton {{
    background: transparent;
    border: none;
    border-radius: 10px;
    padding: 0;
    min-height: 22px;
}}
QPushButton#rowRemoveButton:hover {{
    background: #F0E9DE;
}}
QPushButton#rowRemoveButton:disabled {{
    background: transparent;
}}
QFrame#cropPreviewPanel {{
    background: {SURFACE_SOFT};
    border: 1px solid {LINE};
    border-radius: 16px;
}}
QFrame#cropInfoCard {{
    background: #F0F6F2;
    border: 1px solid #DCE9E1;
    border-radius: 12px;
}}
QLabel#cropInfoTitle {{
    color: {INK};
    font-size: 12px;
    font-weight: 700;
    background: transparent;
}}
QLabel#cropInfoBullet {{
    color: {INK_SOFT};
    font-size: 11px;
    background: transparent;
}}
QLabel#cropSourceLabel, QLabel#cropPageLabel {{
    color: {MUTED};
    font-size: 11.5px;
    background: transparent;
}}
QPushButton#cropNavButton {{
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 2px;
    min-height: 22px;
}}
QPushButton#cropNavButton:hover {{
    background: #F0E9DE;
}}
QPushButton#cropNavButton:disabled {{
    background: transparent;
}}
QPushButton#linkButton {{
    background: transparent;
    border: none;
    color: {ACCENT_DARK};
    font-size: 12px;
    font-weight: 600;
    padding: 0;
    min-height: 22px;
}}
QPushButton#linkButton:hover {{
    color: {ACCENT};
}}
QLabel#previewTitle {{
    color: {INK};
    font-size: 12px;
    font-weight: 700;
    background: transparent;
}}
QLabel#previewMeta {{
    color: {MUTED};
    font-size: 11px;
    background: transparent;
}}
QLabel#previewFileName {{
    color: {INK};
    font-size: 11.5px;
    background: transparent;
}}
QLabel#previewPageCount {{
    color: {MUTED};
    font-size: 11px;
    background: transparent;
}}
QLabel#previewError {{
    color: {DANGER};
    font-size: 12px;
    background: transparent;
}}
QLabel#filenameSuffix {{
    color: {MUTED};
    font-size: 12.5px;
    font-weight: 600;
    padding-right: 12px;
}}
QFrame#resultPanel {{
    background: {SURFACE};
    border: 1px solid {LINE};
    border-radius: 14px;
}}
QLabel#resultFileName {{
    color: {INK};
    font-size: 14px;
    font-weight: 700;
    background: transparent;
}}
QLabel#resultMeta {{
    color: {MUTED};
    font-size: 11.5px;
    background: transparent;
}}
QLabel#resultPath {{
    color: {MUTED};
    font-size: 11px;
    background: transparent;
}}
QLabel#progressFileName {{
    color: {INK};
    font-size: 14px;
    font-weight: 600;
    background: transparent;
}}
QLabel#progressPhase {{
    color: {MUTED};
    font-size: 12px;
    background: transparent;
}}
QLabel#progressCount {{
    color: {INK_SOFT};
    font-size: 11.5px;
    background: transparent;
}}
QLabel#progressHint {{
    color: {MUTED};
    font-size: 11px;
    background: transparent;
}}
QProgressBar#importProgress {{
    background: #EAE4D9;
    border: none;
    border-radius: 5px;
    min-height: 10px;
    max-height: 10px;
}}
QProgressBar#importProgress::chunk {{
    background: {ACCENT};
    border-radius: 5px;
}}
QFrame#previewStage {{
    background: #EDE8DE;
    border: 1px solid {LINE};
    border-radius: 14px;
}}
QScrollArea#previewScroll {{
    background: transparent;
    border: none;
}}
QWidget#previewCanvas {{
    background: transparent;
}}
QLabel#previewImage {{
    background: #FFFFFF;
    border: 1px solid #DCD5C8;
}}
QLabel#previewLoading {{
    background: transparent;
    color: {MUTED};
    font-size: 12px;
}}
QLabel#previewError {{
    background: transparent;
    color: {DANGER};
    font-size: 12px;
}}
QLabel#previewSource {{
    color: {INK_SOFT};
    font-size: 12px;
    background: transparent;
}}
QLabel#previewPageInfo {{
    color: {INK_SOFT};
    font-size: 12px;
    background: transparent;
}}
QLabel#previewZoomLabel {{
    color: {MUTED};
    font-size: 11.5px;
    background: transparent;
}}
QPushButton#pagerButton {{
    background: {SURFACE};
    border: 1px solid {LINE};
    border-radius: 8px;
    padding: 0;
    min-width: 32px;
    max-width: 32px;
    min-height: 32px;
    max-height: 32px;
}}
QPushButton#pagerButton:hover {{
    background: #FBF9F5;
    border-color: {LINE_STRONG};
}}
QPushButton#pagerButton:pressed {{
    background: #F1ECE3;
}}
QPushButton#pagerButton:disabled {{
    background: #F3EFE7;
    border-color: #EAE4D9;
    color: {SOFT_MUTED};
}}
QToolTip {{
    background: #2B312D;
    color: #FFFFFF;
    border: none;
    padding: 7px 9px;
    font-size: 12px;
}}
"""


# Backwards-friendly alias for code that imports the palette name.
COLORS = {
    "bg": BG,
    "surface": SURFACE,
    "surface_soft": SURFACE_SOFT,
    "sidebar": SIDEBAR,
    "ink": INK,
    "muted": MUTED,
    "soft_muted": SOFT_MUTED,
    "line": LINE,
    "accent": ACCENT,
    "accent_dark": ACCENT_DARK,
    "accent_soft": ACCENT_SOFT,
}
