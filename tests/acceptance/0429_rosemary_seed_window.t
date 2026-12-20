#!/usr/bin/env bash
# Acceptance for #429: rosemary has a seed window, started indoors 10 weeks before its spring transplant.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0429_rosemary_seed_window.t      or   bash tests/acceptance/0429_rosemary_seed_window.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
code=$(cd "$here/../.." && pwd)
templates="$code/data/templates/planting_templates.csv"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN
g() { "$GARDEN" "$@" 2>&1 </dev/null; }

plan 4

seed_row=$(grep -F "Rosemary (variety TBD) — seed,start indoors,1,rosemary|LSF27|7|transplant," "$templates")
starts_row=$(grep -F "Rosemary (variety TBD) — starts,transplant,1,rosemary|LSF27|7|transplant," "$templates")
ok $([ -n "$seed_row" ] && [ -n "$starts_row" ]; echo $?) \
   "Rosemary has a seed window: start indoors, paired with its spring transplant (rosemary|LSF27|7|transplant), like oregano's"

like "$seed_row" ",70$" \
     "It starts 70 days (10 weeks) before that transplant: Baker Creek says 8-10 weeks for 'Rosy', Johnny's 10-12 weeks for rosemary"

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 \
    --last-spring-frost 03-20 --first-fall-frost 11-15 >/dev/null
cd "$tmp/g" || exit 1
g plant enable "Rosemary 'Rosy'" --bags 1 --yes >/dev/null
dates=$(g plant list --enabled --dates | cut -d, -f1,2,8 | tr '\n' ' ')
like "$dates" "Rosemary 'Rosy' — seed,start indoors,2027-01-16 Rosemary 'Rosy' — starts,transplant,2027-03-27" \
     "garden plant enable \"Rosemary 'Rosy'\" gives a start-indoors date in 2027-01 and the transplant on 2027-03-27 (a garden whose last spring frost is 03-20)"

again=$(cd "$code" && python3 docs/dev/data_changes/0429_rosemary_seed_window.py)
like "$again" "already there" \
     "Running the data-change script again changes nothing; the report builds as before (tests/acceptance_report.sh, by hand)"
