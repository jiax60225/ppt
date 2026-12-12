"""在独立浏览器配置中测试工作台，不读写日常浏览器的草稿。"""

import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import serve_app  # noqa: E402


EDGE = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
BROWSER = shutil.which("chromium") or shutil.which("google-chrome") or (EDGE if EDGE.is_file() else None)


class BrowserHandler(serve_app.WorkbenchHandler):
    def do_GET(self):
        if self.path != "/check.js":
            return super().do_GET()
        script = Path(__file__).with_name("workbench.browser.js").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/javascript; charset=utf-8")
        self.end_headers()
        self.wfile.write(script)

    def send_static_file(self, rel_path):
        if rel_path != "index.html":
            return super().send_static_file(rel_path)
        page = (ROOT / "web/index.html").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(page.replace(b"</body>", b'<script src="/check.js"></script></body>'))


@unittest.skipUnless(BROWSER, "未找到本机 Edge 或 Chromium")
class WorkbenchBrowserTests(unittest.TestCase):
    def test_editor_and_preview(self):
        (ROOT / ".tmp").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / ".tmp") as profile:
            with ThreadingHTTPServer(("127.0.0.1", 0), BrowserHandler) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    result = subprocess.run(
                        [BROWSER, "--headless=new", "--disable-gpu", "--disable-background-networking",
                         "--no-first-run", "--disable-sync", f"--user-data-dir={profile}",
                         "--window-size=1100,900", "--virtual-time-budget=10000", "--dump-dom",
                         f"http://127.0.0.1:{server.server_port}/"],
                        capture_output=True, encoding="utf-8", errors="replace", timeout=30,
                    )
                finally:
                    server.shutdown()
                    thread.join(timeout=2)
        self.assertEqual(result.returncode, 0, result.stderr[-1000:])
        self.assertIn("<title>PASS</title>", result.stdout[:500], result.stdout[:500])
