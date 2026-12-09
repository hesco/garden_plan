#!/usr/bin/env bash
# Acceptance for #7 (growing units: bags, square feet, row feet), step 1 (PR #107). Runs the real `garden` command
# (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/7_units.t      or   bash tests/acceptance/7_units.t
# By hand: in `garden report build`, a square-foot planting's variety page counts plants by area, holds no bag soil, and
# doesn't count as bags in use on the Budget page. Spaces, capacity and protection are #98's and #99's.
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
kale="Kale 'Dwarf Siberian'"
calculated() {      # calculated PLANTING_ID: spacing_in, qty_to_plant, est_yield_lb_per_plant, est_total_yield_lb
    g data dump -q >/dev/null
    "$python" - data/local/calculated/plantings.csv "$1" <<'PY'
import csv, sys
for row in csv.DictReader(open(sys.argv[1])):
    if row["planting_id"] == sys.argv[2]:
        print(row["spacing_in"], row["qty_to_plant"], row["est_yield_lb_per_plant"], row["est_total_yield_lb"])
PY
}

plan 9

# Rule 2: with every row a bag, nothing moves.
like "$(g plant list --variety "Beets (variety TBD)" | sed -n 2p)" ",2,bag," "the fixture's plantings are bags after the migration"
is "$(g shop | sed -n 's/.*Total with a researched price: //p')" '$1,278.53' "garden shop's total is unchanged (\$1,278.53, as on master)"
like "$(cd "$code" && "$python" -m unittest tests.unit.test_model tests.unit.test_units 2>&1 | tail -1)" "^OK" \
     "every calculated value still matches the fixture (tests.unit.test_model)"

# An old plantings text, before the unit and space columns, still loads: amount = bags, unit = bag.
g data dump -q >/dev/null
"$python" - data/local/plan/plantings.csv <<'PY'
import csv, sys
path = sys.argv[1]
rows = list(csv.DictReader(open(path)))
columns = [name for name in rows[0] if name not in ("unit", "space")]
with open(path, "w", newline="") as text:
    writer = csv.DictWriter(text, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
PY
like "$(head -1 data/local/plan/plantings.csv)" "bags_to_plant" "(an old plantings.csv, with bags_to_plant and no unit column)"
g -y -q data load >/dev/null
like "$(g plant list --variety "Beets (variety TBD)" | sed -n 2p)" ",2,bag," "still loads: amount = bags, unit = bag"

# A square-foot planting: 8 x 144 / spacing² plants, in a square grid (in-row spacing both ways) until #99.
like "$(g plant enable "$kale" --amount 8 --unit sq_ft -y)" "Adding 1 row\(s\) \(8 sq ft each" "plant enable --amount 8 --unit sq_ft"
read -r spacing plants per_plant total <<<"$(calculated "kaledwarfsiberian|NOW26|0|transplant")"
is "$plants" "$((8 * 144 / (spacing * spacing)))" "gives 8 x 144 / spacing² plants ($spacing in spacing, a square grid)"
is "$total" "$("$python" -c "print(round($plants * $per_plant, 6))")" "and a yield from that count"
is "$(g plant enable "$kale" --amount 8 --unit sq_ft --dry-run >/dev/null; g plant list --variety "$kale" | tail -1 | cut -d, -f5,6)" "8.0,sq_ft" \
   "plant list shows the planting's amount and unit"
