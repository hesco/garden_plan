"""#29, #77: garden images add / fetch (a stand-in for Commons: no network) and garden images charts."""
import json
import os
import shutil
import sys
import tempfile
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import db, images                               # noqa: E402
from test_data import run, ODS                              # noqa: E402

STRAWBERRY = "Alpine strawberry 'Regina'"


COMMONS_PAGE = "https://commons.wikimedia.org/wiki/File:Fragaria_vesca_fruit.jpg"
# A Commons file page cut to the machine-readable markup garden reads (Commons:Machine-readable data): the licence
# template's licensetpl_* spans, the {{Information}} author row (fileinfotpl_aut) and the image link.
FILE_PAGE = """<html><head>
<meta property="og:image" content="https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Fragaria_vesca_fruit.jpg/1200px-Fragaria_vesca_fruit.jpg">
</head><body>
<div class="fullImageLink" id="file"><a href="//upload.wikimedia.org/wikipedia/commons/a/ab/Fragaria_vesca_fruit.jpg">x</a></div>
<table><tr><td id="fileinfotpl_aut" class="fileinfo-paramfield">Author</td><td><a href="/wiki/User:Ann">Ann Gardener</a></td></tr></table>
<table class="licensetpl"><tr><td><span class="licensetpl_short">CC BY-SA 4.0</span>
<span class="licensetpl_link">https://creativecommons.org/licenses/by-sa/4.0</span>
<span class="licensetpl_attr">Ann Gardener</span></td></tr></table>
</body></html>"""


class FakeClient:
    """Answers the file page and the image; counts what was asked."""

    def __init__(self, page=FILE_PAGE):
        self.page = page
        self.requests = []

    def get_bytes(self, url, say, for_a_person=False):
        self.requests.append((url, for_a_person))
        return self.page.encode("utf-8") if "/wiki/File:" in url else b"\xff\xd8 not really a jpeg"


class ImagesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp(prefix="garden-images-")
        cls.data = os.path.join(cls.folder, "data")
        code, _, error = run("--data-dir", cls.data, "data", "import-ods", ODS, "-y", "-q")
        assert code == 0, error

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder)

    def setUp(self):
        self.photos = tempfile.mkdtemp(prefix="garden-photos-")
        self.connection = db.connect(self.data, readonly=True)

    def tearDown(self):
        self.connection.close()
        shutil.rmtree(self.photos)

    def test_a_file_page_gives_the_image_and_its_credit(self):
        photo = images.parse_commons_file_page(FILE_PAGE, COMMONS_PAGE)
        self.assertEqual(photo["image_url"], "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/"
                                             "Fragaria_vesca_fruit.jpg/1200px-Fragaria_vesca_fruit.jpg")
        self.assertEqual((photo["licence"], photo["author"]), ("CC BY-SA 4.0", "Ann Gardener"))
        self.assertEqual(photo["title"], "File:Fragaria vesca fruit.jpg")

    def test_only_open_licences_and_only_commons_file_pages(self):
        closed = FILE_PAGE.replace("CC BY-SA 4.0", "All rights reserved")
        with self.assertRaises(images.GardenError):
            images.parse_commons_file_page(closed, COMMONS_PAGE)
        with self.assertRaises(images.GardenError):
            images.parse_commons_file_page("<html>no licence here</html>", COMMONS_PAGE)
        with self.assertRaises(images.GardenError):
            images.add_photo(self.data, STRAWBERRY, "plant", "https://example.com/some.jpg", client=FakeClient())
        self.assertTrue(images.parse_commons_file_page(FILE_PAGE.replace("CC BY-SA 4.0", "Public domain"),
                                                       COMMONS_PAGE))

    def test_add_then_fetch_restores_a_missing_photo(self):
        with unittest.mock.patch.object(images, "photo_folder", return_value=self.photos):
            client = FakeClient()
            credit = images.add_photo(self.data, STRAWBERRY, "edible", COMMONS_PAGE, client=client,
                                      say=lambda line: None)
        self.assertEqual(client.requests[0], (COMMONS_PAGE, True), "a page the person named, fetched for them")
        self.assertEqual(credit["license"], "CC BY-SA 4.0")
        photo = os.path.join(self.photos, images.slug(STRAWBERRY), "edible.jpg")
        self.assertTrue(os.path.exists(photo))

        os.remove(photo)
        again = FakeClient()
        result = images.fetch_photos(self.connection, self.photos, only="strawberry", say=lambda line: None,
                                     client=again)
        self.assertEqual(result["fetched"], [images.slug(STRAWBERRY) + "/edible"])
        self.assertEqual(again.requests, [(credit["image_url"], False)],
                         "only the recorded image, and unattended: robots.txt is honoured")
        self.assertEqual(sorted(result["without_source"]), [images.slug(STRAWBERRY) + "/plant",
                                                            images.slug(STRAWBERRY) + "/seedling"])

    def test_a_saved_page_needs_no_request_for_the_page(self):
        saved = os.path.join(self.photos, "page.html")
        with open(saved, "w", encoding="utf-8") as page_file:
            page_file.write(FILE_PAGE)
        with unittest.mock.patch.object(images, "photo_folder", return_value=self.photos):
            client = FakeClient()
            images.add_photo(self.data, STRAWBERRY, "plant", COMMONS_PAGE, saved_page=saved, client=client,
                             say=lambda line: None)
        self.assertEqual(len(client.requests), 1, "the image only")

    def test_robots_txt_for_unattended_requests_not_for_one_a_person_asked_for(self):
        from garden import webfetch
        url = "https://commons.wikimedia.org/w/api.php?action=query"
        with unittest.mock.patch.object(webfetch, "allowed", return_value=False):
            with self.assertRaises(webfetch.Disallowed):
                webfetch.get_bytes(url)
            opened = unittest.mock.MagicMock()
            opened.__enter__.return_value.read.return_value = b"{}"
            with unittest.mock.patch.object(webfetch._session, "open", return_value=opened) as request:
                self.assertEqual(webfetch.get_bytes(url, for_a_person=True)[0], b"{}")
            self.assertEqual(request.call_count, 1)

    def test_search_lists_open_licence_candidates_for_the_person(self):
        answer = {"query": {"pages": {
            "1": {"index": 1, "title": "File:Kale plant.jpg", "imageinfo": [{
                "mime": "image/jpeg", "descriptionurl": "https://commons.wikimedia.org/wiki/File:Kale_plant.jpg",
                "thumburl": "https://upload.wikimedia.org/t.jpg",
                "extmetadata": {"LicenseShortName": {"value": "CC BY-SA 4.0"}, "Artist": {"value": "<a>Ann</a>"}}}]},
            "2": {"index": 2, "title": "File:Kale shop.jpg", "imageinfo": [{
                "mime": "image/jpeg", "descriptionurl": "https://commons.wikimedia.org/wiki/File:Kale_shop.jpg",
                "extmetadata": {"LicenseShortName": {"value": "All rights reserved"}}}]}}}}
        client = FakeClient(page=json.dumps(answer))
        client.get_bytes = lambda url, say, for_a_person=False: (client.requests.append((url, for_a_person))
                                                                 or json.dumps(answer).encode())
        candidates = images.search_commons("kale plant", client=client, say=lambda line: None)
        self.assertEqual([candidate["title"] for candidate in candidates], ["File:Kale plant.jpg"])
        self.assertEqual(candidates[0]["author"], "Ann")
        self.assertEqual(len(client.requests), 1)
        self.assertTrue(client.requests[0][1], "made for the person who typed it")

    def test_search_terms(self):
        self.assertEqual(images.search_term("Tomato (variety TBD)"), "tomato")
        self.assertEqual(images.search_term("Asparagus crowns"), "asparagus")

    def test_your_own_photo_is_kept(self):
        folder = os.path.join(self.photos, images.slug(STRAWBERRY))
        os.makedirs(folder)
        with open(os.path.join(folder, "edible.png"), "wb") as own:
            own.write(b"mine")
        result = images.fetch_photos(self.connection, self.photos, only="strawberry", say=lambda line: None,
                                     client=FakeClient())
        self.assertNotIn(images.slug(STRAWBERRY) + "/edible", result["without_source"])

    def test_polite_client_pauses_between_requests(self):
        slept = []
        clock = iter([100.0, 100.0, 101.0, 101.0])
        client = images.PoliteClient(pause_seconds=5, sleep=slept.append, clock=lambda: next(clock))
        with unittest.mock.patch.object(images.webfetch, "get_bytes", return_value=(b"x", None, "image/jpeg")) as get:
            client.get_bytes("https://a/1", print)
            client.get_bytes("https://a/2", print)
        self.assertEqual(slept[-1], 4.0)
        self.assertIn("garden-plan-photo-fetch", get.call_args.kwargs["headers"]["User-Agent"])

    def test_charts_from_the_database(self):
        out = tempfile.mkdtemp(prefix="garden-charts-")
        try:
            written = images.make_charts(self.connection, self.data, out, "svg", only="strawberry")
            self.assertEqual([os.path.basename(path) for path in written], ["alpine_strawberry_regina.svg"])
            with open(written[0], encoding="utf-8") as chart:
                self.assertIn("Anticipated harvest", chart.read())
        finally:
            shutil.rmtree(out)


class NetworkRetryTest(unittest.TestCase):
    """A request a person waits for says what is happening while it retries an unreachable site (found while writing
    #77's test recipe: a search with no network was silent for over two minutes)."""

    def test_each_retry_is_announced(self):
        import urllib.error
        from unittest import mock
        from garden import webfetch
        said = []
        with mock.patch.object(webfetch._session, "open", side_effect=urllib.error.URLError("no route")), \
                mock.patch.object(webfetch.time, "sleep"):
            with self.assertRaises(urllib.error.URLError):
                webfetch.get_bytes("https://commons.wikimedia.org/w/api.php", tries=3, say=said.append,
                                   for_a_person=True)
        self.assertEqual(len(said), 2)
        self.assertIn("cannot reach commons.wikimedia.org (no route); trying again in 3s (try 1/2)", said[0])


if __name__ == "__main__":
    unittest.main()
