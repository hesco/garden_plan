#!/usr/bin/env bash
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" XDG_DOCUMENTS_DIR="$tmp/Documents"
unset GARDEN_HOME GARDEN_OPEN GARDEN_OPEN_NAME
code=$(cd "$here/../.." && pwd)
fixture="$code/tests/fixtures/garden_plan_2027.ods"
g() { (cd "$tmp" && "$GARDEN" "$@" 2>&1 </dev/null); }

plan 4

# The same two steps `garden dev try N` takes to make its garden: a new garden, then the 2027 workbook imported into it.
g init "$tmp/try" --year 2027 --non-interactive --no-default --no-link >/dev/null
imported=$(g --data-dir "$tmp/try/data" -y data import-ods "$fixture")
kept=$(sed -n "s/^Kept [0-9]* crop(s) garden ships that the workbook doesn't list, with their planting templates: //p" <<<"$imported")
first=${kept%%, *}

like "$(g --data-dir "$tmp/try/data" find "${first%% (*}")" "s[0-9]{4}  $(sed 's/[][()*.]/\\&/g' <<<"$first")" \
     "Importing a workbook keeps every shipped variety, and its planting templates, that the workbook doesn't mention"

like "$imported" "^Kept [0-9]+ crop\(s\) garden ships that the workbook doesn't list" \
     "The import says how many shipped crops it kept that the workbook didn't have"

like "$(g --data-dir "$tmp/try/data" plant templates --all | grep -c "variety TBD")" "^[1-9][0-9]*$" \
     "A garden dev try N garden (the 2027 fixture) has the crops garden ships (#286's, once #287 is in)"

g init "$tmp/pruned" --year 2027 --non-interactive --no-default --no-link >/dev/null
"$(dirname "$GARDEN")/python3" - "$tmp/pruned/data/local/garden.sqlite" "$first" <<'EOF_PY'
import sqlite3, sys
connection = sqlite3.connect(sys.argv[1])
connection.execute("DELETE FROM varieties WHERE variety = ?", (sys.argv[2],))
connection.commit()
EOF_PY
g --data-dir "$tmp/pruned/data" -y data import-ods "$fixture" >/dev/null
# the varieties table, not `garden find`: find lists a crop by its planting templates too, which stay (#331)
like "$("$(dirname "$GARDEN")/python3" - "$tmp/pruned/data/local/garden.sqlite" "$first" <<'EOF_PY'
import sqlite3, sys
connection = sqlite3.connect(sys.argv[1])
print(connection.execute("SELECT COUNT(*) FROM varieties WHERE variety = ?", (sys.argv[2],)).fetchone()[0])
EOF_PY
)" "^0$" \
     "A crop the gardener deleted on purpose isn't brought back by the import"

# ---------------------------------------------------------------------------------------------------------------------
# Acceptance for #307: importing a workbook keeps the crops garden ships that the workbook doesn't list (found
# reviewing #287 in a try, whose garden is the 2027 workbook imported over a new one). One test per checkbox in the
# ticket. The third box runs the try's own two steps rather than `garden dev try`, which needs a pull request to fetch.
# ---------------------------------------------------------------------------------------------------------------------
