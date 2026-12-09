#!/usr/bin/env bash
# Acceptance for #10 (garden sheet: build the workbook, pull edits back). Closed; its acceptance derived from what was built (see the ticket's comment).
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/10_sheet.t      or   bash tests/acceptance/10_sheet.t
# By hand: the pair auto-balance macro, on a non-hidden load with macros enabled.
# The workbook's values against the original: 126_report_values.t, and 13_odf_sheet.t with #97.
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

plan 5

built=$(g sheet build)
if printf '%s' "$built" | grep -q "soffice not found\|cannot import 'uno'"; then
    for i in 1 2 3 4 5; do skip "garden sheet build needs LibreOffice on this version (no longer after #97)"; done
else
    like "$built" "^Built .*garden_plan_2027\.ods" "garden sheet build makes the workbook from the database"
    like "$(g sheet status)" "^0 edit\(s\) in .* not yet pulled\.$" "sheet status reads its edits"
    g plant bags 'beets|NOW26|0|direct' 5 -y >/dev/null
    refused=$(g sheet pull; echo "exit $?")
    like "$refused" "Refusing to pull: rebuild the sheet" "pull refuses when the database changed after the build"
    like "$refused" "exit 1" "(exit 1)"
    like "$(g sheet pull --force)" "Pulled 1 change\(s\)" "unless --force (the sheet's values win)"
fi
