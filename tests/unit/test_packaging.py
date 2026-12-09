"""#44: a built package carries the reference data, the legacy scripts and its version."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import paths, version                         # noqa: E402

try:
    import tomllib
except ImportError:                                        # Python 3.9 / 3.10
    import tomli as tomllib


class PackagingTest(unittest.TestCase):
    def test_checkout_layout_is_used_in_a_checkout(self):
        self.assertEqual(paths.shipped_data(), os.path.join(ROOT, "data"))

    def test_scripts_are_not_packaged(self):
        """Since the legacy report went (#56), scripts/ holds only checkout tools: no garden._scripts package."""
        with open(os.path.join(ROOT, "pyproject.toml"), "rb") as project_file:
            setuptools = tomllib.load(project_file)["tool"]["setuptools"]
        self.assertNotIn("garden._scripts", setuptools["packages"])
        self.assertFalse(hasattr(paths, "legacy_scripts"))

    def test_package_data_covers_what_garden_init_copies(self):
        """Every file garden init copies from data/ matches a package-data pattern (so an installed copy has it)."""
        import fnmatch
        from garden import workspace
        with open(os.path.join(ROOT, "pyproject.toml"), "rb") as project_file:
            project = tomllib.load(project_file)
        patterns = project["tool"]["setuptools"]["package-data"]["garden._data"]
        data = os.path.join(ROOT, "data")
        for name in workspace.SHIPPED:
            source = os.path.join(data, name)
            files = ([os.path.relpath(os.path.join(folder, file), data) for folder, _, names in os.walk(source)
                      for file in names] if os.path.isdir(source) else [name])
            for relative in files:
                if relative.endswith((".pyc",)) or "/images/" in relative:
                    continue
                self.assertTrue(any(fnmatch.fnmatch(relative, pattern) for pattern in patterns), relative)
        self.assertFalse(any(pattern.startswith("local") for pattern in patterns), "never a gardener's own data")

    def test_recorded_version_is_read_when_there_is_no_git(self):
        written = os.path.join(ROOT, "garden", "_version.py")
        if os.path.exists(written):
            self.assertRegex(version.recorded_version(), r"^\d+\.\d+")
        else:
            self.assertIsNone(version.recorded_version())
        self.assertTrue(re.match(r"^\d", version.pep440("0.22.0-3-gabc1234")))


if __name__ == "__main__":
    unittest.main()
