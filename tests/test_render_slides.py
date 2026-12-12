import base64
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import render_slides  # noqa: E402


TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aF9sAAAAASUVORK5CYII="
)


class RenderSlidesTests(unittest.TestCase):
    def test_showcase_is_five_atomic_pages_in_all_themes(self):
        source = (ROOT / "sources/layout-showcase.md").read_text(encoding="utf-8")
        for md in (source, source.replace("\n---\n", "\n")):
            self.assertEqual(render_slides.auto_split_markdown(md, max_lines=1), (md, 0))
            for theme in render_slides.THEMES:
                with self.subTest(theme=theme, manual=md == source):
                    deck = render_slides.render_deck_bundle(md, theme)
                    self.assertEqual(deck["page_count"], 5)
                    self.assertEqual(deck["warnings"], [])
                    self.assertEqual(deck["dense_pages"], [])
                    self.assertEqual(deck["html"].count('<article class="layout-item"'), 12)
                    self.assertNotIn("&lt;!-- layout:", deck["html"])
                    for layout in render_slides.LAYOUTS:
                        self.assertIn(f' data-layout="{layout}"', deck["html"])

    def test_mixed_auto_split_keeps_directive_with_its_heading(self):
        cards = "<!-- layout: cards -->\n## Title\n\n### A\n\na\n\n### B\n\nb"
        md = "# First\n\nText\n\n" + cards + "\n\n## Last\n\nIntro\n\n### Extra\n\nEnd"
        split, count = render_slides.auto_split_markdown(md)
        self.assertEqual(count, 3)
        self.assertIn("---\n\n" + cards + "\n\n---", split)
        self.assertEqual(render_slides.auto_split_markdown(split), (split, 0))
        deck = render_slides.render_deck_bundle(split, "tech-dark")
        self.assertEqual(deck["page_count"], 4)
        self.assertEqual(deck["warnings"], [])
        self.assertEqual(deck["html"].count('<article class="layout-item"'), 2)

    def test_layout_fallback_and_literals(self):
        md = ("<!-- layout: two-column -->\n\n## Title\n\n### Left\n\n> ### Nested\n\n"
              "---\n\n<!-- layout: missing -->\n\n## Next\n\n<script>x</script>\n\n"
              "---\n\n~~~\n<!-- layout: cover -->\n# Example\n~~~\n\n"
              "> <!-- layout: cards -->\n> ## Quoted\n")
        deck = render_slides.render_deck_bundle(md, "report-light")
        self.assertEqual(deck["page_count"], 3)
        self.assertEqual(len(deck["warnings"]), 2)
        self.assertIn("第 1 页", deck["warnings"][0])
        self.assertIn("missing", deck["warnings"][1])
        self.assertNotIn("data-layout=", deck["html"])
        for item in ("Nested", "Left", "&lt;script&gt;", "&lt;!-- layout: cover", "&lt;!-- layout: cards"):
            self.assertIn(item, deck["html"])

    def test_column_content_keeps_markdown_and_page_footnotes(self):
        md = ("<!-- layout: two-column -->\n\n## Title\n\n### Left\n\n**Text**[^1]\n\n"
              "> ### Nested\n\n### Right\n\n![img](missing.png)\n\n[^1]: Note")
        deck = render_slides.render_deck_bundle(md, "signal-dark")
        html = deck["html"]
        self.assertEqual(html.count('<article class="layout-item"'), 2)
        self.assertIn("<strong>Text</strong>", html)
        self.assertIn('href="#fn1"', html)
        self.assertGreater(html.index('class="footnotes"'), html.rindex("</article>"))
        self.assertEqual(len(deck["warnings"]), 1)
        self.assertIn("missing.png", deck["warnings"][0])

    def test_hard_breaks_increase_height_but_keep_paragraph_intact(self):
        for separator in ("  \n", "\\\n"):
            with self.subTest(separator=separator):
                paragraph = separator.join(["x"] * 16)
                md = "# title\n\n" + paragraph
                bundle = render_slides.render_deck_bundle(md, "report-light")
                self.assertGreaterEqual(bundle["dense_pages"][0]["estimatedLines"], 16)
                self.assertEqual(render_slides.auto_split_markdown(md), (md, 0))
                split, count = render_slides.auto_split_markdown(md + "\n\nnext")
                self.assertEqual(count, 1)
                self.assertIn(paragraph + "\n\n---", split)
        soft = "\n".join(["x"] * 16)
        self.assertFalse(render_slides.render_deck_bundle(soft, "report-light")["dense_pages"])

    def test_explicit_page_breaks_ignore_code_blocks_and_handle_crlf(self):
        md = (
            "# 第一页\r\n\r\n"
            "```markdown\r\n"
            "---\r\n"
            "```\r\n\r\n"
            "***\r\n\r\n"
            "---\r\n\r\n"
            "## 第二页\r\n\r\n"
            "正文\r\n"
        )
        html, warnings, page_count = render_slides.render_deck_text(md, "report-light", title="测试")
        self.assertEqual(page_count, 2)
        self.assertEqual(warnings, [])
        self.assertIn("1 / 2", html)
        self.assertIn('<code class="language-markdown">---\n</code>', html)
        self.assertIn("<hr />", html)

    def test_auto_split_on_h1_and_h2_when_no_explicit_break(self):
        md = "# 封面\n\n简介\n\n## 第二节\n\n内容 A\n\n### 小节\n\n内容 B\n\n# 第三页\n\n收尾\n"
        html, warnings, page_count = render_slides.render_deck_text(md, "tech-dark")
        self.assertEqual(page_count, 3)
        self.assertEqual(warnings, [])
        self.assertIn('data-theme="tech-dark"', html)

    def test_single_page_without_h1_or_h2(self):
        md = "只有一段正文\n\n- 要点 1\n- 要点 2\n"
        html, _, page_count = render_slides.render_deck_text(md, "signal-dark")
        self.assertEqual(page_count, 1)
        self.assertIn('id="next" disabled', html)

    def test_empty_markdown_raises(self):
        for empty in ("", "   \n\r\n\t  "):
            with self.assertRaises(ValueError):
                render_slides.render_deck_text(empty, "report-light")

    def test_raw_html_escaped_as_text(self):
        md = "# 安全测试\n\n<script>alert(1)</script>\n"
        html, _, _ = render_slides.render_deck_text(md, "report-light")
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)

    def test_image_embedding_and_warnings(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            assets = tmp_dir / "assets"
            assets.mkdir()
            (assets / "ok.png").write_bytes(TINY_PNG)
            outside = tmp_dir.parent / "outside.png"
            outside_exists = outside.exists()

            md = (
                "# 第一页\n\n"
                "![正常图](assets/ok.png)\n\n"
                "---\n\n"
                "# 第二页\n\n"
                "![远程](https://example.com/a.png)\n\n"
                "![缺失](assets/missing.png)\n\n"
                "![越界](../outside.png)\n\n"
                "![格式](assets/vector.svg)\n"
            )
            html, warnings, page_count = render_slides.render_deck_text(
                md, "report-light", source_directory=tmp_dir
            )
            self.assertEqual(page_count, 2)
            self.assertIn("data:image/png;base64,", html)
            self.assertEqual(len(warnings), 4)
            for w in warnings:
                self.assertTrue(w.startswith("第 2 页图片"))
            self.assertIn("图片未嵌入：远程", html)
            self.assertIn("图片未嵌入：缺失", html)
            self.assertIn("图片未嵌入：越界", html)
            self.assertIn("图片未嵌入：格式", html)
            self.assertEqual(outside.exists(), outside_exists)

    def test_embedded_images_mapping(self):
        data_url = "data:image/png;base64," + base64.b64encode(TINY_PNG).decode("ascii")
        md = "# 封面\n\n![内存图](./assets/mem.png)\n"
        html, warnings, _ = render_slides.render_deck_text(
            md,
            "report-light",
            embedded_images={"assets/mem.png": data_url},
        )
        self.assertEqual(warnings, [])
        self.assertIn(data_url, html)

    def test_cli_force_overwrite_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "deck.md"
            out = tmp_dir / "deck.html"
            src.write_text("# 标题\n\n第一版\n", encoding="utf-8")

            first = subprocess.run(
                [sys.executable, str(ROOT / "scripts/render_slides.py"), str(src), "--output", str(out)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(first.returncode, 0, first.stderr)

            second = subprocess.run(
                [sys.executable, str(ROOT / "scripts/render_slides.py"), str(src), "--output", str(out)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(second.returncode, 0)

            src.write_text("# 标题\n\n第二版\n", encoding="utf-8")
            third = subprocess.run(
                [sys.executable, str(ROOT / "scripts/render_slides.py"), str(src), "--output", str(out), "--force"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(third.returncode, 0, third.stderr)
            self.assertIn("第二版", out.read_text(encoding="utf-8"))

    def test_template_consistency_across_themes(self):
        template = ROOT / "sources/markdown-template.md"
        results = {}
        for theme in render_slides.THEMES:
            html, warnings = render_slides.render_deck(template, theme)
            self.assertEqual(warnings, [], f"{theme} 出现意外警告：{warnings}")
            self.assertIn(f'data-theme="{theme}"', html)
            self.assertIn("1 / 10", html)
            results[theme] = html
        self.assertNotEqual(results["report-light"], results["signal-dark"])

    def test_auto_split_markdown_handles_long_ordered_list_and_h3(self):
        long_items = "\n".join(
            f"{i}. 第 {i} 条规范说明，包含一些较长的接口返回值与参数校验描述。"
            for i in range(1, 10)
        )
        md = f"## 编码规范\n\n{long_items}\n\n### 补充小节\n\n```python\n---\n```\n"
        split_md, inserted = render_slides.auto_split_markdown(md, split_h3=True, max_lines=10)
        self.assertGreaterEqual(inserted, 2)
        self.assertIn("## 编码规范（续）", split_md)
        self.assertNotIn("（续）（续）", split_md)
        # 确保代码块内 --- 没有被重复切分，且生成的幻灯片超过 2 页
        html, warnings, page_count = render_slides.render_deck_text(split_md, "tech-dark")
        self.assertEqual(warnings, [])
        self.assertGreaterEqual(page_count, 3)
        self.assertIn('<code class="language-python">---\n</code>', html)

    def test_compact_density_and_dense_page_detection(self):
        long_items = "\n".join(
            f"{i}. 第 {i} 条规范：controller 与 service 统一使用包装返回对象并补充详细注释说明。"
            for i in range(1, 10)
        )
        md = f"## 长清单\n\n{long_items}\n"
        standard = render_slides.render_deck_bundle(md, "report-light", density="standard")
        self.assertIn('<main class="deck" data-theme="report-light">', standard["html"])
        self.assertEqual(len(standard["dense_pages"]), 1)
        self.assertEqual(standard["dense_pages"][0]["page"], 1)

        compact = render_slides.render_deck_bundle(md, "report-light", density="compact")
        self.assertIn('<main class="deck" data-theme="report-light" data-density="compact">', compact["html"])

        auto_rendered = render_slides.render_deck_bundle(
            md, "report-light", density="standard", max_lines=10
        )
        self.assertGreaterEqual(auto_rendered["page_count"], 2)

    def test_split_preserves_implicit_cover_and_setext_heading(self):
        items = "\n".join("1. 短条目" for _ in range(17))
        markdown = f"# 封面\n\n编码规范\n--------\n\n{items}\n"
        split, _ = render_slides.auto_split_markdown(markdown, max_lines=9)
        self.assertIn("# 封面\n\n---\n\n编码规范\n--------", split)
        self.assertIn("## 编码规范（续）", split)
        self.assertEqual(render_slides.auto_split_markdown(split, max_lines=9), (split, 0))

        html, _, _ = render_slides.render_deck_text(split, "report-light")
        self.assertEqual(html.count("<li>短条目</li>"), 17)
        self.assertIn('<ol start="5">', html)
        self.assertIn('<ol start="13">', html)

    def test_split_h3_keeps_manual_pages_and_footnote_definition(self):
        markdown = (
            "# 封面\n\n引言。\n\n---\n\n## 章节\n\n正文[^note]。\n\n"
            "[^note]: 脚注首行。\n\n    脚注续行。\n\n### 小节\n\n内容。\n"
        )
        html, _, pages = render_slides.render_deck_text(markdown, "report-light", split_h3=True)
        self.assertEqual(pages, 3)
        self.assertIn('<h3>小节</h3>', html)
        self.assertIn('href="#fn1"', html)
        self.assertIn('<p>脚注续行。', html)

        _, _, adjacent_heading_pages = render_slides.render_deck_text(
            "## 章节\n\n### 小节\n\n内容。", "report-light", split_h3=True
        )
        self.assertEqual(adjacent_heading_pages, 2)

    def test_bom_stripped_in_memory_rendering_and_auto_split(self):
        md = "\ufeff# 封面\n\n" + "\n\n".join(f"段落 {i}" for i in range(1, 10))
        split_md, inserted = render_slides.auto_split_markdown(md, max_lines=6)
        self.assertGreaterEqual(inserted, 1)
        self.assertFalse(split_md.startswith("\ufeff"))
        html, _, _ = render_slides.render_deck_text("\ufeff# 封面\n\n正文", "report-light")
        self.assertIn("<h1>封面</h1>", html)

    def test_multiline_setext_heading_normalized_in_continuation(self):
        items = "\n".join(f"1. 条目 {i}" for i in range(1, 10))
        md = f"第一行\n第二行\n======\n\n{items}\n"
        split_md, inserted = render_slides.auto_split_markdown(md, max_lines=8)
        self.assertGreaterEqual(inserted, 1)
        self.assertIn("# 第一行 第二行（续）", split_md)
        html, _, _ = render_slides.render_deck_text(split_md, "report-light")
        self.assertIn("<h1>第一行 第二行（续）</h1>", html)

    def test_list_item_nested_code_fence_and_images_affect_metrics(self):
        code_lines = "\n".join(f"   x_{i} = {i}" for i in range(14))
        md = f"## 清单\n\n1. 短条目\n\n2. 带代码条目\n\n   ```python\n{code_lines}\n   ```\n"
        bundle = render_slides.render_deck_bundle(md, "report-light", density="standard")
        self.assertEqual(len(bundle["dense_pages"]), 1)
        self.assertGreaterEqual(bundle["dense_pages"][0]["estimatedLines"], 16)

        split_md, inserted = render_slides.auto_split_markdown(md, max_lines=10)
        self.assertGreaterEqual(inserted, 1)
        self.assertIn("## 清单（续）", split_md)

        data_url = "data:image/png;base64," + base64.b64encode(TINY_PNG).decode("ascii")
        img_md = "## 双图\n\n![图一](a.png)\n\n![图二](b.png)\n\n说明文字\n"
        img_bundle = render_slides.render_deck_bundle(
            img_md, "report-light", embedded_images={"a.png": data_url, "b.png": data_url}
        )
        self.assertEqual(len(img_bundle["dense_pages"]), 1)

    def test_tab_ordered_list_continuation_preserves_tab_indent(self):
        items = ["1.\t首项"] + [f"1.\t条目 {i}\n   续行 {i}" for i in range(2, 12)]
        md = "## 列表\n\n" + "\n\n".join(items)
        split_md, inserted = render_slides.auto_split_markdown(md, max_lines=6)
        self.assertGreaterEqual(inserted, 1)
        self.assertIn("11.\t条目 11\n   续行 11", split_md)

    def test_cli_rejects_negative_max_lines_and_supports_split_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "long.md"
            out = tmp_dir / "long.html"
            src.write_text("## 节\n\n### 子节\n\n" + "\n\n".join(f"段落 {i}" for i in range(1, 12)), encoding="utf-8")

            bad = subprocess.run(
                [sys.executable, str(ROOT / "scripts/render_slides.py"), str(src), "--max-lines", "-1"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("--max-lines", bad.stderr)

            ok = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/render_slides.py"),
                    str(src),
                    "--split-h3",
                    "--max-lines",
                    "8",
                    "--density",
                    "compact",
                    "--output",
                    str(out),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(ok.returncode, 0, ok.stderr)
            html = out.read_text(encoding="utf-8")
            self.assertIn('data-density="compact"', html)
            self.assertIn("<h3>子节（续）</h3>", html)


if __name__ == "__main__":
    unittest.main()
