#!/usr/bin/env bash
# Acceptance for #440: Gaea's Blessing's Giant Winter Spinach, from its packet and its website.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0440_giant_winter_spinach.t      or   bash tests/acceptance/0440_giant_winter_spinach.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
data="$code/data"
variety="Giant Winter Spinach"

plan 4

row=$(grep -F ",$variety," "$data/crops/varieties.csv" | cut -d, -f4,8,11)
researched=$(grep -F "varieties,$variety," "$data/crops/provenance.csv" \
    | grep -E ",(planting_depth_in|spacing_in|days_to_germinate),researched,https://www.gaeasblessing.com/" \
    | wc -l)
is "$row $researched" "0.5,1,14 3" \
   "Giant Winter Spinach's depth (0.5 in), spacing (1 in) and days to germinate (14, from 7-21) are researched, from the packet, each saying so"

record="$data/seeds/records/gaeasblessing-com-giant-winter-spinach-packet.json"
vendor=$(grep -c "^Gaea's Blessing Seeds,https://www.gaeasblessing.com,gaeasblessing.com," "$data/seeds/vendors.csv")
like "$vendor $(tr '\n' ' ' < "$record")" '^1 .*Germination 95%; lot 2026-223; packed for 2026-27' \
     "Gaea's Blessing Seeds is a vendor at gaeasblessing.com, with the packet's record in data/seeds/records/ (lot, germination, packed-for season)"

TODO="#440 the product page is not read yet (auto mode held the browser read for @hesco's yes)"
ok 1 "Gaea's Blessing's product page, read in a browser and run through garden's parser, gives its price(s) and the facts it shows; the parser reads a \"Days to Sprout\" label as germination, never as days to maturity"
unset TODO

again=$(cd "$code" && python3 docs/dev/data_changes/0440_gaeas_blessing_giant_winter_spinach.py 2>&1 | tail -1)
like "$again" "added 0: nothing new" \
     "The data-change script, run again, changes nothing; the report builds as before (tests/acceptance_report.sh, by hand)"
