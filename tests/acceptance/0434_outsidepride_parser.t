#!/usr/bin/env bash
# Acceptance for #434: garden seed fetch reads Outsidepride product pages.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0434_outsidepride_parser.t      or   bash tests/acceptance/0434_outsidepride_parser.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
code=$(cd "$here/../.." && pwd)
page="$code/seed_ingest_example/outsidepride-com-purslane-golden-html.html"
url="https://www.outsidepride.com/seed/herb-seed/purslane/purslane-golden.html"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN

plan 5

"$GARDEN" init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null 2>&1
cd "$tmp/g" || exit 1
"$GARDEN" seed fetch --html "$page" --url "$url" --no-images --out "$tmp/records" >/dev/null 2>&1
record="$tmp/records/outsidepride-com-purslane-golden-html.json"
field() { python3 -c "import json, sys; r = json.load(open(sys.argv[1])); f = r['facts']; print(eval(sys.argv[2]))" "$record" "$1"; }

is "$(field '[(o["seed_count"], o["price_usd"]) for o in r["offers"]]')" "[(5000, 4.99), (10000, 8.99)]" \
   "An Outsidepride page gives one offer per size, with its seed count and price: 5000 seeds at \$4.99, 10000 at \$8.99"

is "$(field '(f["days_to_germination"]["num"], "days_to_maturity" in f)')" "(17.5, False)" \
   "Days to germination 17.5 from AVERAGE GERM TIME 14 - 21 days, and that line isn't taken as the days to maturity"

is "$(field '(f["annual_perennial"]["value"], f["spacing_in"]["num"], f["planting_depth_in"]["num"], f["latin_name"]["text"], f["indoor_lead_days"]["num"])')" \
   "('annual', 10.5, 0, 'Portulaca oleracea sativa', 28)" \
   "Life cycle annual, spacing 10.5 in, depth 0 (surface sown), Latin name Portulaca oleracea sativa, indoor lead 28 days"

fixtures=$(cd "$code" && python3 -m unittest tests.unit.test_seedpage 2>&1 | tail -1)
is "$fixtures" "OK" \
   "Outsidepride is a supported vendor: a fixture in seed_ingest_example/ gives its record, and every earlier fixture still gives its own"

bc=$(cd "$code" && python3 -c "import json; r = json.load(open('seed_ingest_example/rareseeds-com-rosemary-rosy.json')); print(r['facts']['spacing_in']['num'], r['facts']['planting_depth_in']['num'])")
is "$bc" "21 0" \
   "Baker Creek's Plant Spacing and Depth: Surface sow are read too (they were missed; #382 and #426 added spacing by hand)"
