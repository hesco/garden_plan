#!/usr/bin/env bash
# Acceptance for #32 (the workbook's plan texts follow the plan year and place; PR #70): a 2028 garden's built workbook
# keeps none of the 2027 template's nine plan texts, and a 2027 garden's at the example site are unchanged.
# Needs LibreOffice for `garden sheet build` (skipped without it). Runs the real `garden` command
# (GARDEN=/path/to/garden to choose one) in a throwaway HOME; never your own garden.
#   prove tests/acceptance/32_plan_texts.t      or   bash tests/acceptance/32_plan_texts.t
# Not here: "a cell you rewrote yourself is left alone and reported" is tests/unit/test_plantexts.py.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
command -v soffice >/dev/null || { echo "1..0 # SKIP no LibreOffice (soffice) for garden sheet build"; exit 0; }
fixture="$here/../fixtures/garden_plan_2027.ods"

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }
python=$(dirname "$(command -v "$GARDEN")")/python3                 # the Python that runs this garden
[ -x "$python" ] || python=python3
"$python" -c 'import garden' 2>/dev/null || echo "# cannot import garden with $python: the cell checks below will fail"

as_in_template() {   # as_in_template WORKBOOK: "N of 9", the plan-text cells still holding the 2027 template's text
    "$python" - "$1" "$code/data/templates/plan_texts.csv" <<'PY'
import csv, re, sys
from garden.odsread import read_ods
book = read_ods(sys.argv[1])
texts = list(csv.DictReader(open(sys.argv[2], encoding="utf-8")))
same = 0
for text in texts:
    column, row = re.match(r"([A-Z]+)(\d+)", text["cell"]).groups()
    same += str(book[text["sheet"]][int(row) - 1][ord(column) - ord("A")][0]) == text["template_text"]
print("%d of %d" % (same, len(texts)))
PY
}

plan 5

g init "$tmp/g2028" --year 2028 --postal 30303 --non-interactive --no-default --no-link >/dev/null
cd "$tmp/g2028" || exit 1
code=$(g config paths | sed -n 's/^ *program (code) *//p')
like "$(g sheet build)" "Built $tmp/g2028/data/local/out/garden_plan_2028\.ods" "a 2028 garden's workbook builds"
readme=$("$python" -c 'import sys; from garden.odsread import read_ods; print(read_ods(sys.argv[1])["Read me"][0][0][0])' data/local/out/garden_plan_2028.ods)
like "$readme" "^2028 Grow-Bag Garden Plan \(zone " "Read me A1 reads '2028 Grow-Bag Garden Plan (zone …)'"
is "$(as_in_template data/local/out/garden_plan_2028.ods)" "0 of 9" "none of the 9 plan-text cells keeps the 2027 template's text"

g init "$tmp/g2027" --year 2027 --zone 8b --non-interactive --no-default --no-link >/dev/null   # the fixture's zone
cd "$tmp/g2027" || exit 1
g -y -q data import-ods "$fixture" >/dev/null
g sheet build >/dev/null
ok $? "the 2027 fixture garden's workbook builds"
is "$(as_in_template data/local/out/garden_plan_2027.ods)" "9 of 9" "its texts (the example site, zone 8b) are unchanged"
