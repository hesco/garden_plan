"""#450: dragon fruit and passion fruit, two crops new to garden, and Gaea's Blessing's seed of each.

    python3 docs/dev/data_changes/0450_gaeas_blessing_tropical_fruit.py   # from the repository's root

Adds two generic crops, Dragon fruit (variety TBD) and Passion fruit (variety TBD), with their planting windows in
data/templates/planting_templates.csv: seed started indoors, starts moved into the bag four weeks after the last spring
frost, when nights stay above 60 F; both are frost-tender and come indoors before the first frost in zone 8b. Values
from UF/IFAS are researched; the rest are estimates (rule 8). Then Gaea's Blessing's two product pages, read in
@hesco's browser on READ_ON, are applied over those crops as `garden seed apply` does. Running it again changes
nothing.
"""
import csv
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
READ_VIA = "page read in @hesco's browser, parsed by garden/seedpage.py; for #450"
TEMPLATES = os.path.join(ROOT, "data", "templates", "planting_templates.csv")

IFAS_PITAYA = "https://ask.ifas.ufl.edu/publication/HS303"
IFAS_PASSION_FRUIT = "https://ask.ifas.ufl.edu/publication/HS1406"
IFAS_PASSION_FRUIT_ZONES = "https://ask.ifas.ufl.edu/publication/FP456"

CROPS = [
    {"variety": "Dragon fruit (variety TBD)",
     "values": {"annual_perennial": "perennial", "planting_depth_in": 0, "bag_size_min_gal": 15,
                "bag_size_preferred_gal": 20, "root_depth_in": 12, "spacing_in": 24, "thin_to_in": 24,
                "plants_per_bag": 1, "days_to_germinate": 22, "days_to_harvest": 2120, "harvest_window_days": 120,
                "indoor_lead_days": 70, "winter_slowdown_applies": "no", "harvest_type": "cut-and-come-again",
                "cold_hardy_to_F": 32, "bolt_risk_temp_F": "n/a", "heat_tolerance_F": 100,
                "sun_hours_needed": "6-8", "sun_fit_6hr": "marginal", "needs_push_into_sun": "yes",
                "est_yield_lb_per_plant": 5, "food_crop": "yes",
                "date_confidence": "UF/IFAS HS1068 (HS303); other fields estimated"},
     "researched": {"annual_perennial": IFAS_PITAYA, "cold_hardy_to_F": IFAS_PITAYA}},
    {"variety": "Passion fruit (variety TBD)",
     "values": {"annual_perennial": "perennial", "planting_depth_in": 0.375, "bag_size_min_gal": 15,
                "bag_size_preferred_gal": 25, "root_depth_in": 18, "spacing_in": 36, "thin_to_in": 36,
                "plants_per_bag": 1, "days_to_germinate": 30, "days_to_harvest": 105, "harvest_window_days": 90,
                "indoor_lead_days": 49, "winter_slowdown_applies": "no", "harvest_type": "cut-and-come-again",
                "cold_hardy_to_F": 32, "bolt_risk_temp_F": "n/a", "heat_tolerance_F": 90,
                "sun_hours_needed": "6-8", "sun_fit_6hr": "marginal", "needs_push_into_sun": "yes",
                "est_yield_lb_per_plant": 5, "food_crop": "yes",
                "date_confidence": "UF/IFAS HS1406, FP456; other fields estimated"},
     "researched": {"annual_perennial": IFAS_PASSION_FRUIT}},
]

WINDOWS = [
    ("2800", "Dragon fruit (variety TBD)", "seed", "start indoors", "dragonfruit|LSF27|28|transplant", "70",
     "Surface-sow (needs light), keep at 70-85 F and humid; slow. One plant to a 15-20 gallon bag with a sturdy "
     "trellis; frost-tender: bring the bag indoors before the first fall frost. Fruit takes years from seed. "
     "Indoor seed start (tray, not a bag). Paired with its 'starts' row."),
    ("2810", "Dragon fruit (variety TBD)", "starts", "transplant", "dragonfruit|LSF27|28|transplant", "70",
     "Move into the bag when nights stay above 60 F. Frost-tender: bring the bag indoors before the first fall "
     "frost."),
    ("2820", "Passion fruit (variety TBD)", "seed", "start indoors", "passionfruit|LSF27|28|transplant", "49",
     "Hard seed coat: nick it and soak 24-48 hours; keep at 75-85 F; germination can take weeks to months. One "
     "plant to a large bag with a trellis. Indoor seed start (tray, not a bag). Paired with its 'starts' row."),
    ("2830", "Passion fruit (variety TBD)", "starts", "transplant", "passionfruit|LSF27|28|transplant", "49",
     "Move into the bag when nights stay above 60 F. Frost-tender: bring the bag indoors before the first fall "
     "frost; a vine is productive for about three to four years."),
]

