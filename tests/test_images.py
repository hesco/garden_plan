"""#29: garden images fetch (with a stand-in for Wikimedia: no network) and garden images charts."""
import json
import os
import shutil
import sys
import tempfile
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from garden import db, images                               # noqa: E402
from test_data import run, ODS                              # noqa: E402

STRAWBERRY = "Alpine strawberry 'Regina'"


class FakeCommons:
    """Answers searches with numbered titles and downloads with a few bytes; counts what was asked."""

    def __init__(self):
        self.searches = []
        self.downloads = []

    def search(self, client, query, skip_titles, say):
        self.searches.append(query)
        number = 1
        while "File:%s %d.jpg" % (query, number) in skip_titles:
            number += 1
        title = "File:%s %d.jpg" % (query, number)
        return "https://upload.example/%d.jpg" % len(self.searches), {"title": title, "license": "CC BY-SA 4.0",
                                                                      "author": "A. Gardener", "page": "https://c/x"}

    def get_bytes(self, url, say):
        self.downloads.append(url)
        return b"\xff\xd8 not really a jpeg"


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

    def fetch(self, commons):
        return images.fetch_photos(self.connection, self.photos, only="strawberry", say=lambda line: None,
                                   search=commons.search, client=commons)

    def test_search_terms(self):
        self.assertEqual(images.search_term("Tomato (variety TBD)"), "tomato")
        self.assertEqual(images.search_term("Asparagus crowns"), "asparagus")
        self.assertEqual(images.search_term("Kale 'Lacinato'"), "kale")

    def test_fetch_writes_photos_and_credits_and_keeps_what_is_there(self):
        commons = FakeCommons()
        result = self.fetch(commons)
        self.assertEqual(result["varieties"], [STRAWBERRY])
        self.assertEqual((result["present"], result["wanted"], len(result["fetched"])), (3, 3, 3))
        folder = os.path.join(self.photos, images.slug(STRAWBERRY))
        self.assertEqual(sorted(os.listdir(folder)), ["edible.jpg", "plant.jpg", "seedling.jpg"])
        with open(os.path.join(self.photos, "credits.json")) as credits_file:
            credits = json.load(credits_file)
        self.assertEqual(credits[images.slug(STRAWBERRY) + "/plant"]["license"], "CC BY-SA 4.0")

        again = FakeCommons()
        self.fetch(again)
        self.assertEqual((again.searches, again.downloads), ([], []), "present photos cost no request")

    def test_a_deleted_photo_is_remembered_and_replaced_by_the_next_candidate(self):
        self.fetch(FakeCommons())
        key = images.slug(STRAWBERRY) + "/plant"
        os.remove(os.path.join(self.photos, key + ".jpg"))
        commons = FakeCommons()
        result = self.fetch(commons)
        self.assertEqual(result["rejected"], [key])
        with open(os.path.join(self.photos, "credits.json")) as credits_file:
            credits = json.load(credits_file)
        self.assertEqual(len(credits["_rejected"][key]), 1)
        self.assertNotEqual(credits[key]["title"], credits["_rejected"][key][0])

    def test_your_own_photo_is_kept(self):
        folder = os.path.join(self.photos, images.slug(STRAWBERRY))
        os.makedirs(folder)
        with open(os.path.join(folder, "edible.png"), "wb") as own:
            own.write(b"mine")
        commons = FakeCommons()
        result = self.fetch(commons)
        self.assertEqual(len(result["fetched"]), 2)
        self.assertFalse(any("harvest" in query or "fruit" in query for query in commons.searches))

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


if __name__ == "__main__":
    unittest.main()
