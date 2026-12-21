#!/usr/bin/env bash
# Acceptance for #450: dragon fruit and passion fruit, from Gaea's Blessing; the parser reads ProductGroups.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0450_tropical_fruit.t      or   bash tests/acceptance/0450_tropical_fruit.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
code=$(cd "$here/../.." && pwd)
data="$code/data"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

plan 7

unit() {
    (cd "$code" && python3 -m unittest "tests.unit.test_seedpage.GaeasBlessingFruitTest.$1" 2>&1 | tail -1)
}

is "$(unit test_a_product_groups_variants_are_its_offers)" "OK" \
   "The seed parser reads a schema.org ProductGroup (Shopify's newer themes) as one product whose variants are its offers, each with its SKU: dragon fruit's Red (GB-DRGNR) and White (GB-DRGNW), \$5.99 each"

facts="$(unit test_dragon_fruit_facts) $(unit test_passion_fruit_facts)"
lead=$(grep -c '"indoor_lead_days"' "$code"/seed_ingest_example/rareseeds-com-{brussels-sprout-long-island-improved,cabbage-sapporo-giant-4,rosemary-rosy}.json | grep -c ":1$")
is "$facts $lead" "OK OK 3" \
   "It reads 'Seedlings should emerge in 14-30 days' (germination), 'Start seeds indoors 6-8 weeks before your last expected frost date' (indoor lead), 'Sprinkle them on the surface ... do not cover them' (surface sowing), and the Latin name last in each product's name; Baker Creek pages that say 'last expected frost' get their indoor lead too"

fixtures=$(ls "$code"/seed_ingest_example/gaeasblessing-com-{dragonfruit,passion-fruit}.{html,json} 2>/dev/null | wc -l)
is "$fixtures" "4" \
   "Both pages are parser fixtures in seed_ingest_example/"

crops=$(grep -E "^[0-9]+,(Dragon|Passion) fruit \(variety TBD\),perennial," "$data/crops/varieties.csv" | cut -d, -f2,5,6,10,17 | tr '\n' ' ')
researched=$(grep -E "varieties,(Dragon|Passion) fruit \(variety TBD\),annual_perennial,researched,https://ask.ifas.ufl.edu/" "$data/crops/provenance.csv" | wc -l)
estimated=$(grep -E "varieties,(Dragon|Passion) fruit \(variety TBD\),[a-z_F]+,estimated," "$data/crops/provenance.csv" | wc -l)
like "$crops $researched $estimated" "^Dragon fruit \(variety TBD\),15,20,1,32 Passion fruit \(variety TBD\),15,25,1,32  2 [34][0-9]$" \
     "garden ships two new crops, Dragon fruit (variety TBD) and Passion fruit (variety TBD): perennial, one plant to a 15–25 gallon bag, frost-tender, with sourced values marked researched and the rest estimates (rule 8)"

export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/home/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN
mkdir -p "$HOME"
"$GARDEN" init "$tmp/g" --non-interactive --no-default --no-link --year 2027 --last-spring-frost 03-20 --first-fall-frost 11-15 >/dev/null 2>&1
cd "$tmp/g" || exit 1
"$GARDEN" plant enable "Passion fruit (Passiflora edulis)" --bags 1 >/dev/null 2>&1
dates=$("$GARDEN" plant list --dates 2>&1 | grep "^Passion fruit" | cut -d, -f2,8,9 | tr '\n' ' ')
is "$dates" "start indoors,2027-02-27, transplant,2027-04-17,2027-04-17 " \
   "Each crop has a planting window: seed started indoors, starts moved into the bag four weeks after the last spring frost (nights above 60 °F)"

prices=$(grep -E ",(Dragon fruit \(Selenicereus undatus\)|Passion fruit \(Passiflora edulis\)),Gaea's Blessing Seeds," "$data/seeds/costs.csv" | cut -d, -f2,5,9 | tr '\n' ' ')
is "$prices" "2026-12-20,GB-DRGNR,5.99 2026-12-20,GB-DRGNW,5.99 2026-12-20,GB-PASSIONFRUIT,5.99 " \
   "Gaea's Blessing's two varieties are applied over those crops, with their dated prices"

again=$(cd "$code" && python3 docs/dev/data_changes/0450_gaeas_blessing_tropical_fruit.py 2>&1 | tail -1)
like "$again" "added 0: nothing new" \
     "The data-change script, run again, changes nothing; the report builds as before"
# The report half of the last box is tests/acceptance_report.sh, run by hand: it rebuilds the 2027 fixture's report.
