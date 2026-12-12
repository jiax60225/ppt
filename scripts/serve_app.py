import argparse
import json
import mimetypes
import sys
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from render_slides import (
    DENSITIES,
    DENSITY_META,
    ROOT,
    THEME_META,
    THEMES,
    auto_split_markdown,
    referenced_image_paths,
    render_deck_bundle,
)


WEB_DIR = ROOT / "web"
SAMPLE_SOURCE = ROOT / "sources/markdown-template.md"
LAYOUT_SOURCE = ROOT / "sources/layout-showcase.md"
MAX_REQUEST_BYTES = 20 * 1024 * 1024


def build_bootstrap_payload():
    sample_markdown = ""
    if SAMPLE_SOURCE.exists():
        sample_markdown = SAMPLE_SOURCE.read_text(encoding="utf-8-sig")
    return {
        "themes": list(THEME_META),
        "defaultTheme": "report-light",
        "densities": list(DENSITY_META),
        "defaultDensity": "standard",
        "sampleTitle": SAMPLE_SOURCE.stem,
        "sampleMarkdown": sample_markdown,
        "layoutTitle": LAYOUT_SOURCE.stem,
        "layoutMarkdown": LAYOUT_SOURCE.read_text(encoding="utf-8-sig") if LAYOUT_SOURCE.is_file() else "",
        "maxRequestBytes": MAX_REQUEST_BYTES,
    }


def get_split_options(payload, default_split_h3, default_max_lines):
    split_h3 = payload.get("splitH3", default_split_h3)
    max_lines = payload.get("maxLines", default_max_lines)
    if type(split_h3) is not bool:
        raise ValueError("splitH3 必须是布尔值。")
    if type(max_lines) is not int or max_lines < 0:
        raise ValueError("maxLines 必须是非负整数。")
    return split_h3, max_lines


def read_markdown(payload):
    if not isinstance(payload, dict):
        raise ValueError("请求体必须是 JSON 对象。")

    markdown = payload.get("markdown")
    if not isinstance(markdown, str) or not markdown.strip():
        raise ValueError("请先输入或导入 Markdown 内容。")
    return markdown


def image_paths_from_payload(payload):
    return {"paths": referenced_image_paths(read_markdown(payload))}


def render_from_payload(payload):
    markdown = read_markdown(payload)

    theme = payload.get("theme") or "report-light"
    if not isinstance(theme, str) or theme not in THEMES:
        raise ValueError(f"不支持的主题：{theme}")

    density = payload.get("density") or "standard"
    if not isinstance(density, str) or density not in DENSITIES:
        raise ValueError(f"不支持的排版密度：{density}")
    split_h3, max_lines = get_split_options(payload, False, 0)

    title = payload.get("title")
    if not isinstance(title, str) or not title.strip():
        title = "slides"

    use_sample_assets = payload.get("useSampleAssets", False)
    if type(use_sample_assets) is not bool:
        raise ValueError("useSampleAssets 必须是布尔值。")
    source_directory = ROOT / "sources" if use_sample_assets else None
    raw_images = payload.get("images")
    if raw_images is not None and not isinstance(raw_images, dict):
        raise ValueError("images 字段必须是路径到 Data URL 的映射。")

    bundle = render_deck_bundle(
        markdown,
        theme,
        title=title.strip(),
        source_directory=source_directory,
        embedded_images=raw_images,
        density=density,
        split_h3=split_h3,
        max_lines=max_lines,
    )
    return {
        "html": bundle["html"],
        "pageCount": bundle["page_count"],
        "warnings": bundle["warnings"],
        "densePages": bundle["dense_pages"],
        "theme": theme,
        "density": density,
    }


def split_from_payload(payload):
    markdown = read_markdown(payload)

    density = payload.get("density") or "standard"
    if not isinstance(density, str) or density not in DENSITIES:
        raise ValueError(f"不支持的排版密度：{density}")

    split_h3, max_lines = get_split_options(payload, True, DENSITIES[density]["max_lines"])

    split_markdown, inserted = auto_split_markdown(
        markdown,
        split_h3=split_h3,
        max_lines=max_lines,
    )
    return {
        "markdown": split_markdown,
        "insertedBreaks": inserted,
    }


class WorkbenchHandler(BaseHTTPRequestHandler):
    server_version = "ppt-workbench/1.0"

    def log_message(self, format, *args):
        # 仅在需要调试时可开启，避免刷屏污染输出
        pass

    def send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_static_file(self, rel_path):
        target = (WEB_DIR / rel_path).resolve()
        web_root = WEB_DIR.resolve()
        if not target.is_relative_to(web_root) or not target.is_file():
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "未找到请求的页面资源。"})
            return

        content_type, _ = mimetypes.guess_type(str(target))
        if not content_type:
            content_type = "application/octet-stream"
        if content_type.startswith("text/") or content_type == "application/javascript":
            content_type = f"{content_type}; charset=utf-8"

        body = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        route = urlsplit(self.path).path
        if route == "/":
            self.send_static_file("index.html")
            return
        if route == "/api/bootstrap":
            self.send_json(HTTPStatus.OK, build_bootstrap_payload())
            return
        if route.startswith("/api/"):
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "未知接口。"})
            return
        self.send_static_file(route.lstrip("/"))

    def do_POST(self):
        origin = self.headers.get("Origin")
        host = self.headers.get("Host")
        if origin and (not host or urlsplit(origin).netloc != host):
            self.send_json(HTTPStatus.FORBIDDEN, {"error": "拒绝跨源请求。"})
            return

        content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            self.send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "请求 Content-Type 必须为 application/json。"})
            return

        route = urlsplit(self.path).path
        handlers = {
            "/api/render": render_from_payload,
            "/api/image-paths": image_paths_from_payload,
            "/api/split": split_from_payload,
        }
        handler = handlers.get(route)
        if handler is None:
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "未知接口。"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "无效的 Content-Length。"})
            return

        if length <= 0 or length > MAX_REQUEST_BYTES:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "请求体积超出限制或为空。"})
            return

        raw = self.rfile.read(length)
        if len(raw) != length:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "请求体未接收完整。"})
            return

        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "无效的 UTF-8 JSON 请求。"})
            return

        try:
            result = handler(payload)
        except ValueError as error:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return
        except OSError:
            self.send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "读取本地资源失败，请检查项目文件完整性。"})
            return

        self.send_json(HTTPStatus.OK, result)


def create_server(host="127.0.0.1", port=8765):
    return ThreadingHTTPServer((host, port), WorkbenchHandler)


def main():
    parser = argparse.ArgumentParser(description="启动 Markdown 幻灯片浏览器转换工作台。")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", help="启动后在默认浏览器打开工作台")
    args = parser.parse_args()

    server = create_server(args.host, args.port)
    actual_port = server.server_address[1]
    url = f"http://{args.host}:{actual_port}/"
    print(f"幻灯片转换工作台已启动：{url}")
    print("按 Ctrl+C 停止服务。")
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止服务。")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
