"""#101: the JSON API in `garden serve`: reads, changes, refusals and its OpenAPI description."""
import json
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
from garden import api, serve                               # noqa: E402
from test_data import run, ODS                              # noqa: E402

KALE = "Kale 'Dwarf Siberian'"


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="garden-api-")
        self.data = os.path.join(self.folder, "data")
        code, out, err = run("--data-dir", self.data, "-y", "-q", "data", "import-ods", ODS)
        self.assertEqual(code, 0, out + err)

    def tearDown(self):
        shutil.rmtree(self.folder)

    def call(self, method, path, body=None, **query):
        return api.handle(method, api.API_PREFIX + path, self.data, query, body)

    # ------------------------------------------------------------------------ reading
    def test_reads(self):
        status, plantings = self.call("GET", "/plantings", enabled="1", dates="1")
        self.assertEqual(status, 200)
        self.assertTrue(plantings and all(row["bags_to_plant"] > 0 for row in plantings))
        self.assertRegex(plantings[0]["action_date"], r"^\d{4}-\d\d-\d\d$", "dates are ISO text")

        status, shopping = self.call("GET", "/shop")
        self.assertEqual((status, round(shopping["total_priced"], 2)), (200, 1278.53))

        status, findings = self.call("GET", "/doctor")
        self.assertEqual(status, 200)
        self.assertIn(findings[0]["level"], ("ok", "warn", "fail"))

        status, varieties = self.call("GET", "/varieties")
        self.assertIn(KALE, [row["variety"] for row in varieties])

        status, windows = self.call("GET", "/windows/" + KALE.replace(" ", "%20"))
        self.assertEqual(status, 200)
        self.assertTrue(windows["windows"])

    # ------------------------------------------------------------------------ changing
    def test_enable_needs_confirm_then_adds(self):
        variety = "Arugula (variety TBD)"
        status, preview = self.call("POST", "/plantings/enable", {"variety": variety, "successions": 1})
        self.assertEqual((status, preview["applied"]), (200, False))
        before = len(self.call("GET", "/plantings", variety=variety)[1])

        status, done = self.call("POST", "/plantings/enable", {"variety": variety, "successions": 1, "confirm": True})
        after = len(self.call("GET", "/plantings", variety=variety)[1])
        if done["added"]:
            self.assertTrue(done["applied"])
            self.assertEqual(after, before + len(done["added"]))
        else:
            self.assertEqual(after, before, "already in the plan: nothing added")

    def test_status_and_disable(self):
        planting = self.call("GET", "/plantings", enabled="1")[1][0]
        status, result = self.call("PATCH", "/plantings/" + planting["planting_id"].replace("|", "%7C"),
                                   {"status": "planned"})
        self.assertEqual(status, 200, result)
        self.assertEqual(self.call("GET", "/plantings", status="planned")[1][0]["planting_id"],
                         planting["planting_id"])

        variety = planting["species_variety"]
        status, preview = self.call("POST", "/plantings/disable", {"variety": variety})
        self.assertEqual((status, preview["applied"]), (200, False))
        self.assertTrue(preview["would_disable"])
        status, done = self.call("POST", "/plantings/disable", {"variety": variety, "confirm": True})
        self.assertTrue(done["applied"])
        self.assertEqual(self.call("GET", "/plantings", enabled="1", variety=variety)[1], [])

    def test_errors(self):
        self.assertEqual(self.call("POST", "/plantings/enable", {})[0], 400)          # variety is required
        self.assertEqual(self.call("PATCH", "/plantings/nope", {"status": "flying"})[0], 400)
        self.assertEqual(self.call("GET", "/nowhere")[0], 404)
        self.assertEqual(self.call("DELETE", "/plantings")[0], 405)

    def test_openapi_lists_every_route(self):
        status, description = self.call("GET", "/openapi.json")
        self.assertEqual(status, 200)
        described = {(method.upper(), path) for path, operations in description["paths"].items()
                     for method in operations}
        self.assertEqual(described, {(method, api.API_PREFIX + path) for method, path, _, _, _ in api.ROUTES})

    # ------------------------------------------------------------------------ over HTTP
    def test_server_accepts_json_from_itself_and_refuses_the_rest(self):
        server = serve.make_server(self.data, 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        address = "http://127.0.0.1:%d" % server.server_address[1]
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))       # never via a proxy

        def send(method, path, body, content_type="application/json", origin=None):
            headers = {"Content-Type": content_type}
            if origin:
                headers["Origin"] = origin
            request = urllib.request.Request(address + path, data=json.dumps(body).encode(), method=method,
                                             headers=headers)
            try:
                with direct.open(request, timeout=30) as response:
                    return response.status, json.loads(response.read())
            except urllib.error.HTTPError as refused:
                return refused.code, json.loads(refused.read())

        try:
            with direct.open(address + api.API_PREFIX + "/shop", timeout=30) as response:
                self.assertEqual(json.loads(response.read())["owned_counted"], False)

            variety = self.call("GET", "/plantings", enabled="1")[1][0]["species_variety"]
            body = {"variety": variety}
            self.assertEqual(send("POST", api.API_PREFIX + "/plantings/disable", body)[0], 200)
            self.assertEqual(send("POST", api.API_PREFIX + "/plantings/disable", body, origin=address)[0], 200)
            self.assertEqual(send("POST", api.API_PREFIX + "/plantings/disable", body,
                                  origin="https://elsewhere.example")[0], 403)
            self.assertEqual(send("POST", api.API_PREFIX + "/plantings/disable", body,
                                  content_type="application/x-www-form-urlencoded")[0], 415)
            self.assertEqual(send("POST", "/", body)[0], 405, "the pages are read-only")
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
