#!/usr/bin/env bash
# Acceptance for #440: Gaea's Blessing's Giant Winter Spinach, from its website and its packet.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0440_giant_winter_spinach.t      or   bash tests/acceptance/0440_giant_winter_spinach.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
data="$code/data"
variety="Giant Winter Spinach"

plan 4

# depth, spacing, thin-to, days to germinate, days to harvest
row=$(grep -F ",$variety," "$data/crops/varieties.csv" | cut -d, -f4,8,9,11,12)
researched=$(grep -F "varieties,$variety," "$data/crops/provenance.csv" \
    | grep -E ",(planting_depth_in|spacing_in|thin_to_in|days_to_germinate|days_to_harvest),researched,\"?https://(www\.)?gaeasblessing\.com/" \
    | wc -l)
is "$row $researched" "0.5,1,5,14,45 5" \
   "Giant Winter Spinach's depth (0.5 in), spacing (1 in), thin-to (5 in), days to maturity (45) and days to germinate (14, from 7-21) are researched, from Gaea's Blessing's page and its packet"

vendor=$(grep -c "^Gaea's Blessing Seeds,https://gaeasblessing.com,gaeasblessing.com," "$data/seeds/vendors.csv")
price=$(grep -F ",$variety,Gaea's Blessing Seeds,GB-GWSOS," "$data/seeds/costs.csv" | cut -d, -f9)
packet=$(grep -c "lot 2026-223; packed for 2026-27" "$data/seeds/records/gaeasblessing-com-giant-winter-spinach-packet.json")
page=$(ls "$data"/seeds/records/gaeasblessing-com-gaeas-blessing-seeds-spinach-*.json | wc -l)
is "$vendor $price $packet $page" "1 5.99 1 1" \
   "Gaea's Blessing Seeds is a vendor at gaeasblessing.com, with its dated price (SKU GB-GWSOS, \$5.99), the page's record and the packet's record (lot, germination, packed-for season) in data/seeds/records/"

parsed=$(cd "$code" && python3 -m unittest tests.unit.test_seedpage.GaeasBlessingTest 2>&1 | tail -1)
is "$parsed" "OK" \
   "Gaea's Blessing's product page, saved in a browser, is a parser fixture (seed_ingest_example/), and garden's parser reads its price and its facts; the parser reads a \"Days to Sprout\" label as germination, never as days to maturity"

again=$(cd "$code" && python3 docs/dev/data_changes/0440_gaeas_blessing_giant_winter_spinach.py 2>&1 | tail -1)
like "$again" "added 0: nothing new" \
     "The data-change script, run again, changes nothing; the report builds as before (tests/acceptance_report.sh, by hand)"
