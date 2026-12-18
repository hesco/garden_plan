#!/usr/bin/env bash
# #329: the workbook comparison before report build, sheet status and sheet pull doesn't crash on blank values.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
fixture="$here/../fixtures/garden_plan_2027.ods"
python=$(dirname "$GARDEN")/python3
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME GARDEN_OPEN GARDEN_OPEN_NAME
g() { "$GARDEN" "$@" 2>&1; }

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
g -y -q data import-ods "$fixture" >/dev/null
built=$(g sheet build --force -q)

# two seed prices alike but for one value: blank in one, text in the other (as a seed added from a saved page can be)
"$python" - "$tmp/g/data/local/garden.sqlite" <<'PYTHON'
import sqlite3, sys
connection = sqlite3.connect(sys.argv[1])
row = "INSERT INTO seed_costs (ord, observed_date, variety, vendor, packet_label) VALUES (?, '2026-12-18', 'Kale (variety TBD)', 'Zz test vendor', ?)"
with connection:
    connection.execute(row, (99990, None))
    connection.execute(row, (99991, "packet"))
PYTHON

plan 3

if ! ls data/local/out/*.ods >/dev/null 2>&1; then
    for check in 1 2 3; do skip "needs a built workbook (LibreOffice and python3-uno): $built"; done
else
    unlike "$(g report build --dry-run)" "Traceback|TypeError" \
           "garden report build builds the report when the seed tables hold blank values beside text (or numbers) in the same column"

    unlike "$(g sheet status; g sheet pull --dry-run)" "Traceback|TypeError" \
           "garden sheet status and garden sheet pull do the same comparison without crashing"

    like "$(g sheet status; g sheet pull --dry-run)" "[Ss]eed costs differs from the database" \
         "The comparison still finds a real difference between the workbook and the database, and reports it as before"
fi
