"""#322: sweet potato's days to harvest and harvest window from extension guidance, each marked researched.

    python3 docs/dev/data_changes/0322_sweet_potato_harvest.py            # from the repository's root

Like 0292_melon_windows.py: loads the shipped text into a scratch database, makes the change, and dumps the text
back over data/. Stops when the values are already there.
"""
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

SWEET_POTATO = "Sweet potato (slips, variety TBD)"
DAYS_TO_HARVEST = 90
HARVEST_WINDOW_DAYS = 60

CLEMSON = ("https://hgic.clemson.edu/factsheet/sweet-potato/ (Clemson HGIC, Sweetpotato, fetched 2026-12-18): "
           "ready to harvest about 90 to 120 days after planting; harvest before frost")
PURDUE = ("https://ag.purdue.edu/department/hla/extension/extension-publications-library/ext-pubs/ho-136-w.html "
          "(Purdue HO-136-W, fetched 2026-12-18): harvested by the time frost kills the vines; 130-170 days from "
          "planting give the highest yields")
CONFIDENCE = "Clemson HGIC, Purdue HO-136-W (days to harvest, harvest window); other fields estimated"

VALUES = [("days_to_harvest", DAYS_TO_HARVEST, CLEMSON),
          ("harvest_window_days", HARVEST_WINDOW_DAYS, PURDUE)]


def run(command, data):
    subprocess.run([sys.executable, "-m", "garden", "--data-dir", data] + command, check=True, cwd=ROOT)


def already_changed(connection):
    """True when every value is already the researched one."""
    for column, value, _ in VALUES:
        found = connection.execute("SELECT %s FROM varieties WHERE variety = ?" % column, (SWEET_POTATO,)).fetchone()
        if found is None or found[0] != value:
            return False
    return True


def set_researched_values(connection):
    """Each value in VALUES on sweet potato's row, with its provenance marked researched and its source named."""
    for column, value, source in VALUES:
        connection.execute("UPDATE varieties SET %s = ? WHERE variety = ?" % column, (value, SWEET_POTATO))

        connection.execute("UPDATE provenance SET provenance = 'researched', source = ? "
                           "WHERE table_name = 'varieties' AND key = ? AND \"column\" = ?",
                           (source, SWEET_POTATO, column))

    connection.execute("UPDATE varieties SET date_confidence = ? WHERE variety = ?", (CONFIDENCE, SWEET_POTATO))


def main():
    work = tempfile.mkdtemp(prefix="garden-0322-")
    data = os.path.join(work, "data")
    shutil.copytree(os.path.join(ROOT, "data"), data, ignore=shutil.ignore_patterns("local"))
    run(["data", "load"], data)

    connection = sqlite3.connect(os.path.join(data, "local", "garden.sqlite"))
    if not connection.execute("SELECT 1 FROM varieties WHERE variety = ?", (SWEET_POTATO,)).fetchone():
        sys.exit("%s is not in data/" % SWEET_POTATO)
    if already_changed(connection):
        sys.exit("already in data/: %s at %d days, harvested over %d"
                 % (SWEET_POTATO, DAYS_TO_HARVEST, HARVEST_WINDOW_DAYS))

    set_researched_values(connection)
    connection.commit()
    connection.close()

    run(["data", "dump"], data)
    shutil.rmtree(os.path.join(ROOT, "data", "crops"))
    shutil.copytree(os.path.join(data, "crops"), os.path.join(ROOT, "data", "crops"))
    shutil.copy(os.path.join(data, "manifest.json"), os.path.join(ROOT, "data", "manifest.json"))
    shutil.rmtree(work)
    print("%s: %d days to harvest, harvested over %d days, both researched"
          % (SWEET_POTATO, DAYS_TO_HARVEST, HARVEST_WINDOW_DAYS))


if __name__ == "__main__":
    main()

# ---------------------------------------------------------------------------------------------------------------------
# DAYS_TO_HARVEST      90: the first day the roots can be dug. Clemson HGIC gives 90 to 120 days after planting;
#                      University of Maryland Extension gives 85 to 120. The old value, 110, was a generalized
#                      estimate.
# HARVEST_WINDOW_DAYS  60: digging runs from 90 days to about 150. The roots keep growing until frost kills the
#                      vines (Purdue), with the highest yields at 130 to 170 days (Purdue HO-136-W), and they
#                      come out before a hard freeze (Clemson: cold soil hurts their quality and storage). 150 days
#                      after a mid-May planting is mid-October, before the first freeze in most of the US. The old
#                      value, 21, was a generalized estimate. Per #322 Q1, the window stays a guide: the signs to
#                      watch and the reminder to dig go to #323.
# CONFIDENCE           date_confidence names the sources for the two researched values, as #286's rows do.
