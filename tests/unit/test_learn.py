"""#106 step 1: the garden-education library: adding a resource a person chose, finding lessons by subject (a variety
inherits its crop's and its plant family's), and this month's and next month's lessons for the plan."""
import datetime
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import db, learning, paths                      # noqa: E402
from garden.db import GardenError                           # noqa: E402
from test_data import run, ODS                              # noqa: E402

KALE = "Kale 'Dwarf Siberian'"


class LearnTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="garden-learn-")
        self.data = os.path.join(self.folder, "data")
        code, out, err = run("--data-dir", self.data, "-y", "-q", "data", "import-ods", ODS)
        self.assertEqual(code, 0, out + err)
        self.connection = db.connect(self.data)
        self.add("https://example.org/kale", "Sowing kale in winter", [("crop", "kale")])
        self.add("https://example.org/brassicas", "Brassica family basics", [("family", "Brassicaceae")])
        self.add("https://example.org/tea", "Compost tea", [("topic", "fertiliser brewing"), ("month", "12")])

    def tearDown(self):
        self.connection.close()
        shutil.rmtree(self.folder)

    def add(self, url, title, filed_under):
        return learning.add_resource(self.connection, url, title, "A description written for garden.", "tester",
                                     filed_under, today=datetime.date(2026, 12, 8))

    def titles(self, lessons):
        return [lesson.resource.title for lesson in lessons]

    def test_schema_5_adds_the_library(self):
        from garden import schema
        self.assertEqual(schema.SCHEMA_VERSION, 5)
        self.assertTrue(any("learning_resources" in statement for statement in schema.MIGRATIONS[5]))

    def test_families_ship_with_the_garden(self):
        self.assertEqual(learning.family_of_crop(self.connection, "kale"), "Brassicaceae")
        provenance = dict(self.connection.execute("SELECT crop, provenance FROM crop_families"))
        self.assertEqual(provenance["good king henry"], "researched")
        self.assertEqual(provenance["kale"], "estimated", "families not checked yet say so (rule 8)")

    def test_a_variety_inherits_its_crop_and_family(self):
        taken_as, lessons = learning.lessons_about(self.connection, KALE, paths.crop_reference(self.data))
        self.assertEqual(taken_as, "variety")
        self.assertEqual(self.titles(lessons), ["Sowing kale in winter", "Brassica family basics"])
        self.assertEqual(lessons[1].because, "family: Brassicaceae")

    def test_a_crop_inherits_its_family_and_a_topic_stands_alone(self):
        self.assertEqual(self.titles(learning.lessons_about(self.connection, "mustard greens",
                                                            paths.crop_reference(self.data))[1]),
                         ["Brassica family basics"])
        self.assertEqual(self.titles(learning.lessons_about(self.connection, "fertiliser brewing",
                                                            paths.crop_reference(self.data))[1]), ["Compost tea"])

    def test_a_family_with_nothing_filed_is_still_a_family(self):
        """An empty answer should still say garden recognised the name, so a typo is told from an empty shelf."""
        reference = paths.crop_reference(self.data)
        self.assertEqual(learning.lessons_about(self.connection, "Amaranthaceae", reference), ("family", []))
        self.assertEqual(learning.lessons_about(self.connection, "amaranthaceae", reference), ("family", []))
        self.assertEqual(learning.lessons_about(self.connection, "Amaranthacea", reference), ("subject", []))

    def test_now_follows_the_plan_and_the_month(self):
        november, december = learning.lessons_now(self.data, datetime.date(2026, 11, 10))
        self.assertIn("Kale (variety TBD)", [variety for variety, _ in november.plan_actions])
        self.assertIn("Brassica family basics", self.titles(november.lessons))
        self.assertEqual(self.titles(december.lessons), ["Compost tea"], "filed under month 12")

    def test_adding_checks_what_a_person_gave(self):
        with self.assertRaises(GardenError):
            self.add("ftp://example.org/x", "Bad link", [("topic", "x")])
        with self.assertRaises(GardenError):
            self.add("https://example.org/kale", "Same link again", [("topic", "x")])
        with self.assertRaises(GardenError):
            self.add("https://example.org/y", "No subject", [])
        with self.assertRaises(GardenError):
            self.add("https://example.org/z", "Bad month", [("month", "13")])

    def test_the_library_is_shared_text(self):
        code, out, err = run("--data-dir", self.data, "data", "dump")
        self.assertEqual(code, 0, out + err)
        with open(os.path.join(self.data, "learning", "resources.csv"), encoding="utf-8") as resources:
            text = resources.read()
        self.assertIn("written for garden by tester", text)
        with open(os.path.join(self.data, "learning", "index.csv"), encoding="utf-8") as index:
            self.assertIn("family,Brassicaceae", index.read())

    def test_commands(self):
        code, out, err = run("--data-dir", self.data, "learn", "about", KALE)
        self.assertEqual(code, 0, err)
        self.assertIn("Brassica family basics", out)
        code, out, err = run("--data-dir", self.data, "learn", "about", "nothing at all")
        self.assertNotEqual(code, 0)


if __name__ == "__main__":
    unittest.main()


class LearnStepTwoTest(unittest.TestCase):
    """#106 step 2: link health (no network: the status function is passed in) and lessons on the report."""

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="garden-learn2-")
        self.data = os.path.join(self.folder, "data")
        code, out, err = run("--data-dir", self.data, "-y", "-q", "data", "import-ods", ODS)
        self.assertEqual(code, 0, out + err)
        self.connection = db.connect(self.data)
        for url, title in (("https://example.org/ok", "Fine"), ("https://example.org/old", "Moved"),
                           ("https://example.org/gone", "Gone"), ("https://blocked.example/x", "Blocked")):
            learning.add_resource(self.connection, url, title, "A description written for garden.", "tester",
                                  [("family", "Brassicaceae")])

    def tearDown(self):
        self.connection.close()
        shutil.rmtree(self.folder)

    def test_check_reports_each_state_without_the_network(self):
        answers = {"https://example.org/ok": (200, "https://example.org/ok"),
                   "https://example.org/old": (200, "https://example.org/new"),
                   "https://example.org/gone": (404, "https://example.org/gone")}
        checks = learning.check_links(self.connection, lambda url: answers[url],
                                      lambda url: not url.startswith("https://blocked"), pause_seconds=0)
        states = {check.resource.title: check.state for check in checks}
        self.assertEqual(states, {"Fine": "ok", "Moved": "moved", "Gone": "gone", "Blocked": "not checked"})
        moved = next(check for check in checks if check.state == "moved")
        self.assertIn("https://example.org/new", moved.detail)

    def test_variety_pages_carry_their_lessons(self):
        from garden.report import content, render
        report = content.report_content(self.connection, self.data)
        kale_pages = [page for page in report.varieties if page.variety.startswith("Kale")]
        self.assertTrue(kale_pages)
        self.assertIn("Fine", [lesson.resource.title for lesson in kale_pages[0].lessons])
        self.assertIn("<a href='https://example.org/ok'>Fine</a>", render.lessons_html(kale_pages[0].lessons))
        self.assertEqual(render.lessons_html([]), "", "no library, no block: the page is unchanged")
