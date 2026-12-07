"""#36: the `garden` command link (garden.launcher) and its use in garden init. Temporary folders only."""
import argparse, io, os, shutil, stat, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from garden import init, launcher                               # noqa: E402
from garden.db import GardenError                               # noqa: E402


class Out:
    def __init__(self):
        self.lines = []

    def info(self, s):
        self.lines.append(s)


class LauncherTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="garden-launcher-"))
        self.cmd = os.path.join(self.tmp, "venv", "bin", "garden")
        os.makedirs(os.path.dirname(self.cmd))
        with open(self.cmd, "w") as f:
            f.write("#!/bin/sh\n")
        self.link = os.path.join(self.tmp, "bin", "garden")

    def tearDown(self):
        for d, dirs, _ in os.walk(self.tmp):
            os.chmod(d, 0o755)
        shutil.rmtree(self.tmp)

    def test_states_and_fix(self):
        self.assertEqual(launcher.state(self.link, self.cmd, "linux"), "missing")
        self.assertEqual(launcher.fix(self.link, self.cmd, "linux"), "missing")
        self.assertEqual(launcher.state(self.link, self.cmd, "linux"), "ok")
        self.assertEqual(launcher.fix(self.link, self.cmd, "linux"), "ok")                # nothing to do
        other = os.path.join(self.tmp, "old", "garden")
        os.makedirs(os.path.dirname(other))
        open(other, "w").close()
        os.remove(self.link)
        os.symlink(other, self.link)
        self.assertEqual(launcher.state(self.link, self.cmd, "linux"), "wrong")
        self.assertIn(other, launcher.describe(self.link, self.cmd, "linux"))
        launcher.fix(self.link, self.cmd, "linux")
        self.assertEqual(os.readlink(self.link), self.cmd)
        os.remove(self.link)
        os.symlink(os.path.join(self.tmp, "gone"), self.link)
        self.assertEqual(launcher.state(self.link, self.cmd, "linux"), "dangling")
        launcher.fix(self.link, self.cmd, "linux")
        self.assertEqual(launcher.state(self.link, self.cmd, "linux"), "ok")
        self.assertEqual(launcher.state(self.link, self.cmd, "windows"), "windows")

    def test_real_file_and_permissions(self):
        os.makedirs(os.path.dirname(self.link))
        with open(self.link, "w") as f:
            f.write("mine")
        self.assertEqual(launcher.state(self.link, self.cmd, "linux"), "not-a-link")
        with self.assertRaises(GardenError):
            launcher.fix(self.link, self.cmd, "linux")
        with open(self.link) as f:
            self.assertEqual(f.read(), "mine")                                       # untouched
        os.remove(self.link)
        if os.geteuid() != 0:
            os.chmod(os.path.dirname(self.link), stat.S_IRUSR | stat.S_IXUSR)
            with self.assertRaises(GardenError) as e:
                launcher.fix(self.link, self.cmd, "linux")
            self.assertIn("ln -sfn", str(e.exception))
        with self.assertRaises(GardenError):
            launcher.fix(self.link, os.path.join(self.tmp, "nope"), "linux")

    def test_choose_link_and_path(self):
        sysdir = os.path.join(self.tmp, "usr-local-bin")
        user = os.path.join(self.tmp, "home", ".local", "bin", "garden")
        self.assertEqual(launcher.choose_link(os.path.join(sysdir, "garden"), user), user)      # no such folder
        os.makedirs(sysdir)
        self.assertEqual(launcher.choose_link(os.path.join(sysdir, "garden"), user), os.path.join(sysdir, "garden"))
        self.assertTrue(launcher.on_path(sysdir, "/x" + os.pathsep + sysdir))
        self.assertFalse(launcher.on_path(sysdir, "/x"))
        self.assertTrue(launcher.command("/v", "linux").endswith(os.path.join("v", "bin", "garden")))
        self.assertTrue(launcher.command("/v", "windows").endswith("garden.exe"))

    def test_init_check_link(self):
        a = argparse.Namespace(no_link=False, link=False, non_interactive=True, yes=False)
        out = Out()
        init.check_link(a, out, self.link, self.cmd)                                   # reports only
        self.assertFalse(os.path.lexists(self.link))
        self.assertTrue(any("--link" in l for l in out.lines))
        a.link = True
        with mock.patch.object(launcher.paths, "system", return_value="linux"):
            init.check_link(a, out, self.link, self.cmd)
        self.assertEqual(os.readlink(self.link), self.cmd)
        a.link, a.no_link = False, True
        out = Out()
        init.check_link(a, out, self.link, self.cmd)
        self.assertEqual(out.lines, [])


if __name__ == "__main__":
    unittest.main()
