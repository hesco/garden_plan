"""#440: Gaea's Blessing's Giant Winter Spinach, from its packet, into garden's shipped data.

    python3 docs/dev/data_changes/0440_gaeas_blessing_giant_winter_spinach.py   # from the repository's root

Giant Winter Spinach is a variety garden ships already, added from an Amazon listing of Gaea's Blessing Seeds that
said only "Full Sun": every other value was the generic spinach estimate. The packet's back (photographed by @hesco on
2026-12-20) gives depth, spacing, days to sprout and sun. This adds Gaea's Blessing Seeds as a vendor, the packet's
record, and refreshes the variety from both records (`garden seed apply --update`), so those values become researched
and the rest stay marked as estimates. Running it again changes nothing.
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
EARLIER_RECORD = "amazon-com-b08l4ndsh3"

ORDER = [{'catalog_number': '9368143815662',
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
    for item, path in zip(ORDER, record_paths):
        record = seed.read_record(path)
        vendor = record["vendor"]["name"]
        priced = connection.execute("SELECT 1 FROM seed_vendors WHERE vendor = ?", (vendor,)).fetchone()
        if priced:
            print("already in data/: %s from %s (%s)" % (item["name"], vendor, item["catalog_number"]))
            continue
        earlier = seed.read_record(os.path.join(ROOT, "data", "seeds", "records", EARLIER_RECORD + ".json"))

        # Its facts only: its price is in data/seeds/costs.csv already, as corrected there.
        earlier["offers"] = []
        report = seed.apply_records(connection, [earlier, record], reference, name=item["name"], base=item["base"],
                                    update=True, today=None)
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

# 0440_gaeas_blessing_giant_winter_spinach.py: the packet's facts for a variety garden ships.
#
# ORDER
#   catalog_number: the packet's barcode, kept in its note (the packet gives no price, so no seed_costs row yet).
#   name: the variety it belongs to.
#   base: the generic row the variety's other values come from.
#   record: what the packet's back says, as `garden seed fetch` writes a record, each fact saying "(the packet)".
# EARLIER_RECORD
#   The Amazon listing the variety came from; applied again with the packet so --update keeps its "Full Sun".
#   Without its offers: its seed_costs row (4.99, corrected since) is left as it is.
# main
#   A scratch copy of data/, both records applied there with update, codes given, crops/ and seeds/ copied back.
#   Already done when Gaea's Blessing Seeds is a vendor.
