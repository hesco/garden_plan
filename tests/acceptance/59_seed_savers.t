#!/usr/bin/env bash
# Acceptance for #59 (Seed Savers Exchange page parses to an empty record). Reads saved pages offline (--html, --no-images): nothing is fetched.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/59_seed_savers.t      or   bash tests/acceptance/59_seed_savers.t
# The Seed Savers fixture is in seed_ingest_example/ (#75).
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
fixture="$here/../fixtures/garden_plan_2027.ods"
python=$(dirname "$GARDEN")/python3                 # the Python that runs this garden
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
g -y -q data import-ods "$fixture" >/dev/null
code=$(g config paths | sed -n 's/^ *program (code) *//p')

examples="$code/seed_ingest_example"
plan 5

printf "<html><head><title></title></head><body><div id='challenge'></div></body></html>" > "$tmp/challenge.html"
challenge=$(g seed fetch --html "$tmp/challenge.html" --url https://shop.example/mizuna --no-images; echo "exit $?")
like "$challenge" "^no product found on https://shop\.example/mizuna: .*challenge or placeholder page" \
     "a page with no product (a challenge or placeholder) is reported as no product on this page"
like "$challenge" "exit 1" "and not applied"
is "$(ls data/local/seed_ingest 2>/dev/null | grep -c .)" 0 "(no record is written for it)"

saved=$(g seed fetch --html "$examples/shop-seedsavers-org-mizuna-organic-asian-green.html" --url https://shop.seedsavers.org/mizuna-organic-asian-green --no-images)
like "$saved" "vendor: Seed Savers Exchange .* product: Mizuna Asian Green \(Organic\)" \
     "with the page saved from a browser, the name, price options and facts are read"
like "$saved" "2 price option\(s\): \[\('Packet 200 seeds', 4\.25\), \('Bulk 1/2oz', 9\.35\)\]" "(its price options)"
