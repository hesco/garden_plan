#!/usr/bin/env bash
# Acceptance for #13 (the workbook without LibreOffice): phase 1, formulas that shift (PR #89), and phases 2-4, the
# odf writer as `garden sheet build`'s default (PR #97). Runs the real `garden` command (GARDEN=/path/to/garden to
# choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/13_odf_sheet.t      or   bash tests/acceptance/13_odf_sheet.t
# "No UNO, no LibreOffice" is made here by hiding them: a stand-in `uno` module that refuses to import (PYTHONPATH),
# and a PATH without soffice. Comparing with the uno build needs both for real; skipped without.
# By hand: opened in LibreOffice 25.2, the odf-built workbook recalculates, and its charts, conditional formats and the
# GardenPairs macro still work (the recipe's "By eye, in LibreOffice").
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

# Without UNO and LibreOffice: a `uno` that won't import, and a PATH holding only what garden needs to run.
mkdir -p "$tmp/no-uno" "$tmp/no-lo-bin"
printf 'raise ImportError("uno hidden by the acceptance test")\n' > "$tmp/no-uno/uno.py"
for tool in sh git env dirname basename uname; do
    found=$(command -v "$tool") && ln -s "$found" "$tmp/no-lo-bin/$tool"
done
bare() { PYTHONPATH="$tmp/no-uno${PYTHONPATH:+:$PYTHONPATH}" PATH="$tmp/no-lo-bin" "$GARDEN" "$@" 2>&1; }

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
g -y -q data import-ods "$fixture" >/dev/null
code=$(g config paths | sed -n 's/^ *program (code) *//p')

plan 9

# Phase 1 (#89): every Plantings formula to row 243 and every Varieties formula is its column's first one, shifted.
like "$(cd "$code" && "$python" -m unittest tests.unit.test_odsformula 2>&1 | tail -1)" "^OK" \
     "phase 1: tests.unit.test_odsformula (every formula is its column's first, shifted; no INDIRECT or OFFSET)"

TODO="#13 phases 2-4 (PR #97): the odf writer as sheet build's default"
built=$(bare sheet build)
like "$built" "^Built .*garden_plan_2027\.ods" "garden sheet build (the odf writer, the default) works with no UNO and no LibreOffice"
is "$(g sheet status)" "0 edit(s) in $tmp/g/data/local/out/garden_plan_2027.ods not yet pulled." "sheet status reads it"
is "$(g sheet pull)" "Nothing to pull." "and sheet pull"
like "$(bare sheet build --writer uno --force -o "$tmp/uno-without-uno.ods")" "install .*python3-uno" \
     "--writer uno without LibreOffice says what to install"

like "$(bare doctor)" "LibreOffice \(soffice\) not found: optional" "garden doctor shows LibreOffice as optional"

# The odf and uno builds hold the same value in every cell, without recalculating: the odf build stores garden's results.
if ! "$python" -c 'import uno' 2>/dev/null || ! command -v soffice >/dev/null; then
    for i in 1 2 3; do skip "comparing with the uno build needs LibreOffice and python3-uno"; done
else
    g sheet build --writer uno --force -o "$tmp/uno.ods" >/dev/null
    lo_version=$(soffice --version 2>/dev/null | awk '{print $2}')
    compare() {     # compare SHEET [ROW_TO_LEAVE_OUT]: the cells whose values differ, as "row,column"
        "$python" - "$tmp/g/data/local/out/garden_plan_2027.ods" "$tmp/uno.ods" "$1" "${2:-0}" <<'PY'
import sys
from garden import odsread
odf_path, uno_path, sheet, row_left_out = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
odf = odsread.read_ods(odf_path, sheets=[sheet])[sheet]
uno = odsread.read_ods(uno_path, sheets=[sheet])[sheet]
for row_number, (odf_row, uno_row) in enumerate(zip(odf, uno), start=1):
    if row_number == row_left_out:
        continue
    for column_number, (odf_cell, uno_cell) in enumerate(zip(odf_row, uno_row), start=1):
        if odf_cell[0] != uno_cell[0]:
            print("%d,%d" % (row_number, column_number))
PY
    }
    is "$(compare Weekly; compare Budget)" "" "the odf and uno builds agree in every cell of Weekly and Budget"
    is "$(compare Varieties; compare Settings)" "" "and of Varieties and Settings"
    case "$lo_version" in
        24.*) diag "LibreOffice $lo_version rounds Plantings row 22 differently from garden's model; row 22 left out"
              is "$(compare Plantings 22)" "" "and of Plantings (row 22 left out on LibreOffice 24)" ;;
        *)    is "$(compare Plantings)" "" "and of Plantings" ;;
    esac
fi