ORDER = [{'record_name': 'gaeasblessing-com-gaeas-blessing-dragonfruit-seeds-pitaya-he',
  'name': 'Dragon fruit (Selenicereus undatus)',
  'base': 'Dragon fruit (variety TBD)',
  'record': {'source_url': 'https://gaeasblessing.com/products/gaeas-blessing-dragonfruit-seeds-pitaya-heirloom-non-gmo-seeds-with-planting-instructions-untreated-open-pollinated-red',
             'retrieved': READ_ON,
             'retrieved_via': READ_VIA,
             'vendor': {'name': "Gaea's Blessing Seeds",
                        'domain': 'gaeasblessing.com',
                        'website': 'https://gaeasblessing.com'},
             'product': {'name': 'Dragonfruit Seeds - Pitaya - Selenicereus undatus',
                         'crop_guess': 'Dragonfruit',
                         'cultivar_guess': 'Pitaya'},
             'offers': [{'sku': 'GB-DRGNR',
                         'label': 'Dragonfruit Seeds - Pitaya - Selenicereus undatus - Red',
                         'price_usd': 5.99,
                         'seed_count': None,
                         'weight_g': None,
                         'in_stock': True},
                        {'sku': 'GB-DRGNW',
                         'label': 'Dragonfruit Seeds - Pitaya - Selenicereus undatus - White',
                         'price_usd': 5.99,
                         'seed_count': None,
                         'weight_g': None,
                         'in_stock': True}],
             'facts': {'days_to_germination': {'text': 'Seedlings should emerge in 14-30 days', 'num': 22},
                       'planting_depth_in': {'text': 'Sprinkle them on the surface of the soil. Gently press them '
                                                     'down to ensure good ',
                                             'num': 0},
                       'sun': {'text': 'full sun'},
                       'latin_name': {'text': 'Selenicereus undatus'}},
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
             'images': []}},
 {'record_name': 'gaeasblessing-com-gaeas-blessing-seeds-passion-fruit-seeds-h',
  'name': 'Passion fruit (Passiflora edulis)',
  'base': 'Passion fruit (variety TBD)',
  'record': {'source_url': 'https://gaeasblessing.com/products/gaeas-blessing-seeds-passion-fruit-seeds-heirloom-non-gmo-seeds-with-easy-to-follow-instructions-passiflora-edulis-90-germination-rate',
             'retrieved': READ_ON,
             'retrieved_via': READ_VIA,
             'vendor': {'name': "Gaea's Blessing Seeds",
                        'domain': 'gaeasblessing.com',
                        'website': 'https://gaeasblessing.com'},
             'product': {'name': 'Passion Fruit Seeds - Passiflora edulis',
                         'crop_guess': 'Passion Fruit',
                         'cultivar_guess': ''},
             'offers': [{'sku': 'GB-PASSIONFRUIT',
                         'label': 'Passion Fruit Seeds - Passiflora edulis',
                         'price_usd': 5.99,
                         'seed_count': None,
                         'weight_g': None,
                         'in_stock': True}],
             'facts': {'days_to_maturity': {'text': '90-120 days to maturity', 'num': 105},
                       'planting_depth_in': {'text': 'Sow seeds about 1/4 to 1/2 inch deep', 'num': 0.375},
                       'spacing_in': {'text': 'Space plants 10-12 feet apart', 'num': 132},
                       'sun': {'text': 'full sun'},
                       'indoor_lead_days': {'text': 'Start seeds indoors 6-8 weeks before the last expected frost',
                                            'num': 49},
                       'latin_name': {'text': 'Passiflora edulis'}},
             'found': ['days_to_maturity', 'planting_depth_in', 'spacing_in', 'sun', 'latin_name'],
             'missing': ['days_to_germination',
                         'thin_to_in',
                         'row_spacing_in',
                         'annual_perennial',
                         'frost_hardy',
                         'sowing_season',
                         'height',
                         'seeds_per_lb'],
             'images': []}}]


