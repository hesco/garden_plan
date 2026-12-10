#!/usr/bin/env bash
# Acceptance for #72 (garden shop: what the plan needs for best yield). Closed; tested as it behaves on master.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/72_shop.t      or   bash tests/acceptance/72_shop.t
# By hand: the report's Shopping list section after the Budget, with the estimates orange italic (#88).
# `garden init --bags-owned` is checked in 9_init.t.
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

plan 8

shop=$(g shop)
bag_costs=$(printf '%s\n' "$shop" | sed -n 's/^  [0-9]* gal .* \$\([0-9.]*\) *\$\([0-9.,]*\) .*/\2/p' | tr -d , | paste -sd+ | bc)
is "$bag_costs" "539.00" "the bag costs are \$539.00"
like "$shop" "^Soil: [0-9.]+ cu ft for the new bags \(\\\$591\.62\)" "plus soil for the new bags (\$591.62)"
like "$shop" "^Total with a researched price: \\\$1,278\.53$" "Total with a researched price is \$1,278.53, the same as the Budget"

g config set growing.bags_owned "5:12, 7:4" >/dev/null
owned=$(g shop)
like "$owned" "^  5 gal +13 +12 +1 " "with bags_owned 5:12, the 5 gal owned column shows 12 and to buy drops from 13 to 1"
like "$owned" "^  7 gal +5 +4 +1 " "and with 7:4, 7 gal drops from 5 to 1"

plants=$(printf '%s\n' "$shop" | sed -n '/^Plants to buy/,/^$/p')
seeds=$(printf '%s\n' "$shop" | sed -n '/^Seed /,/^$/p')
is "$(printf '%s\n' "$plants" | grep -cE "Asparagus crowns|Sweet potato \(slips|Seed potato|Tree collards") $(printf '%s\n' "$seeds" | grep -cE "Asparagus crowns|Sweet potato \(slips|Seed potato|Tree collards")" "4 0" \
   "crown, slip, tuber and cutting rows (asparagus, sweet potato, seed potato, tree collards) appear under Plants to buy, not under Seed"
like "$seeds" "Beets \(variety TBD\) .*no packet recorded for this variety" "anything without a price says so by name, never a guessed price"
like "$shop" "^Plus estimates: \\\$26\.24 for 5 TBD seed line" "TBD seed rows borrow a named variety's price, marked ~ estimate and totalled separately"
