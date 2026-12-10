#!/usr/bin/env bash
# Acceptance for #147: Amazon pages parsed to $10.00, read from the "Under $10" menu (a #5 regression). Runs the real
# `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME, on the saved pages in
# seed_ingest_example/ (--html, --no-images): nothing is fetched. Never your own garden.
#   prove tests/acceptance/147_amazon_price.t      or   bash tests/acceptance/147_amazon_price.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
python=$(dirname "$GARDEN")/python3                 # the Python that runs this garden
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
code=$(g config paths | sed -n 's/^ *program (code) *//p')
examples="$code/seed_ingest_example"
price_of() {        # price_of ASIN: the price garden reads from the saved page
    g seed fetch --html "$examples/amazon-com-$1.html" --url "https://www.amazon.com/dp/${1^^}" --no-images \
        | sed -n 's/.*price option(s): \[.*, \([0-9.]*\))\]$/\1/p'
}

plan 6

is "$(price_of b07crsdh11) $(price_of b08l4ndsh3) $(price_of b08xpqxfjf)" "12.99 4.99 4.44" \
   "the three saved Amazon pages give \$12.99, \$4.99 and \$4.44, from the buy box's priceAmount"

printf '<html><head><title>Mizuna seeds</title></head><body><p>Shop Under $10</p><p>Get $60 off</p>
<p>Mizuna, 500 seeds</p></body></html>\n' > "$tmp/promotions.html"
promotions=$(g seed fetch --html "$tmp/promotions.html" --url https://shop.example/mizuna --no-images)
unlike "$promotions" "price option\(s\): \[\('.*', (10|60)\.0\)\]" "a navigation or promotion line (\"Under \$10\", \"Get \$60 off\") is never read as a price"
like "$promotions" "NOT found: .*price" "a page with no price leaves it blank and says so"

is "$("$python" -c 'import glob, json, sys
prices = [json.load(open(path))["offers"][0]["price_usd"] for path in sorted(glob.glob(sys.argv[1] + "/amazon-com-*.json"))]
print(prices)' "$examples")" "[12.99, 4.99, 4.44]" "the fixture records in seed_ingest_example/ are corrected"
like "$(cd "$code" && "$python" -m unittest tests.unit.test_seedpage 2>&1 | tail -1)" "^OK" "and tests.unit.test_seedpage checks the real prices"
is "$(grep -c '^TODO=' "$here/5_amazon_price.t")" 0 "tests/acceptance/5_amazon_price.t loses its TODO markers"
