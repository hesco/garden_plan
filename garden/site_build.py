"""`garden site build`: build the postal-code tables (zone, latitude, frost dates) from public sources (#8).

A maintainer's command: it downloads PRISM's USDA PHZM 2023 ZIP listings, the Census ZCTA gazetteer and NOAA's 1991-2020
normals (about 60 MB, kept in the user cache: `--cache`), honouring robots.txt, and writes data/zones/ in the program's
data store (`--out`), never a garden. Already-downloaded files are reused; pass files you fetched yourself with
--prism-dir, --gazetteer, --normals. Check the sample ZIP codes it prints. data/zones/ is generated and gitignored: a release builds it and ships it in
the package (docs/dev/Package.md)."""
import os
from . import sitedata
from .cli import OK

TARGET, NAME, HELP = "site", "build", "build the postal-code tables from PRISM, Census and NOAA (maintainers)"


def add_arguments(p):
    p.add_argument("--out", metavar="DIR", help="where to write the tables (default: the program's data/zones)")
    p.add_argument("--cache", metavar="DIR", help="downloads (default: your cache folder; `garden config paths` shows it)")
    p.add_argument("--sleep", type=float, default=2.0, metavar="SECONDS", help="pause between downloads")
    p.add_argument("--prism-dir", metavar="DIR", help="folder with phzm_*_zipcode_2023.csv you downloaded")
    p.add_argument("--gazetteer", metavar="FILE", help="the Census *_Gaz_zcta_national.zip you downloaded")
    p.add_argument("--gazetteer-year", type=int, default=2026, metavar="YEAR")
    p.add_argument("--normals", metavar="FILE", help="the normals annual/seasonal by-station .tar.gz (or a folder of CSVs)")


def run(a, out):
    if a.dry_run:
        out.info("Dry run: would build %s from %s" % (a.out or "the program's data/zones", a.cache or "the user cache"))
        return OK
    s = sitedata.build_all(a.out and os.path.abspath(a.out), a.cache and os.path.abspath(a.cache), a.sleep,
                           a.prism_dir, a.gazetteer, a.gazetteer_year, a.normals, say=out.info)
    out.info("")
    out.info("Check these against https://planthardiness.ars.usda.gov and the stations' NOAA pages:")
    for z, r, st in s["checks"]:
        if not r:
            out.info("  %s  (not in the table)" % z)
            continue
        st = st or {}
        if st.get("kind") == "dates":
            frost = "last spring %s/%s/%s  first fall %s/%s/%s (10/30/50 %%)" % (
                st["lsf10"], st["lsf30"], st["lsf50"], st["fff10"], st["fff30"], st["fff50"])
        else:
            frost = {"rare": "freezes rare", "cold": "frost all year"}.get(st.get("kind"), "no station within range")
        if st.get("occ32"):
            frost += "  (32 F in %s %% of years)" % st["occ32"]
        out.info("  %s  zone %-3s  %s,%s  station %s %s (%s km)  %s"
                 % (z, r["zone"], r["lat"], r["lon"], r["station"] or "-", st.get("name", ""), r["dist_km"] or "-",
                    frost))
    out.info("")
    out.info("Wrote %s (us_zip.csv, us_frost_stations.csv, SOURCES.md): %d ZIP codes, %d stations. Downloads kept in %s."
             % (s["out"], s["meta"]["zips"], s["meta"]["stations"], s["cache"]))
    return OK
