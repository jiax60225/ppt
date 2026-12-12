# ppt

将 Markdown 转成可离线播放的单文件 HTML 幻灯片，面向文字汇报和代码分享。

## 快速验证

双击[语法测试幻灯片](outputs/markdown-template.html)，用方向键或页面下方的按钮翻页。对应的 [Markdown 模板](sources/markdown-template.md)覆盖常见语法、本地图片，以及脚注跨页回链。

同一份模板也可查看[暗场信号样片](outputs/markdown-signal-dark.html)。[暗场信号设计规则](themes/signal-dark/README.md)记录参考观察和版式。

在工作台点击「版式示例」，即可预览[五页交付指南](sources/layout-showcase.md)中的封面、双栏、卡片、数据指标和时间轴。复制其中一页到自己的稿件，保留页首的 `<!-- layout: ... -->` 并替换标题和正文即可。具体写法见[逐页版式](docs/product/slide-format.md#逐页版式)。

## 转换自己的 Markdown

项目依赖安装到本地虚拟环境。以下命令从项目根目录执行，要求 Python 3.10 或更新版本。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/render_slides.py sources/markdown-template.md --theme tech-dark --output outputs/template-dark.html
```

把自己的 Markdown 和相对图片目录放入 `sources/`，将命令中的源稿和输出文件名换成自己的。省略 `--theme` 时使用商务浅色，省略 `--output` 时输出到 `outputs/` 下同名的 HTML 文件；若需覆盖已存在的输出文件，可加上 `--force`。

## 浏览器转换工作台

从项目根目录运行以下命令启动本地转换台（默认监听 `http://127.0.0.1:8765/`）：

```powershell
python scripts/serve_app.py --open
```

启动后可访问 `http://127.0.0.1:8765/?demo=layouts`。已有本机草稿时工作台优先恢复草稿，可先下载源稿，再选择示例。

1. 打开 `.md` 文件、导入含相对路径图片的整个文稿目录、拖拽文件，或载入内置语法示例，在左侧直接编辑 Markdown（单独一行 `---` 分页，前后留空行）。
2. 选择主题和密度后点击「生成预览」。演示模式按 16∶9 等比缩放，点击溢出提示中的页码可直接检查长页。切换「手机竖屏」可查看窄屏重排。长稿可点「智能拆页」，检查分页符和续页标题后重新预览。继续编辑前可点「撤销拆页」恢复原稿。
3. 点击「下载 .html」保存与当前预览完全一致的单文件幻灯片，双击即可离线播放。支持方向键、`PageUp` / `PageDown`、`Space`、`Home` / `End`、`F` 全屏和触屏左右滑动翻页。

**保存源稿**　点击「下载 .md」可保存编辑区文本，原文件保持不变。同一浏览器、同一工作台地址（含端口）保留一份本机文本草稿。编辑、拆页和撤销都会更新草稿，刷新后自动恢复。确认换稿会清除当前草稿。草稿不包含图片，恢复后可点「重新关联配图」选择原目录，保留已编辑的文字。

**图片与大小限制**　生成预览时只读取文稿实际引用的图片。包含文稿和 Base64 图片的 JSON 请求不得超过 20 MiB。缺图时预览仍可生成，请按页码检查占位提示。

命令行处理长稿时可加 `--split-h3` 按三级标题拆页、`--max-lines 13` 按估算行数拆页，或用 `--density compact` 缩小字号和间距。例如：

```powershell
python scripts/render_slides.py sources/<文件名>.md --split-h3 --max-lines 13 --density compact
```

## 运行测试

```powershell
python -m unittest discover -s tests -v
```

浏览器测试使用独立的临时配置和本机随机端口。未找到默认位置的 Windows Edge 或 PATH 中的 `chromium`、`google-chrome` 时自动跳过该项。

## 当前状态

本地转换命令、浏览器转换工作台、自动化测试套件和语法样稿均已可用。跨机断网打开导出文件的最终验收待在另一台电脑上执行。

## 相关文档

- [MVP 产品架构设计](docs/plans/2026-12-03-markdown-slides-mvp.md)
- [幻灯片格式与主题](docs/product/slide-format.md)
- [幻灯片制稿工作流](workflows/slide-production.md)
- [项目进度与验证](ROADMAP.md)
