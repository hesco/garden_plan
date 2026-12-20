#!/usr/bin/env bash
# Acceptance for #438: Outsidepride's Winter Purslane (Claytonia perfoliata) in garden's shipped data.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0438_winter_purslane.t      or   bash tests/acceptance/0438_winter_purslane.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
code=$(cd "$here/../.." && pwd)
data="$code/data"
variety="Claytonia 'Winter Purslane'"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

plan 4

code_line=$(grep -cF ",$variety" "$data/crops/codes.csv")
costs=$(grep -F ",$variety,Outsidepride,19096," "$data/seeds/costs.csv" | cut -d, -f7,9 | tr '\n' ' ')
is "$code_line $costs" "1 5000,4.99 10000,8.99 " \
   "Claytonia 'Winter Purslane' is a variety in data/crops with a short code, and Outsidepride's dated prices in data/seeds/costs.csv under item 19096: 5000 seeds at \$4.99, 10000 at \$8.99"

record="$data/seeds/records/outsidepride-com-purslane-winter-html.json"
like "$(tr '\n' ' ' < "$record")" '"retrieved": "2026-12-20".*"packet_note": "@hesco.s packet: LOC 485, F1274' \
     "Its record in data/seeds/records/ says what the page showed and when, and the packet's codes (LOC 485, F1274)"

inherited=$(grep -F "varieties,$variety," "$data/crops/provenance.csv" | grep -c "inherited from \"Claytonia / miner's lettuce\"\|inherited from 'Claytonia / miner's lettuce'")
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN
"$GARDEN" init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null 2>&1
windows=$(cd "$tmp/g" && "$GARDEN" plant templates "$variety" 2>&1 | grep -c "claytonia|")
ok $([ "$inherited" -gt 0 ] && [ "$windows" -ge 4 ]; echo $?) \
   "Its blanks are inherited from Claytonia / miner's lettuce and marked as estimates (rule 8); it gets the claytonia planting windows"

again=$(cd "$code" && python3 docs/dev/data_changes/0438_outsidepride_winter_purslane.py 2>&1 | tail -1)
like "$again" "added 0: nothing new" \
     "Running the data-change script again changes nothing; the report builds as before (tests/acceptance_report.sh, by hand)"
