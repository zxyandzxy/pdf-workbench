# 第三方组件与许可声明

PDF 工作台本身以 **GNU Affero General Public License v3.0 or later（AGPL-3.0-or-later）** 发布，见根目录 `LICENSE`。
本项目在运行或发布时使用下列第三方组件；它们的版权归各自作者所有，并适用各自的许可证。

| 组件 | 用途 | 许可证 | 项目地址 |
| --- | --- | --- | --- |
| PyMuPDF / MuPDF | PDF 解析、渲染、页面操作与压缩 | AGPL-3.0（或商业许可） | https://github.com/pymupdf/PyMuPDF |
| Qt for Python (PySide6) | 桌面界面 | LGPL-3.0（另有商业许可） | https://doc.qt.io/qtforpython-6/ |
| Qt (Core / Gui / Widgets / Svg) | PySide6 运行时 | LGPL-3.0 / GPL-3.0 等 | https://www.qt.io/licensing/ |
| Pillow | 图片读取与转换 | MIT-CMU | https://python-pillow.org/ |
| python-docx | 生成图片版 Word 文档 | MIT | https://github.com/python-openxml/python-docx |
| python-pptx | 生成图片版 PowerPoint 文档 | MIT | https://github.com/scanny/python-pptx |
| lxml | Office 文档 XML 处理 | BSD-3-Clause | https://lxml.de/ |
| XlsxWriter | 生成 Office 兼容文件时使用的依赖 | BSD-2-Clause | https://xlsxwriter.readthedocs.io/ |
| LibreOffice | Office 文档转 PDF（**外部前置依赖，不随安装包捆绑**） | MPL-2.0 | https://www.libreoffice.org/ |

## 分发说明

- 由于 PyMuPDF 采用 AGPL-3.0，本项目将整体以 AGPL-3.0-or-later 开源，并在公开仓库中提供完整对应源码。
- 如果需要闭源分发或商业授权，请先自行取得 PyMuPDF 的商业许可，并评估 PySide6（LGPL-3.0）和 LibreOffice（MPL-2.0）的分发义务。
- Windows / macOS 安装包中的 Qt 动态库以可替换的独立文件形式分发；相应的许可证文本可从 Qt 官方仓库获取。
- `LibreOffice` 由用户单独安装，安装包中不包含其二进制文件。未安装 LibreOffice 时，PDF 合并、拆分、裁剪、压缩、页面整理、导出与图片转换仍可使用；Office 文档导入和 Office 导出不可用。

## 完整许可证文本

- AGPL-3.0：根目录 `LICENSE`（https://www.gnu.org/licenses/agpl-3.0.txt）
- LGPL-3.0：https://www.gnu.org/licenses/lgpl-3.0.txt
- MPL-2.0：https://www.mozilla.org/MPL/2.0/
- MIT / BSD 许可证文本见各组件源码仓库。
