import argparse
import math
import re
import sys
from base64 import b64encode
from html import escape
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt
from mdit_py_plugins.deflist import deflist_plugin
from mdit_py_plugins.footnote import footnote_plugin
from mdit_py_plugins.tasklists import tasklists_plugin


ROOT = Path(__file__).resolve().parent.parent
THEMES = {
    "report-light": "report-light.css",
    "tech-dark": "tech-dark.css",
    "signal-dark": "signal-dark/theme.css",
}
THEME_META = (
    {"id": "report-light", "label": "商务浅色", "description": "浅灰白背景、深蓝正文、蓝色强调"},
    {"id": "tech-dark", "label": "技术深色", "description": "深蓝灰背景、浅色正文、青色强调"},
    {"id": "signal-dark", "label": "暗场信号", "description": "石墨蓝背景、暖白标题、琥珀强调"},
)
DENSITIES = {
    "standard": {"label": "标准", "max_lines": 13, "max_chars": 320},
    "compact": {"label": "紧凑", "max_lines": 18, "max_chars": 450},
}
DENSITY_META = (
    {"id": "standard", "label": "标准"},
    {"id": "compact", "label": "紧凑"},
)
IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}
DATA_IMAGE_RE = re.compile(r"^data:image/(?:png|jpeg|gif|webp);base64,[A-Za-z0-9+/=]+$")
ORDERED_ITEM_RE = re.compile(r"^ {0,3}([0-9]{1,9})([.)])([ \t]|$)")
LAYOUT_RE = re.compile(r"<!--\s*layout:\s*([a-zA-Z0-9_-]+)\s*-->")
LAYOUTS = {"cover", "two-column", "cards", "metrics", "timeline"}


def normalize_relative_image_path(source):
    url = urlsplit(source)
    raw_path = unquote(url.path).replace("\\", "/")
    path = Path(raw_path)
    if url.scheme or url.netloc or path.anchor or raw_path.startswith("/"):
        raise ValueError("需要稿件目录内的相对图片路径")

    parts = []
    for part in PurePosixPath(raw_path).parts:
        if part in ("", "."):
            continue
        if part == "..":
            if not parts:
                raise ValueError("图片路径超出稿件目录")
            parts.pop()
        else:
            parts.append(part)
    if not parts:
        raise ValueError("需要有效的相对图片路径")
    return "/".join(parts)


def image_as_data_url(source, source_directory=None, embedded_images=None):
    normalized = normalize_relative_image_path(source)
    suffix = PurePosixPath(normalized).suffix.lower()
    media_type = IMAGE_TYPES.get(suffix)
    if media_type is None:
        raise ValueError("支持 PNG、JPEG、GIF 和 WebP")

    if embedded_images:
        data_url = embedded_images.get(normalized)
        if data_url:
            if not DATA_IMAGE_RE.match(data_url):
                raise ValueError("内嵌图片数据格式无效")
            return data_url

    if source_directory is None:
        raise ValueError("未导入该相对路径图片")

    base_directory = source_directory.resolve()
    image = (base_directory / normalized).resolve()
    if not image.is_relative_to(base_directory):
        raise ValueError("图片路径超出稿件目录")
    return f"data:{media_type};base64,{b64encode(image.read_bytes()).decode('ascii')}"


def render_image(renderer, tokens, index, options, env):
    token = tokens[index]
    source = token.attrGet("src") or ""
    alt = renderer.renderInlineAsText(token.children or [], options, env)
    try:
        token.attrSet(
            "src",
            image_as_data_url(
                source,
                env.get("source_directory"),
                env.get("embedded_images"),
            ),
        )
    except ValueError as error:
        reason = str(error)
    except OSError:
        reason = "无法读取图片文件"
    else:
        return renderer.image(tokens, index, options, env)

    env["warnings"].append(f"第 {env['page']} 页图片 {source!r}：{reason}")
    label = f"图片未嵌入：{alt or source}"
    return f'<span class="image-placeholder">{escape(label)}</span>'


def explicit_break(token, lines):
    if token.type != "hr" or token.level != 0 or token.map is None:
        return False
    start, end = token.map
    return (
        lines[start].strip() == "---"
        and (start == 0 or not lines[start - 1].strip())
        and (end == len(lines) or not lines[end].strip())
    )


def split_pages(tokens, lines):
    manual = any(explicit_break(token, lines) for token in tokens)
    pages = [[]]
    for token in tokens:
        if manual and explicit_break(token, lines):
            pages.append([])
            continue
        if (
            not manual
            and token.type == "heading_open"
            and token.level == 0
            and token.tag in {"h1", "h2"}
            and pages[-1]
        ):
            pages.append([])
        pages[-1].append(token)
    return [page for page in pages if page]


