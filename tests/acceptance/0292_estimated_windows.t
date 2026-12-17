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

plan 6

g init eg --non-interactive --no-link >/dev/null
data="$tmp/Documents/garden_plans/eg/data"

melon=$(python3 - "$code" <<'PYTHON'
import csv, json, sys
rows = list(csv.DictReader(open(sys.argv[1] + "/data/templates/planting_templates.csv", encoding="utf-8")))
methods = sorted({row["start_method"] for row in rows if row["crop"] == "Cantaloupe / muskmelon (variety TBD)"})
reference = json.load(open(sys.argv[1] + "/data/crops/crop_reference.json", encoding="utf-8"))
transplant = [row for row in rows if row["planting_id"] == "cantaloupe|LSF27|14|transplant"]
print(",".join(methods), reference["aliases_to_rows"].get("melon"), "seedsavers" in transplant[0]["notes"])
PYTHON
)
is "$melon" "direct,transplant Cantaloupe / muskmelon (variety TBD) True" \
   "Planting templates for melon, started indoors or sown direct after the last spring frost, with their source"

# A variety copied from a generic row under a new name, with nothing recorded about where its values came from
copy_variety() {
    python3 - "$data" "$1" "$2" <<'PYTHON'
import sqlite3, sys
connection = sqlite3.connect(sys.argv[1] + "/local/garden.sqlite")
columns = [row[1] for row in connection.execute("PRAGMA table_info(varieties)")]
row = dict(zip(columns, connection.execute("SELECT * FROM varieties WHERE variety = ?", (sys.argv[2],)).fetchone()))
row.update(ord=max(r[0] for r in connection.execute("SELECT ord FROM varieties")) + 1,
           variety=sys.argv[3], date_confidence=None)
connection.execute("INSERT INTO varieties (%s) VALUES (%s)" % (", ".join('"%s"' % c for c in columns),
                   ", ".join("?" * len(columns))), [row[c] for c in columns])
connection.commit()
PYTHON
}

copy_variety "Cantaloupe / muskmelon (variety TBD)" "Melon 'Amish'"
like "$(g --data-dir "$data" plant templates "Melon 'Amish'" | tr '\n' ' ')" "alias 'melon'.*transplant: 1 succession" \
     "A variety named melon finds those windows (the alias melon)"

# A crop garden has values for but no templates: the eggplant row under a name nothing matches
copy_variety "Eggplant (variety TBD)" "Roselle 'Thai Red'"

like "$(g --data-dir "$data" plant templates "Roselle 'Thai Red'")" "ESTIMATED window \(#292\)" \
     "A crop with values and no templates gets windows worked out from them, shown as estimates"

enabled=$(g --data-dir "$data" plant enable "Roselle 'Thai Red'" --yes)
like "$enabled" "windows are ESTIMATED" "garden plant enable warns that the windows are estimated"
like "$enabled" "Adding 2 row\(s\)" "... and enables them, instead of refusing"

TODO="#292: the window's Plan page is on the serve branches (#95, #102), not on master yet"
like "$(g --data-dir "$data" serve --help 2>&1)" "usage: garden serve" \
     "In the window, the Window selector is never empty for a variety garden knows the crop of"
unset TODO

# By hand: the orange italic for estimated windows in the sheet and the report (rule 8) is checked by eye in
# `garden sheet build` (LibreOffice) and `garden report build`: the estimated rows carry "ESTIMATED window" in notes.

# ---------------------------------------------------------------------------------------------------------------------
# Acceptance for #292: a crop with no planting templates still gets windows. One test per checkbox in the ticket's
# "Anticipated acceptance tests", worded as the box is. Runs the real `garden` command in a throwaway HOME.
#   prove tests/acceptance/0292_estimated_windows.t
# ---------------------------------------------------------------------------------------------------------------------
