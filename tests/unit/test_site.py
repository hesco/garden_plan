"""#8: postal code -> zone, latitude, frost dates (garden.site, garden config zone, init --postal) and the table builder
(garden/sitedata.py, `garden site build`) on small synthetic inputs. Stdlib only, no network, no LibreOffice.
The stations and dates here are made up for the tests; they are not NOAA values."""
import csv, datetime as dt, importlib.util, io, os, shutil, sys, tempfile, unittest, zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import cli, config, paths, site                       # noqa: E402
from test_data import run                                         # noqa: E402

from garden import sitedata as bsd                                # noqa: E402

ZIPS = [  # zip, lat, lon, zone, station, dist_km
    ("66044", "39.0320", "-95.2100", "6b", "TEST0001", "12.3"),
    ("10001", "40.7503", "-73.9970", "7b", "TEST0002", "4.0"),
    ("99999", "", "", "5a", "", ""),
]
STATIONS = [  # station, name, lat, lon, lsf10, lsf30, lsf50, fff10, fff30, fff50
    ("TEST0001", "SOUTH TEST GA", "39.07", "-95.08", "04-10", "03-31", "03-24", "10-28", "11-06", "11-12"),
    ("TEST0002", "NORTH TEST NY", "40.78", "-73.97", "04-20", "04-10", "04-03", "10-30", "11-08", "11-15"),
]


def write_tables(root):
    d = os.path.join(root, "zones")
    os.makedirs(d)
    with open(os.path.join(d, "us_zip.csv"), "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["zip", "lat", "lon", "zone", "station", "dist_km"])
        w.writerows(ZIPS)
    with open(os.path.join(d, "us_frost_stations.csv"), "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["station", "name", "lat", "lon", "lsf10", "lsf30", "lsf50", "fff10", "fff30", "fff50"])
        w.writerows(STATIONS)


class SiteLookupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="garden-site-"))
        self.shipped = os.path.join(self.tmp, "shipped")
        write_tables(self.shipped)
        site._cache.clear()

    def tearDown(self):
        site._cache.clear()
        shutil.rmtree(self.tmp)

    def test_lookup_and_probabilities(self):
        r = site.lookup("66044", root=self.shipped)
        self.assertEqual((r["zone"], r["latitude"], r["longitude"]), ("6b", 39.0, -95.2))
        self.assertEqual((r["last_spring_frost"], r["first_fall_frost"], r["probability"]), ("03-31", "11-06", 30))
        self.assertIn("not the official map", r["source"])
        r10 = site.lookup("66044-1234", 10, root=self.shipped)              # ZIP+4 accepted
        self.assertEqual((r10["last_spring_frost"], r10["first_fall_frost"]), ("04-10", "10-28"))
        r50 = site.lookup(" 66044 ", "50", root=self.shipped)
        self.assertEqual((r50["last_spring_frost"], r50["first_fall_frost"]), ("03-24", "11-12"))
        with self.assertRaises(ValueError):
            site.lookup("66044", 20, root=self.shipped)

    def test_partial_and_missing(self):
        r = site.lookup("99999", root=self.shipped)                         # zone but no ZCTA point / station
        self.assertEqual(r["zone"], "5a")
        self.assertIsNone(r["latitude"])
        self.assertEqual(site.config_values(r), {"site.zone": "5a", "site.source": r["source"]})
        self.assertIsNone(site.lookup("12345", root=self.shipped))
        self.assertIsNone(site.lookup("ab", root=self.shipped))
        self.assertIsNone(site.lookup("66044", root=os.path.join(self.tmp, "nowhere")))
        self.assertFalse(site.available(os.path.join(self.tmp, "nowhere")))

    def test_describe_units(self):
        r = site.lookup("66044", root=self.shipped)
        self.assertIn("12 km", site.describe(r, metric=True))
        self.assertIn("8 mi", site.describe(r))
        self.assertIn("zone 6b", site.describe(r))
        self.assertIsNone(r["station_elevation_m"], "tables built before #51 have no elevation")
        self.assertNotIn(" at ", site.describe(r))

    def test_config_key(self):
        self.assertEqual(config.convert("site.frost_probability", "10%"), 10)
        with self.assertRaises(Exception):
            config.convert("site.frost_probability", "20")
        self.assertIn("garden config set site.frost_probability 10", config.KEYS["site.frost_probability"][2])
        self.assertIn("Almanac", site.PROBABILITY_NOTE)


