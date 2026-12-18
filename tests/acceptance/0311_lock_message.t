#!/usr/bin/env bash
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
command -v soffice >/dev/null || { echo "1..0 # SKIP LibreOffice (soffice) is not installed"; exit 0; }

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" XDG_DOCUMENTS_DIR="$tmp/Documents"
unset GARDEN_HOME GARDEN_OPEN GARDEN_OPEN_NAME
code=$(cd "$here/../.." && pwd)
g() { (cd "$tmp" && "$GARDEN" "$@" 2>&1 </dev/null); }

plan 3

cp "$code/tests/fixtures/garden_plan_2027.ods" "$tmp/"
workbook="$tmp/garden_plan_2027.ods"
lock="$tmp/.~lock.garden_plan_2027.ods#"
g --data-dir "$tmp/data" data import-ods "$workbook" -y -q >/dev/null

# A lock in your own name, as a LibreOffice run that stopped part-way leaves it: LibreOffice won't open the file
printf ',%s,%s,17.12.2026 22:08,file:///tmp;\n' "$(id -un)" "$(hostname)" > "$lock"
locked=$(g --data-dir "$tmp/data" sheet template "$workbook" -o "$tmp/template.ods" -y -q | tr '\n' ' ')

like "$locked" "Unable to open: $workbook Remove this file: $lock  \(left by $(id -un) on $(hostname), 17\.12\.2026 22:08\)" \
     "With a lock file beside the workbook: Unable to open: PATH and Remove this file: LOCK, with who left it and when"
like "$locked" "If the document is open in LibreOffice now, close it there instead" \
     "It says to close the workbook in LibreOffice instead if it's open there"

rm "$lock"
printf 'not a workbook\n' > "$tmp/damaged.ods"
like "$(g --data-dir "$tmp/data" sheet template "$tmp/damaged.ods" -o "$tmp/template2.ods" -y -q | tr '\n' ' ')" \
     "Unable to open: $tmp/damaged\.ods .*may be damaged, or not a workbook" \
     "Without a lock file: Unable to open: PATH, and that it may be damaged or not a workbook"

# ---------------------------------------------------------------------------------------------------------------------
# Acceptance for #311: a clearer message when LibreOffice can't open a workbook. One test per checkbox in the ticket.
# Needs LibreOffice and python3-uno (run with the Python that has UNO: PYTHON=/usr/bin/python3); skips without them.
# ---------------------------------------------------------------------------------------------------------------------
