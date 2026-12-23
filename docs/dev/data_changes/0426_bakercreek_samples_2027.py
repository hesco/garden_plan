"""#426: the free samples Baker Creek sent with @hesco's 2027 order, into garden's shipped data, by catalog number.

    python3 docs/dev/data_changes/0426_bakercreek_samples_2027.py    # from the repository's root

Writes each product's record into data/seeds/records/, loads the shipped text into a scratch database, applies the
records as `garden seed apply` does (vendor, prices, variety; blanks inherited from the crop's generic row and marked
as estimates, rule 8), gives new rows their short codes, and dumps the text back over data/. A variety already in
data/ is left as it is, so running it again changes nothing.

The product pages can't be fetched from where this was written (no network to the vendors there). Each was read in
@hesco's own browser and the parts garden's parser reads were run through it (garden/seedpage.py), so each record is
what `garden seed fetch` gives for the page, read on the date given, with the page as its source. The parser doesn't
read Plant Spacing or Sun Requirement yet; those two are added from the page as #382 did.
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
READ_ON = "2026-12-20"
READ_VIA = "page read in @hesco's browser, parsed by garden/seedpage.py, for #426"

ORDER = [{'catalog_number': 'OR159',
  'record_name': 'rareseeds-com-bok-choy-hedou-tiny',
  'base': 'Bok choy (variety TBD)',
  'record': {'source_url': 'https://www.rareseeds.com/products/bok-choy-hedou-tiny',
             'retrieved': READ_ON,
             'retrieved_via': READ_VIA,
             'vendor': BAKER_CREEK,
             'product': {'name': 'Bok Choy Seeds, Hedou Tiny',
                         'crop_guess': 'Bok Choy',
                         'cultivar_guess': 'Hedou Tiny'},
             'offers': [{'sku': 'OR159',
                         'label': 'Bok Choy Seeds, Hedou Tiny',
                         'price_usd': 3.5,
                         'seed_count': 200,
                         'weight_g': None,
                         'in_stock': True}],
             'facts': {'days_to_maturity': {'text': 'Days to Maturity\n35–45', 'num': 40},
                       'days_to_germination': {'text': 'Days to Germinate\n10–14', 'num': 12},
                       'planting_depth_in': {'text': 'Planting Depth\n¼ in', 'num': 0.25},
                       'annual_perennial': {'text': 'Life Cycle\nAnnual', 'value': 'annual'},
                       'frost_hardy': {'text': 'Frost Hardy\nYes', 'value': 'yes'},
                       'latin_name': {'text': 'Brassica rapa subsp. chinensis'},
                       'spacing_in': {'text': 'Plant Spacing\n3 in.', 'num': 3.0},
                       'sun': {'text': '4–6 hr.'}},
             'found': ['days_to_maturity',
                       'days_to_germination',
                       'planting_depth_in',
                       'annual_perennial',
                       'frost_hardy',
                       'latin_name',
                       'spacing_in',
                       'sun'],
             'missing': ['thin_to_in', 'row_spacing_in', 'sowing_season', 'height', 'seeds_per_lb'],
             'images': ['https://www.rareseeds.com/cdn/shop/files/cld_693c473c978c4_OR159-Bok_Choy_Seeds_-_Hedou_Tiny_zyp2sy.jpg?v=1782402698&width=800',
                        'https://www.rareseeds.com/cdn/shop/files/bok-choy-hedou-tiny-lss-dsc_1497.jpg?v=1782402703&width=800',
                        'https://www.rareseeds.com/cdn/shop/files/oriental-greens-extra-dwarf-pak-choy-lss-dsc_8936.jpg?v=1782402709&width=800']}},
 {'catalog_number': 'TS173',
  'record_name': 'rareseeds-com-tomato-wooly-kate',
  'base': 'Tomato (indeterminate, variety TBD)',
  'record': {'source_url': 'https://www.rareseeds.com/products/tomato-wooly-kate',
             'retrieved': READ_ON,
             'retrieved_via': READ_VIA,
             'vendor': BAKER_CREEK,
             'product': {'name': 'Tomato Seeds, Wooly Kate Yellow',
                         'crop_guess': 'Tomato',
                         'cultivar_guess': 'Wooly Kate Yellow'},
             'offers': [{'sku': 'TS173',
                         'label': 'Tomato Seeds, Wooly Kate Yellow',
                         'price_usd': 3.5,
                         'seed_count': 25,
                         'weight_g': None,
                         'in_stock': True}],
             'facts': {'days_to_maturity': {'text': 'Days to Maturity\n75', 'num': 75},
                       'days_to_germination': {'text': 'Days to Germinate\n7–14', 'num': 10.5},
                       'planting_depth_in': {'text': 'Planting Depth\n⅛ in', 'num': 0.125},
                       'annual_perennial': {'text': 'Life Cycle\nAnnual', 'value': 'annual'},
                       'frost_hardy': {'text': 'Frost Hardy\nNo', 'value': 'no'},
                       'latin_name': {'text': 'Solanum lycopersicum'},
                       'spacing_in': {'text': 'Plant Spacing\n24 in.', 'num': 24.0},
                       'sun': {'text': '6–8 hr.'}},
             'found': ['days_to_maturity',
                       'days_to_germination',
                       'planting_depth_in',
                       'annual_perennial',
                       'frost_hardy',
                       'latin_name',
                       'spacing_in',
                       'sun'],
             'missing': ['thin_to_in', 'row_spacing_in', 'sowing_season', 'height', 'seeds_per_lb'],
             'images': ['https://www.rareseeds.com/cdn/shop/files/tomato_wooly_kate_yellow.jpg?v=1782406267&width=800',
                        'https://www.rareseeds.com/cdn/shop/files/tomato2-woolly-kate-yellow-lss-dsc_6455.jpg?v=1782406273&width=800',
                        'https://www.rareseeds.com/cdn/shop/files/tomato-woolly-kate-yellow-lss-dsc_6492.jpg?v=1782406278&width=800']}},
 {'catalog_number': 'OR181',
  'record_name': 'rareseeds-com-mizuna-seeds-benigoromo',
  'base': 'Mizuna Asian Green',
  'record': {'source_url': 'https://www.rareseeds.com/products/mizuna-seeds-benigoromo',
             'retrieved': READ_ON,
             'retrieved_via': READ_VIA,
             'vendor': BAKER_CREEK,
             'product': {'name': 'Mizuna Seeds, Benigoromo', 'crop_guess': 'Mizuna', 'cultivar_guess': 'Benigoromo'},
             'offers': [{'sku': 'OR181',
                         'label': 'Mizuna Seeds, Benigoromo',
                         'price_usd': 3.75,
                         'seed_count': 200,
                         'weight_g': None,
                         'in_stock': True}],
             'facts': {'days_to_maturity': {'text': 'Days to Maturity\n30–45', 'num': 37.5},
                       'days_to_germination': {'text': 'Days to Germinate\n3–7', 'num': 5},
                       'planting_depth_in': {'text': 'Planting Depth\n¼ in', 'num': 0.25},
                       'annual_perennial': {'text': 'Life Cycle\nAnnual', 'value': 'annual'},
                       'frost_hardy': {'text': 'Frost Hardy\nYes', 'value': 'yes'},
                       'latin_name': {'text': 'Brassica rapa subsp. nipposinica'},
                       'spacing_in': {'text': 'Plant Spacing\n6–8 in.', 'num': 7.0},
                       'sun': {'text': '4–6 hr.'}},
             'found': ['days_to_maturity',
                       'days_to_germination',
                       'planting_depth_in',
                       'annual_perennial',
                       'frost_hardy',
                       'latin_name',
                       'spacing_in',
                       'sun'],
             'missing': ['thin_to_in', 'row_spacing_in', 'sowing_season', 'height', 'seeds_per_lb'],
             'images': ['https://www.rareseeds.com/cdn/shop/files/mizuna_benigoromo.jpg?v=1782407139&width=800',
                        'https://www.rareseeds.com/cdn/shop/files/mizuna-red-with-miso-soup-nr--lss-dsc_1531.jpg?v=1782407145&width=800']}}]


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

    work = tempfile.mkdtemp(prefix="garden-0426-")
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

# 0426_bakercreek_samples_2027.py: Baker Creek's free samples into the shipped data, one ORDER entry per catalog number.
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
