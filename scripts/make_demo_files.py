#!/usr/bin/env python
"""Build the small local sample set used for screenshots and manual smoke tests."""

from __future__ import annotations

import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".demo"
FONT_REGULAR = r"C:\Windows\Fonts\simhei.ttf"
FONT_BOLD = r"C:\Windows\Fonts\simhei.ttf"

GREEN = (0.18, 0.44, 0.37)
GREEN_DARK = (0.14, 0.35, 0.29)
GREEN_SOFT = (0.89, 0.94, 0.91)
INK = (0.14, 0.15, 0.14)
MUTED = (0.54, 0.56, 0.53)
LINE = (0.77, 0.78, 0.75)
CREAM = (0.97, 0.95, 0.91)
PAPER = (1.0, 0.995, 0.98)
TAN = (0.72, 0.43, 0.29)
BEIGE = (0.93, 0.80, 0.65)
RED = (0.72, 0.23, 0.18)
PAGE_W, PAGE_H = 595, 842


def rgb(color, alpha=1.0):
    return (color[0], color[1], color[2])


class Canvas:
    def __init__(self, doc: pymupdf.Document, background=PAPER):
        self.page = doc.new_page(width=PAGE_W, height=PAGE_H)
        self.page.insert_font(fontname="reg", fontfile=FONT_REGULAR)

    def rect(self, x, y, w, h, color, alpha=1.0, radius=None):
        rect = pymupdf.Rect(x, y, x + w, y + h)
        if radius:
            self.page.draw_rect(rect, color=rgb(color, alpha), fill=rgb(color, alpha), radius=radius)
        else:
            self.page.draw_rect(rect, color=rgb(color, alpha), fill=rgb(color, alpha))

    def line(self, x1, y1, x2, y2, color=LINE, width=0.8, alpha=1.0):
        self.page.draw_line((x1, y1), (x2, y2), color=rgb(color, alpha), width=width)

    def circle(self, cx, cy, r, color, fill=False, width=1.0, alpha=1.0):
        self.page.draw_circle(
            pymupdf.Point(cx, cy),
            r,
            color=rgb(color, alpha),
            fill=rgb(color, alpha) if fill else None,
            width=width,
            fill_opacity=alpha,
        )

    def text(self, x, y, value, size=12, color=INK, bold=False, align=0, max_width=500):
        font = "reg"
        if "\n" in value:
            rect = pymupdf.Rect(x, y, x + max_width, y + 400)
            self.page.insert_textbox(
                rect, value, fontname=font, fontsize=size, color=rgb(color), align=align, lineheight=1.35
            )
        else:
            self.page.insert_text(
                (x, y), value, fontname=font, fontsize=size, color=rgb(color)
            )

    def seal(self, cx, cy, r=34):
        red = rgb(RED)
        self.page.draw_oval(pymupdf.Rect(cx - r, cy - r, cx + r, cy + r), color=red, width=2.4)
        self.page.insert_text((cx - 18, cy + 8), "合同", fontname="reg", fontsize=17, color=red)


def save(doc, name):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / name
    doc.set_metadata(
        {
            "title": name.removesuffix(".pdf"),
            "author": "PDF 工作台",
            "creator": "PDF 工作台 demo",
            "producer": "PyMuPDF",
        }
    )
    doc.save(path, garbage=3, deflate=True)
    doc.close()
    print("wrote", path)


