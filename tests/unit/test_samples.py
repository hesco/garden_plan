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
                         [(datetime.date(2026, 12, 21), datetime.date(2027, 3, 20))])
        self.assertEqual(samples.season_between("four-season", 2027), [])

    def test_the_season_coming_up_by_default(self):
        """@hesco, 2026-12-16: a sample is for the season coming up, not the one after it."""
        today = datetime.date(2026, 12, 16)
        self.assertEqual(samples.coming_season_year("winter", today), 2027)       # starts December 21
        self.assertEqual(samples.coming_season_year("fall", today), 2027)         # fall 2026 is under way
        self.assertEqual(samples.season_under_way("fall", today), 2026)
        self.assertIsNone(samples.season_under_way("winter", today))
        self.assertEqual(samples.coming_season_year("winter", datetime.date(2027, 1, 10)), 2028)
        self.assertEqual(samples.season_under_way("winter", datetime.date(2027, 1, 10)), 2027)

    def test_a_year_in_the_name(self):
        self.assertEqual(samples.kind_and_year("feed_me/winter/2028"), ("winter", 2028))
        self.assertEqual(samples.kind_and_year("winter/2028"), ("winter", 2028))
        self.assertEqual(samples.kind_and_year("fall"), ("fall", None))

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


class SeasonChoiceTest(unittest.TestCase):
    """@hesco, #278 Q3 and 2026-12-16: each crop in its window that feeds the sample's season most; a crop that can
    no longer feed it is named as too late, not planted for the season after."""

    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        environment = {"HOME": self.home.name, "XDG_CONFIG_HOME": os.path.join(self.home.name, ".config")}
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_kept_plantings_feed_the_season_and_the_rest_are_named(self):
        for kind in samples.SEASON_DAYS:
            sample = samples.make_sample(kind)
            for planting in sample["plantings"]:
                days = samples.days_in(planting.first_harvest_date, planting.harvest_window_end, sample["season"])
                self.assertGreaterEqual(days, samples.MIN_DAYS_IN_SEASON, "%s: %s" % (kind, planting.crop))
            named = len(sample["plantings"]) + len(sample["too_late"]) + len(sample["outside_season"])
            self.assertEqual(named, len(samples.curated(kind)), kind)
            self.assertTrue(sample["coming"])

    def test_the_winter_after_takes_the_fall_sowings(self):
        coming = samples.coming_season_year("winter")
        sample = samples.make_sample("winter", year=coming + 1)
        kale = next(planting for planting in sample["plantings"] if planting.crop == "Kale (variety TBD)")
        self.assertEqual(samples.season_of(kale.action_date), "summer")
        self.assertFalse(sample["coming"])
        self.assertEqual(os.path.basename(sample["folder"]), "sample_winter_%d" % (coming + 1))

    def test_a_season_that_is_over(self):
        with self.assertRaisesRegex(GardenError, "is over"):
            samples.make_sample("summer", year=datetime.date.today().year - 1)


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
        named = len(sample["plantings"]) + len(sample["too_late"]) + len(sample["outside_season"])
        self.assertEqual(named, len(samples.curated("fall")))
        self.assertIn(sample["folder"], gardens.listed().values())
        self.assertIsNone(gardens.default_folder())
        self.assertEqual(os.path.basename(sample["folder"]), "sample_fall")
        for planting in sample["plantings"]:
            self.assertRegex(planting.code or "", r"^s\d{4}$", planting.crop)

    def test_too_late_dates_are_as_if_planted_on_time_with_variety_codes(self):
        """#277, @hesco 2026-12-17: the too-late list shows when each would have harvested in this season had it
        been planted on time, and the variety's code."""
        sample = samples.make_sample("winter", today=datetime.date(2026, 12, 17))
        first, last = sample["season"][0]

        self.assertTrue(sample["too_late"])
        for late in sample["too_late"]:
            self.assertRegex(late.code or "", r"^s\d{4}$", late.crop)
            self.assertLessEqual(late.first_harvest_date, last, late.crop)
            self.assertGreater(samples.days_in(late.first_harvest_date, late.harvest_window_end, sample["season"]), 0,
                               late.crop)

    def test_a_later_winter_sows_its_greens_the_december_before_it(self):
        """#277, @hesco 2026-12-17: winter 2028's greens were dated a year early (harvesting March 2027)."""
        sample = samples.make_sample("winter", year=2028, today=datetime.date(2026, 12, 17))

        self.assertEqual(sample["too_late"], [])
        for planting in sample["plantings"]:
            days = samples.days_in(planting.first_harvest_date, planting.harvest_window_end, sample["season"])
            self.assertGreaterEqual(days, samples.MIN_DAYS_IN_SEASON, planting.crop)
            self.assertRegex(planting.code or "", r"^[su]\d{4}$", planting.crop)

    def test_sweet_potato_feeds_fall_2027_in_december_2026(self):
        """#322: run in December 2026, the fall 2027 sample plants sweet potato; nothing is too late."""
        sample = samples.make_sample("fall", year=2027, today=datetime.date(2026, 12, 18))

        self.assertIn("Sweet potato (slips, variety TBD)", [planting.crop for planting in sample["plantings"]])
        self.assertEqual(sample["too_late"], [])

    def test_too_late_only_when_the_last_planting_date_has_passed(self):
        """#322: too late means its last planting date for the season is before today; a crop still in time that
        harvests less than a week in the season is listed apart, with that planting's dates."""
        today = datetime.date(2026, 12, 18)
        sample = samples.make_sample("winter", today=today)

        for late in sample["too_late"]:
            self.assertNotIn(late.crop, [left_out.crop for left_out in sample["outside_season"]])
        for left_out in sample["outside_season"]:
            self.assertGreaterEqual(left_out.action_date, today, left_out.crop)
            days = samples.days_in(left_out.first_harvest_date, left_out.harvest_window_end, sample["season"])
            self.assertLess(days, samples.MIN_DAYS_IN_SEASON, left_out.crop)

    def test_a_late_crop_stays_in_warned_and_a_red_one_goes_on_the_too_late_list(self):
        """#289 Q1 and Q2: late but not red is kept, with its lateness; red is too late, graded."""
        sample = samples.make_sample("fall", year=2027, today=datetime.date(2027, 6, 10))

        sweet_potato = next(planting for planting in sample["plantings"] if planting.crop.startswith("Sweet potato"))
        self.assertEqual(sweet_potato.lateness.label(), "late 4 days")
        for planting in sample["plantings"]:
            self.assertFalse(planting.lateness and planting.lateness.is_red, planting.crop)
        for late in sample["too_late"]:
            self.assertTrue(late.lateness.label().startswith(("late", "very late")), late.crop)

    def test_planting_time_has_passed(self):
        today = datetime.date(2026, 12, 18)

        self.assertTrue(samples.planting_time_has_passed(datetime.date(2026, 12, 17), today))
        self.assertFalse(samples.planting_time_has_passed(today, today))
        self.assertFalse(samples.planting_time_has_passed(None, today))

    def test_last_planting_moves_back_with_its_harvest(self):
        """A window dated a year after the season counts, moved back a year, planting date and all (#322)."""
        season = samples.season_between("winter", 2027)
        window = ("FFF27", "transplant")
        harvests = {("Kale", window): (datetime.date(2027, 10, 16), datetime.date(2028, 1, 14))}
        planting_dates = {("Kale", window): datetime.date(2027, 8, 22)}

        planted_on, first, last = samples.last_planting_for("Kale", harvests, planting_dates, season)
        self.assertEqual(planted_on, datetime.date(2026, 8, 22))
        self.assertEqual((first, last), (datetime.date(2026, 10, 16), datetime.date(2027, 1, 14)))

        unreachable = {("Kale", window): (datetime.date(2027, 5, 1), datetime.date(2027, 5, 20))}
        self.assertEqual(samples.last_planting_for("Kale", unreachable, planting_dates, season), (None, None, None))

    def test_as_if_on_time_moves_a_window_back_by_whole_years(self):
        season = samples.season_between("fall", 2026)
        moved = samples.as_if_on_time(datetime.date(2027, 10, 7), datetime.date(2027, 10, 28), season)
        self.assertEqual(moved, (datetime.date(2026, 10, 7), datetime.date(2026, 10, 28)))

        unreachable = (datetime.date(2027, 5, 1), datetime.date(2027, 5, 20))
        self.assertEqual(samples.as_if_on_time(*unreachable, season), unreachable)

    def test_bags_sizes_every_planting_and_the_harvest_grows(self):
        """#305: bags N for each planting (@hesco, Q2), and the projected harvest in season and in all (Q1)."""
        one = samples.make_sample("fall", year=2027, today=datetime.date(2026, 12, 17))
        six = samples.make_sample("fall", year=2027, today=datetime.date(2026, 12, 17), bags=6, replace=True)

        connection = db.connect(six["data"], readonly=True)
        bags = {row[0] for row in connection.execute("SELECT bags_to_plant FROM plantings")}
        connection.close()

        self.assertEqual(bags, {6})
        self.assertAlmostEqual(six["harvest"]["lb"], 6 * one["harvest"]["lb"], delta=0.5)
        self.assertLessEqual(one["harvest"]["lb_in_season"], one["harvest"]["lb"])
        self.assertGreater(one["harvest"]["lb_in_season"], 0)
        for planting in six["plantings"]:
            self.assertIsNotNone(planting.harvest_lb, planting.crop)

    def test_a_sample_without_a_season_has_no_in_season_harvest(self):
        sample = samples.make_sample("perennial-only")
        self.assertIsNone(sample["harvest"]["lb_in_season"])
        self.assertGreater(sample["harvest"]["lb"], 0)

    def test_bags_must_be_one_or_more(self):
        with self.assertRaisesRegex(GardenError, "bags must be 1 or more"):
            samples.make_sample("fall", bags=0)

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
