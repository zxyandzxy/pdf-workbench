# PDF 工作台

本地优先的 PDF 与办公文件处理工作台，面向 Windows 与 macOS。把 PDF、Word、Excel、PPT 和图片加入同一个页面池，整理好页面后导出为一份新的 PDF。所有文件都在本机处理，不上传、不需要账号，也不依赖网络。

技术栈：PySide6 · PyMuPDF · Pillow · python-docx / python-pptx · LibreOffice（可选，用于 Office 文件）。

![页面工作台](docs/screenshots/main-pages.png)

## 下载与安装

安装包由 GitHub Actions 自动构建，发布在本仓库的 [GitHub Releases](../../releases/latest) 页面，仓库中不存放二进制文件。

### Windows

1. 在 Releases 页面下载 `PDFWorkbench-<版本>-win-x64-setup.exe`（以及对应的 `.sha256` 校验文件）。
2. 运行安装包，按向导完成安装。安装到当前用户目录，不需要管理员权限；默认创建桌面快捷方式，可从开始菜单或桌面启动。
3. 系统要求：Windows 10（1809 或更高版本）/ Windows 11，64 位 x64。

> 安装包目前未做代码签名，首次运行可能出现 SmartScreen 提示。点击“更多信息 → 仍要运行”即可。

### macOS

1. 在 Releases 页面按芯片类型下载：
   - Apple Silicon（M 系列）：`PDFWorkbench-<版本>-macos-arm64.dmg`
   - Intel：`PDFWorkbench-<版本>-macos-x64.dmg`
2. 打开 DMG，把 `PDFWorkbench.app` 拖入“应用程序”文件夹。
3. 系统要求：macOS 13 或更高版本（Qt 6.11 的最低支持版本）。

> 当前 macOS 安装包未签名、未公证。首次打开如被拦截，请在 Finder 中右键 `PDFWorkbench.app` → “打开” → 确认打开；或到“系统设置 → 隐私与安全性”中点击“仍要打开”。如果仍失败，可在终端执行：
>
> ```bash
> xattr -dr com.apple.quarantine /Applications/PDFWorkbench.app
> ```

### 需要安装 LibreOffice

PDF 合并、拆分、裁剪、压缩、排序、预览，以及图片转 PDF、PDF 转图片 / Word / PPT **不需要** LibreOffice。

