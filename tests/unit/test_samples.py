"""#277: sample gardens. The curated mixes, the kinds and their names, the seasons, and a sample made in a throwaway
home: one bag per window, in your list but not the default, harvesting in its season; started N for perennials."""
import csv
import datetime
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import config, db, gardens, paths, plant, samples      # noqa: E402
from garden.db import GardenError                                  # noqa: E402


class CuratedTest(unittest.TestCase):
    def test_every_row_is_a_window_of_the_templates(self):
        templates_path = os.path.join(ROOT, "data", "templates", "planting_templates.csv")
        with open(templates_path, newline="", encoding="utf-8") as templates_file:
            windows = {(row["crop"], row["anchor"], row["start_method"]) for row in csv.DictReader(templates_file)}

        for kind in samples.KINDS:
            rows = samples.curated(kind)
            self.assertTrue(os.path.exists(os.path.join(ROOT, "data", "samples", "feed_me", kind + ".csv")))
            self.assertTrue(rows, "%s has a mix" % kind)
            for row in rows:
                self.assertIn((row["crop"], row["anchor"], row["start_method"]), windows)
                self.assertTrue(row["why"], "%s: %s says why" % (kind, row["crop"]))

    def test_names(self):
        self.assertEqual(samples.kind_name("Fall"), "fall")
        self.assertEqual(samples.kind_name("four season"), "four-season")
        self.assertEqual(samples.kind_name("perennials"), "perennial-only")
        self.assertEqual(samples.kind_name("perennial only"), "perennial-only")
        self.assertEqual(samples.kind_name("feed_me/fall"), "fall")
        with self.assertRaises(GardenError):
            samples.kind_name("monsoon")

    def test_seasons_start_on_the_21st(self):
        self.assertEqual(samples.season_between("fall", 2027),
                         [(datetime.date(2027, 9, 21), datetime.date(2027, 12, 20))])
        self.assertEqual(samples.season_between("winter", 2027),
                         [(datetime.date(2026, 12, 21), datetime.date(2027, 3, 20)),
                          (datetime.date(2027, 12, 21), datetime.date(2028, 3, 20))])
        self.assertEqual(samples.season_between("four-season", 2027), [])

    def test_years_before_handles_leap_day(self):
        self.assertEqual(samples.years_before(datetime.date(2028, 2, 29), 1), datetime.date(2027, 2, 28))


class PlantingOrderTest(unittest.TestCase):
    """@hesco, #277, 2026-12-16: "eating in the Fall means planting in the Spring and Summer", said first, and the
    plantings listed in the order they go in."""

    def planting(self, crop, action_date, started_on=None):
        return samples.SamplePlanting(crop, "", "", False, action_date=action_date, started_on=started_on)

    def test_season_of_by_the_21st(self):
        self.assertEqual(samples.season_of(datetime.date(2027, 6, 20)), "spring")
        self.assertEqual(samples.season_of(datetime.date(2027, 6, 21)), "summer")
        self.assertEqual(samples.season_of(datetime.date(2027, 9, 21)), "fall")
        self.assertEqual(samples.season_of(datetime.date(2027, 12, 21)), "winter")
        self.assertEqual(samples.season_of(datetime.date(2027, 3, 20)), "winter")

    def test_counts_by_the_season_each_goes_in(self):
        plantings = [self.planting("sweet potato", datetime.date(2027, 6, 6)),
                     self.planting("kale", datetime.date(2027, 8, 22)),
                     self.planting("lettuce", datetime.date(2027, 9, 2)),
                     self.planting("asparagus", datetime.date(2027, 3, 13), started_on=datetime.date(2024, 3, 13))]
        self.assertEqual(samples.planting_seasons(plantings), {"already in": 1, "spring": 1, "summer": 2})

    def test_planting_order(self):
        plantings = [self.planting("late", datetime.date(2027, 9, 2)), self.planting("early", datetime.date(2027, 6, 6)),
                     self.planting("old bed", datetime.date(2027, 3, 13), started_on=datetime.date(2024, 3, 13))]
        self.assertEqual([planting.crop for planting in samples.in_planting_order(plantings)],
                         ["old bed", "early", "late"])

    def test_the_lead_says_when_to_plant(self):
        from garden import gardens_sample
        sample = {"kind": "fall", "season": samples.season_between("fall", 2027),
                  "plantings": [self.planting("sweet potato", datetime.date(2027, 6, 6)),
                                self.planting("kale", datetime.date(2027, 8, 22))]}
        self.assertEqual(gardens_sample.planting_lead(sample),
                         "  To eat in fall, plant from 2027-06-06 to 2027-08-22: 1 in spring, 1 in summer.")


