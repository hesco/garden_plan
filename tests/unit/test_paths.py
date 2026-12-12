"""#30: where garden finds things (garden.paths) and garden.toml (garden.config, `garden config`). Stdlib only."""
import os, shutil, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import cli, config, paths                    # noqa: E402
from test_data import run                                # noqa: E402

try:
    import tomllib
except ImportError:
    import tomli as tomllib


class PathsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="garden-paths-"))
        self.env = mock.patch.dict(os.environ, {"HOME": os.path.join(self.tmp, "home"),
                                                "XDG_CONFIG_HOME": os.path.join(self.tmp, "home", ".config")})
        self.env.start()
        os.environ.pop("GARDEN_HOME", None)
        self.cwd = os.getcwd()

    def tearDown(self):
        os.chdir(self.cwd)
        self.env.stop()
        shutil.rmtree(self.tmp)

    def mk(self, *parts):
        p = os.path.join(self.tmp, *parts)
        os.makedirs(p, exist_ok=True)
        return p

    def garden(self, ws, data="data", **extra):
        d = config.defaults()
        config.set_(d, "plan.year", 2027)
        config.set_(d, "paths.data", data)
        for k, v in extra.items():
            config.set_(d, k.replace("__", "."), v)
        config.write(os.path.join(ws, paths.CONFIG_NAME), {"garden": {"format": config.FORMAT}, **d})

    # ------------------------------------------------------------ resolution order
    def test_resolution_order(self):
        ws = self.mk("ws")
        self.garden(ws)
        sub = self.mk("ws", "notes", "deep")
        other = self.mk("checkout")
        self.mk("checkout", "data")
        nowhere = self.mk("nowhere")
        # 3. nearest garden.toml at or above the current folder
        self.assertEqual(paths.resolve(cwd=sub)[:2], (os.path.join(ws, "data"), ws))
        # a bare ./data (e.g. the program's own checkout) is never chosen
        self.mk("checkout", "data", "local")
        open(os.path.join(other, "data", "local", "garden.sqlite"), "w").close()
        self.assertIsNone(paths.resolve(cwd=other)[1])
        self.assertIn("--data-dir data", paths.resolve(cwd=other)[2])
        # 6. nothing found
        self.assertIn("garden init", paths.resolve(cwd=nowhere)[2])
        # 4. the default garden remembered in the user config file, also from a checkout with its own data/
        config.write(paths.user_config_file(), {"default": {"workspace": ws}})
        self.assertEqual(paths.resolve(cwd=nowhere)[:2], (os.path.join(ws, "data"), ws))
        self.assertEqual(paths.resolve(cwd=other)[:2], (os.path.join(ws, "data"), ws))
        # 2. $GARDEN_HOME, 1. --data-dir win over everything
        with mock.patch.dict(os.environ, {"GARDEN_HOME": other}):
            self.assertEqual(paths.resolve(cwd=sub)[0], other)
            self.assertEqual(paths.resolve(os.path.join(self.tmp, "x"), cwd=sub)[0], os.path.join(self.tmp, "x"))

    def test_custom_data_folder_and_workspace_of_data(self):
        ws = self.mk("ws2")
        self.garden(ws, data="mydata")
        self.assertEqual(paths.resolve(cwd=ws)[0], os.path.join(ws, "mydata"))
        self.mk("ws3", "data")
        self.garden(os.path.join(self.tmp, "ws3"))
        self.assertEqual(paths.resolve(os.path.join(self.tmp, "ws3", "data"))[1], os.path.join(self.tmp, "ws3"))

    def test_recommendations_per_platform(self):
        for osname in ("linux", "macos", "windows"):
            r = paths.recommend(osname)
            self.assertEqual(set(r), {"gardens", "workspace", "code", "launcher", "user_config"})
            self.assertTrue(r["gardens"][0].endswith(paths.GARDENS_NAME))
            self.assertEqual(os.path.dirname(r["workspace"][0]), r["gardens"][0])        # one folder per garden (#211)
        self.assertEqual(paths.recommend("linux")["code"][0], "/usr/local/garden")
        self.assertIn("Library", paths.recommend("macos")["user_config"][0])
        with mock.patch.dict(os.environ, {"APPDATA": os.path.join(self.tmp, "AppData", "Roaming")}):
            self.assertTrue(paths.user_config_dir("windows").startswith(os.path.join(self.tmp, "AppData", "Roaming")))

    def test_linux_documents_folder_from_xdg_user_dirs(self):
        cfg = self.mk("home", ".config")
        with open(os.path.join(cfg, "user-dirs.dirs"), "w") as f:
            f.write('XDG_DOCUMENTS_DIR="$HOME/Dokumente"\n')
        self.assertEqual(paths.documents_dir("linux"), os.path.join(self.tmp, "home", "Dokumente"))

    # ------------------------------------------------------------ garden.toml
    def test_toml_round_trip_and_validation(self):
        d = {"garden": {"format": 1}, "site": {"postal_code": 'tab\t "quote" back\\slash', "latitude": 33.5},
             "growing": {"bag_sizes": [5, 7, 10], "perennials": True}, "x y": {"key with space": "v"}}
        self.assertEqual(tomllib.loads(config.dumps(d)), d)
        self.assertEqual(config.convert("growing.bag_sizes", "5, 7,10"), [5, 7, 10])
        self.assertEqual(config.convert("growing.perennials", "no"), False)
        self.assertEqual(config.convert("site.last_spring_frost", "04-02"), "04-02")
        for key, bad in (("site.last_spring_frost", "02-30"), ("site.last_spring_frost", "4/2"), ("plan.year", "27"),
                         ("growing.medium", "pots"), ("site.latitude", "95"), ("no.such", "1")):
            with self.assertRaises(cli.GardenError, msg=(key, bad)):
                config.convert(key, bad)

    def test_config_commands(self):
        ws = self.mk("ws4")
        self.mk("ws4", "data")
        self.garden(ws)
        os.chdir(ws)
        code, out, _ = run("config", "show")
        self.assertEqual(code, 0)
        self.assertIn("plan.year = 2027", out)
        self.assertEqual(run("config", "get", "site.zone")[1].strip(), "6b")
        self.assertEqual(run("config", "set", "site.zone", "7b", "--dry-run")[0], 0)
        self.assertEqual(run("config", "get", "site.zone")[1].strip(), "6b")
        code, out, _ = run("config", "set", "site.last_spring_frost", "04-02")
        self.assertEqual(code, 0)
        self.assertIn("\"04-17\" -> \"04-02\"", out)          # no plan database here: recorded only
        self.assertEqual(config.read(os.path.join(ws, paths.CONFIG_NAME))["site"]["last_spring_frost"], "04-02")
        self.assertEqual(run("config", "set", "site.last_spring_frost", "04-02")[0], cli.NOTHING)
        self.assertEqual(run("config", "set", "growing.medium", "pots")[0], cli.ERROR)
        self.assertEqual(run("config", "get", "nope.key")[0], cli.ERROR)
        code, out, _ = run("config", "show", "--all")
        self.assertIn("units.system", out)
        code, out, _ = run("config", "paths")
        self.assertIn("garden.toml in %s" % ws, out)
        os.chdir(self.mk("plain"))
        self.assertEqual(run("config", "show")[0], cli.ERROR)


if __name__ == "__main__":
    unittest.main()
