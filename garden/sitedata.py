#!/usr/bin/env python3
"""Build garden's site tables (US postal code -> hardiness zone, latitude/longitude, frost dates) from public sources.
The logic behind `garden site build` (a maintainer's command; garden/site_build.py); garden/site.py reads the result.

Writes, into the program's data store (paths.shipped_data()/zones; never a user's garden):
  us_zip.csv             zip, lat, lon, zone, station, dist_km     (about 41,000 ZIP codes)
  us_frost_stations.csv  station, name, lat, lon, kind, occ32, lsf10, lsf30, lsf50, fff10, fff30, fff50  (dates MM-DD)
                         kind: dates | rare (freezes in under OCC_MIN % of years, or the season wraps the new year)
                               | cold (NOAA flag V: frost risk all year)
  SOURCES.md             where every column came from, when, and the terms (incl. the USDA map statement)

Sources (downloaded into the user cache unless given as files; robots.txt is honoured; requests say who is asking):
  zone      USDA Plant Hardiness Zone Map 2023, ZIP listings by the PRISM Climate Group, Oregon State University
  lat/lon   US Census Bureau Gazetteer, ZIP Code Tabulation Areas (INTPTLAT, INTPTLONG)
  frost     NOAA NCEI U.S. Climate Normals 1991-2020, annual/seasonal, by station: 32 F last-spring / first-fall dates at
            10/30/50 % probability; the NOAA Open Data (AWS) copy, since www.ncei.noaa.gov disallows /data to robots
Each ZIP gets the nearest normals station that has all six frost dates. Stdlib only."""
import csv, datetime as dt, io, math, os, re, shutil, tarfile, time, urllib.parse, urllib.request
import urllib.error, urllib.robotparser, zipfile

from .db import GardenError

UA = "garden_plan site-data builder (+https://github.com/hesco/garden_plan; one-time download of public data)"
PRISM = "https://prism.oregonstate.edu/phzm/data/2023/phzm_%s_zipcode_2023.csv"
PRISM_REGIONS = ["us", "ak", "hi", "pr"]
GAZETTEER = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/%d_Gazetteer/%d_Gaz_zcta_national.zip"
NORMALS = ("https://noaa-normals-pds.s3.amazonaws.com/normals-annualseasonal/1991-2020/archive/"
           "us-climate-normals_1991-2020_v1.0.1_annualseasonal_multivariate_by-station_c20230404.tar.gz")
FROST = {"lsf10": "ANN-TMIN-PRBLST-T32FP10", "lsf30": "ANN-TMIN-PRBLST-T32FP30", "lsf50": "ANN-TMIN-PRBLST-T32FP50",
         "fff10": "ANN-TMIN-PRBFST-T32FP10", "fff30": "ANN-TMIN-PRBFST-T32FP30", "fff50": "ANN-TMIN-PRBFST-T32FP50"}
OCC = "ANN-TMIN-PRBOCC-LSTH032"      # probability that the year has a minimum of 32 F or lower at all
OCC_MIN = 50.0                       # below this (% of years), freezes are rare: the dates are not a plan's anchors
MAX_KM = 150.0                       # farther than this, a station says little about a ZIP's frost
CHECK_ZIPS = ["66044", "10001", "60601", "80202", "98101", "33101", "99501", "96813"]
CHECK_STATIONS = ["USW00013874", "USW00012839", "USC00087020", "USW00022521", "USC00513099"]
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