**Word、Excel、PPT 转 PDF** 需要本机安装 [LibreOffice](https://www.libreoffice.org/download/download-libreoffice/)。Windows 使用官方安装包即可；macOS 也可执行 `brew install --cask libreoffice`。安装后把 `LibreOffice.app` 放在 `/Applications` 中，重新启动 PDF 工作台即可识别。若未安装，导入 Office 文件时会在弹窗中提示原因，其他功能不受影响。

## 功能

- **统一页面池工作流**：添加 PDF / Office / 图片 → 自动变成 PDF 页面进入同一个页面池 → 自由排序、旋转、裁剪、预览、提取、拆分或导出。多个 PDF 一起加入页面池再导出，就是 PDF 合并。
- **页面预览**：双击任意页面卡片，或选中页面后点击底部“预览”。支持放大、缩小、适合窗口、100% 原始比例、上一页/下一页和键盘翻页，适合查看合同、扫描件等小字内容。
- **阻塞式导入进度**：选择文件后立即显示加载进度弹窗，逐个文件显示当前文件名、处理阶段和总进度（例如“已完成 4 / 10 个文件”）。处理完成前无法操作主界面，完成后自动关闭；失败文件会汇总提示，不会中断其余文件。
- **页面整理**：多选、全选、拖动排序、旋转、删除、清空、提取所选；卡片序号是当前页面池中的位置，副标题始终标注来源文件与原始页码。
- **裁剪页面**：左侧大图预览 + 可拖动裁剪框（四角与四边手柄），或直接输入上/下/左/右毫米边距。可应用到所选页面或全部页面，多页按当前页比例套用；“重置”恢复整页。原文件不会被改写。
- **拆分文档**：数字窗格配置要输出的页码区间（默认每个连续区段一行），也可以选择“每 N 页”。每行生成一个 PDF，文件名如 `拆分结果_第1-3页.pdf`；范围按卡片序号，必须完整覆盖选定的全部页面且不重叠。
- **导出 PDF**：导出全部页面或仅所选页面；三档压缩预设：
  - **无损**：清理冗余数据与压缩数据流，不降低图片分辨率；
  - **推荐**：降低图片体积，适合大多数 PDF（默认用于“压缩 PDF”入口）；
  - **强压缩**：更小体积，图片清晰度降低。
- **压缩 PDF / 提取**：左侧“压缩 PDF”复用导出弹窗并默认选中“推荐”；底部“提取所选”只导出所选页面。输出不会覆盖任何原始文件。
- **格式转换**：PDF 页面转 PNG / JPG（逐页文件）、Word 图片版、PPT 图片版；可选 150 / 300 DPI。Word 图片版保留原页面尺寸与方向，PPT 图片版每页一张图片、按 16:9 居中，**文字不可编辑**。
- **本地处理**：所有处理在本机完成，临时文件与缓存只写入本机用户目录；界面与产物不依赖网络。

### 快捷键

| 操作 | 快捷键 |
| --- | --- |
| 添加文件 | `Ctrl+O` |
| 全选页面 | `Ctrl+A` |
| 删除所选页面 | `Delete` |
| 取消选择 / 关闭弹窗 | `Esc` |
| 预览中上一页 / 下一页 | `←` / `→` |
| 预览中适合窗口 / 原始比例 | `0` / `1` |
| 预览中放大 / 缩小 | `+` / `-`（或按住 `Ctrl` 滚动滚轮） |

## 典型用法

1. 点击“添加文件”或把文件 / 文件夹拖进窗口，等待加载进度完成。
2. 在页面池中拖动卡片排序，双击卡片预览，选择页面后使用底部栏或左侧栏旋转、裁剪、提取、删除。
3. 需要拆分时打开“拆分文档”；需要其他格式时打开“格式转换”。
4. 点击“导出 PDF”或“压缩 PDF”，选择范围、压缩档位和保存位置，完成后直接打开输出目录。

## 界面截图

![页面预览](docs/screenshots/dialog-preview.png)

<details>
<summary>查看更多截图（空状态、加载进度、预览放大、裁剪、拆分、转换、导出与压缩）</summary>

### 空状态

![空状态](docs/screenshots/main-empty.png)

### 添加文件时的阻塞式进度

![加载进度](docs/screenshots/dialog-import-progress.png)

### 页面预览：放大与翻页

![预览放大](docs/screenshots/dialog-preview-zoom.png)

### 裁剪页面

![裁剪页面](docs/screenshots/dialog-crop.png)

### 拆分文档

![拆分文档](docs/screenshots/dialog-split.png)

### 格式转换

![格式转换](docs/screenshots/dialog-convert.png)

### 导出 PDF

![导出 PDF](docs/screenshots/dialog-export.png)

### 压缩 PDF

![压缩 PDF](docs/screenshots/dialog-compress.png)

</details>

## 开发

### 环境

- Python 3.12（推荐）
- Windows 10/11 或 macOS 13+
- LibreOffice（只有 Office 文件转 PDF 的开发 / 测试需要）

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS:   source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python run.py
```

`python run.py`（或 `python -m pdf_workbench`）用于源码开发。最终用户请使用 Releases 中的安装包。

### 测试

```powershell
# Windows PowerShell
$env:QT_QPA_PLATFORM = "offscreen"
python -m pytest tests -q -p no:cacheprovider
```

```bash
# macOS / Linux 中的引擎测试
python -m pytest tests/test_engine.py -q
```

测试覆盖：PDF/图片/Office 导入、裁剪坐标与页面像素、导出与三档压缩、范围与按页数拆分、图片/Word/PPT 转换、页面池交互、拖动排序、预览与翻页、阻塞式导入进度、各弹窗流程与结果页。Office 转 PDF 的测试在没有 LibreOffice 的机器上会自动跳过。

### 生成演示文件与截图

```bash
python scripts/make_demo_files.py
# Windows 上使用离屏模式生成 1440x920 文档截图
$env:QT_QPA_PLATFORM = "offscreen"
python scripts/screenshot_ui.py --offscreen
```

`scripts/make_demo_files.py` 在 `.demo/` 生成演示 PDF；截图脚本写入 `docs/screenshots/`。这两个目录都是本地生成物，不纳入版本控制（`docs/screenshots/` 中用于 README 的图片除外）。图标由 `python scripts/make_icon_assets.py` 从界面内置 Logo 生成。

## 仓库结构

```text
pdf-workbench/
├── .github/workflows/release.yml   # GitHub Actions：测试 → 构建 Windows/macOS 安装包 → 发布 Release
├── assets/                         # 应用图标（icon.png、app.ico）
├── docs/screenshots/               # README 中使用的界面截图
├── packaging/
│   ├── windows/
│   │   ├── PDFWorkbench.spec       # PyInstaller 打包配置
│   │   └── PDFWorkbench.iss        # Inno Setup 安装器配置
│   └── macos/PDFWorkbench.spec     # macOS .app / DMG 打包配置
├── pdf_workbench/
│   ├── app.py                      # 应用入口、样式与启动
│   ├── constants.py                # 名称、版本、扩展名、MIME
│   ├── models.py                   # 页面 / 结果数据模型
│   ├── core/engine.py              # 导入、渲染、裁剪、拆分、压缩、转换
│   └── ui/
│       ├── main_window.py          # 主窗口、页面池、导入流程、工具栏
│       ├── page_board.py           # 缩略图卡片、选择、拖动排序
│       ├── widgets.py              # 通用控件与模态弹窗基类
│       ├── workers.py              # 导入 / 导出 / 拆分 / 转换后台线程
│       ├── theme.py, icons.py      # 视觉样式与图标
│       ├── export_dialog.py        # 导出 / 压缩 / 提取
│       ├── crop_dialog.py          # 裁剪
│       ├── split_dialog.py         # 拆分
│       ├── convert_dialog.py       # 格式转换
│       ├── preview_dialog.py       # 页面预览
│       └── import_progress.py      # 阻塞式导入进度
├── scripts/
│   ├── build_windows.py            # CI 中构建 Windows 应用与安装器
│   ├── build_macos.sh              # CI 中构建 macOS .app 与 DMG
│   ├── make_demo_files.py          # 生成演示文件
│   ├── make_icon_assets.py         # 生成图标资源
│   └── screenshot_ui.py            # 生成文档截图
├── tests/                          # 引擎测试 + 离屏 UI 流程测试
├── run.py                          # 源码运行入口
├── pyproject.toml
├── requirements.txt
├── requirements-dev.txt
├── THIRD_PARTY_NOTICES.md
└── LICENSE
```

## 安装包如何发布

安装包只在 GitHub Actions 中构建，不在本地提交或手动上传预编译文件：

1. 修改 `pdf_workbench/constants.py` 中的 `VERSION`（例如 `0.2.0`），提交并推送。
2. 创建并推送同名标签：`git tag v0.2.0 && git push origin v0.2.0`。
3. `.github/workflows/release.yml` 依次执行：
   - Windows：安装依赖、运行完整测试、安装 Inno Setup 7.1.1、用 PyInstaller 生成应用目录、执行打包后冒烟检查、生成安装包与 SHA256；
   - macOS：在 `macos-15-intel`（x64）和 `macos-15`（arm64）上分别生成 `.app` 与 DMG；
   - 发布：校验标签与 `VERSION` 一致，将 Windows 安装包和 macOS DMG 上传为 GitHub Release 资产。
4. 也可以手动触发（Actions → Build Installers → Run workflow）；手动触发只上传构建产物，不创建 Release。

### CI 构建说明

- **Windows**：`scripts/build_windows.py` 使用 PyInstaller 生成单目录应用，然后用 Inno Setup 编译 `packaging/windows/PDFWorkbench.iss`。Inno Setup 从官方 GitHub Release 下载并校验 SHA256 后安装。
- **macOS**：`scripts/build_macos.sh` 用 `sips` + `iconutil` 生成 `.icns`，PyInstaller 生成 `.app`，再通过 `hdiutil` 制作 DMG。两个架构分别构建。
- **冒烟检查**：打包后的程序以 `--smoke-shot` 参数启动，保存窗口截图并以退出码验证能否正常启动。
- **签名与公证**：工作流当前生成未签名安装包。正式分发时可以在 CI 中补充 Windows 代码签名证书和 Apple Developer ID / 公证。macOS 未公证时用户需要按上文步骤首次放行。

## 已知边界

- Word / PPT 导出是图片版，文字不可编辑；不提供可编辑文本 Word 转换、PDF→Excel、OCR。
- Office 文件转 PDF 依赖外部 LibreOffice，未随安装包捆绑。
- 拆分范围使用页面池中的卡片序号，不是原文件页码；范围必须完整覆盖选定范围且不能重叠。
- 页面旋转 / 裁剪 / 排序只影响当前工作区，不写回源文件；关闭工作区前需要自行导出结果。
- 安装包（Windows / macOS）尚未签名，macOS 首次打开需要手动放行。
- 应用不收集任何遥测，不保存文档内容到云端；缓存与临时文件仅保存在本机用户目录。

## 许可

本项目以 **AGPL-3.0-or-later** 发布，详见 [LICENSE](LICENSE)。原因是核心 PDF 引擎 PyMuPDF 采用 AGPL-3.0；如果你需要闭源分发，需要自行取得 PyMuPDF 商业许可或其他替代方案。

第三方组件及其许可见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。其中 LibreOffice 作为外部可选依赖使用，不随安装包分发。
