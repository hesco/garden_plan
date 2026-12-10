#!/usr/bin/env bash
# Acceptance for #1 (SQLite working store, text dump under data/). Closed; its acceptance derived from what was built (see the ticket's comment).
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/1_text_store.t      or   bash tests/acceptance/1_text_store.t
# Covered elsewhere: the workbook built from the database (10_sheet.t; 13_odf_sheet.t with #97), the report's values
# against the workbook's (126_report_values.t), and .ods / .sqlite / PDF untracked (11_repo_hygiene.t).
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

plan 4

g data dump -q >/dev/null
cp -r data "$tmp/text-before"
rm -f data/local/garden.sqlite
g -y -q data load >/dev/null
is "$(g data sql 'SELECT count(*) FROM plantings' | tail -1)" 239 "the text plus garden data load rebuilds the database"
g data dump -q >/dev/null
is "$(diff -r -x '*.sqlite*' -x backup -x calculated -x manifest.json "$tmp/text-before" data && echo same)" same \
   "and dumping it again gives the same text (deterministic)"
like "$(g data dump --check; echo "exit $?")" "up to date.*|exit 0" "garden data dump --check: the dump matches the database"
like "$(find data -name '*.csv' | wc -l)" "^[1-9][0-9]" "the plan, the shared facts and the user's choices are text under data/"
