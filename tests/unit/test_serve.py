"""#25 spike: `garden serve` shows the garden in a browser, using only the API endpoints."""
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import serve, webview                          # noqa: E402
from test_data import run, ODS                              # noqa: E402


class ServeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp(prefix="garden-serve-")
        cls.data = os.path.join(cls.folder, "data")
        code, out, err = run("--data-dir", cls.data, "-y", "-q", "data", "import-ods", ODS)
        assert code == 0, out + err

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder)

    def test_pages_render_from_the_api(self):
        status, plan = webview.render("/", self.data)
        self.assertEqual(status, 200)
        self.assertIn("enabled planting step(s)", plan)

        status, shopping = webview.render("/shop", self.data)
        self.assertEqual(status, 200)
        self.assertIn("$1,278.53", shopping)                    # the same total as `garden shop`

        status, health = webview.render("/doctor", self.data)
        self.assertEqual(status, 200)
        self.assertIn("<li class=", health)

        self.assertEqual(webview.render("/nowhere", self.data)[0], 404)

    def test_text_is_escaped(self):
        self.assertEqual(webview.table(["a"], [("<b>",)]), "<table><tr><th>a</th></tr><tr><td>&lt;b&gt;</td></tr></table>")

    def test_server_answers_on_localhost_only(self):
        server = serve.make_server(self.data, 0)
        self.assertEqual(server.server_address[0], "127.0.0.1")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            address = "http://127.0.0.1:%d" % server.server_address[1]
            direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))     # never via a proxy
            with direct.open(address + "/shop", timeout=30) as response:
                self.assertIn("Shopping list", response.read().decode("utf-8"))
            with self.assertRaises(urllib.error.HTTPError) as caught:
                direct.open(urllib.request.Request(address + "/", method="POST"), timeout=30)
            self.assertEqual(caught.exception.code, 405)       # the pages are read-only (changes go to the API)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
