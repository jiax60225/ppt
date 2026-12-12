import base64
import json
import sys
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import serve_app  # noqa: E402


TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aF9sAAAAASUVORK5CYII="
)


class ServeAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = serve_app.create_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def post_json(self, path, payload):
        body = json.dumps(payload).encode("utf-8")
        req = Request(
            f"{self.base_url}{path}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        return urlopen(req)

    def test_index_and_bootstrap(self):
        with urlopen(f"{self.base_url}/") as resp:
            self.assertEqual(resp.status, 200)
            html = resp.read().decode("utf-8")
            self.assertIn("Markdown 幻灯片转换台", html)

        with urlopen(f"{self.base_url}/api/bootstrap") as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
            theme_ids = [item["id"] for item in data["themes"]]
            self.assertEqual(theme_ids, ["report-light", "tech-dark", "signal-dark"])
            density_ids = [item["id"] for item in data["densities"]]
            self.assertEqual(density_ids, ["standard", "compact"])
            self.assertIn("Markdown", data["sampleMarkdown"])

    def test_render_endpoint_success_and_sample_assets(self):
        bootstrap = json.loads(urlopen(f"{self.base_url}/api/bootstrap").read().decode("utf-8"))
        with self.post_json(
            "/api/render",
            {
                "markdown": bootstrap["sampleMarkdown"],
                "theme": "signal-dark",
                "title": "模板测试",
                "useSampleAssets": True,
            },
        ) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(data["pageCount"], 10)
            self.assertEqual(data["warnings"], [])
            self.assertIn('data-theme="signal-dark"', data["html"])
            self.assertIn("data:image/png;base64,", data["html"])

    def test_render_endpoint_with_uploaded_images(self):
        data_url = "data:image/png;base64," + base64.b64encode(TINY_PNG).decode("ascii")
        with self.post_json(
            "/api/render",
            {
                "markdown": "# 图示\n\n![内嵌](figs/pic.png)\n\n![丢失](figs/none.png)\n",
                "theme": "tech-dark",
                "images": {"figs/pic.png": data_url},
            },
        ) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(data["pageCount"], 1)
            self.assertIn(data_url, data["html"])
            self.assertEqual(len(data["warnings"]), 1)
            self.assertIn("第 1 页", data["warnings"][0])

    def test_image_paths_only_returns_referenced_local_images(self):
        md = (
            "![one][id]\n\n![same](./fig/a%20b.png)\n\n"
            "> ![two](图/图.webp)\n\n"
            "![remote](https://example.org/c.png) ![outside](../d.png) ![bad](x.svg)\n\n"
            "`![inline](code.png)`\n\n~~~\n![code](sample.jpg)\n~~~\n\n"
            "[id]: fig/a%20b.png\n[unused]: other.png\n"
        )
        with self.post_json("/api/image-paths", {"markdown": md}) as resp:
            self.assertEqual(json.load(resp)["paths"], ["fig/a b.png", "图/图.webp"])
        with self.post_json("/api/image-paths", {"markdown": "# no images"}) as resp:
            self.assertEqual(json.load(resp)["paths"], [])
        for bad in (None, {}, {"markdown": 1}, {"markdown": " "}):
            with self.subTest(bad=bad), self.assertRaises(HTTPError) as exc:
                self.post_json("/api/image-paths", bad)
            self.assertEqual(exc.exception.code, 400)
            exc.exception.close()

    def test_render_endpoint_rejects_empty_or_bad_theme(self):
        for payload in (
            {"markdown": "   ", "theme": "report-light"},
            {"markdown": "# hi", "theme": "nonexistent"},
            {"markdown": "# hi", "theme": "report-light", "density": "huge"},
        ):
            with self.assertRaises(HTTPError) as ctx:
                self.post_json("/api/render", payload)
            self.assertEqual(ctx.exception.code, 400)
            ctx.exception.close()

    def test_split_endpoint_and_dense_warning(self):
        long_items = "\n\n".join(
            f"{i}. 第 {i} 条接口规范要求配置完整参数校验与返回值说明，确保前后端联调顺畅。"
            for i in range(1, 10)
        )
        md = f"## 后端开发规范\n\n{long_items}\n"
        with self.post_json("/api/render", {"markdown": md, "theme": "tech-dark"}) as resp:
            rendered = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(rendered["pageCount"], 1)
            self.assertEqual(len(rendered["densePages"]), 1)

        with self.post_json("/api/split", {"markdown": md, "density": "standard"}) as resp:
            split_res = json.loads(resp.read().decode("utf-8"))
            self.assertGreaterEqual(split_res["insertedBreaks"], 1)
            self.assertIn("---", split_res["markdown"])
            self.assertIn("## 后端开发规范（续）", split_res["markdown"])

        with self.post_json("/api/render", {"markdown": split_res["markdown"], "theme": "tech-dark"}) as resp:
            after_split = json.loads(resp.read().decode("utf-8"))
            self.assertGreaterEqual(after_split["pageCount"], 2)
            self.assertEqual(after_split["densePages"], [])

    def test_path_traversal_blocked_on_static(self):
        with self.assertRaises(HTTPError) as ctx:
            urlopen(f"{self.base_url}/../scripts/render_slides.py")
        self.assertEqual(ctx.exception.code, 404)
        ctx.exception.close()

    def test_render_endpoint_accepts_split_options_and_rejects_invalid_types(self):
        markdown = "# 封面\n\n引言\n\n---\n\n## 正文\n\n内容\n\n### 小节\n\n补充"
        with self.post_json(
            "/api/render", {"markdown": markdown, "splitH3": True, "maxLines": 0}
        ) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        self.assertEqual(data["pageCount"], 3)

        for endpoint in ("/api/render", "/api/split"):
            for invalid_options in ({"splitH3": "false"}, {"maxLines": 3.5}, {"maxLines": -1}):
                with self.subTest(endpoint=endpoint, options=invalid_options):
                    with self.assertRaises(HTTPError) as ctx:
                        self.post_json(endpoint, {"markdown": markdown, **invalid_options})
                    self.assertEqual(ctx.exception.code, 400)
                    ctx.exception.close()

    def test_rejects_cross_origin_non_json_and_bad_use_sample_assets(self):
        body = json.dumps({"markdown": "# hi"}).encode("utf-8")
        cross_origin_req = Request(
            f"{self.base_url}/api/render",
            data=body,
            headers={"Content-Type": "application/json", "Origin": "https://evil.example"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as ctx:
            urlopen(cross_origin_req)
        self.assertEqual(ctx.exception.code, 403)
        ctx.exception.close()

        non_json_req = Request(
            f"{self.base_url}/api/render",
            data=body,
            headers={"Content-Type": "text/plain"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as ctx:
            urlopen(non_json_req)
        self.assertEqual(ctx.exception.code, 415)
        ctx.exception.close()

        with self.assertRaises(HTTPError) as ctx:
            self.post_json("/api/render", {"markdown": "# hi", "useSampleAssets": "false"})
        self.assertEqual(ctx.exception.code, 400)
        ctx.exception.close()


if __name__ == "__main__":
    unittest.main()