def quarterly_report():
    doc = pymupdf.open()
    # page 1: cover
    c = Canvas(doc)
    c.rect(72, 52, 451, 110, GREEN_DARK)
    c.text(94, 92, "QUARTERLY REPORT", size=10, color=(1, 1, 1))
    c.text(94, 90, "2026 年度\n季度报告", size=24, color=(1, 1, 1))
    c.rect(94, 178, 385, 1, LINE)
    c.rect(72, 202, 451, 140, GREEN_SOFT)
    c.text(94, 228, "PREPARED FOR THE BOARD", size=9, color=MUTED)
    c.text(94, 264, "经营概况 · 业务回顾", size=17, color=INK)
    c.text(94, 294, "2026 年第四季度", size=11, color=MUTED)
    c.rect(94, 318, 130, 6, GREEN)
    for i, h in enumerate((30, 46, 38, 62, 78, 54, 96)):
        c.rect(88 + i * 30, 500 - h, 16, h, GREEN if i % 2 else (0.55, 0.74, 0.66))
    c.line(72, 500, 523, 500, LINE, 1)
    c.text(72, 532, "01", size=11, color=GREEN)
    c.text(72, 760, "2026 · Q4", size=9, color=MUTED)
    # page 2: overview
    c = Canvas(doc)
    c.rect(90, 60, 415, 230, (0.95, 0.93, 0.89), radius=0.08)
    c.circle(220, 150, 56, GREEN, fill=True)
    c.circle(185, 135, 56, (0.93, 0.78, 0.6), fill=True)
    c.rect(300, 92, 140, 5, INK)
    c.rect(300, 108, 118, 5, LINE)
    c.rect(300, 124, 128, 5, LINE)
    c.rect(300, 140, 90, 5, LINE)
    c.text(90, 318, "数据概览", size=20, color=INK)
    for i, h in enumerate((36, 58, 44, 72, 54, 88, 66, 96)):
        c.rect(110 + i * 48, 610 - h, 22, h, GREEN if i % 3 else (0.55, 0.74, 0.66))
    c.line(90, 610, 505, 610, LINE)
    c.text(90, 650, "收入保持增长，成本结构持续优化", size=11, color=MUTED)
    c.text(90, 782, "02", size=10, color=MUTED)
    # page 3: trend
    c = Canvas(doc)
    c.text(90, 100, "趋势与展望", size=24, color=INK)
    pts = [(90, 300), (150, 270), (210, 285), (270, 240), (330, 255), (390, 205), (470, 190)]
    for a, b in zip(pts, pts[1:]):
        c.line(a[0], a[1], b[0], b[1], GREEN, 2.2)
    c.line(90, 338, 500, 338, LINE, 1)
    for i, y in enumerate((110, 132, 110, 150)):
        c.rect(90, 384 + i * 24, 380 - i * 32, 5, LINE)
    c.text(90, 520, "增长来自续约、增购与新客户", size=12, color=GREEN_DARK)
    for i, t in enumerate(("续约率维持高位", "重点产品线稳步放量", "交付效率继续改善")):
        c.circle(96, 552 + i * 26, 3, GREEN, fill=True)
        c.text(108, 557 + i * 26, t, size=10.5, color=INK)
    c.text(90, 782, "03", size=10, color=MUTED)
    save(doc, "季度报告.pdf")


def contract_scan():
    doc = pymupdf.open()
    c = Canvas(doc)
    c.rect(90, 96, 415, 1, LINE)
    c.text(222, 148, "合  同", size=30, color=INK)
    c.text(266, 182, "CONTRACT", size=9, color=MUTED)
    c.rect(150, 218, 295, 1, LINE)
    for y in (260, 292, 324, 356):
        c.rect(136, y, 323, 4, LINE)
    c.text(120, 432, "甲方（盖章）：", size=11, color=INK)
    c.line(220, 437, 440, 437, LINE)
    c.rect(136, 476, 323, 4, LINE)
    c.rect(136, 498, 262, 4, LINE)
    c.text(120, 596, "乙方（签字）：", size=11, color=INK)
    c.line(220, 601, 440, 601, LINE)
    c.seal(376, 596, 36)
    c.rect(136, 662, 323, 4, LINE)
    c.text(120, 706, "日期：    年    月    日", size=10, color=MUTED)
    # page 2: signature page
    c = Canvas(doc)
    c.text(180, 130, "签 署 页", size=26, color=INK)
    c.text(120, 210, "本页为合同签署页，与合同正文具有同等法律效力。", size=10, color=MUTED)
    c.line(120, 236, 470, 236, LINE)
    for y in (280, 308, 336, 366):
        c.rect(120, y, 320, 4, LINE)
    c.line(120, 450, 470, 450, LINE)
    c.text(120, 492, "甲方（盖章）：", size=11, color=INK)
    c.line(220, 497, 400, 497, LINE)
    c.text(120, 590, "乙方（签字）：", size=11, color=INK)
    c.line(220, 595, 400, 595, LINE)
    c.seal(408, 588, 32)
    c.text(120, 688, "日期：    年    月    日", size=10, color=MUTED)
    save(doc, "合同扫描件.pdf")


