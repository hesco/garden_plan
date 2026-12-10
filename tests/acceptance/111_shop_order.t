#!/usr/bin/env bash
# Acceptance for #111 (garden shop in the order you need things). Closed; tested as it behaves on master.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/111_shop_order.t      or   bash tests/acceptance/111_shop_order.t
# By hand: the report's Shopping list (#88) shows the same order.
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

plan 6

g shop > "$tmp/shop.txt"
in_order() {        # in_order SECTION DATE_WORD: "ok" when the section's lines go by date, then by name (or size)
    "$python" - "$tmp/shop.txt" "$1" "$2" <<'PY'
import re, sys
text, section, date_word = open(sys.argv[1]).read(), sys.argv[2], sys.argv[3]
block = text.split(section, 1)[1].split("\n\n", 1)[0].splitlines()[1:]
keys = []
for line in block:
    found = re.search(date_word + r" (\d{4}-\d\d-\d\d)", line) or re.search(r" (\d{4}-\d\d-\d\d)$", line)
    if not found:
        continue
    name = line[:48].strip()
    size = re.match(r"\s*(\d+) gal", line)
    keys.append((found.group(1), int(size.group(1)) if size else 0, name))
print("ok" if keys and keys == sorted(keys) else "out of order: %s" % keys)
PY
}
is "$(in_order 'Bags (' 'first needed')" ok "bags: in order of first needed; the same day by size"
is "$(in_order 'Seed (' 'first sown')" ok "seed: in order of first sown; the same day by name"
is "$(sed -n '/^Seed (/,/^$/p' "$tmp/shop.txt" | sed -n '2,7p' | cut -c3-30 | sed 's/ *$//; s/ (variety TBD)//')" "Beets
Claytonia / miner's lettuce
Daikon
Mustard greens
Tatsoi
Alpine strawberry 'Regina'" "(Beets, Claytonia, Daikon, Mustard greens, Tatsoi on 2026-11-28, then Alpine strawberry 'Regina' on 2027-01-09)"
is "$(in_order 'Plants to buy' 'needed by')" ok "plants to buy: in order of needed by; the same day by name"
like "$(grep -E '^(Total|Plus)' "$tmp/shop.txt" | tr '\n' ' ')" "1,278\.53.*26\.24" "the totals do not change (\$1,278.53 priced, \$26.24 estimates)"
like "$(cd "$code" && "$python" -m unittest tests.unit.test_shopping 2>&1 | tail -1)" "^OK" \
     "a line with no date comes last; the order comes from the model's shopping_list() (tests.unit.test_shopping)"
