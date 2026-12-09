"""#38: the Debian package has garden, its data and the command, and never a gardener's own data."""
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository


@unittest.skipUnless(shutil.which("dpkg-deb") and shutil.which("git"), "needs dpkg-deb and git")
class DebianPackageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp(prefix="garden-deb-")
        subprocess.run(["bash", os.path.join(ROOT, "packaging", "build_deb.sh"), cls.out], check=True,
                       capture_output=True)
        cls.deb = next(os.path.join(cls.out, name) for name in os.listdir(cls.out) if name.endswith(".deb"))
        listing = subprocess.run(["dpkg-deb", "-c", cls.deb], capture_output=True, text=True, check=True).stdout
        cls.files = [line.split()[-1].lstrip(".") for line in listing.splitlines()]
        cls.control = subprocess.run(["dpkg-deb", "-f", cls.deb], capture_output=True, text=True, check=True).stdout

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out)

    def test_contents(self):
        self.assertIn("/usr/bin/garden", self.files)
        self.assertIn("/usr/lib/python3/dist-packages/garden/cli.py", self.files)
        self.assertIn("/usr/lib/python3/dist-packages/garden/_data/templates/workbook.ods", self.files)
        self.assertFalse([name for name in self.files if "/garden/_scripts/" in name], "scripts are not packaged (#56)")
        self.assertIn("/usr/share/doc/garden/copyright", self.files)
        self.assertFalse([name for name in self.files if "/_data/local" in name or name.endswith(".sqlite")])
        self.assertFalse([name for name in self.files if name.endswith("direct_url.json")])

    def test_control(self):
        self.assertIn("Package: garden", self.control)
        self.assertIn("Architecture: all", self.control)
        version = next(line.split(": ")[1] for line in self.control.splitlines() if line.startswith("Version:"))
        self.assertRegex(version, r"^\d+\.\d+\.\d+([+.][0-9a-z.+]+)?$", "a Debian version: no '-' in it")


if __name__ == "__main__":
    unittest.main()
