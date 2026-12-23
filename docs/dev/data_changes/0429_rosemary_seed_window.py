"""#429: rosemary gets a seed window, started indoors 10 weeks before its spring transplant.

    python3 docs/dev/data_changes/0429_rosemary_seed_window.py       # from the repository's root

Writes one row into data/templates/planting_templates.csv, paired with the spring "starts" row as oregano's is.
A row already there is left as it is, so running it again changes nothing.
"""
import csv
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
TEMPLATES = os.path.join(ROOT, "data", "templates", "planting_templates.csv")
MANIFEST = os.path.join(ROOT, "data", "manifest.json")

INDOOR_LEAD_DAYS = 70

SEED_ROW = {
    "ord": "335",
    "crop": "Rosemary (variety TBD)",
    "species_variety": "Rosemary (variety TBD) — seed",
    "row_type": "start indoors",
    "planting_number": "1",
    "planting_id": "rosemary|LSF27|7|transplant",
    "succession_interval_days": "",
    "start_method": "transplant",
    "anchor": "LSF27",
    "offset_days": "7",
    "notes": ("Slow, uneven germination (up to four weeks): sow extra, keep warm. Spring. Indoor seed start "
              "(tray, not a bag), 10 weeks before transplanting. Paired with its 'starts' row."),
    "days_to_harvest_override": "",
    "harvest_window_days_override": "",
    "indoor_lead_days_override": str(INDOOR_LEAD_DAYS),
}


def main():
    with open(TEMPLATES, encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        columns = reader.fieldnames
        rows = list(reader)

    if any(row["species_variety"] == SEED_ROW["species_variety"] for row in rows):
        print("already there: %s" % SEED_ROW["species_variety"])
        return

    rows.append(SEED_ROW)
    rows.sort(key=lambda row: int(row["ord"]))

    with open(TEMPLATES, "w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    count_templates_in_manifest(len(rows))
    print("added: %s" % SEED_ROW["species_variety"])


def count_templates_in_manifest(count):
    """The manifest's row count for planting_templates, as `garden data dump` writes it."""
    with open(MANIFEST, encoding="utf-8") as source:
        manifest = json.load(source)
    manifest["tables"]["planting_templates"] = count
    with open(MANIFEST, "w", encoding="utf-8") as target:
        json.dump(manifest, target, indent=2)
        target.write("\n")


if __name__ == "__main__":
    main()

# 0429_rosemary_seed_window.py: the seed row rosemary was missing.
#
# INDOOR_LEAD_DAYS
#   70 days, 10 weeks: Baker Creek says 8-10 weeks before the last frost for 'Rosy'
#   (rareseeds.com/products/rosemary-rosy); Johnny's says 10-12 weeks (johnnyseeds.com growers' library). The
#   transplant is a week after the last spring frost (the starts row), so the start is ~9 weeks before the frost.
# SEED_ROW
#   Shares its planting_id with the spring starts row (ord 990), as oregano's seed and starts rows do: one planting,
#   started indoors, then moved into its bag.
