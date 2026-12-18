#!/bin/sh
# Acceptance test for issues #3, #10 and #56:
#   import WORKBOOK -> sheet template -> sheet build, and compare every sheet cell with the original as LibreOffice
#   recalculates it. Then the report (garden report build, no LibreOffice): every value the legacy report printed,
#   section by section, from tests/fixtures/legacy_report_values_2027.json (the legacy pipeline was removed after
#   0.29.0, #56 phase 6; its last report of the 2027 fixture is kept as values only).
# usage: sh tests/acceptance_report.sh [WORKBOOK.ods] [WORKDIR]      (takes a minute or two)
#   default WORKBOOK: tests/fixtures/garden_plan_2027.ods (the frozen report values are for this workbook)
# The sheet half needs LibreOffice and python3-uno. Use the Python that has UNO:
#   PYTHON=/usr/bin/python3 sh tests/acceptance_report.sh
set -eu
HERE=$(cd "$(dirname "$0")/.." && pwd)
WB=$(realpath "${1:-$HERE/tests/fixtures/garden_plan_2027.ods}")
W=${2:-$(mktemp -d /tmp/garden-accept-XXXXXX)}
PY=${PYTHON:-python3}
D="$W/data"
G() { (cd "$HERE" && "$PY" -m garden --data-dir "$D" "$@"); }

echo "== workdir $W"
G data import-ods "$WB" -y -q
G sheet template "$WB" -o "$W/template.ods" -y -q
G sheet build --template "$W/template.ods" --force -q
BUILT="$D/local/out/garden_plan_2027.ods"

echo "== sheets: generated vs original as LibreOffice recalculates it"
(cd "$HERE" && "$PY" - "$WB" "$W/recalc.ods" <<'EOF'
import sys; sys.path.insert(0, ".")
from garden.uno_session import Office
with Office() as lo:
    d = lo.load(sys.argv[1]); d.calculateAll(); lo.save(d, sys.argv[2]); d.close(True)
EOF
)
# numbers equal to within 0.01 % are the same; the cells listed in expected_sheet_differences.txt differ on purpose
FAILED=""
"$PY" "$HERE/tests/compare_ods.py" "$W/recalc.ods" "$BUILT" -n 3 --rel 1e-4 \
    --expected "$HERE/tests/expected_sheet_differences.txt" || FAILED="$FAILED sheets"
"$PY" "$HERE/tests/compare_ods.py" "$W/recalc.ods" "$BUILT" --sheets Weekly,Budget \
    || FAILED="$FAILED weekly-budget"                                              # exact, not merely close

echo "== report: every value of the legacy report, from its frozen values"
G report build -o "$W/r_new"
"$PY" "$HERE/tests/compare_report_values.py" "$HERE/tests/fixtures/legacy_report_values_2027.json" \
    "$W/r_new/garden_plan_2027_report.pdf" "$D" || FAILED="$FAILED report"     # $D: its quiet weeks (#277)
echo "== expected: sheets: no unexpected differences; Weekly/Budget identical; report: every section ok"
if [ -n "$FAILED" ]; then
    echo "== FAILED:$FAILED (workdir $W)"
    exit 1
fi
echo "== PASSED (workdir $W)"
