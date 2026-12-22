"""Dates print the same on Windows as on Linux (#366): no glibc-only strftime flags."""

import pathlib
import re
import unittest

from garden import webview


GARDEN_SOURCE = pathlib.Path(__file__).resolve().parents[2] / "garden"

GLIBC_ONLY_FLAG = re.compile(r"%[-_^#][A-Za-z]")


class PortableDatesTest(unittest.TestCase):

    def test_long_date_has_no_leading_zero(self):
        self.assertEqual(webview.long_date("2026-12-05"), "Saturday 5 December 2026")

    def test_today_row_names_the_day(self):
        self.assertIn("Tuesday 22 December 2026", webview.today_row("2026-12-22", 4))

    def test_no_glibc_only_strftime_flags_in_garden(self):
        offenders = []

        for source in sorted(GARDEN_SOURCE.rglob("*.py")):
            for number, line in enumerate(source.read_text(encoding="utf-8").splitlines(), start=1):
                if "strftime" in line and GLIBC_ONLY_FLAG.search(line):
                    offenders.append("%s:%d" % (source.relative_to(GARDEN_SOURCE.parent), number))

        self.assertEqual(offenders, [], "Windows rejects these strftime flags")


if __name__ == "__main__":
    unittest.main()
