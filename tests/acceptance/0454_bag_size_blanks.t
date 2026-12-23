#!/usr/bin/env bash
# Acceptance for #454: four varieties that filled their blanks from each other, and the checks that catch it.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0454_bag_size_blanks.t      or   bash tests/acceptance/0454_bag_size_blanks.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/home/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN
mkdir -p "$HOME"

plan 4

"$GARDEN" init "$tmp/g" --non-interactive --no-default --no-link --year 2027 \
    --last-spring-frost 03-20 --first-fall-frost 11-15 >/dev/null 2>&1
cd "$tmp/g" || exit 1

four=$("$GARDEN" data sql "SELECT variety, bag_size_min_gal, bag_size_preferred_gal, root_depth_in, plants_per_bag
    FROM varieties WHERE variety IN ('Green ''Joi Choi''', 'Green ''Vit''', 'Pea ''Oregon Giant''',
    'Pea ''Sugar Daddy Snap''') ORDER BY variety" | tail -n +2 | tr '\n' ' ')
inherited=$(grep -c -E "^varieties,(Green 'Joi Choi'|Green 'Vit'|Pea 'Oregon Giant'|Pea 'Sugar Daddy Snap'),bag_size_min_gal,estimated,"inherited from '(Bok choy|Corn salad / mache|Peas, English) \(variety TBD\)'" \
    "$code/data/crops/provenance.csv")
is "$four$inherited" "Green 'Joi Choi',3,5,8,3 Green 'Vit',3,5,6,10 Pea 'Oregon Giant',5,7,12,10 Pea 'Sugar Daddy Snap',5,7,12,10 4" \
   "Green 'Joi Choi' fills its blanks from Bok choy (variety TBD), Green 'Vit' (a mâche) from Corn salad / mache (variety TBD), and both peas from Peas, English (variety TBD). The filled values are shown as inherited (rule 8)"

python3 - "$tmp/g/data/local/garden.sqlite" <<'PY'
import sqlite3, sys
connection = sqlite3.connect(sys.argv[1])
connection.execute("UPDATE varieties SET root_depth_in = NULL WHERE variety = 'Green ''Vit'''")
connection.commit()
PY
warning=$("$GARDEN" data check 2>&1 | grep -o "variety \"Green 'Vit'\": no root_depth_in")
is "$warning" "variety \"Green 'Vit'\": no root_depth_in" \
   "garden data check warns about any variety with no bag size, root depth or plants per bag"

unit=$(cd "$code" && python3 -m unittest tests.unit.test_planning_values.BaseWarningsTest \
    tests.unit.test_planning_values.ResolveProfileTest 2>&1 | tail -1)
is "$unit" "OK" \
   "garden seed apply --base warns when the base row has blanks in those columns itself, or was filled from the variety being applied"

again=$(cd "$code" && python3 docs/dev/data_changes/0454_fill_bag_size_blanks.py 2>&1 | tail -1)
like "$again" "filled 0 varieties: nothing new" \
     "The data-change script, run again, changes nothing; the report builds as before"
# The report half of the last box is tests/acceptance_report.sh, run by hand.
