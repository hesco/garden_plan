#!/usr/bin/env python3
"""Build garden's site tables (US postal code -> hardiness zone, latitude/longitude, frost dates) from public sources.

usage: python3 scripts/build_site_data.py [--out DIR] [--cache DIR] [--sleep SECONDS]
                                          [--prism-dir DIR] [--gazetteer FILE.zip] [--normals FILE.tar.gz]

Writes, into the program's data store (default data/zones/; never a user's garden):
  us_zip.csv          zip, lat, lon, zone, station, dist_km     (about 41,000 ZIP codes)
  us_frost_stations.csv  station, name, lat, lon, lsf10, lsf30, lsf50, fff10, fff30, fff50  (dates MM-DD)
  SOURCES.md          where every column came from, when, and the terms (incl. the USDA map statement)

Sources (downloaded into --cache unless given as files; robots.txt is honoured; the requests say who is asking):
  zone      USDA Plant Hardiness Zone Map 2023, ZIP listings by the PRISM Climate Group, Oregon State University
            https://prism.oregonstate.edu/phzm  (CONUS, AK, HI, PR)
  lat/lon   US Census Bureau Gazetteer, ZIP Code Tabulation Areas (INTPTLAT, INTPTLONG)
  frost     NOAA NCEI U.S. Climate Normals 1991-2020, annual/seasonal, by station: 32 F last-spring / first-fall dates at
            10/30/50 % probability; the NOAA Open Data (AWS) copy, since www.ncei.noaa.gov disallows /data to robots
Each ZIP gets the nearest normals station that has all six frost dates (great-circle distance from the ZIP's point).
Needs only python3. Run it when a source is updated (new PHZM, new normals in 2031), review the printed checks, commit."""
import argparse, csv, datetime as dt, io, math, os, re, sys, tarfile, time, urllib.parse, urllib.request
import urllib.error, urllib.robotparser, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
UA = "garden_plan site-data builder (+https://github.com/hesco/garden_plan; one-time download of public data)"
PRISM = "https://prism.oregonstate.edu/phzm/data/2023/phzm_%s_zipcode_2023.csv"
PRISM_REGIONS = ["us", "ak", "hi", "pr"]
GAZETTEER = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/%d_Gazetteer/%d_Gaz_zcta_national.zip"
NORMALS = ("https://noaa-normals-pds.s3.amazonaws.com/normals-annualseasonal/1991-2020/archive/"
           "us-climate-normals_1991-2020_v1.0.1_annualseasonal_multivariate_by-station_c20230404.tar.gz")
FROST = {"lsf10": "ANN-TMIN-PRBLST-T32FP10", "lsf30": "ANN-TMIN-PRBLST-T32FP30", "lsf50": "ANN-TMIN-PRBLST-T32FP50",
         "fff10": "ANN-TMIN-PRBFST-T32FP10", "fff30": "ANN-TMIN-PRBFST-T32FP30", "fff50": "ANN-TMIN-PRBFST-T32FP50"}
CHECK_ZIPS = ["30213", "10001", "60601", "80202", "98101", "33101", "99501", "96813"]
ZONE = re.compile(r"^\d{1,2}[ab]$")


# ------------------------------------------------------------------ polite downloads
_robots = {}


def allowed(url):
    p = urllib.parse.urlsplit(url)
    host = "%s://%s" % (p.scheme, p.netloc)
    if host not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            with urllib.request.urlopen(urllib.request.Request(host + "/robots.txt", headers={"User-Agent": UA}),
                                        timeout=30) as r:
                rp.parse(r.read().decode("utf-8", "replace").splitlines())
        except urllib.error.HTTPError as e:
            rp.parse([] if e.code in (404, 410) else ["User-agent: *", "Disallow: /"])
        except Exception:
            rp.parse([])
        _robots[host] = rp
    return _robots[host].can_fetch(UA, url)


