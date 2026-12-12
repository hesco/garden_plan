"""#220: the package is garden-plan; an install made before the rename is found under its old name, garden."""
import os
import sys
import unittest
from importlib.metadata import PackageNotFoundError
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import version                         # noqa: E402


def installed(*names):
    """A stand-in for importlib.metadata.distribution that knows only these names."""
    def distribution(name):
        if name not in names:
            raise PackageNotFoundError(name)
        return mock.Mock(version="0.70.0" if name == "garden" else "0.78.0", metadata={"Name": name})
    return distribution


class InstalledDistributionTest(unittest.TestCase):
    def test_its_name_first_then_the_old_one(self):
        with mock.patch("importlib.metadata.distribution", installed("garden-plan", "garden")):
            self.assertEqual(version.installed_distribution().metadata["Name"], "garden-plan")
        with mock.patch("importlib.metadata.distribution", installed("garden")):
            self.assertEqual(version.installed_distribution().metadata["Name"], "garden")
            self.assertEqual(version.installed_distribution(version.DISTRIBUTION), None)
        with mock.patch("importlib.metadata.distribution", installed()):
            self.assertIsNone(version.installed_distribution())


if __name__ == "__main__":
    unittest.main()
