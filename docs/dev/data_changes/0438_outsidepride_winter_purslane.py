"""#438: Outsidepride's Winter Purslane into garden's shipped data: Claytonia perfoliata, miner's lettuce.

    python3 docs/dev/data_changes/0438_outsidepride_winter_purslane.py   # from the repository's root

Writes the product's record into data/seeds/records/ and applies it as `garden seed apply` does: the vendor, its
dated prices and a new variety, Claytonia 'Winter Purslane', its blanks inherited from Claytonia / miner's lettuce
(not purslane: it isn't a Portulaca) and marked as estimates. Running it again changes nothing.

The page was read in @hesco's browser and the parts garden's parser reads were run through it (garden/seedpage.py).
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

READ_ON = "2026-12-20"
READ_VIA = "page read in @hesco's browser, parsed by garden/seedpage.py, for #438"

ORDER = [{'catalog_number': '19096',
  'record_name': 'outsidepride-com-purslane-winter-html',
  'name': "Claytonia 'Winter Purslane'",
  'base': "Claytonia / miner's lettuce",
  'record': {'source_url': 'https://www.outsidepride.com/seed/herb-seed/purslane/purslane-winter.html',
             'retrieved': READ_ON,
             'retrieved_via': READ_VIA,
             'vendor': {'name': 'Outsidepride', 'domain': 'outsidepride.com', 'website': 'https://outsidepride.com'},
             'product': {'name': 'Purslane Seeds - Winter', 'crop_guess': 'Purslane', 'cultivar_guess': 'Winter'},
             'offers': [{'sku': '19096',
                         'label': '5000 Seeds',
                         'price_usd': 4.99,
                         'seed_count': 5000,
                         'weight_g': None,
                         'in_stock': None},
                        {'sku': '19096',
                         'label': '10000 Seeds',
                         'price_usd': 8.99,
                         'seed_count': 10000,
                         'weight_g': None,
                         'in_stock': None}],
             'facts': {'days_to_germination': {'text': 'GERM TIME\n7 - 10 days', 'num': 8.5},
                       'planting_depth_in': {'text': 'DEPTH\nDo not cover the seed but tightly press into the soil',
                                             'num': 0},
                       'spacing_in': {'text': 'PLANT SPACING\n9 - 12 inches', 'num': 10.5},
                       'annual_perennial': {'text': 'SEASON\nAnnual', 'value': 'annual'},
                       'sun': {'text': 'Full sun'},
                       'latin_name': {'text': 'Claytonia perfoliata'},
                       'height': {'text': '10 - 20 inches'},
                       'indoor_lead_days': {'text': "Start the Miner's Lettuce seeds indoors 4 weeks before the end "
                                                    'of frost season',
                                            'num': 28}},
             'found': ['days_to_germination',
                       'planting_depth_in',
                       'spacing_in',
                       'annual_perennial',
                       'sun',
                       'latin_name',
                       'height'],
             'missing': ['days_to_maturity',
                         'thin_to_in',
                         'row_spacing_in',
                         'frost_hardy',
                         'sowing_season',
                         'seeds_per_lb'],
             'images': ['https://www.outsidepride.com/assets/image/products/thumbs/19096.jpg'],
             'found_offers_from': 'page text (all size options)',
             'packet_note': "@hesco's packet: LOC 485, F1274 (as printed on it)"}}]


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

    work = tempfile.mkdtemp(prefix="garden-0438-")
    data = os.path.join(work, "data")
    shutil.copytree(os.path.join(ROOT, "data"), data, ignore=shutil.ignore_patterns("local"))
    run(["data", "load"], data)

    connection = sqlite3.connect(os.path.join(data, "local", "garden.sqlite"))
    reference = os.path.join(data, "crops", "crop_reference.json")

    added = []
    for item, path in zip(ORDER, record_paths):
        record = seed.read_record(path)
        vendor = record["vendor"]["name"]
        priced = connection.execute("SELECT 1 FROM seed_costs WHERE vendor = ? AND sku = ?",
                                    (vendor, item["catalog_number"])).fetchone()
        if priced:
            print("already in data/: %s from %s (%s)" % (item["name"], vendor, item["catalog_number"]))
            continue
        report = seed.apply_records(connection, [record], reference, name=item["name"], base=item["base"], today=None)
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

# 0438_outsidepride_winter_purslane.py: Outsidepride's Winter Purslane, a variety new to garden.
#
# ORDER
#   catalog_number: Outsidepride's item number (19096), kept as the SKU of both packet sizes.
#   name: the variety, under the crop it is (Claytonia), with Outsidepride's name for it as the cultivar.
#   base: the generic row its blanks are inherited from.
#   record: what the page showed on READ_ON, as `garden seed fetch` writes it, and the codes on @hesco's packet.
# main
#   A scratch copy of data/, the record applied there, codes given, and crops/ and seeds/ copied back.
