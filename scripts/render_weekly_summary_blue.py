import argparse
import re
from html import escape
from pathlib import Path
from string import Template

from markdown_it import MarkdownIt

from render_slides import ROOT, render_image, split_pages


TEMPLATE = ROOT / "scripts/templates/weekly-summary-blue.html"
CARD_DIAGRAMS = (("swatches", 3), ("sample-pages", 10))
SECTIONS = (
    ("overview", "总览", "report-cover"),
    ("delivery", "交付", "report-body"),
    ("templates", "样板", "report-table"),
    ("validation", "验证", "report-evidence"),
    ("next-steps", "下一步", "report-body"),
)


def separate_image(tokens, page_number):
    images = [
        index
        for index, token in enumerate(tokens)
        if token.type == "inline"
        and len(token.children or []) == 1
        and token.children[0].type == "image"
        and token.level == 1
        and tokens[index - 1].type == "paragraph_open"
        and tokens[index + 1].type == "paragraph_close"
    ]
    if len(images) != 1:
        raise ValueError(f"第 {page_number} 页需要恰好一张独立配图。")
    index = images[0]
    return tokens[: index - 1] + tokens[index + 2 :], tokens[index]


def render_cards(markdown, tokens, image, env):
    token_types = [token.type for token in tokens]
    table_error = "第 3 页需要一张包含三行数据和两列的交付表格。"
    if token_types.count("table_open") != 1 or "tbody_open" not in token_types:
        raise ValueError(table_error)
    start = token_types.index("table_open")
    end = token_types.index("table_close", start)
    body_start = token_types.index("tbody_open", start, end)
    body_end = token_types.index("tbody_close", body_start, end)
    cells = [token for token in tokens[body_start:body_end] if token.type == "inline"]
    if token_types[body_start:body_end].count("tr_open") != 3 or len(cells) != 6:
        raise ValueError(table_error)

    cards = []
    for row, (title, description) in enumerate(zip(cells[::2], cells[1::2], strict=True)):
        heading = markdown.renderer.render([title], markdown.options, env)
        heading = re.sub(r"^([0-9]+)\s+", r"<strong>\1</strong>", heading)
        details = markdown.renderer.render([description], markdown.options, env)
        visual = f'<figure class="card-visual card-art">{image}</figure>'
        if row < len(CARD_DIAGRAMS):
            kind, count = CARD_DIAGRAMS[row]
            markers = "<span></span>" * count
            visual = f'<div aria-hidden="true" class="card-visual {kind}">{markers}</div>'
        cards.append(f'<article class="summary-card"><h3>{heading}</h3>{visual}<p>{details}</p></article>')

    tokens[0].attrSet("class", "summary-title")
    intro = markdown.renderer.render(tokens[:start], markdown.options, env)
    outro = markdown.renderer.render(tokens[end + 1 :], markdown.options, env)
    return f'{intro}<div class="summary-cards">{"".join(cards)}</div>{outro}'


def render_report(source):
    source = source.resolve()
    markdown = MarkdownIt("gfm-like", {"html": False})
    markdown.add_render_rule("image", render_image)
    text = source.read_text(encoding="utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    pages = split_pages(markdown.parse(text), text.split("\n"))
    if len(pages) != len(SECTIONS):
        raise ValueError(f"深蓝版需要 {len(SECTIONS)} 页，读取到 {len(pages)} 页。")

    env = {"source_directory": source.parent, "warnings": []}
    navigation = []
    slides = []
    for index, (page, (page_id, label, layout)) in enumerate(zip(pages, SECTIONS, strict=True)):
        env["page"] = index + 1
        tokens, image_token = separate_image(page, env["page"])
        if not tokens or tokens[0].type != "heading_open":
            raise ValueError(f"第 {env['page']} 页需要以标题开头。")
        image = markdown.renderer.render([image_token], markdown.options, env)
        if layout == "report-table":
            content = render_cards(markdown, tokens, image, env)
            grid = ""
        else:
            copy = markdown.renderer.render(tokens, markdown.options, env)
            if layout == "report-cover":
                copy += '<button class="start" type="button">进入汇报</button>'
            caption = ""
            if layout == "report-evidence":
                caption = "<figcaption>实际导出的暗场信号样片，第 7 页</figcaption>"
            content = f'<div class="report-copy">{copy}</div><figure class="report-art">{image}{caption}</figure>'
            grid = " report-grid"
        current = ' aria-current="page"' if index == 0 else ""
        hidden = "" if index == 0 else " hidden"
        navigation.append(f'<a href="#{page_id}"{current}>{label}</a>')
        slides.append(
            f'<section class="slide {layout}" id="{page_id}" aria-label="第 {index + 1} 页"{hidden}>\n'
            f'<div class="slide__content{grid}">\n{content}\n</div>\n</section>'
        )

    if env["warnings"]:
        raise ValueError("\n".join(env["warnings"]))
    cover = pages[0][1]
    title = markdown.renderer.renderInlineAsText(cover.children or [], markdown.options, env)
    return Template(TEMPLATE.read_text(encoding="utf-8")).substitute(
        title=escape(title), sections="\n".join(navigation), slides="\n".join(slides)
    )


def main():
    parser = argparse.ArgumentParser(description="从五页 Markdown 生成深蓝青色周报。")
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    source = args.source
    output = args.output or ROOT / "outputs" / f"{source.stem}-blue.html"
    try:
        html = render_report(source)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8", newline="\n") as file:
            file.write(html)
    except FileExistsError:
        parser.exit(1, f"输出已存在，请通过 --output 指定新文件：{output}\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"转换失败：{error}\n")
    print(f"已生成 {output.resolve()}")


if __name__ == "__main__":
    main()