def attach_layouts(tokens, lines):
    """仅识别页首独立段落中的版式指令，沿用解析器对代码、引用和列表的判断。"""
    manual = any(explicit_break(token, lines) for token in tokens)
    result = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if (token.type == "paragraph_open" and token.level == 0 and i + 3 < len(tokens)
                and tokens[i + 3].type == "heading_open" and tokens[i + 3].tag in ("h1", "h2")
                and (not manual or not result or explicit_break(result[-1], lines))):
            match = LAYOUT_RE.fullmatch(tokens[i + 1].content)
            if match:
                heading = tokens[i + 3]
                heading.meta["layout"] = match[1]
                # 自动分页时，分页符应落在指令之前。
                heading.map[0] = token.map[0]
                i += 3
                continue
        result.append(token)
        i += 1
    return result


def render_page(markdown, page, env):
    def render(tokens):
        return markdown.renderer.render(tokens, markdown.options, env)

    layout = page[0].meta.get("layout")
    if not layout:
        return "", render(page), estimate_page_metrics(page)

    def fallback(reason):
        env["warnings"].append(f"第 {env['page']} 页{reason}，已按普通版式显示。")
        return "", render(page), estimate_page_metrics(page)

    if layout not in LAYOUTS:
        return fallback(f"不支持版式 {layout}")
    if layout == "cover":
        content = f'<div class="cover-copy">{render(page)}</div><div class="cover-art" aria-hidden="true"></div>'
        return layout, content, estimate_page_metrics(page)

    # 只在顶层三级标题处分组，末页的脚注仍属于整页。
    starts = [i for i, token in enumerate(page)
              if token.type == "heading_open" and token.tag == "h3" and token.level == 0]
    if layout == "two-column" and len(starts) != 2:
        return fallback("的双栏版式需要恰好 2 个顶层三级标题")
    if len(starts) < 2:
        return fallback(f"的 {layout} 版式至少需要 2 个顶层三级标题")
    end = next((i for i, token in enumerate(page) if token.type == "footnote_block_open"), len(page))
    count = len(starts)
    columns = min(count, 3)
    if count == 4:
        columns = 2 if layout == "cards" else 4
    parts = [f'<div class="layout-intro">{render(page[:starts[0]])}</div>',
             f'<div class="layout-grid cols-{columns}">']
    # 同一行的栏目并排显示，行高由最高一栏决定。引言和脚注占整行。
    chars, height = _measure_sequence(page, 0, starts[0])
    column_heights = []
    for number, (start, stop) in enumerate(zip(starts, starts[1:] + [end]), 1):
        item_chars, item_height = _measure_sequence(page, start, stop)
        chars += item_chars
        column_heights.append(item_height)
        parts.append(f'<article class="layout-item" data-index="{number:02d}">{render(page[start:stop])}</article>')
    parts.extend(["</div>", render(page[end:])])
    footer_chars, footer_height = _measure_sequence(page, end, len(page))
    for i in range(0, count, columns):
        height += max(column_heights[i:i + columns])
    metrics = {"chars": chars + footer_chars, "estimatedLines": round(height + footer_height)}
    return layout, "".join(parts), metrics


def _find_matching_close(tokens, start_index):
    open_level = tokens[start_index].level
    for idx in range(start_index + 1, len(tokens)):
        if tokens[idx].level == open_level and tokens[idx].type.endswith("_close"):
            return idx
    return start_index


def _block_chars(tokens):
    return sum(len(t.content.strip()) for t in tokens if t.type == "inline")


def _heading_weight(tag, chars):
    base = 2.1 if tag in {"h1", "h2"} else 1.5
    return base + math.ceil(max(1, chars) / 22) * 0.6


def _text_block_weight(chars):
    return max(1.2, math.ceil(chars / 28) + 0.5)


