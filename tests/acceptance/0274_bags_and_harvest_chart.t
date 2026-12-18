#!/usr/bin/env bash
# #274: bags in use and projected harvest on one chart, on the cover. Runs the real `garden` on the 2027 fixture.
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
code=$(g config paths code)
built=$(g report build --force)
pdf=$(ls data/local/out/report/*.pdf 2>/dev/null | head -1)

# the text of the cover, and of the whole report
pdf_text() {
    "$python" - "$pdf" "$1" <<'PYTHON'
import sys
from pypdf import PdfReader
pages = PdfReader(sys.argv[1]).pages
chosen = pages[:1] if sys.argv[2] == "cover" else pages
print(" ".join(" ".join(page.extract_text().split()) for page in chosen))
PYTHON
}

# the chart as drawn, an SVG, from the same code the report uses
chart_svg=$(cd "$code" && "$python" - "$tmp/g/data" <<'PYTHON'
import sqlite3, sys
from garden import model
from garden.report import charts, content
connection = sqlite3.connect(sys.argv[1] + "/local/garden.sqlite")
connection.row_factory = sqlite3.Row
inputs = model.plan_inputs.read_inputs(connection)
plan = content.PlanView(inputs, model.calculate_from_inputs(inputs), connection)
print(charts.harvest_chart_svg(content.bags_and_harvest_chart(plan)))
PYTHON
)

plan 11

if [ -z "$pdf" ]; then
    for check in $(seq 1 10); do skip "the report needs Chromium (playwright install chromium): $built"; done
else
    cover=$(pdf_text cover)
    report=$(pdf_text all)

    like "$cover" "harvest, lb per week.*harvest from perennials \(lb, estimate\).*harvest from annuals \(lb, estimate\)" \
         "Harvest as flat stacked bars, on the left axis (lb per week): perennials at the bottom, annuals on top (#279), the legend naming both"

    like "$cover" "bags in use \(right axis\) [0-9 ]+ bags in use" \
         "Bags in use as a line, on the right axis (bags), its axis labelled"

    like "$cover" "nothing to eat.*lean weeks" \
         "The hungry weeks shaded behind the bars (#119)"

    like "$cover" "Estimate: harvest follows bags in use by about [0-9]+ weeks" \
         "The lag stated under the chart (\"harvest follows bags in use by about N weeks\"), worked out from the plan and marked as an estimate"
    # By hand: shown to @hesco before it's kept (#274 Q4).

    like "$(cd "$code" && "$python" -m unittest tests.unit.test_harvest_chart 2>&1 | tail -1)" "^OK" \
         "One chart: \"Bags in use and projected harvest by week\", with the same weeks and values as garden/model/budget.py"

    like "$(printf '%s' "$report" | grep -o 'Bags in use by week\|Projected harvest by week\|Food crops in harvest by week' | sort -u | tr '\n' ';')" \
         "^Food crops in harvest by week;$" \
         "The two old charts are gone from the report. Food crops in harvest by week stays"

    like "$cover" "AT A GLANCE.*Bags in use and projected harvest by week" \
         "It's on the cover (page 1)"
    # #273's "Start here" steps join it there once #273's Q3 is answered.

    like "$(printf '%s' "$chart_svg" | grep -c 'stroke-dasharray') $(printf '%s' "$chart_svg" | grep -c '<pattern')" \
         "^[1-9][0-9]* [1-9][0-9]*$" \
         "It reads in black and white: bags and harvest differ by shape as well as color, and the legend names both with their units"
    # By hand: print page 1 in grey, or look at it: dotted annual bars, solid perennial bars, a dashed line with dots.

    like "$cover" "\(lb, estimate\)" \
         "Estimates are marked (rule 8): the harvest series is labelled as an estimate"

    like "$("$python" "$code/tests/compare_report_values.py" "$code/tests/fixtures/legacy_report_values_2027.json" "$pdf" "$tmp/g/data" 2>&1 | grep -c ': ok$')" \
         "^8$" \
         "No regression elsewhere: the variety pages, the daylight chart and every other section still have every value of the legacy report"
fi

# By hand: look at the chart on its page; a planting enabled with `garden plant bags` raises the bars and, weeks
# later, the harvest.
skip "By hand: a planting enabled with garden plant bags raises the line and, weeks later, the bars (look at page 1)"
