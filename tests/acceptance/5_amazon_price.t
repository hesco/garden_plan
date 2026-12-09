#!/usr/bin/env bash
# Acceptance for #5 (Amazon prices). Closed, but its bug is still there: #147.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/5_amazon_price.t      or   bash tests/acceptance/5_amazon_price.t
# The price is in each page's buy box ("priceAmount"); "Under $10" is Amazon's department menu.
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
fetch() { g seed fetch --html "$examples/amazon-com-$1.html" --url "https://www.amazon.com/dp/$1" --no-images; }

plan 4

TODO="#147: Amazon prices come from the Under \$10 menu"
like "$(fetch b07crsdh11)" "price option\(s\): \[\('.*', 12\.99\)\]" "B07CRSDH11 is \$12.99, from the page, not \$10.00"
like "$(fetch b08l4ndsh3)" "price option\(s\): \[\('.*', 4\.99\)\]" "B08L4NDSH3 is \$4.99"
like "$(fetch b08xpqxfjf)" "price option\(s\): \[\('.*', 4\.44\)\]" "B08XPQXFJF is \$4.44"
TODO=""
like "$(fetch b07crsdh11)" "vendor: .*\(amazon\.com\)" "a marketplace page still gives its product (name it with --name)"
