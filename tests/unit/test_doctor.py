"""#269: garden doctor's findings come in two sections, the versions first, and --report adds what the Works on my
platform form (#240) asks: how garden was installed, what has been tried, the home folder shown as ~."""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import doctor                                  # noqa: E402


class SectionsTest(unittest.TestCase):
    def test_the_versions_come_first_whatever_order_the_checks_run_in(self):
        findings = doctor.diagnose(quick=True)
        sections = [finding.section for finding in findings]
        first_check = sections.index(doctor.CHECKS)
        self.assertEqual(set(sections[:first_check]), {doctor.VERSIONS})
        self.assertNotIn(doctor.VERSIONS, sections[first_check:])
        self.assertTrue(findings[0].text.startswith("operating system: "))


class OperatingSystemTest(unittest.TestCase):
    def test_linux_names_its_distribution_and_says_when_it_runs_in_wsl(self):
        with mock.patch.object(doctor.platform, "system", return_value="Linux"), \
                mock.patch.object(doctor.platform, "release", return_value="5.15.167.4-microsoft-standard-WSL2"), \
                mock.patch.object(doctor, "os_release_name", return_value="Debian GNU/Linux 13 (trixie)"):
            self.assertEqual(doctor.operating_system(), "Debian GNU/Linux 13 (trixie) (in WSL)")

    def test_macos_by_its_version(self):
        with mock.patch.object(doctor.platform, "system", return_value="Darwin"), \
                mock.patch.object(doctor.platform, "mac_ver", return_value=("26.1", ("", "", ""), "arm64")):
            self.assertEqual(doctor.operating_system(), "macOS 26.1")


class ReportTest(unittest.TestCase):
    def test_the_home_folder_shows_as_a_tilde(self):
        with mock.patch.dict(os.environ, {"HOME": "/home/someone"}):
            self.assertEqual(doctor.without_home("data folder /home/someone/gardens/backyard/data"),
                             "data folder ~/gardens/backyard/data")

    def test_only_whole_paths_under_home_are_shortened(self):
        with mock.patch.dict(os.environ, {"HOME": "/tmp"}):
            self.assertEqual(doctor.without_home("garden /tmp/tmp.x/g"), "garden ~/tmp.x/g")
        with mock.patch.dict(os.environ, {"HOME": "/home/ann"}):
            self.assertEqual(doctor.without_home("/home/anna/g and /home/ann"), "/home/anna/g and ~")

    def test_what_has_been_tried_names_each_command_the_form_used_to_list(self):
        report = doctor.platform_report()
        tried = " ".join(report["tried"])
        for command in ("garden site build", "garden report build", "garden sheet build", "garden upgrade check"):
            self.assertIn(command, tried)
        self.assertTrue(report["installed_from"].startswith(("a git clone", "not a git clone")))


if __name__ == "__main__":
    unittest.main()
