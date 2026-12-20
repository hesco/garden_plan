"""#440: Gaea's Blessing's Giant Winter Spinach, from its website and its packet, into garden's shipped data.

    python3 docs/dev/data_changes/0440_gaeas_blessing_giant_winter_spinach.py   # from the repository's root

Giant Winter Spinach is a variety garden ships already, added from an Amazon listing of Gaea's Blessing Seeds that
said only "Full Sun": every other value was the generic spinach estimate. Gaea's Blessing's own page (saved by @hesco
on 2026-12-20) gives its price, days to maturity, depth, spacing and thin-to; the packet's back (photographed the same
day) gives days to sprout. This adds Gaea's Blessing Seeds as a vendor with its dated price, both records, and refreshes
the variety from them and the Amazon listing (`garden seed apply --update`), so those values become researched and the
rest stay marked as estimates. Running it again changes nothing.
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
READ_VIA = "the packet's back, photographed by @hesco and read by Claude; for #440"
PAGE_VIA = "page saved by @hesco in his browser, parsed by garden/seedpage.py; for #440"
EARLIER_RECORD = "amazon-com-b08l4ndsh3"

ORDER = [{'catalog_number': 'GB-GWSOS',
  'record_name': 'gaeasblessing-com-gaeas-blessing-seeds-spinach-seeds-3-0g-gi',
  'name': 'Giant Winter Spinach',
  'base': 'Spinach (variety TBD)',
  'record': {'source_url': 'https://gaeasblessing.com/products/gaeas-blessing-seeds-spinach-seeds-3-0g-giant-winter-spinach-non-gmo-seeds-with-easy-to-follow-planting-instructions-open-pollinated-heirloom-95-germination-rate',
             'retrieved': READ_ON,
             'retrieved_via': PAGE_VIA,
             'vendor': {'name': "Gaea's Blessing Seeds",
                        'domain': 'gaeasblessing.com',
                        'website': 'https://gaeasblessing.com'},
             'product': {'name': 'Spinach Seeds - Giant Winter Spinach - Spinacia oleracea',
                         'crop_guess': 'Spinach',
                         'cultivar_guess': 'Giant Winter'},
             'offers': [{'sku': 'GB-GWSOS',
                         'label': 'Spinach Seeds - Giant Winter Spinach - Spinacia oleracea',
                         'price_usd': 5.99,
                         'seed_count': None,
                         'weight_g': None,
                         'in_stock': True}],
             'facts': {'days_to_maturity': {'text': 'maturing in about 45 days', 'num': 45},
                       'planting_depth_in': {'text': 'Seed Depth: Plant seeds 1/2 inch deep', 'num': 0.5},
                       'thin_to_in': {'text': 'thin them to a final spacing of 4-6 inch', 'num': 5},
                       'row_spacing_in': {'text': 'rows that are 12 to 18 inches apart', 'num': 15},
                       'sun': {'text': 'full sun'},
                       'spacing_in': {'text': 'seeds about 1 inch apart', 'num': 1},
                       'latin_name': {'text': 'Spinacia oleracea'}},
             'found': ['days_to_maturity',
                       'planting_depth_in',
                       'thin_to_in',
                       'spacing_in',
                       'row_spacing_in',
                       'sun',
                       'latin_name'],
             'missing': ['days_to_germination',
                         'annual_perennial',
                         'frost_hardy',
                         'sowing_season',
                         'height',
                         'seeds_per_lb'],
             'images': []}},
 {'catalog_number': '9368143815662',
  'record_name': 'gaeasblessing-com-giant-winter-spinach-packet',
  'name': 'Giant Winter Spinach',
  'base': 'Spinach (variety TBD)',
  'record': {'source_url': 'https://www.gaeasblessing.com/',
             'retrieved': READ_ON,
             'retrieved_via': READ_VIA,
             'vendor': {'name': "Gaea's Blessing Seeds",
                        'domain': 'gaeasblessing.com',
                        'website': 'https://www.gaeasblessing.com'},
             'product': {'name': 'Giant Winter Spinach (Spinacia oleracea)',
                         'crop_guess': 'Spinach',
                         'cultivar_guess': 'Giant Winter'},
             'offers': [],
             'facts': {'latin_name': {'text': 'Spinacia oleracea (the packet)'},
                       'planting_depth_in': {'text': 'Depth (in) 1/2" (the packet)', 'num': 0.5},
                       'spacing_in': {'text': 'Spacing (in) 1" (the packet)', 'num': 1},
                       'days_to_germination': {'text': 'Days to Sprout 7-21 days (the packet)', 'num': 14},
                       'sun': {'text': 'Sun: Full (the packet)'},
                       'sowing_season': {'text': 'For fall crop sow in July-Aug; to overwinter, sow late Aug-Sept. '
                                                 'Requires cooler temperatures (below 65F to germinate); Temp (F) '
                                                 '45-65 (the packet)'}},
             'found': ['planting_depth_in', 'spacing_in', 'days_to_germination', 'sun', 'sowing_season',
                       'latin_name'],
             'missing': ['days_to_maturity', 'thin_to_in', 'row_spacing_in', 'annual_perennial', 'frost_hardy',
                         'height', 'seeds_per_lb'],
             'images': [],
             'packet_note': 'Germination 95%; lot 2026-223; packed for 2026-27; barcode 9 368143 815662; do not use '
                            'heat mats; bolts when days get hot and long (the packet)'}}]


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

    work = tempfile.mkdtemp(prefix="garden-0440-")
    data = os.path.join(work, "data")
    shutil.copytree(os.path.join(ROOT, "data"), data, ignore=shutil.ignore_patterns("local"))
    run(["data", "load"], data)

    connection = sqlite3.connect(os.path.join(data, "local", "garden.sqlite"))
    reference = os.path.join(data, "crops", "crop_reference.json")

    added = []
    website = ORDER[0]
    priced = connection.execute("SELECT 1 FROM seed_costs WHERE vendor = ? AND sku = ?",
                                (website["record"]["vendor"]["name"], website["catalog_number"])).fetchone()
    if priced:
        print("already in data/: %s from %s (%s)" % (website["name"], website["record"]["vendor"]["name"],
                                                    website["catalog_number"]))
    else:
        earlier = seed.read_record(os.path.join(ROOT, "data", "seeds", "records", EARLIER_RECORD + ".json"))

        # Its facts only: its price is in data/seeds/costs.csv already, as corrected there.
        earlier["offers"] = []

        records = [earlier] + [seed.read_record(path) for path in record_paths]
        report = seed.apply_records(connection, records, reference, name=website["name"], base=website["base"],
                                    update=True, today=None)
        added.append("%s (%s)" % (report.variety, website["catalog_number"]))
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

# 0440_gaeas_blessing_giant_winter_spinach.py: the packet's facts for a variety garden ships.
#
# ORDER
#   catalog_number: the website's SKU (GB-GWSOS); the packet's barcode, kept in its note.
#   name: the variety it belongs to.
#   base: the generic row the variety's other values come from.
#   record: what the page showed on READ_ON; what the packet's back says, each fact saying "(the packet)".
# EARLIER_RECORD
#   The Amazon listing the variety came from; applied again with the packet so --update keeps its "Full Sun".
#   Without its offers: its seed_costs row (4.99, corrected since) is left as it is.
# main
#   A scratch copy of data/, the three records applied there with update, codes given, crops/ and seeds/ copied back.
#   Already done when the website's price (GB-GWSOS) is in seed_costs.
