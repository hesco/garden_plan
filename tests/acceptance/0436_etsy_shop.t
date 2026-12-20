#!/usr/bin/env bash
# Acceptance for #436: Etsy listings, with the shop as vendor (Palm Beach Seed Company's Good King Henry).
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0436_etsy_shop.t      or   bash tests/acceptance/0436_etsy_shop.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
code=$(cd "$here/../.." && pwd)
page="$code/seed_ingest_example/etsy-com-good-king-henry-seeds-chenopodium-bonus.html"
url="https://www.etsy.com/listing/832508819/good-king-henry-seeds-chenopodium-bonus"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN

plan 5

"$GARDEN" init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null 2>&1
cd "$tmp/g" || exit 1
"$GARDEN" seed fetch --html "$page" --url "$url" --no-images --out "$tmp/records" >/dev/null 2>&1
record="$tmp/records/etsy-com-good-king-henry-seeds-chenopodium-bonus.json"
field() { python3 -c "import json, sys; r = json.load(open(sys.argv[1])); print(eval(sys.argv[2]))" "$record" "$1"; }

is "$(field 'r["vendor"]["name"] + " | " + r["vendor"]["website"]')" \
   "Palm Beach Seed Company | https://www.etsy.com/shop/PalmBeachSeedCompany" \
   "An Etsy listing's vendor is the shop named in its title (... - Palm Beach Seed Company - Etsy), with the shop's page as its website"

is "$(field 'r["facts"]["latin_name"]["text"]')" "Chenopodium bonus-henricus" \
   "A Latin name in the product's name, in parentheses, is the record's Latin name"

is "$(field '(r["offers"][0]["seed_count"], r["offers"][0]["price_usd"])')" "(30, 11.99)" \
   "The seed count (30) and price (\$11.99) come from the listing; the variety name is still given with --name, as for every marketplace"

without_name=$("$GARDEN" seed apply "$record" --yes 2>&1)
like "$without_name" "Pass --name" "... and applying it without --name asks for one"

fixtures=$(cd "$code" && python3 -m unittest tests.unit.test_seedpage 2>&1 | tail -1)
is "$fixtures" "OK" \
   "A fixture in seed_ingest_example/ gives its record, and every earlier fixture still gives its own"