def download(url, cache, sleep, say=print):
    os.makedirs(cache, exist_ok=True)
    dest = os.path.join(cache, os.path.basename(urllib.parse.urlsplit(url).path))
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        say("  cached   %s" % dest)
        return dest
    if not allowed(url):
        raise GardenError("robots.txt of %s does not allow automated download of\n  %s\nDownload it in a browser and pass it "
                 "with --prism-dir / --gazetteer / --normals." % (urllib.parse.urlsplit(url).netloc, url))
    say("  download %s" % url)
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
                raise GardenError("%s: expected columns zipcode and zone, found %s" % (p, rd.fieldnames))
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
                raise GardenError("%s: no .txt or .csv inside (found %s)" % (path, z.namelist()))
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
        raise GardenError("%s: no column %s in the header (delimiter %r): %s" % (name, " or ".join(names), delim, head))
    gi, la, lo = col("GEOID", "ZCTA5", "ZCTA"), col("INTPTLAT"), col("INTPTLONG", "INTPTLON")
    out = {}
    for r in rd:
        if len(r) > max(gi, la, lo):
            try:
                out[r[gi].strip()[-5:].zfill(5)] = (float(r[la]), float(r[lo]))
            except ValueError:
                continue
    if not out:
        raise GardenError("%s: no rows read (delimiter %r, header %s)" % (name, delim, head))
    return out


def _key(k):
    return str(k or "").strip().strip('"').strip().upper()


def _csv_rows(path):
    """(member name, header, first data row as {NORMALISED KEY: value}) for each station CSV in the normals archive
    (or a folder of CSVs). Keys are stripped of spaces and quotes and upper-cased."""
    def rows(f):
        rd = csv.reader(f, skipinitialspace=True)
        head = next(rd, None)
        if head is None:
            return None, None
        keys = [_key(h) for h in head]
        merged = None
        for row in rd:                       # a value may sit on any row (annual vs seasonal rows): first non-blank wins
            merged = merged or {}
            for k, v in zip(keys, row):
                v = v.strip()
                if v and not merged.get(k):
                    merged[k] = v
        return keys, merged
    if os.path.isdir(path):
        for n in sorted(os.listdir(path)):
            if n.lower().endswith(".csv"):
                with open(os.path.join(path, n), newline="", encoding="utf-8", errors="replace") as f:
                    yield (n,) + rows(f)
        return
    with tarfile.open(path, "r:*") as t:
        for m in t:
            if m.isfile() and m.name.lower().endswith(".csv"):
                f = io.TextIOWrapper(t.extractfile(m), encoding="utf-8", errors="replace", newline="")
                yield (m.name,) + rows(f)


def _num(v):
    """A number (MMDD or day of year), or None for blanks and NOAA's special values (-9999 missing; -7777, -6666,
    -5555 etc. are codes such as 'no freeze in most years', never dates). Dates written as M/D, MM-DD or YYYY-MM-DD
    become MMDD numbers."""
    t = str(v or "").strip().strip('"')
    m = re.match(r"^(?:\d{4}-)?(\d{1,2})[/-](\d{1,2})$", t)
    if m:
        return float(int(m.group(1)) * 100 + int(m.group(2)))
    try:
        x = float(t)
    except ValueError:
        return None
    return None if x < 0 else x


