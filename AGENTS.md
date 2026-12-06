# ppt 项目规范

## 项目定位

`ppt` 将 Markdown 转成可离线播放的单文件 HTML 幻灯片。制稿流程使用本地 Python 命令，浏览器转换页面按 MVP 方案开发。

## 核心约定

- Markdown 源稿放在 `sources/`，可交付的 HTML 放在 `outputs/`。收到现成 Markdown 时，执行制稿工作流的「已有 Markdown」流程。
- 预览和下载使用同一份生成结果。输出内嵌页面内容、`themes/` 中的基础样式和所选主题，以及翻页脚本。
- 更新转换器或播放器后，用语法样稿核对分页、链接、图片与翻页，并检查 HTML 的离线打开行为。

## 文档入口

- [项目说明](README.md)
- [当前进度与验证](ROADMAP.md)
- [MVP 产品架构设计](docs/plans/2026-12-03-markdown-slides-mvp.md)
- [幻灯片格式与主题](docs/product/slide-format.md)
- [幻灯片制稿工作流](workflows/slide-production.md)

`docs/` 存放产品与架构文档，`workflows/` 存放制稿流程，`themes/` 存放播放器的共享样式与内置主题，`scripts/` 存放本地转换命令、工作台服务端与播放器脚本，`web/` 存放浏览器转换工作台页面，`tests/` 存放自动化测试。
