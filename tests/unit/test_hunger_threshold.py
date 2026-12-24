"""Harvest by Week's hunger threshold: said under the chart, set from the page (#354)."""

import os
import tempfile
import unittest
from unittest import mock

from garden import api, config, paths, plan_by_week, samples, webview


class HungerThresholdTest(unittest.TestCase):

    def setUp(self):
        home = tempfile.mkdtemp()
        self.environment = mock.patch.dict(os.environ, {"HOME": home, "USERPROFILE": home})
        self.environment.start()
        made = samples.make_sample("four-season")
        self.data_folder = os.path.join(made["folder"] if isinstance(made, dict) else made, "data")

    def tearDown(self):
        self.environment.stop()

    def saved_need(self):
        workspace = paths._ws_of(self.data_folder)
        return config.need_lb_per_week(config.read(os.path.join(workspace, paths.CONFIG_NAME)))

    def test_without_a_setting_the_line_gives_gardens_rule_with_this_plans_numbers(self):
        threshold = plan_by_week.hunger_threshold(plan_by_week.gaps_view(self.data_folder))

        self.assertEqual(threshold["source"], "formula")
        self.assertAlmostEqual(threshold["lean_line_lb"], threshold["average_week_lb"] / 2)
        self.assertIn("is currently not set, so it has defaulted to", webview.hunger_line(threshold))
        self.assertIn("then set your threshold to half of that", webview.hunger_line(threshold))
        self.assertIn(">Set Hunger Threshold</button>", webview.hunger_line(threshold))

    def test_setting_it_saves_the_weekly_need_and_the_line_says_so(self):
        answer = api.patch_hunger_threshold(self.data_folder, {}, {"need_lb_per_week": 4})

        self.assertEqual((answer["source"], answer["lean_line_lb"]), ("setting", 4.0))
        self.assertEqual(self.saved_need(), 4.0)
        self.assertIn("has been set in your garden's configuration at 4 lb of produce each week",
                      webview.hunger_line(plan_by_week.hunger_threshold(plan_by_week.gaps_view(self.data_folder))))

    def test_zero_clears_it_back_to_gardens_rule(self):
        api.patch_hunger_threshold(self.data_folder, {}, {"need_lb_per_week": 4})

        answer = api.patch_hunger_threshold(self.data_folder, {}, {"need_lb_per_week": 0})

        self.assertEqual(answer["source"], "formula")
        self.assertIsNone(self.saved_need())


if __name__ == "__main__":
    unittest.main()