def _measure_sequence(tokens, start_index, end_index):
    chars = 0
    lines = 0.0
    index = start_index
    while index < end_index:
        token = tokens[index]
        if token.type == "heading_open":
            close_idx = _find_matching_close(tokens, index)
            heading_chars = _block_chars(tokens[index:close_idx])
            chars += heading_chars
            lines += _heading_weight(token.tag, heading_chars)
            index = close_idx + 1
            continue

        if token.type in ("fence", "code_block"):
            code_lines = max(1, len(token.content.splitlines()))
            chars += len(token.content.strip())
            lines += code_lines + 1.5
            index += 1
            continue

        if token.type == "table_open":
            close_idx = _find_matching_close(tokens, index)
            block_tokens = tokens[index:close_idx]
            chars += _block_chars(block_tokens)
            rows = sum(1 for t in block_tokens if t.type == "tr_open")
            lines += rows * 1.25 + 1.5
            index = close_idx + 1
            continue

        if token.type in ("bullet_list_open", "ordered_list_open", "blockquote_open", "dl_open"):
            close_idx = _find_matching_close(tokens, index)
            sub_chars, sub_lines = _measure_sequence(tokens, index + 1, close_idx)
            chars += sub_chars
            lines += sub_lines
            index = close_idx + 1
            continue

        if token.type == "list_item_open":
            close_idx = _find_matching_close(tokens, index)
            sub_chars, sub_lines = _measure_sequence(tokens, index + 1, close_idx)
            chars += sub_chars
            lines += max(1.2, sub_lines)
            index = close_idx + 1
            continue

        if token.type == "paragraph_open":
            close_idx = _find_matching_close(tokens, index)
            block_tokens = tokens[index:close_idx]
            block_chars = _block_chars(block_tokens)
            image_count = sum(
                1
                for t in block_tokens
                if t.type == "inline"
                for child in (t.children or [])
                if child.type == "image"
            )
            chars += block_chars
            hard_breaks = sum(
                child.type == "hardbreak"
                for t in block_tokens if t.type == "inline"
                for child in (t.children or [])
            )
            lines += max(_text_block_weight(block_chars), hard_breaks + 1.5) + image_count * 5.0
            index = close_idx + 1
            continue

        if token.type in ("dt_open", "dd_open"):
            close_idx = _find_matching_close(tokens, index)
            block_chars = _block_chars(tokens[index:close_idx])
            chars += block_chars
            lines += _text_block_weight(block_chars)
            index = close_idx + 1
            continue

        index += 1
    return chars, lines


def estimate_page_metrics(tokens):
    chars, lines = _measure_sequence(tokens, 0, len(tokens))
    return {"chars": chars, "estimatedLines": max(1, round(lines))}


def _collect_source_units(tokens, lines):
    units = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token.level != 0:
            index += 1
            continue

        if explicit_break(token, lines):
            units.append({"kind": "break"})
            index += 1
            continue

        if token.type in ("bullet_list_open", "ordered_list_open"):
            close_idx = _find_matching_close(tokens, index)
            sub_idx = index + 1
            number = int(token.attrGet("start") or 1) if token.type == "ordered_list_open" else None
            while sub_idx < close_idx:
                sub = tokens[sub_idx]
                if sub.type == "list_item_open" and sub.level == 1 and sub.map:
                    item_close = _find_matching_close(tokens, sub_idx)
                    _, item_weight = _measure_sequence(tokens, sub_idx + 1, item_close)
                    units.append({
                        "kind": "block",
                        "start": sub.map[0],
                        "end": sub.map[1],
                        "number": number,
                        "weight": max(1.2, item_weight),
                    })
                    if number is not None:
                        number += 1
                    sub_idx = item_close + 1
                    continue
                sub_idx += 1
            index = close_idx + 1
            continue

        if token.type == "heading_open":
            close_idx = _find_matching_close(tokens, index)
            if token.map:
                heading_chars = _block_chars(tokens[index:close_idx])
                units.append({
                    "kind": "heading",
                    "tag": token.tag,
                    "start": token.map[0],
                    "weight": _heading_weight(token.tag, heading_chars),
                    "heading_text": " ".join(tokens[index + 1].content.split()),
                    "layout": token.meta.get("layout"),
                })
            index = close_idx + 1
            continue

        if token.type in ("fence", "code_block") and token.map:
            _, weight = _measure_sequence(tokens, index, index + 1)
            units.append({
                "kind": "block",
                "start": token.map[0],
                "weight": weight,
            })
            index += 1
            continue

        if token.type.endswith("_open"):
            close_idx = _find_matching_close(tokens, index)
            if token.map and token.type != "footnote_reference_open":
                _, weight = _measure_sequence(tokens, index, close_idx + 1)
                units.append({
                    "kind": "block",
                    "start": token.map[0],
                    "weight": max(1.0, weight),
                })
            index = close_idx + 1
            continue

        if token.map:
            units.append({"kind": "block", "start": token.map[0], "weight": 1.0})
        index += 1
    return units


def continue_list_numbering(lines, unit):
    number = unit.get("number")
    if number is None or number > 999_999_999:
        return
    start = unit["start"]
    marker = ORDERED_ITEM_RE.match(lines[start])
    if marker is None or int(marker[1]) == number:
        return

    digits = str(number).zfill(len(marker[1]))
    lines[start] = lines[start][:marker.start(1)] + digits + lines[start][marker.end(1):]
    extra_indent = "" if marker[3] == "\t" else " " * (len(digits) - len(marker[1]))
    if extra_indent:
        for index in range(start + 1, unit["end"]):
            if lines[index].strip():
                lines[index] = extra_indent + lines[index]


