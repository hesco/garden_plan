"""US postal code -> hardiness zone, latitude, frost dates, offline (#8).

Reads the site tables in the program's data store (paths.shipped_data()/zones, built by `garden site build`);
they are never copied into a user's garden. Sources and terms: data/zones/SOURCES.md.

Frost dates are NOAA 1991-2020 normals for the nearest station, at a chosen probability:
  50  the median date: in half of years the last spring frost comes later (the first fall frost earlier)
  30  garden's default, the threshold the Old Farmer's Almanac uses: 3 years in 10 are later in spring / earlier in fall
  10  the cautious choice: only 1 year in 10
Change it with `garden config set site.frost_probability 10`, then `garden config zone`."""
import csv, os
from . import paths

PROBABILITIES = (10, 30, 50)
DEFAULT_PROBABILITY = 30
PROBABILITY_NOTE = ("Frost dates use the %d %% probability date (site.frost_probability): 50 = the median date; "
                    "30 = the threshold the Old Farmer's Almanac uses (default); 10 = the most cautious. "
                    "Change it: garden config set site.frost_probability 10, then garden config zone.")
_cache = {}


KIND_NOTE = {"rare": "freezes are rare here, so there are no frost dates to plan around; set them by hand",
             "cold": "frost is possible all year (NOAA cannot compute dates); set them by hand"}


def zones_dir(root=None):
    return os.path.join(root or paths.shipped_data(), "zones")


def available(root=None):
    d = zones_dir(root)
    return os.path.exists(os.path.join(d, "us_zip.csv")) and os.path.exists(os.path.join(d, "us_frost_stations.csv"))


def _load(root=None):
    d = zones_dir(root)
    if d not in _cache:
        with open(os.path.join(d, "us_zip.csv"), newline="", encoding="utf-8") as f:
            zips = {r["zip"]: r for r in csv.DictReader(f)}
        with open(os.path.join(d, "us_frost_stations.csv"), newline="", encoding="utf-8") as f:
            stations = {r["station"]: r for r in csv.DictReader(f)}
        _cache[d] = (zips, stations)
    return _cache[d]


def normalise_zip(postal):
    s = "".join(ch for ch in str(postal or "") if ch.isdigit())
    return s[:5].zfill(5) if len(s) >= 3 else None


def lookup(postal, probability=DEFAULT_PROBABILITY, root=None):
    """A dict for a US postal code, or None when it is not in the tables (or the tables are not installed):
    zip, zone, latitude, longitude, last_spring_frost, first_fall_frost (MM-DD at `probability`), station, station_name,
    distance_km, probability, source (one line naming where each value came from)."""
    probability = int(probability)
    if probability not in PROBABILITIES:
        raise ValueError("probability must be one of %s" % (PROBABILITIES,))
    z = normalise_zip(postal)
    if not z or not available(root):
        return None
    zips, stations = _load(root)
    r = zips.get(z)
    if not r:
        return None
    st = stations.get(r.get("station") or "")
    kind = (st.get("kind") or "dates") if st else None      # tables built before #8's kinds have dates only
    has_dates = kind == "dates" and bool(st.get("lsf%d" % probability))
    out = {"zip": z, "zone": r.get("zone") or None, "frost": kind,
           "occ32": float(st["occ32"]) if st and st.get("occ32") else None,
           "latitude": round(float(r["lat"]), 1) if r.get("lat") else None,
           "longitude": round(float(r["lon"]), 1) if r.get("lon") else None,
           "last_spring_frost": st["lsf%d" % probability] if has_dates else None,
           "first_fall_frost": st["fff%d" % probability] if has_dates else None,
           "station": st["station"] if st else None, "station_name": st.get("name") if st else None,
           "distance_km": float(r["dist_km"]) if r.get("dist_km") else None, "probability": int(probability),
           "station_elevation_m": float(st["elev_m"]) if st and st.get("elev_m") else None}   # tables since #51
    parts = []
    if out["zone"]:
        parts.append("zone: USDA PHZM 2023 by ZIP (PRISM/OSU; not the official map)")
    if out["latitude"] is not None:
        parts.append("location: Census ZCTA")
    if has_dates:
        parts.append("frost: NOAA 1991-2020 normals, %s %s, %.0f km, %d %%" % (
            out["station"], out["station_name"] or "", out["distance_km"] or 0, out["probability"]))
    elif st:
        parts.append("frost: NOAA 1991-2020 normals, %s %s, %.0f km: %s" % (
            out["station"], out["station_name"] or "", out["distance_km"] or 0, KIND_NOTE[kind]))
    out["source"] = "; ".join(parts)
    return out


def describe(r, metric=False):
    """One line for people: zone 8a, latitude 33.6, last spring frost 03-28 / first fall frost 11-08 (30 %), from ..."""
    if not r:
        return ""
    bits = []
    if r["zone"]:
        bits.append("zone %s" % r["zone"])
    if r["latitude"] is not None:
        bits.append("latitude %s" % r["latitude"])
    if r["last_spring_frost"]:
        dist = r["distance_km"] or 0
        bits.append("last spring frost %s / first fall frost %s (%d %%), from station %s %s, %s away%s" % (
            r["last_spring_frost"], r["first_fall_frost"], r["probability"], r["station"], r["station_name"] or "",
            ("%.0f km" % dist) if metric else ("%.0f mi" % (dist / 1.609344)),
            station_height_text(r.get("station_elevation_m"), metric)))
    elif r.get("frost") in KIND_NOTE:
        bits.append("%s (station %s %s)" % (KIND_NOTE[r["frost"]], r["station"], r["station_name"] or ""))
    else:
        bits.append("no weather station within 150 km with frost data; set frost dates by hand")
    return ", ".join(bits)


def station_height_text(elevation_m, metric):
    """', at 312 m' (or ft): the frost station's elevation, so a gardener in hilly country can compare it with theirs."""
    if elevation_m is None:
        return ""
    return ", at %.0f m" % elevation_m if metric else ", at %.0f ft" % (elevation_m / 0.3048)


def config_values(r):
    """{dotted config key: value} for a lookup result (only the values it found), incl. site.source."""
    if not r:
        return {}
    out = {}
    if r["zone"]:
        out["site.zone"] = r["zone"]
    if r["latitude"] is not None:
        out["site.latitude"] = r["latitude"]
    if r["last_spring_frost"]:
        out["site.last_spring_frost"] = r["last_spring_frost"]
        out["site.first_fall_frost"] = r["first_fall_frost"]
    if out:
        out["site.source"] = r["source"]
    return out


def missing_note():
    return ("The postal-code tables are not installed with this copy of garden (%s); zone, latitude and frost dates "
            "keep their defaults. A maintainer builds them with `garden site build`." % zones_dir())