class BestWindowTest(unittest.TestCase):
    """@hesco, #278 Q3: a seasonal sample uses each crop's window that harvests most in its season."""

    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        environment = {"HOME": self.home.name, "XDG_CONFIG_HOME": os.path.join(self.home.name, ".config")}
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)

    def harvests_of_every_window(self):
        """{(crop, anchor, start method): (first harvest, end)} for every window of every crop in the samples."""
        from garden import workspace
        from garden.model import inputs as plan_inputs
        made = workspace.create(os.path.join(self.home.name, "every_window"), {}, set_default=False)
        connection = db.connect(made["data"])
        delta = plant.year_delta(connection)
        crops = {row["crop"] for kind in samples.SEASON_DAYS for row in samples.curated(kind)}
        with connection:
            for crop in sorted(crops):
                for key, rows in plant.windows(connection, crop, delta).items():
                    _, new_rows = plant.enable_plan(connection, crop, crop, key, rows, 1, plant.defaults(rows)[1], 1)
                    plant.insert_rows(connection, crop, crop, new_rows)
        inputs = plan_inputs.read_inputs(connection)
        results = samples.model.calculate_from_inputs(inputs)
        connection.close()

        harvests = {}
        for planting, calculated in zip(inputs.plantings, results.plantings):
            if calculated["first_harvest_date"] is None:
                continue
            window = (calculated["variety"], planting["anchor"], planting["start_method"])
            harvests.setdefault(window, (calculated["first_harvest_date"], calculated["harvest_window_end"]))
        return harvests, made["year"]

    def days_in(self, harvest, seasons):
        first, last = harvest
        return sum(max(0, (min(last, season_last) - max(first, season_first)).days + 1)
                   for season_first, season_last in seasons)

    def test_each_crop_in_its_best_window_for_the_season(self):
        harvests, year = self.harvests_of_every_window()
        for kind in samples.SEASON_DAYS:
            seasons = samples.season_between(kind, year)
            for row in samples.curated(kind):
                chosen = self.days_in(harvests[(row["crop"], row["anchor"], row["start_method"])], seasons)
                best = max(self.days_in(harvest, seasons) for window, harvest in harvests.items()
                           if window[0] == row["crop"])
                self.assertEqual(chosen, best, "%s: %s %s %s feeds %d days in season; another window feeds %d"
                                 % (kind, row["crop"], row["anchor"], row["start_method"], chosen, best))


class MadeTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        environment = {"HOME": self.home.name, "XDG_CONFIG_HOME": os.path.join(self.home.name, ".config")}
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        for variable in ("GARDEN_HOME", "GARDEN_OPEN", "GARDEN_OPEN_NAME"):
            os.environ.pop(variable, None)

    def overlaps(self, planting, seasons):
        return any(planting.first_harvest_date <= last and planting.harvest_window_end >= first
                   for first, last in seasons)

    def test_each_seasonal_mix_harvests_in_its_season(self):
        for kind in ("spring", "summer", "fall", "winter"):
            sample = samples.make_sample(kind)
            for planting in sample["plantings"]:
                self.assertTrue(self.overlaps(planting, sample["season"]),
                                "%s: %s harvests %s to %s" % (kind, planting.crop, planting.first_harvest_date,
                                                             planting.harvest_window_end))

    def test_four_season_harvests_in_every_season(self):
        sample = samples.make_sample("four-season")
        year = sample["plantings"][0].first_harvest_date.year
        for kind in ("spring", "summer", "fall", "winter"):
            seasons = samples.season_between(kind, year)
            self.assertTrue(any(self.overlaps(planting, seasons) for planting in sample["plantings"]), kind)

    def test_one_bag_each_in_the_list_not_the_default(self):
        sample = samples.make_sample("fall")
        connection = db.connect(sample["data"], readonly=True)
        bags = [row[0] for row in connection.execute("SELECT bags_to_plant FROM plantings")]
        connection.close()

        self.assertEqual(set(bags), {1})
        self.assertEqual(len(sample["plantings"]), len(samples.curated("fall")))
        self.assertIn(sample["folder"], gardens.listed().values())
        self.assertIsNone(gardens.default_folder())
        self.assertEqual(os.path.basename(sample["folder"]), "sample_fall")
        for planting in sample["plantings"]:
            self.assertRegex(planting.code or "", r"^s\d{4}$", planting.crop)

    def test_perennial_only_is_perennials(self):
        sample = samples.make_sample("perennial-only")
        self.assertTrue(all(planting.perennial for planting in sample["plantings"]))

    def test_started_years_ago(self):
        new_bed = {planting.crop: planting for planting in samples.make_sample("perennial-only")["plantings"]}
        old_bed = {planting.crop: planting
                   for planting in samples.make_sample("perennial-only", started_years=3)["plantings"]}

        asparagus_new, asparagus_old = new_bed["Asparagus crowns"], old_bed["Asparagus crowns"]
        self.assertEqual(asparagus_old.started_on, samples.years_before(asparagus_new.action_date, 3))
        self.assertLess(asparagus_old.first_harvest_date, asparagus_new.first_harvest_date)
        self.assertGreater(asparagus_new.first_harvest_date.year, asparagus_old.first_harvest_date.year)
        for crop, planting in old_bed.items():
            self.assertEqual(planting.harvest_window_end, new_bed[crop].harvest_window_end, crop)

    def test_made_twice_and_replace(self):
        samples.make_sample("summer")
        with self.assertRaisesRegex(GardenError, "--replace"):
            samples.make_sample("summer")
        samples.make_sample("summer", replace=True)

    def test_replace_leaves_your_own_garden_alone(self):
        folder = os.path.join(paths.gardens_dir(), "sample_summer")
        os.makedirs(folder)
        config.write(os.path.join(folder, paths.CONFIG_NAME), {"garden": {"name": "My summer plot"}})
        with self.assertRaisesRegex(GardenError, "not a sample"):
            samples.make_sample("summer", replace=True)
        self.assertTrue(os.path.isdir(folder))

    def test_borrows_your_site(self):
        own = samples.make_sample("spring")
        settings = config.read(os.path.join(own["folder"], paths.CONFIG_NAME))
        config.set_(settings, "site.zone", "7a")
        config.write(os.path.join(own["folder"], paths.CONFIG_NAME), settings)

        borrowed = samples.make_sample("fall", borrow_from=own["folder"])
        written = config.read(os.path.join(borrowed["folder"], paths.CONFIG_NAME))
        self.assertEqual(config.get(written, "site.zone"), "7a")


if __name__ == "__main__":
    unittest.main()
