"""#436: Palm Beach Seed Company's Good King Henry (an Etsy listing, and its packet) into garden's shipped data.

    python3 docs/dev/data_changes/0436_palm_beach_good_king_henry.py   # from the repository's root

Good King Henry is a variety garden ships already (from an Amazon listing). This adds Palm Beach Seed Company as a
vendor of it, with its dated price and the record of where its values came from; the variety itself is left alone
(`garden seed apply` without --update). Running it again changes nothing.

The listing was read in @hesco's browser and run through garden's parser (garden/seedpage.py). The listing has no
growing facts; the packet's back does, photographed by @hesco on 2026-12-20, and those are added to the record, each
saying "(the packet)".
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
READ_VIA = "listing read in @hesco's browser, parsed by garden/seedpage.py; growing facts from the packet; for #436"

ORDER = [{'catalog_number': '832508819',
  'record_name': 'etsy-com-good-king-henry-seeds-chenopodium-bonus',
  'name': 'Good King Henry',
  'base': 'Good King Henry (variety TBD)',
  'record': {'source_url': 'https://www.etsy.com/listing/832508819/good-king-henry-seeds-chenopodium-bonus',
             'retrieved': READ_ON,
             'retrieved_via': READ_VIA,
             'vendor': {'name': 'Palm Beach Seed Company',
                        'domain': 'etsy.com',
                        'website': 'https://www.etsy.com/shop/PalmBeachSeedCompany'},
             'product': {'name': 'Good King Henry Seeds (Chenopodium bonus-henricus) Packet of 30 Seeds - Palm Beach '
                                 'Seed Company',
                         'crop_guess': 'Good King Henry  (Chenopodium bonus-henricus) Packet of 30',
                         'cultivar_guess': 'Palm Beach  Company'},
             'offers': [{'sku': '832508819',
                         'label': 'Good King Henry Seeds (Chenopodium bonus-henricus) Packet of 30 Seeds - Palm '
                                  'Beach Seed Company',
                         'price_usd': 11.99,
                         'seed_count': 30,
                         'weight_g': None,
                         'in_stock': True}],
             'facts': {'latin_name': {'text': 'Chenopodium bonus-henricus'},
                       'days_to_germination': {'text': 'Germinates in about 14-21 days (the packet)', 'num': 17.5},
                       'planting_depth_in': {'text': 'Sow seeds on the surface of the soil and press in firmly (the '
                                                     'packet)',
                                             'num': 0},
                       'sun': {'text': 'Prefers partial shade (the packet)'}},
             'found': ['days_to_germination', 'planting_depth_in', 'sun', 'latin_name'],
             'missing': ['days_to_maturity',
                         'thin_to_in',
                         'spacing_in',
                         'row_spacing_in',
                         'annual_perennial',
                         'frost_hardy',
                         'sowing_season',
                         'height',
                         'seeds_per_lb'],
             'images': [],
             'packet_note': 'Packed for 2027; 30 seeds; keep moist, not wet, at 75°F; can be difficult to germinate '
                            '(the packet)'}}]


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

    work = tempfile.mkdtemp(prefix="garden-0436-")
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

# 0436_palm_beach_good_king_henry.py: one vendor more for a variety garden ships.
#
# ORDER
#   catalog_number: the Etsy listing's number, kept as the vendor's SKU.
#   name: the variety it belongs to (marketplaces need it given: their titles are the sellers' own).
#   base: the generic row the variety's blanks came from, should the variety be new.
#   record: what the listing showed on READ_ON, as `garden seed fetch` writes it, with the packet's facts added.
# main
#   A scratch copy of data/, the record applied there (the vendor and its price), and crops/ and seeds/ copied back.
