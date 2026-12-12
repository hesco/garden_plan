#!/usr/bin/env bash
# Acceptance for #169: day length from latitude, in the report; phase 2 (the winter slow-down from your own days, and
# no hometown in the defaults) waits on #169's Questions on Design and is marked TODO.
# Needs Playwright's Chromium (for garden report build) and pdftotext (poppler-utils); skipped without them.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0169_daylength.t      or   bash tests/acceptance/0169_daylength.t
# By hand: page "Settings" of the report: the chart, the shaded winter slow-down, the frost dates marked.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
command -v pdftotext >/dev/null || { echo "1..0 # SKIP no pdftotext (apt install poppler-utils)"; exit 0; }
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
real_home=$HOME
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
export PLAYWRIGHT_BROWSERS_PATH=${PLAYWRIGHT_BROWSERS_PATH:-$real_home/.cache/ms-playwright}   # your installed Chromium
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }

# report_text NAME INIT-OPTIONS...: a new garden, its report as text (or "SKIP" without Chromium)
report_text() {
    local name=$1; shift
    g init "$tmp/$name" --year 2027 --non-interactive --no-default --no-link "$@" >/dev/null
    local built
    built=$(cd "$tmp/$name" && g report build)
    if printf '%s' "$built" | grep -q "needs Playwright"; then echo SKIP; return; fi
    pdftotext -layout "$tmp/$name/data/local/out/report/garden_plan_2027_report.pdf" - | tr -s ' '
}

atlanta=$(report_text atlanta --zone 8a --latitude 33.75 --last-spring-frost 03-25 --first-fall-frost 11-10)
[ "$atlanta" = SKIP ] && { echo "1..0 # SKIP the report needs Playwright's Chromium: python3 -m playwright install chromium"; exit 0; }
north=$(report_text north --zone 4b --latitude 45 --last-spring-frost 05-10 --first-fall-frost 09-30)
example=$(report_text example)                       # no postal code, no site options: the example site
initialized=$(g init "$tmp/example-note" --year 2027 --non-interactive --no-default --no-link)

plan 19

# Atlanta, 33.75° N: published 9 h 54 m on Dec 21 and 4 h 29 m more at the summer solstice (14 h 23 m).
like "$atlanta" "Shortest: 9 h 5[1-7] m \(Dec 2[0-3], 2026\); longest: 14 h 2[0-6] m \(Jun 2[0-3], 2027\)" \
     "day length at 33.75° N is within 3 minutes of published values (9 h 54 m, 14 h 23 m)"
like "$north" "at 45\.0° N\. Shortest: 8 h 4[0-9] m" "and follows the garden's latitude (45° N: about 8 h 45 m at midwinter)"
like "$atlanta" "Day Length at Your Garden" "the report has a chart of day length across the plan's year, titled 'Day Length at Your Garden'"
like "$atlanta" "for latitude: 33\.8 degrees North\." "labeled with the garden's latitude ('for latitude: 33.8 degrees North.')"
like "$atlanta" "Wrong latitude\? .garden config zone --postal" "with a note on how to correct the latitude"
like "$atlanta" "10-hour days" "a line at 10-hour days"
like "$(printf '%s' "$atlanta" | tr '\n' ' ')" "Days under 10 hours \(the dotted line\): Dec [0-9]+ to Jan [0-9]+ each winter\. With so little light" \
     "explained: when days are under 10 hours, and what that does to growth"
like "$(printf '%s' "$(report_text south --zone 10a --latitude 26 --last-spring-frost 01-20 --first-fall-frost 12-20)" | tr '\n' ' ')" \
     "Your days never drop below 10 hours" "where days never fall under 10 hours (26° N), the report says so"
like "$atlanta" "winter slow-down" "with the winter slow-down marked"
like "$atlanta" "last spring frost, Mar 25" "and the frost dates marked (the garden's own: Mar 25)"
like "$north" "USDA ZONE 4B" "the cover names the garden's own zone"
like "$(printf '%s' "$north" | tr '\n' ' ')" "estimates made for zone 8b \(not yet checked for zone 4b\)" \
     "and the footnote says the estimates were made for zone 8b, not for this zone"

moved=$(mkdir -p "$tmp/empty-home" && cd "$tmp/north" && env -u PLAYWRIGHT_BROWSERS_PATH HOME="$tmp/empty-home" "$GARDEN" report build 2>&1)
like "$moved" "found none in $tmp/empty-home/.cache/ms-playwright \(Playwright's default, under HOME=$tmp/empty-home\)" \
     "without Chromium where it looks (a throwaway HOME), the report says where it looked and how to point to it"

TODO="#169 phase 2 (Q1): the winter slow-down from the garden's latitude"
like "$(cd "$tmp/north" && g data sql "SELECT b FROM settings WHERE a = 'winter1_stall_start'" | tail -1)" "^2026-(10-[0-3][0-9]|11-[01][0-9])$" \
     "at 45° N the winter slow-down starts earlier than the 33.5° N estimate's Nov 22"
unset TODO
# The example site (#169 Q2): Lawrence, KS, 66044, for a garden made without a postal code.
like "$initialized" "No postal code: zone, latitude and frost dates are the example site's \(Lawrence, KS, 66044: zone 6b, latitude 39\.0, last spring frost Apr 17, first fall frost Oct 22\)" \
     "without a postal code, garden init says it uses the example site, Lawrence, KS (66044), and its values"
like "$(printf '%s' "$example" | tr '\n' ' ')" "USDA ZONE 6B .*WARNING: no postal code was given, so this plan uses the example site" \
     "and the report's cover says so, with how to give your own"
unlike "$atlanta" "WARNING: no postal code" "(a garden that gave its own site gets no such warning)"
town='fair''burn'                        # split, so this file doesn't name it either
is "$(git -C "$code" grep -il "$town" 2>/dev/null | grep -v '^docs/dev/development_history.md$\|^docs/dev/issues/\|^.claude/HANDOFF.md$' | tr '\n' ' ')" "" \
   "no tracked file outside the project's history names the maintainer's town (#169 Q2, Q4)"
is "$(for workbook in "$code"/data/templates/workbook.ods "$code"/tests/fixtures/garden_plan_2027.ods; do unzip -p "$workbook" content.xml | grep -ci "$town"; done | tr '\n' ' ')" "0 0 " \
   "nor do the workbook template and the fixture (their plan texts say \"the example site\")"
