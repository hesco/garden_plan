#!/usr/bin/env bash
# #279: perennials' share of the projected harvest, on the chart, in the Budget and on the cover.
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

# the text of a garden's report, on one line: the cover, or every page
report_text() {
    local pdf
    pdf=$(ls "$1"/data/local/out/report/*.pdf 2>/dev/null | head -1)
    [ -n "$pdf" ] || return 1
    "$python" - "$pdf" "$2" <<'PYTHON'
import sys
from pypdf import PdfReader
pages = PdfReader(sys.argv[1]).pages
chosen = pages[:1] if sys.argv[2] == "cover" else pages
print(" ".join(" ".join(page.extract_text().split()) for page in chosen))
PYTHON
}

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
g -y -q data import-ods "$fixture" >/dev/null
code=$(g config paths code)
built=$(g report build --force)

plan 9

if ! cover=$(report_text "$tmp/g" cover); then
    for check in $(seq 1 6); do skip "the report needs Chromium (playwright install chromium): $built"; done
else
    report=$(report_text "$tmp/g" all)

    like "$cover" "harvest from perennials \(lb, estimate\).*harvest from annuals \(lb, estimate\)" \
         "On the harvest chart: each week's bar is stacked, perennials' pounds at the bottom as the base, annuals' above, with the legend naming both"

    like "$report" "of which from perennials \(lb\) [0-9.]+ \([0-9]+%\)" \
         "In numbers: the Budget gives perennials' share of the projected harvest, in pounds and as a percentage of the plan's total"

    like "$cover" "Projected harvest from perennials [0-9,]+ lb, [0-9]+% of the projected harvest" \
         "At a glance on the cover gives perennials' share: pounds, and the percentage of the plan's projected harvest"

    share_before=$(printf '%s' "$cover" | grep -oE "Projected harvest from perennials [0-9,]+ lb" | grep -oE "[0-9,]+ lb")
    g crops set "Jalapeno (variety TBD)" annual_perennial "tender perennial (kept over winter)" -y >/dev/null
    g report build --force >/dev/null
    after=$(report_text "$tmp/g" cover)
    share_after=$(printf '%s' "$after" | grep -oE "Projected harvest from perennials [0-9,]+ lb" | grep -oE "[0-9,]+ lb")
    like "$(printf '%s' "$cover" | grep -c 'Counted as annuals, until you say you keep them over winter: Jalapeno') | $share_before -> $share_after | $(printf '%s' "$after" | grep -c 'winter: Jalapeno')" \
         "^1 \| ([0-9,]+) lb -> ([0-9,]+) lb \| 0$" \
         "Tender perennials count the way the gardener grows them: a per-variety setting (kept over winter, or replanted each year). Unset, they count as annuals, and the report names each one counted that way"
    [ "$share_before" != "$share_after" ] || diag "the perennials' pounds didn't change: $share_before"

    g init "$tmp/annuals" --non-interactive --no-default --no-link --year 2027 >/dev/null
    (cd "$tmp/annuals" && g plant enable "Kale (variety TBD)" --bags 2 --yes >/dev/null && g report build --force >/dev/null)
    annuals=$(report_text "$tmp/annuals" cover)
    like "$(printf '%s' "$annuals" | grep -c 'projected harvest (lb, estimate)') $(printf '%s' "$annuals" | grep -c 'from perennials')" \
         "^1 0$" \
         "No perennials, no clutter: a plan with none shows the chart as today"

    like "$cover" "\(lb, estimate\).*|Orange italic: an estimate" \
         "Estimates marked (rule 8)"
    like "$cover" "Orange italic: an estimate" \
         "The cover says what orange italic means, under At a glance (@hesco, 2026-12-18)"
fi

weekly=$(cd "$code" && "$python" - "$tmp/g/data" <<'PYTHON'
import sqlite3, sys
from garden import model
connection = sqlite3.connect(sys.argv[1] + "/local/garden.sqlite")
connection.row_factory = sqlite3.Row
weeks = model.calculate_from_inputs(model.plan_inputs.read_inputs(connection)).budget["weeks"]
print(sorted(key for key in weeks[0] if key.startswith("projected_harvest")))
PYTHON
)
like "$weekly" "projected_harvest_annual_lb.*projected_harvest_lb.*projected_harvest_perennial_lb" \
     "For the API: the weekly split comes from garden/model/budget.py as data, not only drawn in the report"

# By hand: garden gardens sample perennial-only started 3, then garden report build in it: page 1 shows the
# perennials carrying the harvest from the plan's first weeks.
skip "By hand: a sample started years ago (garden gardens sample perennial-only started 3) shows the perennials carrying the harvest from the plan's first weeks"