def decide_encoding(values):
    """'mmdd' or 'doy' for the frost-date integers. Fall frosts written as MMDD are above 366 (1105) and all values
    have month 1-12, day 1-31; day-of-year values never exceed 366 and many (60, 145, 290) are not valid MMDD.
    Exits when the two tests disagree."""
    vals = [int(v) for v in values if v is not None]
    if not vals:
        raise GardenError("no frost dates found in the normals")
    ok = sum(1 for v in vals if 1 <= v // 100 <= 12 and 1 <= v % 100 <= 31)
    share = ok / len(vals)
    if share > 0.98 and max(vals) > 366:
        return "mmdd", share
    if share < 0.9 and max(vals) <= 366:
        return "doy", share
    raise GardenError("cannot tell how the frost dates are written (%.0f %% look like MMDD, largest %d); check a station by hand"
             % (100 * share, max(vals)))


def to_mmdd(v, enc):
    v = int(v)
    if enc == "mmdd":
        return "%02d-%02d" % (v // 100, v % 100)
    d = dt.date(2001, 1, 1) + dt.timedelta(days=v - 1)       # non-leap reference year
    return d.strftime("%m-%d")


def _flag(r, col):
    return (r.get("MEAS_FLAG_" + col) or "").strip().upper()


def classify(dates, occ, flags):
    """'dates', 'rare' or 'cold' for a station, or None when it says nothing usable about frost.
    dates: {lsf10..fff50: number or None}; occ: % of years with a 32 F minimum (or None); flags: NOAA measurement flags."""
    if "V" in flags:
        return "cold"
    if occ is not None and occ < OCC_MIN:
        return "rare"
    if all(v is not None for v in dates.values()):
        return "dates"
    if occ is not None and occ < 100 and all(v is None for v in dates.values()):
        return "rare"                         # NOAA leaves the dates out where freezes are too rare to compute
    return None


def read_normals(path, say=print):
    """([station dict], encoding, MMDD share). Each station: station, name, lat, lon, kind (see classify), occ32 and
    the six frost dates as MM-DD ('' when none). When no station has dates, GardenError says what was read."""
    raw, n_files, no_cols, unknown, sample_head, sample_vals, seen = [], 0, 0, 0, None, None, {}
    for name, head, r in _csv_rows(path):
        n_files += 1
        if n_files % 2000 == 0:
            say("  read %d station files ..." % n_files)
        if head and (sample_head is None or (not any(c in sample_head[1] for c in FROST.values())
                                              and any(c in head for c in FROST.values()))):
            sample_head = (name, head)
        if not r:
            continue
        if not any(c in r for c in FROST.values()) and OCC not in r:
            no_cols += 1
            continue
        vals = {k: _num(r.get(c, "")) for k, c in FROST.items()}
        occ = _num(r.get(OCC, ""))
        if occ is not None and occ > 100:
            occ = occ / 10.0                   # tenths of a percent
        flags = {_flag(r, c) for c in list(FROST.values()) + [OCC]} - {""}
        station = r.get("STATION", name).strip()
        if station in CHECK_STATIONS:
            seen[station] = {"name": r.get("NAME", ""), OCC: r.get(OCC), "flags": sorted(flags),
                             **{c: r.get(c) for c in FROST.values()}}
        kind = classify(vals, occ, flags)
        if kind is None:
            unknown += 1
            if sample_vals is None:
                sample_vals = (name, {c: r.get(c) for c in list(FROST.values()) + [OCC]})
            continue
        try:
            lat, lon = float(r["LATITUDE"]), float(r["LONGITUDE"])
        except (KeyError, ValueError):
            continue
        raw.append({"station": station, "name": r.get("NAME", "").strip(), "lat": lat, "lon": lon, "kind": kind,
                    "occ32": "" if occ is None else "%g" % occ, "elev_m": station_elevation(r), **vals})
    kinds = {k: sum(1 for x in raw if x["kind"] == k) for k in ("dates", "rare", "cold")}
    say("  %d station files: %d with frost dates, %d where freezes are rare, %d too cold to compute, %d unclear, "
        "%d without frost columns" % (n_files, kinds["dates"], kinds["rare"], kinds["cold"], unknown, no_cols))
    for st in CHECK_STATIONS:
        if st in seen:
            say("  check %s: %s" % (st, seen[st]))
    if not kinds["dates"]:
        lines = ["no station in %s has all six frost dates (%s)." % (path, ", ".join(FROST.values())),
                 "  station files read: %d; without those columns: %d; unclear: %d" % (n_files, no_cols, unknown)]
        if sample_head:
            frost_like = [h for h in sample_head[1] if ("PRBLST" in h or "PRBFST" in h or "T32" in h)
                          and not h.startswith(("MEAS_FLAG", "COMP_FLAG", "YEARS_"))]
            lines.append("  %s has %d columns; frost-like ones: %s" % (sample_head[0], len(sample_head[1]),
                                                                     ", ".join(frost_like[:12]) or "(none)"))
            lines.append("  its first columns: %s" % ", ".join(sample_head[1][:10]))
        if sample_vals:
            lines.append("  e.g. %s has the columns, with values %s" % sample_vals)
        raise GardenError("\n".join(lines))
    enc, share = decide_encoding([x[k] for x in raw if x["kind"] == "dates" for k in FROST])
    for x in raw:
        for k in FROST:
            x[k] = to_mmdd(x[k], enc) if x[k] is not None and x["kind"] == "dates" else ""
        if x["kind"] == "dates" and (x["fff10"] < x["lsf10"] or x["fff50"] < x["lsf50"]):
            x["kind"] = "rare"                 # first fall freeze in the next calendar year: subtropical
            for k in FROST:
                x[k] = ""
    return raw, enc, share


def station_elevation(record):
    """The station's elevation above sea level in metres, as text ('' when missing), from the normals' ELEVATION
    column (#51). NOAA writes a missing value as -999.9 or similar."""
    elevation = _num(record.get("ELEVATION", ""))
    if elevation is None or elevation < -500:
        return ""
    return "%g" % elevation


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
def build(zones, points, stations, max_km=MAX_KM):
    """One row per ZIP: its nearest station that says something about frost (dates, rare, cold), within max_km."""
    grid = Grid(stations)
    rows = []
    for z in sorted(set(zones) | set(points)):
        pt = points.get(z)
        st, d = grid.nearest(pt) if pt else (None, None)
        if d is not None and d > max_km:
            st, d = None, None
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
        w = csv.DictWriter(f, ["station", "name", "lat", "lon", "elev_m", "kind", "occ32"] + list(FROST),
                           lineterminator="\n")
        w.writeheader()
        for s in sorted(stations, key=lambda s: s["station"]):
            if s["station"] in used:
                w.writerow({**s, "lat": "%.4f" % s["lat"], "lon": "%.4f" % s["lon"]})
    with open(os.path.join(out, "SOURCES.md"), "w", encoding="utf-8") as f:
        f.write(SOURCES % meta)


SOURCES = """# Site tables: sources and terms

Built %(built)s by `garden site build`. Program data (not part of any user's garden); used by `garden init
--postal` and `garden config zone`.

| File | Rows |
|---|---|
| `us_zip.csv` (zip, lat, lon, zone, station, dist_km) | %(zips)d ZIP codes; %(with_zone)d with a zone, %(with_point)d with a location |
| `us_frost_stations.csv` (station, name, lat, lon, elev_m, last spring / first fall 32 F dates at 10, 30, 50 %%) | %(stations)d stations |

**Hardiness zone.** USDA Plant Hardiness Zone Map (2023), ZIP code listings prepared by the PRISM Climate Group, Oregon
State University (%(prism)s). Reduced here to ZIP and zone. **This is not the official USDA Plant Hardiness Zone Map**;
for the official map and zone finder see https://planthardiness.ars.usda.gov.

**Location.** U.S. Census Bureau, Gazetteer Files, ZIP Code Tabulation Areas (%(gazetteer)s): the internal point
(INTPTLAT, INTPTLONG) of each ZCTA. ZCTAs approximate USPS ZIP codes; some ZIP codes (PO boxes, single buildings)
have no ZCTA, so no location or frost dates here. Public domain.

**Frost dates.** NOAA National Centers for Environmental Information, U.S. Climate Normals 1991-2020, annual/seasonal
normals by station (%(normals)s), elements ANN-TMIN-PRBLST-T32FP10/30/50 (last spring 32 F) and
ANN-TMIN-PRBFST-T32FP10/30/50 (first fall 32 F), with ANN-TMIN-PRBOCC-LSTH032 (share of years with a 32 F minimum at
all; `occ32`, %%) and NOAA's measurement flags. Dates in the source were written as %(encoding)s. Each station has a
`kind`: `dates`; `rare` (freezes in under 50 %% of years, NOAA gives no dates, or the first fall freeze falls in the
next calendar year: NOAA's dates there are conditional on a freeze happening, so they are not used); `cold` (flag V,
frost risk all year). Each ZIP is matched to the nearest such station within 150 km (great-circle distance from the
ZCTA point; `dist_km` says how far); farther than that, no frost data. The station's elevation (`elev_m`, metres, from
the normals' ELEVATION) is recorded and shown by `garden site lookup`, but not used in matching: in hilly country,
compare it with your own; frost dates can differ by weeks over a few hundred metres (#51).
NOAA data disseminated through the NOAA Open Data Dissemination program are open to the public.
Cite as: NOAA U.S. Climate Normals, accessed %(built)s from https://registry.opendata.aws/noaa-climate-normals.

**Which probability.** `garden` uses 30 %% by default (`site.frost_probability`): 50 %% is the median date, 30 %% is
the threshold the Old Farmer's Almanac uses, 10 %% is the cautious choice.
"""


def adopt_legacy_cache(cache, legacy, say=print):
    """Move downloads from the old cache (data/local/site_build in the checkout) into `cache`; never overwrites."""
    if not os.path.isdir(legacy) or os.path.realpath(legacy) == os.path.realpath(cache):
        return []
    os.makedirs(cache, exist_ok=True)
    moved = []
    for n in sorted(os.listdir(legacy)):
        src, dst = os.path.join(legacy, n), os.path.join(cache, n)
        if os.path.isfile(src) and not n.endswith(".part") and not os.path.exists(dst):
            os.replace(src, dst) if os.stat(legacy).st_dev == os.stat(cache).st_dev else shutil.move(src, dst)
            moved.append(n)
    if moved:
        say("  moved %d earlier download(s) from %s to %s" % (len(moved), legacy, cache))
    left = [n for n in os.listdir(legacy) if not n.endswith(".part")]
    if left:
        say("  %s still holds %s (already in the cache; delete it when you like)" % (legacy, ", ".join(sorted(left))))
    return moved


def build_all(out=None, cache=None, sleep=2.0, prism_dir=None, gazetteer=None, gazetteer_year=2026, normals=None,
              say=print, today=None):
    """Download (or take) the sources, write the tables into `out`. Returns a summary dict incl. check rows."""
    from . import paths
    out = out or os.path.join(paths.shipped_data(), "zones")
    if not cache:
        cache = os.path.join(paths.user_cache_dir(), "site_build")
        adopt_legacy_cache(cache, os.path.join(paths.code_root(), "data", "local", "site_build"), say)
    say("PRISM zone listings:")
    prism = [os.path.join(prism_dir, os.path.basename(PRISM % r)) for r in PRISM_REGIONS] if prism_dir else \
        [download(PRISM % r, cache, sleep, say) for r in PRISM_REGIONS]
    say("Census ZCTA gazetteer:")
    gaz = gazetteer or download(GAZETTEER % (gazetteer_year, gazetteer_year), cache, sleep, say)
    say("NOAA normals:")
    nor = normals or download(NORMALS, cache, sleep, say)
    zones = read_prism([p for p in prism if os.path.exists(p)])
    points = read_gazetteer(gaz)
    stations, enc, share = read_normals(nor, say)
    say("read %d zone rows, %d ZCTA points, %d stations (dates as %s, %.1f %% MMDD-shaped)"
        % (len(zones), len(points), len(stations), enc, 100 * share))
    rows = build(zones, points, stations)
    built = (today or dt.date.today()).isoformat()
    meta = {"built": built, "zips": len(rows), "with_zone": sum(1 for r in rows if r["zone"]),
            "with_point": sum(1 for r in rows if r["lat"]), "stations": len({r["station"] for r in rows if r["station"]}),
            "prism": ", ".join(PRISM % r for r in PRISM_REGIONS),
            "gazetteer": os.path.basename(gaz), "normals": NORMALS, "encoding": "MMDD" if enc == "mmdd" else "day of year"}
    write(out, rows, stations, meta)
    by_zip = {r["zip"]: r for r in rows}
    st = {s["station"]: s for s in stations}
    checks = []
    for z in CHECK_ZIPS:
        r = by_zip.get(z)
        checks.append((z, r, st.get(r["station"]) if r else None))
    return {"out": out, "cache": cache, "meta": meta, "checks": checks}