def add_windows():
    """The crops' template rows in data/templates/planting_templates.csv; rows already there are left as they are."""
    with open(TEMPLATES, encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        columns = reader.fieldnames
        rows = list(reader)

    present = {row["species_variety"] for row in rows}
    added = 0
    for ord_value, crop, kind, row_type, planting_id, indoor_lead, notes in WINDOWS:
        species_variety = "%s — %s" % (crop, kind)
        if species_variety in present:
            continue
        anchor, offset = planting_id.split("|")[1:3]
        rows.append({"ord": ord_value, "crop": crop, "species_variety": species_variety, "row_type": row_type,
                     "planting_number": "1", "planting_id": planting_id, "succession_interval_days": "",
                     "start_method": "transplant", "anchor": anchor, "offset_days": offset, "notes": notes,
                     "days_to_harvest_override": "", "harvest_window_days_override": "",
                     "indoor_lead_days_override": indoor_lead})
        added += 1

    if added:
        rows.sort(key=lambda row: int(row["ord"]))
        with open(TEMPLATES, "w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=columns, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    return added


def add_crop(connection, crop):
    """A generic crop's varieties row and the provenance of each value; False when it's there already."""
    if connection.execute("SELECT 1 FROM varieties WHERE variety = ?", (crop["variety"],)).fetchone():
        return False

    values = crop["values"]
    columns = ["variety"] + list(values)
    ord_value = seed.next_ord(connection, "varieties")
    connection.execute("INSERT INTO varieties (ord, %s) VALUES (?, %s)"
                       % (", ".join('"%s"' % column for column in columns), ", ".join("?" for _ in columns)),
                       [ord_value, crop["variety"]] + list(values.values()))

    for column in values:
        if column == "date_confidence":
            continue
        source = crop["researched"].get(column)
        connection.execute("INSERT INTO provenance (table_name, key, \"column\", provenance, source) "
                           "VALUES ('varieties', ?, ?, ?, ?)",
                           (crop["variety"], column, "researched" if source else "estimated",
                            source or "estimate for zone 8b grow bags, #450"))
    return True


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
    windows_added = add_windows()
    record_paths = write_records()

    work = tempfile.mkdtemp(prefix="garden-0450-")
    data = os.path.join(work, "data")
    shutil.copytree(os.path.join(ROOT, "data"), data, ignore=shutil.ignore_patterns("local"))
    run(["data", "load"], data)

    connection = sqlite3.connect(os.path.join(data, "local", "garden.sqlite"))
    reference = os.path.join(data, "crops", "crop_reference.json")

    added = []
    for crop in CROPS:
        if add_crop(connection, crop):
            added.append(crop["variety"])

    for item, path in zip(ORDER, record_paths):
        if connection.execute("SELECT 1 FROM varieties WHERE variety = ?", (item["name"],)).fetchone():
            continue
        report = seed.apply_records(connection, [seed.read_record(path)], reference, name=item["name"],
                                    base=item["base"], today=None)
        added.append(report.variety)
        for warning in report.warnings:
            print("  warning: %s" % warning)
    connection.commit()
    connection.close()

    if added or windows_added:
        run(["data", "codes", "--assign", "--system"], data)
        run(["data", "dump"], data)
        for folder in ("crops", "seeds"):
            shutil.rmtree(os.path.join(ROOT, "data", folder))
            shutil.copytree(os.path.join(data, folder), os.path.join(ROOT, "data", folder))
        shutil.copy(os.path.join(data, "manifest.json"), os.path.join(ROOT, "data", "manifest.json"))
    shutil.rmtree(work)
    print("added %d: %s" % (len(added) + windows_added, "; ".join(added + ["%d window rows" % windows_added]
                                                                   if windows_added else added) or "nothing new"))


if __name__ == "__main__":
    main()

# 0450_gaeas_blessing_tropical_fruit.py: two crops new to garden, and Gaea's Blessing's seed of each.
#
# CROPS
#   The generic rows. researched names the UF/IFAS page each sourced value comes from; every other value is an
#   estimate for zone 8b grow bags. Dragon fruit's days_to_harvest (2120) is about six years from the bag: fruit
#   takes 5-7 years from seed, as Gaea's Blessing's page says, so it lies beyond a one-year plan.
# WINDOWS
#   A seed row (start indoors) and a starts row (transplant) per crop, paired by planting_id: four weeks after the
#   last spring frost, as alpine strawberry's are paired.
# ORDER
#   Gaea's Blessing's two pages as `garden seed fetch` writes them: dragon fruit's Red and White variants are one
#   variety's two prices.
# main
#   The windows into data/templates, then a scratch copy of data/: the crops added, the records applied over them,
#   codes given, crops/ and seeds/ copied back. Each step is skipped when its rows are there.
