#!/usr/bin/env bash
# Acceptance for #431: garden seed fetch reads Ferry-Morse product pages.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0431_ferrymorse_parser.t      or   bash tests/acceptance/0431_ferrymorse_parser.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
code=$(cd "$here/../.." && pwd)
page="$code/seed_ingest_example/ferrymorse-com-watermelon-sugar-baby-organic-seeds.html"
url="https://ferrymorse.com/products/watermelon-sugar-baby-organic-seeds"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN

plan 6

"$GARDEN" init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null 2>&1
cd "$tmp/g" || exit 1
"$GARDEN" seed fetch --html "$page" --url "$url" --no-images --out "$tmp/records" >/dev/null 2>&1
record="$tmp/records/ferrymorse-com-watermelon-sugar-baby-organic-seeds.json"
field() { python3 -c "import json, sys; r = json.load(open(sys.argv[1])); print(eval(sys.argv[2]))" "$record" "$1"; }

is "$(field 'r["facts"]["planting_depth_in"]["num"]')" "0.5" \
   "A Ferry-Morse page gives planting depth 0.5 in, from Planting Depth: 0.5\""

is "$(field 'r["product"]["crop_guess"] + " | " + r["product"]["cultivar_guess"]')" "Watermelon | Sugar Baby" \
   "The cultivar is Sugar Baby, without the packet size"

is "$(field 'r["offers"][0]["seed_count"]')" "12" \
   "Approximate Seed Count: 8 - 15 gives the offer a seed count (12)"

is "$(field '(r["facts"]["spacing_in"]["num"], r["facts"]["row_spacing_in"]["num"])')" "(60, 72)" \
   "5' apart in rows, keeping rows approximately 6' apart gives spacing 60 in and row spacing 72 in"

fixtures=$(cd "$code" && python3 -m unittest tests.unit.test_seedpage 2>&1 | tail -1)
is "$fixtures" "OK" \
   "Ferry-Morse is a supported vendor: a fixture in seed_ingest_example/ gives its record, and every earlier fixture still gives its own"

# By hand (the recipe): a rack packet whose number isn't on the site (7821) is added from the packet.
skip "by hand: a rack packet whose number isn't on the site (7821) can still be added from the packet"