def download(url, cache, sleep):
    os.makedirs(cache, exist_ok=True)
    dest = os.path.join(cache, os.path.basename(urllib.parse.urlsplit(url).path))
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        print("  cached   %s" % dest)
        return dest
    if not allowed(url):
        sys.exit("robots.txt of %s does not allow automated download of\n  %s\nDownload it in a browser and pass it "
                 "with --prism-dir / --gazetteer / --normals." % (urllib.parse.urlsplit(url).netloc, url))
    print("  download %s" % url)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=600) as r, open(dest + ".part", "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    os.replace(dest + ".part", dest)
    time.sleep(sleep)
    return dest


# ------------------------------------------------------------------ readers
def read_prism(paths):
    """{zip: zone} from the PRISM ZIP listings (columns zipcode, zone, trange, zonetitle)."""
    out = {}
    for p in paths:
        with open(p, newline="", encoding="utf-8-sig") as f:
            rd = csv.DictReader(f)
            cols = {c.strip().lower(): c for c in rd.fieldnames or []}
            zc, zn = cols.get("zipcode") or cols.get("zip"), cols.get("zone")
            if not zc or not zn:
                sys.exit("%s: expected columns zipcode and zone, found %s" % (p, rd.fieldnames))
            for r in rd:
                z, zone = r[zc].strip().zfill(5), r[zn].strip()
                if ZONE.match(zone):
                    out[z] = zone
    return out


def read_gazetteer(path):
    """{zip: (lat, lon)} from the Census ZCTA gazetteer: a zip holding a delimited text file (tab in older years, the
    delimiter is detected), or that text file itself. Columns GEOID (or a GEOID* variant), INTPTLAT, INTPTLONG."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.lower().endswith((".txt", ".csv"))]
            if not names:
                sys.exit("%s: no .txt or .csv inside (found %s)" % (path, z.namelist()))
            name = next((n for n in names if "zcta" in n.lower()), names[0])
            text = z.read(name).decode("utf-8-sig", "replace")
    else:
        name = path
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
    first = text.split("\n", 1)[0]
    delim = max(["\t", "|", ","], key=first.count)
    rd = csv.reader(io.StringIO(text), delimiter=delim)
    head = [h.strip().strip('"').upper() for h in next(rd)]

    def col(*names):
        for n in names:
            if n in head:
                return head.index(n)
        for i, h in enumerate(head):
            if any(h.startswith(n) for n in names):
                return i
        sys.exit("%s: no column %s in the header (delimiter %r): %s" % (name, " or ".join(names), delim, head))
    gi, la, lo = col("GEOID", "ZCTA5", "ZCTA"), col("INTPTLAT"), col("INTPTLONG", "INTPTLON")
    out = {}
    for r in rd:
        if len(r) > max(gi, la, lo):
            try:
                out[r[gi].strip()[-5:].zfill(5)] = (float(r[la]), float(r[lo]))
            except ValueError:
                continue
    if not out:
        sys.exit("%s: no rows read (delimiter %r, header %s)" % (name, delim, head))
    return out


def _csv_rows(path):
    """(member name, first data row as dict) for each station CSV in the normals archive (or a folder of CSVs)."""
    if os.path.isdir(path):
        for n in sorted(os.listdir(path)):
            if n.lower().endswith(".csv"):
                with open(os.path.join(path, n), newline="", encoding="utf-8", errors="replace") as f:
                    yield n, next(csv.DictReader(f), None)
        return
    with tarfile.open(path, "r:*") as t:
        for m in t:
            if m.isfile() and m.name.lower().endswith(".csv"):
                f = t.extractfile(m)
                rd = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8", errors="replace", newline=""))
                yield m.name, next(rd, None)


def _num(v):
    try:
        x = float(str(v).strip())
    except ValueError:
        return None
    return None if x <= -9999 else x


def decide_encoding(values):
    """'mmdd' or 'doy' for the frost-date integers. Fall frosts written as MMDD are above 366 (1105) and all values
    have month 1-12, day 1-31; day-of-year values never exceed 366 and many (60, 145, 290) are not valid MMDD.
    Exits when the two tests disagree."""
    vals = [int(v) for v in values if v is not None]
    if not vals:
        sys.exit("no frost dates found in the normals")
    ok = sum(1 for v in vals if 1 <= v // 100 <= 12 and 1 <= v % 100 <= 31)
    share = ok / len(vals)
    if share > 0.98 and max(vals) > 366:
        return "mmdd", share
    if share < 0.9 and max(vals) <= 366:
        return "doy", share
    sys.exit("cannot tell how the frost dates are written (%.0f %% look like MMDD, largest %d); check a station by hand"
             % (100 * share, max(vals)))


def to_mmdd(v, enc):
    v = int(v)
    if enc == "mmdd":
        return "%02d-%02d" % (v // 100, v % 100)
    d = dt.date(2001, 1, 1) + dt.timedelta(days=v - 1)       # non-leap reference year
    return d.strftime("%m-%d")


def read_normals(path):
    """[station dict] with the six frost dates (MM-DD), only stations that have all six; and the encoding found."""
    raw = []
    for name, r in _csv_rows(path):
        if not r:
            continue
        cols = {k.strip().upper(): k for k in r}
        vals = {k: _num(r.get(cols.get(c, ""), "")) for k, c in FROST.items()}
        if any(v is None for v in vals.values()):
            continue
        try:
            lat, lon = float(r[cols["LATITUDE"]]), float(r[cols["LONGITUDE"]])
        except (KeyError, ValueError):
            continue
        raw.append({"station": r[cols["STATION"]].strip(), "name": r[cols.get("NAME", "")].strip() if cols.get("NAME") else "",
                    "lat": lat, "lon": lon, **vals})
    enc, share = decide_encoding([s[k] for s in raw for k in FROST])
    for s in raw:
        for k in FROST:
            s[k] = to_mmdd(s[k], enc)
    return raw, enc, share


# ------------------------------------------------------------------ nearest station
def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371.0 * 2 * math.asin(min(1.0, math.sqrt(h)))


class Grid:
    """Stations in 1-degree cells; nearest() looks at growing rings of cells."""

    def __init__(self, stations):
        self.cells = {}
        for s in stations:
            self.cells.setdefault((math.floor(s["lat"]), math.floor(s["lon"])), []).append(s)

    def nearest(self, pt, max_ring=30):
        ci, cj = math.floor(pt[0]), math.floor(pt[1])
        best, best_d = None, None
        for ring in range(max_ring + 1):
            for i in range(ci - ring, ci + ring + 1):
                for j in range(cj - ring, cj + ring + 1):
                    if ring and abs(i - ci) != ring and abs(j - cj) != ring:
                        continue
                    for s in self.cells.get((i, j), ()):
                        d = km(pt, (s["lat"], s["lon"]))
                        if best_d is None or d < best_d:
                            best, best_d = s, d
            # a station found within this ring is the nearest once the ring is wider than its distance
            if best is not None and best_d < ring * 111.0 * math.cos(math.radians(min(abs(pt[0]) + ring, 89))):
                break
        return best, best_d


# ------------------------------------------------------------------ build
def build(zones, points, stations):
    grid = Grid(stations)
    rows = []
    for z in sorted(set(zones) | set(points)):
        pt = points.get(z)
        st, d = grid.nearest(pt) if pt else (None, None)
        rows.append({"zip": z, "lat": "%.4f" % pt[0] if pt else "", "lon": "%.4f" % pt[1] if pt else "",
                     "zone": zones.get(z, ""), "station": st["station"] if st else "",
                     "dist_km": "%.1f" % d if d is not None else ""})
    return rows


def write(out, rows, stations, meta):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "us_zip.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["zip", "lat", "lon", "zone", "station", "dist_km"], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    used = {r["station"] for r in rows if r["station"]}
    with open(os.path.join(out, "us_frost_stations.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["station", "name", "lat", "lon"] + list(FROST), lineterminator="\n")
        w.writeheader()
        for s in sorted(stations, key=lambda s: s["station"]):
            if s["station"] in used:
                w.writerow({**s, "lat": "%.4f" % s["lat"], "lon": "%.4f" % s["lon"]})
    with open(os.path.join(out, "SOURCES.md"), "w", encoding="utf-8") as f:
        f.write(SOURCES % meta)


SOURCES = """# Site tables: sources and terms

Built %(built)s by `scripts/build_site_data.py`. Program data (not part of any user's garden); used by `garden init
--postal` and `garden config zone`.

| File | Rows |
|---|---|
| `us_zip.csv` (zip, lat, lon, zone, station, dist_km) | %(zips)d ZIP codes; %(with_zone)d with a zone, %(with_point)d with a location |
| `us_frost_stations.csv` (station, name, lat, lon, last spring / first fall 32 F dates at 10, 30, 50 %%) | %(stations)d stations |

**Hardiness zone.** USDA Plant Hardiness Zone Map (2023), ZIP code listings prepared by the PRISM Climate Group, Oregon
State University (%(prism)s). Reduced here to ZIP and zone. **This is not the official USDA Plant Hardiness Zone Map**;
for the official map and zone finder see https://planthardiness.ars.usda.gov.

**Location.** U.S. Census Bureau, Gazetteer Files, ZIP Code Tabulation Areas (%(gazetteer)s): the internal point
(INTPTLAT, INTPTLONG) of each ZCTA. ZCTAs approximate USPS ZIP codes; some ZIP codes (PO boxes, single buildings)
have no ZCTA, so no location or frost dates here. Public domain.

**Frost dates.** NOAA National Centers for Environmental Information, U.S. Climate Normals 1991-2020, annual/seasonal
normals by station (%(normals)s), elements ANN-TMIN-PRBLST-T32FP10/30/50 (last spring 32 F) and
ANN-TMIN-PRBFST-T32FP10/30/50 (first fall 32 F). Dates in the source were written as %(encoding)s. Each ZIP is matched
to the nearest station with all six dates (great-circle distance from the ZCTA point); `dist_km` says how far.
NOAA data disseminated through the NOAA Open Data Dissemination program are open to the public.
Cite as: NOAA U.S. Climate Normals, accessed %(built)s from https://registry.opendata.aws/noaa-climate-normals.

**Which probability.** `garden` uses 30 %% by default (`site.frost_probability`): 50 %% is the median date, 30 %% is
the threshold the Old Farmer's Almanac uses, 10 %% is the cautious choice.
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "zones"))
    ap.add_argument("--cache", default=os.path.join(ROOT, "data", "local", "site_build"))
    ap.add_argument("--sleep", type=float, default=2.0)
    ap.add_argument("--prism-dir", help="folder with phzm_*_zipcode_2023.csv you downloaded")
    ap.add_argument("--gazetteer", help="the Census *_Gaz_zcta_national.zip you downloaded")
    ap.add_argument("--gazetteer-year", type=int, default=2026)
    ap.add_argument("--normals", help="the normals annual/seasonal by-station .tar.gz (or a folder of station CSVs)")
    a = ap.parse_args()
    print("PRISM zone listings:")
    prism = [os.path.join(a.prism_dir, os.path.basename(PRISM % r)) for r in PRISM_REGIONS] if a.prism_dir else \
        [download(PRISM % r, a.cache, a.sleep) for r in PRISM_REGIONS]
    print("Census ZCTA gazetteer:")
    gaz = a.gazetteer or download(GAZETTEER % (a.gazetteer_year, a.gazetteer_year), a.cache, a.sleep)
    print("NOAA normals:")
    nor = a.normals or download(NORMALS, a.cache, a.sleep)
    zones = read_prism([p for p in prism if os.path.exists(p)])
    points = read_gazetteer(gaz)
    stations, enc, share = read_normals(nor)
    print("read %d zone rows, %d ZCTA points, %d stations with all six frost dates (dates as %s, %.1f %% MMDD-shaped)"
          % (len(zones), len(points), len(stations), enc, 100 * share))
    rows = build(zones, points, stations)
    meta = {"built": dt.date.today().isoformat(), "zips": len(rows), "with_zone": sum(1 for r in rows if r["zone"]),
            "with_point": sum(1 for r in rows if r["lat"]), "stations": len({r["station"] for r in rows if r["station"]}),
            "prism": ", ".join(PRISM % r for r in PRISM_REGIONS),
            "gazetteer": os.path.basename(gaz), "normals": NORMALS, "encoding": "MMDD" if enc == "mmdd" else "day of year"}
    write(a.out, rows, stations, meta)
    by_zip = {r["zip"]: r for r in rows}
    st = {s["station"]: s for s in stations}
    print("\nCheck these against https://planthardiness.ars.usda.gov and the stations' NOAA pages:")
    for z in CHECK_ZIPS:
        r = by_zip.get(z)
        if not r:
            print("  %s  (not in the table)" % z)
            continue
        s = st.get(r["station"], {})
        print("  %s  zone %-3s  %s,%s  station %s %s (%s km)  last spring %s/%s/%s  first fall %s/%s/%s (10/30/50 %%)"
              % (z, r["zone"], r["lat"], r["lon"], r["station"], s.get("name", ""), r["dist_km"],
                 s.get("lsf10"), s.get("lsf30"), s.get("lsf50"), s.get("fff10"), s.get("fff30"), s.get("fff50")))
    print("\nWrote %s (us_zip.csv, us_frost_stations.csv, SOURCES.md)." % a.out)


if __name__ == "__main__":
    main()