def build_parser(*, move_footnotes=True):
    return (
        MarkdownIt("gfm-like", {"html": False})
        .use(tasklists_plugin)
        .use(footnote_plugin, move_to_end=move_footnotes)
        .use(deflist_plugin)
    )


def referenced_image_paths(text):
    paths = {}
    for token in build_parser().parse(text.lstrip("\ufeff")):
        for child in token.children or []:
            if child.type != "image":
                continue
            try:
                path = normalize_relative_image_path(child.attrGet("src") or "")
            except ValueError:
                continue  # 远程或无效路径由正式渲染时按页提示。
            if PurePosixPath(path).suffix.lower() in IMAGE_TYPES:
                paths[path] = None
    return list(paths)


def auto_split_markdown(text, split_h3=True, max_lines=13):
    normalized = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    markdown = build_parser(move_footnotes=False)
    tokens = attach_layouts(markdown.parse(normalized), lines)
    units = _collect_source_units(tokens, lines)
    if not units:
        return normalized, 0

    manual = any(unit["kind"] == "break" for unit in units)
    implicit_breaks = {}
    insertions = {}
    slide_has_body = False
    slide_weight = 0.0
    active_heading = None
    keep_layout = False
    for unit in units:
        kind = unit["kind"]
        if kind == "break" or (not manual and kind == "heading" and unit["tag"] in {"h1", "h2"}):
            keep_layout = False
        if keep_layout:
            continue
        if kind == "break":
            slide_has_body = False
            slide_weight = 0.0
            active_heading = None
            continue
        if kind == "heading":
            keep_layout = unit["layout"] in LAYOUTS
            tag = unit["tag"]
            if not manual and tag in {"h1", "h2"} and slide_weight:
                implicit_breaks[unit["start"]] = None
                slide_has_body = False
                slide_weight = 0.0
            elif (split_h3 and tag == "h3" and slide_weight) or (
                slide_has_body and max_lines > 0 and round(slide_weight + unit["weight"]) > max_lines
            ):
                insertions[unit["start"]] = None
                slide_has_body = False
                slide_weight = 0.0
            if unit["heading_text"]:
                active_heading = (tag, unit["heading_text"].removesuffix("（续）"))
            slide_weight += unit["weight"]
            continue

        if max_lines > 0 and slide_has_body and round(slide_weight + unit["weight"]) > max_lines:
            slide_weight = 0.0
            cont_heading = None
            if active_heading:
                tag, heading_text = active_heading
                heading_text += "（续）"
                cont_heading = f"{'#' * int(tag[1:])} {heading_text}"
                slide_weight = _heading_weight(tag, len(heading_text))
            insertions[unit["start"]] = cont_heading
            continue_list_numbering(lines, unit)
        slide_has_body = True
        slide_weight += unit["weight"]

    if not insertions:
        return normalized, 0

    insertions.update(implicit_breaks)
    output_lines = []
    for line_idx, line in enumerate(lines):
        if line_idx in insertions:
            if output_lines and output_lines[-1].strip():
                output_lines.append("")
            output_lines.append("---")
            output_lines.append("")
            continuation = insertions[line_idx]
            if continuation:
                output_lines.append(continuation)
                output_lines.append("")
        output_lines.append(line)
    return "\n".join(output_lines), len(insertions)


def normalize_embedded_images(raw_images):
    if not raw_images:
        return {}
    normalized = {}
    for key, value in raw_images.items():
        if not isinstance(key, str) or not isinstance(value, str):
            continue
        clean_key = normalize_relative_image_path(key)
        normalized[clean_key] = value
    return normalized


