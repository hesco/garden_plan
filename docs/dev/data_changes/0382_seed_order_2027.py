"""#382: @hesco's 2027 seed order into garden's shipped data (data/crops, data/seeds), by catalog number.

    python3 docs/dev/data_changes/0382_seed_order_2027.py            # from the repository's root

Writes each product's record into data/seeds/records/, loads the shipped text into a scratch database, applies the
records as `garden seed apply` does (vendor, prices, variety; blanks inherited from the crop's generic row and marked
as estimates, rule 8), gives new rows their short codes, and dumps the text back over data/. A variety already in
data/ is left as it is, so running it again changes nothing.

The product pages can't be fetched from where this was written (no network to the vendors there), so each record
holds what the page showed, read on the date given, with the page as its source.
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)

from garden import seed  # noqa: E402

BAKER_CREEK = {"name": "Baker Creek Heirloom Seeds", "domain": "rareseeds.com", "website": "https://rareseeds.com"}
READ_ON = "2026-12-19"
READ_VIA = "page read by Claude (WebFetch) for #382"

ORDER = [
    {
        "catalog_number": "SSQ116",
        "record_name": "rareseeds-com-squash-summer-crookneck-early-golden",
        "base": "Summer squash (bush, variety TBD)",
        "record": {
            "source_url": "https://www.rareseeds.com/products/squash-summer-crookneck-early-golden",
            "retrieved": READ_ON,
            "retrieved_via": READ_VIA,
            "vendor": BAKER_CREEK,
            "product": {
                "name": "Summer Squash Seeds, Crookneck Early Golden",
                "crop_guess": "Summer squash",
                "cultivar_guess": "Early Golden Crookneck",
            },
            "images": [
                "https://www.rareseeds.com/cdn/shop/files/summer_squash_crookneck_early_golden.jpg?v=1782393870&width=800",
                "https://www.rareseeds.com/cdn/shop/files/squash-crookneck-early-golden-lss-dsc_5799.jpg?v=1782393876&width=800",
                "https://www.rareseeds.com/cdn/shop/files/squash-crookneck-early-golden-summer-zs015.jpg?v=1782393881&width=800",
            ],
            "offers": [
                {"sku": "SSQ116", "label": "Summer Squash Seeds, Crookneck Early Golden", "price_usd": 3.00,
                 "seed_count": 20, "weight_g": None, "in_stock": True},
            ],
            "facts": {
                "days_to_maturity": {"text": "Days to Maturity\n50–60", "num": 55.0},
                "days_to_germination": {"text": "Days to Germinate\n5–10", "num": 7.5},
                "planting_depth_in": {"text": "Planting Depth\n1 in.", "num": 1.0},
                "spacing_in": {"text": "Plant Spacing\n24–36 in.", "num": 30.0},
                "annual_perennial": {"text": "Life Cycle\nAnnual", "value": "annual"},
                "sun": {"text": "full sun"},
                "frost_hardy": {"text": "Frost Hardy\nNo", "value": "no"},
                "latin_name": {"text": "Cucurbita pepo"},
            },
            "found": ["days_to_maturity", "days_to_germination", "planting_depth_in", "spacing_in",
                      "annual_perennial", "sun", "frost_hardy", "latin_name"],
            "missing": ["thin_to_in", "row_spacing_in", "sowing_season", "height", "seeds_per_lb"],
        },
    },
]


def write_records():
    """Each product's record in data/seeds/records/, as `garden seed fetch` would have written it."""
    paths = []
    for item in ORDER:
        path = os.path.join(ROOT, "data", "seeds", "records", item["record_name"] + ".json")
        with open(path, "w", encoding="utf-8") as record_file:
            json.dump(item["record"], record_file, indent=1, ensure_ascii=False)
            record_file.write("\n")
        paths.append(path)
    return paths


def run(command, data):
    subprocess.run([sys.executable, "-m", "garden", "--data-dir", data] + command, check=True, cwd=ROOT)


def main():
    record_paths = write_records()

    work = tempfile.mkdtemp(prefix="garden-0382-")
    data = os.path.join(work, "data")
    shutil.copytree(os.path.join(ROOT, "data"), data, ignore=shutil.ignore_patterns("local"))
    run(["data", "load"], data)

    connection = sqlite3.connect(os.path.join(data, "local", "garden.sqlite"))
    have = {row[0] for row in connection.execute("SELECT variety FROM varieties")}
    reference = os.path.join(data, "crops", "crop_reference.json")

    added = []
    for item, path in zip(ORDER, record_paths):
        record = seed.read_record(path)
        variety = seed.variety_name([record])
        if variety in have:
            print("already in data/: %s (%s)" % (variety, item["catalog_number"]))
            continue
        report = seed.apply_records(connection, [record], reference, base=item["base"], today=None)
        added.append("%s (%s)" % (report.variety, item["catalog_number"]))
        for warning in report.warnings:
            print("  warning: %s" % warning)
    connection.close()

    if added:
        run(["data", "codes", "--assign", "--system"], data)
        run(["data", "dump"], data)
        for folder in ("crops", "seeds"):
            shutil.rmtree(os.path.join(ROOT, "data", folder))
            shutil.copytree(os.path.join(data, folder), os.path.join(ROOT, "data", folder))
        shutil.copy(os.path.join(data, "manifest.json"), os.path.join(ROOT, "data", "manifest.json"))
    shutil.rmtree(work)
    print("added %d: %s" % (len(added), "; ".join(added) or "nothing new"))


if __name__ == "__main__":
    main()

# 0382_seed_order_2027.py: @hesco's 2027 seed order into the shipped data, one ORDER entry per catalog number.
#
# ORDER
#   catalog_number: the number on the packet (Baker Creek's CAT#, Johnny's item number), kept as the vendor's SKU.
#   record_name: the record's file name under data/seeds/records/, as `garden seed fetch` names it.
#   base: the generic row the variety's blanks are inherited from (marked as estimates).
#   record: what the product page showed on READ_ON, in the shape `garden seed fetch` writes.
# write_records
#   The records are part of the shipped data: they show where each value came from.
# main
#   A scratch copy of data/, the records applied there, codes given, and crops/ and seeds/ copied back.
