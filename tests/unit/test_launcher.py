"""#36: the `garden` command link (garden.launcher) and its use in garden init. Temporary folders only."""
import argparse, io, os, shutil, stat, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import cli, launcher                                # noqa: E402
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
        syslink = os.path.join(sysdir, "garden")
        user = os.path.join(self.tmp, "home", ".local", "bin", "garden")
        path = os.pathsep.join([os.path.dirname(user), sysdir])
        self.assertEqual(launcher.choose_link(self.cmd, syslink, user, path), user)          # no such folder
        os.makedirs(sysdir)
        self.assertEqual(launcher.choose_link(self.cmd, syslink, user, path), syslink)       # writable
        self.assertTrue(launcher.on_path(sysdir, "/x" + os.pathsep + sysdir))
        self.assertFalse(launcher.on_path(sysdir, "/x"))
        self.assertTrue(launcher.command("/v", "linux").endswith(os.path.join("v", "bin", "garden")))
        self.assertTrue(launcher.command("/v", "windows").endswith("garden.exe"))

    def test_working_link_wins_over_broken_system_link(self):
        """The case from #36: a dangling /usr/local/bin/garden you cannot write, a working ~/.local/bin/garden."""
        sysdir = os.path.join(self.tmp, "usr-local-bin")
        syslink = os.path.join(sysdir, "garden")
        user = os.path.join(self.tmp, "home", ".local", "bin", "garden")
        os.makedirs(sysdir)
        os.symlink(os.path.join(self.tmp, "old-venv", "bin", "garden"), syslink)
        os.makedirs(os.path.dirname(user))
        os.symlink(self.cmd, user)
        os.chmod(self.cmd, 0o755)
        if os.geteuid() != 0:
            os.chmod(sysdir, stat.S_IRUSR | stat.S_IXUSR)
        path = os.pathsep.join([os.path.dirname(user), sysdir])
        info = launcher.survey(self.cmd, path, syslink, user, "linux")
        self.assertEqual((info["link"], info["state"]), (user, "ok"))
        self.assertEqual(info["stale"], [(syslink, "dangling")])
        self.assertTrue(info["which_ok"])
        f = launcher.findings(info)
        self.assertEqual(f[0][0], "ok")
        self.assertTrue(any(syslink in t and how and how.endswith("rm " + syslink) for _, t, how in f))
        # a different garden first on PATH is reported
        other = os.path.join(self.tmp, "other", "garden")
        os.makedirs(os.path.dirname(other))
        with open(other, "w") as fh:
            fh.write("#!/bin/sh\n")
        os.chmod(other, 0o755)
        info = launcher.survey(self.cmd, os.pathsep.join([os.path.dirname(other), path]), syslink, user, "linux")
        self.assertFalse(info["which_ok"])
        self.assertTrue(any("not this program" in t for _, t, _ in launcher.findings(info)))

    def _script(self, path, text, mode="w"):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, mode) as script:
            script.write(text)
        os.chmod(path, 0o755)
        return path

    def test_a_different_garden_is_named_not_run(self):
        """#224: another install of this garden (pip's script, a try's wrapper) is told apart from a different
        program called garden by reading the file, never by running it; the known ones are named by where they live."""
        pip_script = self._script(os.path.join(self.tmp, "venv2", "bin", "garden"),
                                  "#!/x/python\nfrom garden.cli import main\nsys.exit(main())\n")
        wrapper = self._script(os.path.join(self.tmp, "try", "garden"), "#!/bin/sh\nexec python -m garden \"$@\"\n")
        game = self._script(os.path.join(self.tmp, "usr", "games", "garden"), b"\x7fELF\0\0garden.cli", "wb")
        devops = self._script(os.path.join(self.tmp, "home", ".garden", "bin", "garden"),
                              "#!/bin/sh\necho 'not garden-plan, nor garden.cli'; touch ran\n")     # a mention isn't code
        os.chmod(self.cmd, 0o755)
        self.assertTrue(launcher.is_this_garden(self.cmd, self.cmd))
        self.assertTrue(launcher.is_this_garden(pip_script, self.cmd))
        self.assertTrue(launcher.is_this_garden(wrapper, self.cmd))
        self.assertFalse(launcher.is_this_garden(game, self.cmd))            # a compiled program, whatever it contains
        self.assertFalse(launcher.is_this_garden(devops, self.cmd))
        self.assertEqual(launcher.known_other(devops), "Garden.io's DevOps command")
        self.assertIsNone(launcher.known_other(wrapper))

        # someone else's garden is installed: give it a wide berth (#220 Q2): no `garden` link of ours, only garden-plan
        plan_cmd = self._script(self.cmd + "-plan", "#!/x/python\nfrom garden.cli import main\n")
        user = os.path.join(self.tmp, "home", ".local", "bin", "garden")
        nosys = os.path.join(self.tmp, "nosys", "garden")
        for order in ([devops, self.cmd], [self.cmd, devops]):           # whichever comes first
            path = os.pathsep.join([os.path.dirname(order[0]), os.path.dirname(order[1]), os.path.dirname(user)])
            info = launcher.survey(self.cmd, path, nosys, user, "linux")
            self.assertTrue(info["give_way"])
            self.assertEqual(info["different_gardens"], [devops])
            self.assertEqual(launcher.links_to_make(info), [(user + "-plan", plan_cmd)])
            texts = launcher.findings(info)
            self.assertEqual(texts[0][0], "ok")
            self.assertIn("left to another program, %s (Garden.io's DevOps command)" % devops, texts[0][1])
            self.assertFalse(any("different program" in text for _, text, _ in texts))

        result = launcher.repair(info)
        self.assertEqual(result["action"], "linked")
        self.assertFalse(os.path.lexists(user))                              # no `garden` of ours on PATH
        self.assertEqual(os.path.realpath(user + "-plan"), os.path.realpath(plan_cmd))
        self.assertTrue(any(level == "ok" and text.startswith(user + "-plan") for level, text, _ in
                            launcher.findings(launcher.survey(self.cmd, path, nosys, user, "linux"))))

        # a `garden` link of ours made before the other arrived stays; then the other first on PATH is reported
        os.symlink(self.cmd, user)
        path = os.pathsep.join([os.path.dirname(devops), os.path.dirname(user)])
        info = launcher.survey(self.cmd, path, nosys, user, "linux")
        self.assertFalse(info["give_way"])
        different = [item for item in launcher.findings(info) if "is a different program" in item[1]]
        self.assertEqual(len(different), 1)                                   # said once, not again for a new terminal
        self.assertEqual(different[0][0], "warn")
        self.assertIn(devops, different[0][1])
        self.assertIn("different_garden_installed.md", different[0][2])
        self.assertIn("garden-plan", different[0][2])
        self.assertFalse(os.path.exists(os.path.join(os.getcwd(), "ran")))

    def test_check_link(self):
        user = os.path.join(self.tmp, "home", ".local", "bin", "garden")
        info = lambda: launcher.survey(self.cmd, os.path.dirname(user), os.path.join(self.tmp, "nosys", "garden"),
                                       user, "linux")
        a = argparse.Namespace(non_interactive=True, yes=False, dry_run=False)
        out = Out()
        cli.check_link(a, out, fix=None, info=info())                      # non-interactive: reports only
        self.assertFalse(os.path.lexists(user))
        self.assertTrue(any("--fix-link" in l for l in out.lines))
        a.dry_run = True
        cli.check_link(a, out, fix=True, info=info())
        self.assertFalse(os.path.lexists(user))
        a.dry_run = False
        with mock.patch.object(launcher.paths, "system", return_value="linux"):
            cli.check_link(a, out, fix=True, info=info())
        self.assertEqual(os.readlink(user), self.cmd)
        out = Out()
        cli.check_link(a, out, fix=False, info=info())
        self.assertIn("links to this program", out.lines[0])

    def test_repair_returns_what_it_did(self):
        """launcher.repair: the decision without the terminal (#48)."""
        user = os.path.join(self.tmp, "home2", ".local", "bin", "garden")
        info = lambda: launcher.survey(self.cmd, os.path.dirname(user), os.path.join(self.tmp, "nosys2", "garden"),
                                       user, "linux")
        self.assertTrue(launcher.needs_repair(info()))
        self.assertEqual(launcher.repair(info(), dry_run=True)["action"], "would link")
        self.assertFalse(os.path.lexists(user))
        with mock.patch.object(launcher.paths, "system", return_value="linux"):
            result = launcher.repair(info())
        self.assertEqual(result["action"], "linked")
        self.assertEqual(os.readlink(user), self.cmd)
        self.assertEqual(launcher.repair(info())["action"], "nothing")


if __name__ == "__main__":
    unittest.main()
