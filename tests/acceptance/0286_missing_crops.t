#!/usr/bin/env bash
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" XDG_DOCUMENTS_DIR="$tmp/Documents"
unset GARDEN_HOME GARDEN_OPEN GARDEN_OPEN_NAME
g() { (cd "$tmp" && "$GARDEN" "$@" 2>&1 </dev/null); }

crops=(
    "Peas, English (variety TBD)" "Snap beans, bush (variety TBD)" "Southern peas / cowpeas (variety TBD)"
    "Turnips (variety TBD)" "Radishes (variety TBD)" "Swiss chard (variety TBD)" "Broccoli (variety TBD)"
    "Cabbage (variety TBD)" "Brussels sprouts (variety TBD)" "Leeks (variety TBD)" "Parsnips (variety TBD)"
    "Winter squash (variety TBD)" "Eggplant (variety TBD)" "Cantaloupe / muskmelon (variety TBD)"
    "Corn salad / mache (variety TBD)" "Rhubarb (crowns)"
)

plan 6

g init cg --non-interactive --no-link >/dev/null
data="$tmp/Documents/garden_plans/cg/data"

templates=$(g --data-dir "$data" plant templates)
listed=0
for crop in "${crops[@]}"; do
    grep -qF "$crop" <<<"$templates" && listed=$((listed + 1))
done
is "$listed" "${#crops[@]}" "Each crop is a shipped variety with planting templates (all 16 in garden plant templates)"

both=$(python3 - "$code" <<'PYTHON'
import csv, sys
rows = list(csv.DictReader(open(sys.argv[1] + "/data/templates/planting_templates.csv", encoding="utf-8")))
for crop in ("Turnips (variety TBD)", "Radishes (variety TBD)", "Snap beans, bush (variety TBD)",
             "Broccoli (variety TBD)", "Cabbage (variety TBD)", "Eggplant (variety TBD)"):
    anchors = {row["anchor"][:3] for row in rows if row["crop"] == crop}
    print(crop.split(" (")[0], "both" if anchors == {"LSF", "FFF"} else sorted(anchors))
PYTHON
)
unlike "$both" "\[" "Spring and fall windows where the sources give both (turnips, radishes, snap beans, broccoli, cabbage, eggplant)"

provenance=$(python3 - "$code" <<'PYTHON'
import csv, sys
rows = [row for row in csv.DictReader(open(sys.argv[1] + "/data/crops/provenance.csv", encoding="utf-8"))
        if row["table_name"] == "varieties" and row["key"] == "Turnips (variety TBD)"]
by_column = {row["column"]: (row["provenance"], row["source"]) for row in rows}
print(by_column["days_to_harvest"][0], "UGA" in by_column["days_to_harvest"][1],
      by_column["bag_size_min_gal"][0], len(rows))
PYTHON
)
like "$provenance" "^researched True estimated 2[0-9]$" \
     "Researched values name their source (turnips' days to harvest: UGA C963); the rest are marked estimated"

codes=$(g --data-dir "$data" find Turnips)
like "$codes" "s0[0-9]+" "Short codes given: garden find Turnips shows an s code"

mkdir "$tmp/shipped"
cp -r "$code/data" "$tmp/shipped/data"
rm -rf "$tmp/shipped/data/local"
g --data-dir "$tmp/shipped/data" data load >/dev/null
g --data-dir "$tmp/shipped/data" data dump >/dev/null
is "$(diff -r "$code/data/crops" "$tmp/shipped/data/crops" >/dev/null \
      && diff -r "$code/data/templates" "$tmp/shipped/data/templates" >/dev/null \
      && diff "$code/data/manifest.json" "$tmp/shipped/data/manifest.json" >/dev/null \
      && echo current)" "current" \
   "The shipped text dump and manifest are current (load data/, dump it, nothing changes)"

g --data-dir "$data" plant enable "Turnips (variety TBD)" --window FFF27 --bags 1 --yes >/dev/null
like "$(g --data-dir "$data" plant list --enabled --dates)" "turnips\|FFF27\|-80\|direct,1.0,new,,20[0-9][0-9]-" \
     "By hand, scripted: enable turnips' fall window at one bag, and its dates are listed"

# Checked elsewhere: the script that made these rows (docs/dev/data_changes/0286_add_crops.py, which stops when
# the crops are already there); nothing else moves (tests/acceptance_report.sh, the unit tests).

# ---------------------------------------------------------------------------------------------------------------------
# Acceptance for #286: the crops every planting calendar relies on, in garden's shipped data. One test per checkbox
# in the ticket's "Anticipated acceptance tests", worded as the box is. Runs the real `garden` command in a throwaway
# HOME.
#   prove tests/acceptance/0286_missing_crops.t
# ---------------------------------------------------------------------------------------------------------------------