def render_deck_bundle(
    text,
    theme,
    title="幻灯片",
    source_directory=None,
    embedded_images=None,
    density="standard",
    split_h3=False,
    max_lines=0,
):
    if theme not in THEMES:
        raise ValueError(f"不支持的主题：{theme}")
    if density not in DENSITIES:
        raise ValueError(f"不支持的排版密度：{density}")
    if type(max_lines) is not int or max_lines < 0:
        raise ValueError("maxLines 必须是非负整数。")

    normalized_text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if split_h3 or max_lines > 0:
        normalized_text, _ = auto_split_markdown(
            normalized_text,
            split_h3=split_h3,
            max_lines=max_lines,
        )

    markdown = build_parser()
    markdown.add_render_rule("image", render_image)
    env = {
        "source_directory": source_directory,
        "embedded_images": normalize_embedded_images(embedded_images),
        "warnings": [],
    }
    lines = normalized_text.split("\n")
    pages = split_pages(attach_layouts(markdown.parse(normalized_text, env), lines), lines)
    if not pages:
        raise ValueError("源稿里没有可转换的内容。")

    limit = DENSITIES[density]
    slides = []
    dense_pages = []
    has_layouts = False
    for index, page in enumerate(pages, 1):
        env["page"] = index
        layout, content, metrics = render_page(markdown, page, env)
        if metrics["estimatedLines"] > limit["max_lines"] or metrics["chars"] > limit["max_chars"]:
            dense_pages.append({"page": index, **metrics})
        layout_attr = ""
        if layout:
            has_layouts = True
            layout_attr = f' data-layout="{layout}"'
        hidden = "" if index == 1 else " hidden"
        slides.append(
            f'<section class="slide" aria-label="第 {index} 页"{layout_attr}{hidden}>'
            f'<div class="slide__content">{content}</div></section>'
        )

    base = (ROOT / "themes/base.css").read_text(encoding="utf-8")
    palette = (ROOT / "themes" / THEMES[theme]).read_text(encoding="utf-8")
    if has_layouts:
        palette += "\n" + (ROOT / "themes/layouts.css").read_text(encoding="utf-8")
    player = (ROOT / "scripts/player.js").read_text(encoding="utf-8")
    density_attr = f' data-density="{density}"' if density != "standard" else ""
    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(title or "幻灯片")}</title>
  <style>{base}\n{palette}</style>
</head>
<body>
<main class="deck" data-theme="{theme}"{density_attr}>
{"".join(slides)}
<nav class="deck-controls" aria-label="幻灯片翻页">
  <button type="button" id="previous" disabled>上一页</button>
  <span id="page-indicator" aria-live="polite">1 / {len(pages)}</span>
  <button type="button" id="next"{' disabled' if len(pages) == 1 else ''}>下一页</button>
</nav>
</main>
<script>{player}</script>
</body>
</html>
"""
    return {
        "html": html,
        "warnings": env["warnings"],
        "page_count": len(pages),
        "dense_pages": dense_pages,
        "density": density,
    }


def render_deck_text(
    text,
    theme,
    title="幻灯片",
    source_directory=None,
    embedded_images=None,
    density="standard",
    split_h3=False,
    max_lines=0,
):
    bundle = render_deck_bundle(
        text,
        theme,
        title=title,
        source_directory=source_directory,
        embedded_images=embedded_images,
        density=density,
        split_h3=split_h3,
        max_lines=max_lines,
    )
    return bundle["html"], bundle["warnings"], bundle["page_count"]


def render_deck(source, theme, density="standard", split_h3=False, max_lines=0):
    text = source.read_text(encoding="utf-8-sig")
    html, warnings, _ = render_deck_text(
        text,
        theme,
        title=source.stem,
        source_directory=source.parent,
        density=density,
        split_h3=split_h3,
        max_lines=max_lines,
    )
    return html, warnings


def main():
    parser = argparse.ArgumentParser(description="将 Markdown 转成单文件 HTML 幻灯片。")
    parser.add_argument("source", type=Path)
    parser.add_argument("--theme", choices=THEMES, default="report-light")
    parser.add_argument("--density", choices=DENSITIES, default="standard", help="排版密度（standard/compact）")
    parser.add_argument("--split-h3", action="store_true", help="按三级标题 ### 也自动分页")
    parser.add_argument("--max-lines", type=int, default=0, help="按估算行数自动拆出续页（如 13，0 表示关闭）")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--force", "-f", action="store_true", help="覆盖已存在的输出文件")
    args = parser.parse_args()
    if args.max_lines < 0:
        parser.error("--max-lines 必须是非负整数。")
    source = args.source.resolve()
    output = args.output or ROOT / "outputs" / f"{source.stem}.html"
    try:
        html, warnings = render_deck(
            source,
            args.theme,
            density=args.density,
            split_h3=args.split_h3,
            max_lines=args.max_lines,
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        mode = "w" if args.force else "x"
        with output.open(mode, encoding="utf-8", newline="\n") as file:
            file.write(html)
    except FileExistsError:
        parser.exit(1, f"输出已存在，请通过 --output 指定新文件或加上 --force 覆盖：{output}\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"转换失败：{error}\n")

    for warning in warnings:
        print(warning, file=sys.stderr)
    print(f"已生成 {output.resolve()}")


if __name__ == "__main__":
    main()