class SiteCommandTest(unittest.TestCase):
    """init --postal and config zone against the synthetic tables (patched in as the program's data store)."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="garden-site-"))
        self.shipped = os.path.join(self.tmp, "shipped")
        write_tables(self.shipped)
        self.env = mock.patch.dict(os.environ, {"HOME": os.path.join(self.tmp, "home"),
                                                "XDG_CONFIG_HOME": os.path.join(self.tmp, "home", ".config")})
        self.env.start()
        os.environ.pop("GARDEN_HOME", None)
        self.zd = mock.patch.object(site, "zones_dir", lambda root=None: os.path.join(root or self.shipped, "zones"))
        self.zd.start()
        site._cache.clear()
        self.cwd = os.getcwd()
        os.chdir(self.tmp)

    def tearDown(self):
        os.chdir(self.cwd)
        self.zd.stop()
        self.env.stop()
        site._cache.clear()
        shutil.rmtree(self.tmp)

    def toml(self, target):
        return config.read(os.path.join(target, paths.CONFIG_NAME))

    def test_init_postal_then_config_zone(self):
        target = os.path.join(self.tmp, "g")
        code, out, err = run("init", target, "--non-interactive", "--no-default", "--year", "2027", "--postal", "66044",
                             "--first-fall-frost", "11-01")
        self.assertEqual(code, 0, err)
        self.assertIn("zone 6b", out)
        t = self.toml(target)
        self.assertEqual(t["site"]["zone"], "6b")
        self.assertEqual(t["site"]["latitude"], 39.0)
        self.assertEqual(t["site"]["last_spring_frost"], "03-31")
        self.assertEqual(t["site"]["first_fall_frost"], "11-01")              # the flag wins over the lookup
        self.assertIn("changed by you: first_fall_frost", t["site"]["source"])
        self.assertEqual(t["site"]["frost_probability"], 30)

        os.chdir(target)
        code, out, err = run("config", "zone", "--probability", "10", "--dry-run")
        self.assertEqual(code, 0, err)
        self.assertIn("site.first_fall_frost: \"11-01\" -> \"10-28\"", out)
        self.assertIn("LSF27  2027-03-31 -> 2027-04-10  (+10 days)", out)    # the plan's anchors move with it (#40)
        self.assertEqual(self.toml(target)["site"]["frost_probability"], 30)  # dry run wrote nothing
        code, out, err = run("config", "zone", "--probability", "10", "--yes")
        self.assertEqual(code, 0, err)
        t = self.toml(target)
        self.assertEqual((t["site"]["frost_probability"], t["site"]["last_spring_frost"]), (10, "04-10"))
        self.assertNotIn("changed by you", t["site"]["source"])
        self.assertEqual(run("config", "zone")[0], cli.NOTHING)                # already up to date
        code, out, err = run("config", "zone", "--postal", "10001", "--yes")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.toml(target)["site"]["zone"], "7b")
        self.assertEqual(run("config", "zone", "--postal", "12345", "--yes")[0], cli.ERROR)

    def test_init_without_tables_or_postal(self):
        site._cache.clear()
        with mock.patch.object(site, "zones_dir", lambda root=None: os.path.join(self.tmp, "nowhere")):
            target = os.path.join(self.tmp, "g2")
            code, out, err = run("init", target, "--non-interactive", "--no-default", "--postal", "66044")
            self.assertEqual(code, 0, err)
            self.assertIn("not installed", out)
            self.assertEqual(self.toml(target)["site"]["zone"], "6b")                  # the example site
            os.chdir(target)
            self.assertEqual(run("config", "zone", "--yes")[0], cli.ERROR)


class BuilderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="garden-sitebuild-"))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_encoding(self):
        self.assertEqual(bsd.decide_encoding([315, 401, 1105, 1028])[0], "mmdd")
        self.assertEqual(bsd.decide_encoding([75, 90, 300, 310, 95, 280])[0], "doy")
        self.assertEqual(bsd.to_mmdd(1105, "mmdd"), "11-05")
        self.assertEqual(bsd.to_mmdd(90, "doy"), "03-31")

    def test_build_end_to_end(self):
        pd = os.path.join(self.tmp, "prism")
        os.makedirs(pd)
        with open(os.path.join(pd, "phzm_us_zipcode_2023.csv"), "w") as f:
            f.write("zipcode,zone,trange,zonetitle\n66044,6b,-5 to 0,6b: -5 to 0\n501,7b,5 to 10,7b: 5 to 10\n")
        gaz = os.path.join(self.tmp, "gaz.zip")
        with zipfile.ZipFile(gaz, "w") as z:
            z.writestr("2026_Gaz_zcta_national.txt", "GEOID\tALAND\tAWATER\tALAND_SQMI\tAWATER_SQMI\tINTPTLAT\t"
                       "INTPTLONG                                                                                 \n"
                       "66044\t1\t0\t1\t0\t39.032\t-95.210\n10001\t1\t0\t1\t0\t40.750\t-73.997\n")
        nd = os.path.join(self.tmp, "normals")
        os.makedirs(nd)
        head = ["STATION", "LATITUDE", "LONGITUDE", "ELEVATION", "NAME"] + list(bsd.FROST.values())
        for st, name, lat, lon, vals in [("TESTA", "SOUTH", "39.07", "-95.08", [410, 331, 324, 1028, 1106, 1112]),
                                         ("TESTB", "NORTH", "40.78", "-73.97", [420, 410, 403, 1030, 1108, 1115]),
                                         ("TESTC", "PARTIAL", "39.03", "-95.21", [-9999, 331, 324, 1028, 1106, 1112])]:
            with open(os.path.join(nd, st + ".csv"), "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(head)
                w.writerow([st, lat, lon, "300", name] + vals)
        stations, enc, _ = bsd.read_normals(nd, say=lambda s: None)
        self.assertEqual((enc, sorted(s["station"] for s in stations)), ("mmdd", ["TESTA", "TESTB"]))
        zones = bsd.read_prism([os.path.join(pd, "phzm_us_zipcode_2023.csv")])
        self.assertEqual(zones, {"66044": "6b", "00501": "7b"})
        points = bsd.read_gazetteer(gaz)
        piped = os.path.join(self.tmp, "gaz_pipe.zip")                # delimiter and GEOIDFQ column variants
        with zipfile.ZipFile(piped, "w") as z:
            z.writestr("readme.txt", "notes")
            z.writestr("2026_Gaz_zcta_national.txt", "GEOID|GEOIDFQ|ALAND|AWATER|ALAND_SQMI|AWATER_SQMI|INTPTLAT|"
                       "INTPTLONG\n66044|860Z200US66044|1|0|1|0|39.032|-95.210\n10001|860Z200US10001|1|0|1|0|40.750|"
                       "-73.997\n")
        self.assertEqual(bsd.read_gazetteer(piped), points)
        rows = {r["zip"]: r for r in bsd.build(zones, points, stations)}
        self.assertEqual(rows["66044"]["station"], "TESTA")         # TESTC is closer but lacks a date
        self.assertEqual(rows["10001"]["station"], "TESTB")
        self.assertEqual((rows["10001"]["zone"], rows["00501"]["station"]), ("", ""))
        out = os.path.join(self.tmp, "zones")
        bsd.write(out, list(rows.values()), stations, {"built": "2026-12-07", "zips": 3, "with_zone": 2,
                                                        "with_point": 2, "stations": 2, "prism": "p",
                                                        "gazetteer": "g", "normals": "n", "encoding": "MMDD"})
        r = site.lookup("66044", root=self.tmp)
        self.assertEqual((r["zone"], r["last_spring_frost"], r["station"]), ("6b", "03-31", "TESTA"))
        self.assertEqual(r["station_elevation_m"], 300.0)                   # #51: shown so hill gardeners can compare
        self.assertIn("at 300 m", site.describe(r, metric=True))
        self.assertIn("at 984 ft", site.describe(r))
        with open(os.path.join(out, "SOURCES.md")) as f:
            self.assertIn("not the official USDA Plant Hardiness Zone Map", f.read())

    def test_normals_quoted_headers_codes_and_diagnostics(self):
        nd = os.path.join(self.tmp, "n2")
        os.makedirs(nd)
        cols = list(bsd.FROST.values())
        with open(os.path.join(nd, "Q.csv"), "w") as f:                  # quoted, space after commas
            f.write(", ".join('"%s"' % c for c in ["STATION", "LATITUDE", "LONGITUDE", "NAME"] + cols) + "\n")
            f.write(", ".join('"%s"' % v for v in ["Q1", "33.6", "-84.4", "Q TOWN", " 410", "331", "324",
                                                   "1028", "1106", "1112"]) + "\n")
        with open(os.path.join(nd, "W.csv"), "w") as f:                  # warm station: -7777 codes, not dates
            f.write(",".join(["STATION", "LATITUDE", "LONGITUDE"] + cols) + "\n")
            f.write(",".join(["W1", "25.8", "-80.2"] + ["-7777"] * 6) + "\n")
        with open(os.path.join(nd, "R.csv"), "w") as f:                  # annual values on a later row, as M/D
            f.write(",".join(["STATION", "LATITUDE", "LONGITUDE", "MONTH"] + cols) + "\n")
            f.write(",".join(["R1", "34.0", "-84.0", "1"] + [""] * 6) + "\n")
            f.write(",".join(["R1", "34.0", "-84.0", ""] + ["4/12", "4/02", "3/26", "10/27", "11/05", "11/11"]) + "\n")
        stations, enc, _ = bsd.read_normals(nd, say=lambda s: None)
        self.assertEqual([(s["station"], s["lsf10"]) for s in stations], [("Q1", "04-10"), ("R1", "04-12")])
        bad = os.path.join(self.tmp, "n3")
        os.makedirs(bad)
        with open(os.path.join(bad, "X.csv"), "w") as f:
            f.write("STATION,LATITUDE,LONGITUDE,ANN-TMIN-PRBLST-T28FP10\nX1,1,1,410\n")
        with self.assertRaises(bsd.GardenError) as e:
            bsd.read_normals(bad, say=lambda s: None)
        self.assertIn("ANN-TMIN-PRBLST-T28FP10", str(e.exception))           # shows what it did find

    def test_rare_cold_and_wrapping_stations(self):
        cols = list(bsd.FROST.values())
        nd = os.path.join(self.tmp, "n4")
        os.makedirs(nd)
        rows = [  # station, lat, lon, occ32, six values, flag
            ("ATL", "33.6", "-84.4", "100", ["404", "323", "315", "1104", "1113", "1120"], ""),
            ("MIA", "25.8", "-80.3", "8", ["201", "129", "118", "1231", "105", "113"], ""),     # rare by occurrence
            ("HNL", "21.3", "-157.9", "0", ["-9999"] * 6, ""),                                 # NOAA left no dates
            ("SUB", "26.5", "-81.9", "60", ["201", "129", "118", "1231", "105", "113"], ""),   # fall freeze in January
            ("TOP", "64.0", "-150.0", "100", ["-9999"] * 6, "V"),                              # too cold
        ]
        for st, lat, lon, occ, vals, flag in rows:
            with open(os.path.join(nd, st + ".csv"), "w") as f:
                f.write(",".join(["STATION", "LATITUDE", "LONGITUDE", bsd.OCC] + cols
                                 + ["MEAS_FLAG_" + c for c in cols]) + "\n")
                f.write(",".join([st, lat, lon, occ] + vals + [flag] * 6) + "\n")
        stations, _, _ = bsd.read_normals(nd, say=lambda s: None)
        kinds = {x["station"]: x["kind"] for x in stations}
        self.assertEqual(kinds, {"ATL": "dates", "MIA": "rare", "HNL": "rare", "SUB": "rare", "TOP": "cold"})
        far = {"96720": (19.7, -155.1)}                                  # Hilo: HNL is ~320 km away
        near = {"96813": (21.31, -157.85), "30303": (33.56, -84.58)}
        rows = {r["zip"]: r for r in bsd.build({}, {**far, **near}, stations)}
        self.assertEqual((rows["96720"]["station"], rows["96813"]["station"], rows["30303"]["station"]),
                         ("", "HNL", "ATL"))
        out = os.path.join(self.tmp, "zones")
        bsd.write(out, list(rows.values()), stations, {"built": "x", "zips": 3, "with_zone": 0, "with_point": 3,
                                                        "stations": 2, "prism": "", "gazetteer": "", "normals": "",
                                                        "encoding": "MMDD"})
        site._cache.clear()
        r = site.lookup("96813", root=self.tmp)
        self.assertEqual((r["frost"], r["last_spring_frost"], r["occ32"]), ("rare", None, 0.0))
        self.assertNotIn("site.last_spring_frost", site.config_values(r))
        self.assertIn("freezes are rare", site.describe(r))
        r = site.lookup("96720", root=self.tmp)
        self.assertIn("no weather station within 150 km", site.describe(r))
        r = site.lookup("30303", root=self.tmp)
        self.assertEqual((r["frost"], r["last_spring_frost"], r["first_fall_frost"]), ("dates", "03-23", "11-13"))
        site._cache.clear()

    def test_adopt_legacy_cache(self):
        legacy, cache = os.path.join(self.tmp, "legacy"), os.path.join(self.tmp, "cache")
        os.makedirs(legacy)
        os.makedirs(cache)
        for n, d in (("a.zip", legacy), ("b.csv", legacy), ("b.csv", cache)):
            with open(os.path.join(d, n), "w") as f:
                f.write(d)
        said = []
        self.assertEqual(bsd.adopt_legacy_cache(cache, legacy, said.append), ["a.zip"])
        self.assertEqual(sorted(os.listdir(cache)), ["a.zip", "b.csv"])
        with open(os.path.join(cache, "b.csv")) as f:
            self.assertEqual(f.read(), cache)                                     # never overwritten
        self.assertTrue(any("b.csv" in s for s in said))

    def test_station_elevation_missing(self):
        self.assertEqual(bsd.station_elevation({"ELEVATION": "312.4"}), "312.4")
        self.assertEqual(bsd.station_elevation({"ELEVATION": "-999.9"}), "")
        self.assertEqual(bsd.station_elevation({}), "")

    def test_nearest_far_away(self):
        g = bsd.Grid([{"station": "X", "lat": 21.3, "lon": -157.9}, {"station": "Y", "lat": 61.2, "lon": -149.9}])
        self.assertEqual(g.nearest((19.7, -155.1))[0]["station"], "X")     # Hawaii, ~5 degrees away
        self.assertEqual(g.nearest((64.8, -147.7))[0]["station"], "Y")


if __name__ == "__main__":
    unittest.main()
