"""Tests for #313: a try's venv links your venv's packages before installing garden, so pip downloads nothing."""
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import dev_try          # noqa: E402

DEPENDENCY = "garden-test-dependency-313"
PYPROJECT = """[build-system]
requires = ["setuptools>=61"]
build-backend = "setuptools.build_meta"

[project]
name = "garden-try-313-probe"
version = "0.1"
dependencies = ["%s"]

[tool.setuptools]
packages = ["probe313"]
""" % DEPENDENCY


def site_packages_of(venv):
    return glob.glob(os.path.join(venv, "lib", "python*", "site-packages"))[0]


class MakeVenvTest(unittest.TestCase):
    """A dependency only your venv has: found there, so pip installs without the network."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="garden-313-")
        self.folder = os.path.join(self.tmp, "try")
        code = os.path.join(self.folder, "code")
        os.makedirs(os.path.join(code, "probe313"))
        open(os.path.join(code, "probe313", "__init__.py"), "w").close()
        with open(os.path.join(code, "pyproject.toml"), "w") as pyproject:
            pyproject.write(PYPROJECT)

        self.yours = os.path.join(self.tmp, "yours")
        subprocess.run([sys.executable, "-m", "venv", self.yours], check=True)
        dist_info = os.path.join(site_packages_of(self.yours), "garden_test_dependency_313-1.0.dist-info")
        os.makedirs(dist_info)
        with open(os.path.join(dist_info, "METADATA"), "w") as metadata:
            metadata.write("Metadata-Version: 2.1\nName: %s\nVersion: 1.0\n" % DEPENDENCY)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_your_packages_are_found_before_pip_runs(self):
        said = []
        with mock.patch.dict(os.environ, {"PIP_NO_INDEX": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1"}):
            venv = dev_try.make_venv(self.folder, said.append, self.yours)

        site_packages = site_packages_of(venv)
        self.assertTrue(os.path.exists(os.path.join(site_packages, "your-venv.pth")))
        self.assertFalse(os.path.exists(os.path.join(site_packages, "garden-source.pth")),
                         "pip should have installed it, not fallen back to linking the source: %s" % said)

    def test_without_a_venv_of_yours_it_falls_back_as_before(self):
        said = []
        with mock.patch.dict(os.environ, {"PIP_NO_INDEX": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1"}):
            venv = dev_try.make_venv(self.folder, said.append)

        site_packages = site_packages_of(venv)
        self.assertFalse(os.path.exists(os.path.join(site_packages, "your-venv.pth")))
        self.assertTrue(os.path.exists(os.path.join(site_packages, "garden-source.pth")))
        self.assertIn("linking the source", " ".join(said))


if __name__ == "__main__":
    unittest.main()