def product_manual():
    doc = pymupdf.open()
    c = Canvas(doc)
    c.rect(72, 52, 451, 210, (0.72, 0.43, 0.29))
    c.circle(305, 132, 52, BEIGE, fill=True)
    c.text(94, 96, "PRODUCT GUIDE", size=10, color=(1, 1, 1))
    c.rect(72, 262, 451, 270, (0.86, 0.67, 0.48))
    c.text(94, 374, "产品手册", size=33, color=(1, 1, 1))
    c.text(94, 398, "PRODUCT BROCHURE", size=9, color=(1, 0.95, 0.87))
    c.text(94, 462, "2026", size=16, color=(1, 1, 1))
    c.rect(72, 532, 451, 1, LINE)
    for i, w in enumerate((220, 160, 180)):
        c.rect(94, 570 + i * 18, w, 3, LINE)
    # page 2
    c = Canvas(doc)
    c.text(84, 98, "PRODUCT LINE", size=9, color=MUTED)
    c.text(84, 132, "轻量、安静、好用", size=22, color=INK)
    c.rect(84, 164, 190, 118, (0.86, 0.67, 0.48), radius=0.06)
    c.rect(288, 164, 190, 118, GREEN_SOFT, radius=0.06)
    c.circle(150, 222, 26, BEIGE, fill=True)
    c.circle(352, 222, 26, (0.55, 0.74, 0.66), fill=True)
    for i, t in enumerate(("系列一", "系列二", "系列三", "系列四")):
        c.text(84 + (i % 2) * 204, 322 + (i // 2) * 38, t, size=12, color=INK)
        c.rect(84 + (i % 2) * 204, 332 + (i // 2) * 38, 150, 3, LINE)
    c.rect(84, 436, 394, 114, CREAM, radius=0.06)
    c.text(102, 470, "为日常工作而设计", size=14, color=GREEN_DARK)
    c.text(102, 496, "简洁的操作，可靠的细节。", size=10, color=MUTED)
    save(doc, "产品手册.pdf")


def attendees():
    doc = pymupdf.open()
    c = Canvas(doc)
    c.rect(0, 0, PAGE_W, 96, GREEN_DARK)
    c.text(60, 60, "参会名单 · 2026", size=21, color=(1, 1, 1))
    c.line(60, 132, 535, 132, LINE)
    rows = 16
    for i in range(rows):
        y = 160 + i * 34
        c.text(66, y, f"{i + 1:02d}", size=9, color=MUTED)
        c.text(108, y, ("王明", "李华", "张敏", "赵磊", "陈静", "周涛", "吴雪", "徐晨")[i % 8], size=10, color=INK)
        c.text(240, y, ("产品部", "设计部", "市场部", "运营部")[i % 4], size=10, color=MUTED)
        c.text(360, y, ("主会场", "分会场 A", "分会场 B")[i % 3], size=10, color=MUTED)
        c.rect(108, y + 8, 380, 0.6, LINE)
    c.text(60, 782, "会议签到使用", size=10, color=MUTED)
    save(doc, "参会名单.pdf")


def project_plan():
    doc = pymupdf.open()
    c = Canvas(doc)
    c.text(84, 100, "项目实施方案", size=25, color=INK)
    c.rect(84, 118, 42, 4, GREEN)
    c.text(84, 162, "01 背景与目标", size=13, color=GREEN_DARK)
    for i, w in enumerate((390, 360, 410, 280)):
        c.rect(84, 184 + i * 20, w, 4, LINE)
    c.rect(84, 290, 411, 1, LINE)
    c.text(84, 326, "02 实施路径", size=13, color=GREEN_DARK)
    for i, (t, desc) in enumerate(
        (("准备阶段", "明确范围与节奏"), ("执行阶段", "按里程碑推进"), ("复盘阶段", "沉淀方法与经验"))
    ):
        y = 366 + i * 66
        c.circle(94, y - 4, 5, GREEN, fill=True)
        c.text(112, y, t, size=11.5, color=INK)
        c.text(112, y + 18, desc, size=9.5, color=MUTED)
        c.rect(112, y + 28, 342, 0.6, LINE)
    c.text(84, 782, "01", size=10, color=MUTED)
    # page 2
    c = Canvas(doc)
    c.text(84, 100, "下一步行动", size=24, color=INK)
    for i, (label, width) in enumerate((("确认需求", 360), ("搭建工作台", 400), ("小范围试用", 330), ("收集反馈", 380))):
        y = 170 + i * 92
        c.text(84, y, f"0{i + 1}", size=11, color=(0.6, 0.65, 0.6))
        c.text(130, y + 2, label, size=15, color=INK)
        c.rect(130, y + 20, width, 4, LINE)
        c.rect(130, y + 36, 300 - i * 22, 3, (0.9, 0.88, 0.84))
    c.rect(84, 600, 411, 88, GREEN_SOFT, radius=0.07)
    c.text(104, 638, "先完成一个能用的版本，再逐步补齐。", size=12.5, color=GREEN_DARK)
    c.text(104, 662, "每一步都请确认效果。", size=10, color=MUTED)
    c.text(84, 782, "02", size=10, color=MUTED)
    save(doc, "项目方案.pdf")


if __name__ == "__main__":
    OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".demo"
    quarterly_report()
    contract_scan()
    product_manual()
    attendees()
    project_plan()
    print("done ->", OUT)
