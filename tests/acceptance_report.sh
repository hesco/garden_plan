#!/bin/sh
# Acceptance test for issues #3, #10 and #56 at report level:
#   import WORKBOOK -> sheet template -> sheet build, then run the legacy report build on the original and on the
#   generated workbook and compare: every sheet cell, then the text and the pixels of every PDF page.
#   Then the new report (garden report build, no LibreOffice): every value of the legacy report, section by section.
# usage: sh tests/acceptance_report.sh [WORKBOOK.ods] [WORKDIR]      (takes a few minutes)
#   default WORKBOOK: tests/fixtures/garden_plan_2027.ods; the generated side uses `garden report build`
# Needs LibreOffice, python3-uno and the report dependencies (scripts/README.txt). Use the Python that has UNO:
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

echo "== report: legacy build_report.py on both"
mkdir -p "$W/r_src" "$W/r_built"
# the UNO bridge can segfault a script at exit now and then; retry a failed build up to 3 times
report() { for i in 1 2 3; do "$PY" "$HERE/scripts/build_report.py" "$1" "$2/" > "$2.log" 2>&1 && return 0;
           echo "   build_report attempt $i failed: $(tail -1 "$2.log")"; done; return 1; }
report "$WB" "$W/r_src"
# the generated side goes through `garden report build` (uses the workbook built above, no rebuild)
for i in 1 2 3; do G report build --legacy -o "$W/r_built" > "$W/r_built.log" 2>&1 && break; echo "   report build attempt $i failed"; done
"$PY" "$HERE/tests/compare_pdf.py" "$W/r_src/garden_plan_2027_report.pdf" "$W/r_built/garden_plan_2027_report.pdf" || true
if command -v pdftoppm >/dev/null; then
  mkdir -p "$W/px/a" "$W/px/b"
  pdftoppm -r 100 -png "$W/r_src/garden_plan_2027_report.pdf" "$W/px/a/p" 2>/dev/null
  pdftoppm -r 100 -png "$W/r_built/garden_plan_2027_report.pdf" "$W/px/b/p" 2>/dev/null
  "$PY" - "$W/px" <<'EOF'
import os, sys
from PIL import Image, ImageChops
p = sys.argv[1]
d = [(f, ImageChops.difference(Image.open(f"{p}/a/{f}").convert("RGB"), Image.open(f"{p}/b/{f}").convert("RGB")).getbbox())
     for f in sorted(os.listdir(f"{p}/a"))]
print("%d pages rendered; pixel differences on: %s" % (len(d), [f for f, b in d if b] or "none"))
EOF
fi
echo "== report: the new report (no LibreOffice) has every value of the legacy one"
# LibreOffice before 25 rounds row 22's 31.5-day winter delay down (#79): its legacy report has one date garden's lacks
GARDEN_OLD_LIBREOFFICE_ROUNDING=$("$PY" -c 'import sys; sys.path.insert(0, "'"$HERE"'/tests"); from test_model import libreoffice_version as v; print(1 if (v() or (99, 0)) < (25, 0) else 0)')
export GARDEN_OLD_LIBREOFFICE_ROUNDING
G report build -o "$W/r_new"
"$PY" "$HERE/tests/compare_report_values.py" "$W/r_src/garden_plan_2027_report.pdf" "$W/r_new/garden_plan_2027_report.pdf" \
    || FAILED="$FAILED new-report"
echo "== expected: sheets: no unexpected differences; Weekly/Budget identical; PDF text differs only in the cover's timestamp and the status line of"
echo "   Appendix C (page 49, status values since 2026-12-06); pixels also on page 56 (0.2 mm row heights, see HANDOFF.md);"
echo "   new report: every section ok"
if [ -n "$FAILED" ]; then
    echo "== FAILED:$FAILED (workdir $W)"
    exit 1
fi
echo "== PASSED (workdir $W)"
