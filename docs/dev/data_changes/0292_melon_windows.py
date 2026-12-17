"""#292: melon finds its planting windows. Adds the names gardeners and vendors use for muskmelon to the
cantaloupe row's aliases, and a start-indoors window beside its direct sowing; and "radish" for the radishes row.

    python3 docs/dev/data_changes/0292_melon_windows.py            # from the repository's root

Like 0286_add_crops.py: loads the shipped text into a scratch database, makes the change, gives new rows their short
codes, and dumps the text back over data/. Stops when the window is already there.
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

CANTALOUPE = "Cantaloupe / muskmelon (variety TBD)"
ALIASES = {CANTALOUPE: ["melon", "melons", "muskmelon", "muskmelons", "cantaloupe", "cantaloupes", "honeydew",
                       "cucumis melo"],
           "Radishes (variety TBD)": ["radish"]}

SEED_SAVERS = ("Seed Savers Exchange, 'Amish' melon, Growing Instructions (shop.seedsavers.org/amish-organic-melon, "
               "saved 2026-12-17): \"Can also be started indoors 2-3 weeks before last frost\"")
INDOOR_LEAD_DAYS = 21
TRANSPLANT_OFFSET = 14
PLANTING_ID = "cantaloupe|LSF27|%d|transplant" % TRANSPLANT_OFFSET
NOTE = ("Ripe when it slips from the vine with a light push. Sling the fruit on a trellis. Started indoors %d days "
        "ahead and moved out two weeks after the last frost, beside the direct sowing (%s)."
        % (INDOOR_LEAD_DAYS, SEED_SAVERS))


def run(command, data):
    subprocess.run([sys.executable, "-m", "garden", "--data-dir", data] + command, check=True, cwd=ROOT)


def add_transplant_window(connection):
    """The start-indoors row and its transplant row, after the cantaloupe's direct-sow row."""
    after = connection.execute("SELECT MAX(ord) FROM planting_templates WHERE crop = ?", (CANTALOUPE,)).fetchone()[0]

    rows = [(after + 3, CANTALOUPE, CANTALOUPE + " — seed", "start indoors", NOTE + " Indoor seed start (tray, not a "
             "bag). Paired with its 'starts' row."),
            (after + 6, CANTALOUPE, CANTALOUPE + " — starts", "transplant", NOTE + " Move seedlings into the bag.")]

    for ord_value, crop, species_variety, row_type, notes in rows:
        connection.execute("INSERT INTO planting_templates (ord, crop, species_variety, row_type, planting_number, "
                           "planting_id, succession_interval_days, start_method, anchor, offset_days, notes, "
                           "days_to_harvest_override, harvest_window_days_override, indoor_lead_days_override) "
                           "VALUES (?, ?, ?, ?, 1, ?, NULL, 'transplant', 'LSF27', ?, ?, NULL, NULL, ?)",
                           (ord_value, crop, species_variety, row_type, PLANTING_ID, TRANSPLANT_OFFSET, notes,
                            INDOOR_LEAD_DAYS))


def add_aliases(reference_path):
    """The names in ALIASES point at their rows. Written straight into aliases_to_rows: `garden crops alias`
    refuses names the generic profile "melon" already answers to, and a row's alias is meant to win over a profile."""
    with open(reference_path, encoding="utf-8") as reference_file:
        reference = json.load(reference_file)

    for row, aliases in ALIASES.items():
        for alias in aliases:
            reference.setdefault("aliases_to_rows", {})[alias] = row

    with open(reference_path, "w", encoding="utf-8") as reference_file:
        json.dump(reference, reference_file, indent=1, ensure_ascii=False)
        reference_file.write("\n")


def main():
    work = tempfile.mkdtemp(prefix="garden-0292-")
    data = os.path.join(work, "data")
    shutil.copytree(os.path.join(ROOT, "data"), data, ignore=shutil.ignore_patterns("local"))
    run(["data", "load"], data)

    connection = sqlite3.connect(os.path.join(data, "local", "garden.sqlite"))
    if not connection.execute("SELECT 1 FROM varieties WHERE variety = ?", (CANTALOUPE,)).fetchone():
        sys.exit("%s is not in data/: merge #287 (#286) first" % CANTALOUPE)
    if connection.execute("SELECT 1 FROM planting_templates WHERE planting_id = ?", (PLANTING_ID,)).fetchone():
        sys.exit("already in data/: %s" % PLANTING_ID)

    add_transplant_window(connection)
    connection.commit()
    connection.close()

    add_aliases(os.path.join(data, "crops", "crop_reference.json"))

    run(["data", "codes", "--assign", "--system"], data)
    run(["data", "dump"], data)
    for folder in ("crops", "templates"):
        shutil.rmtree(os.path.join(ROOT, "data", folder))
        shutil.copytree(os.path.join(data, folder), os.path.join(ROOT, "data", folder))
    shutil.copy(os.path.join(data, "manifest.json"), os.path.join(ROOT, "data", "manifest.json"))
    shutil.rmtree(work)
    print("%d aliases, and a start-indoors window for cantaloupe (%s)" % (sum(map(len, ALIASES.values())), PLANTING_ID))


if __name__ == "__main__":
    main()

# ---------------------------------------------------------------------------------------------------------------------
# ALIASES      the names on seed packets and vendor pages ('Amish' melon is a muskmelon); "cucumis melo" so a page's
#              Latin name finds it too. Watermelon (Citrullus lanatus) keeps its own row. "radish": Radish 'French
#              Breakfast' didn't find "Radishes (variety TBD)" (the plural doesn't singularize to radish).
# INDOOR_LEAD  21 days, from Seed Savers Exchange's "2-3 weeks before last frost"; the transplant goes out with the
#              direct sowing, 14 days after the last frost (UGA C963's window for the direct sowing, from #286).
