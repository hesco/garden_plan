#!/usr/bin/env bash
# Acceptance for #73 (the report's plan texts follow the plan year and place; PR #94): a 2028 garden's report says
# "2028 Grow-Bag Garden Plan" in appendices B and C, and neither "2027 Grow-Bag" nor the template's place anywhere.
# Needs Playwright's Chromium (for garden report build) and pdftotext (poppler-utils); skipped without them.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0073_report_plan_texts.t      or   bash tests/acceptance/0073_report_plan_texts.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
command -v pdftotext >/dev/null || { echo "1..0 # SKIP no pdftotext (apt install poppler-utils)"; exit 0; }

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
real_home=$HOME
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
export PLAYWRIGHT_BROWSERS_PATH=${PLAYWRIGHT_BROWSERS_PATH:-$real_home/.cache/ms-playwright}   # your installed Chromium
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }

g init "$tmp/g" --year 2028 --postal 99999 --non-interactive --no-default --no-link >/dev/null   # not the example site
cd "$tmp/g" || exit 1
built=$(g report build)
if printf '%s' "$built" | grep -q "needs Playwright"; then
    echo "1..0 # SKIP the report needs Playwright's Chromium: python3 -m playwright install chromium"; exit 0
fi

plan 5

like "$built" "Wrote $tmp/g/data/local/out/report/garden_plan_2028_report\.pdf" "a 2028 garden's report builds"
pdftotext data/local/out/report/garden_plan_2028_report.pdf "$tmp/report.txt"
appendices=$(sed -n '/^Appendix B/,$p' "$tmp/report.txt")
like "$appendices" "2028 Grow-Bag Garden Plan" "appendices B and C say '2028 Grow-Bag Garden Plan'"
is "$(grep -c '2027 Grow-Bag' "$tmp/report.txt")" 0 "no '2027 Grow-Bag' anywhere in the report"
is "$(grep -c 'the example site' "$tmp/report.txt")" 0 "no 'the example site' (the template's place) anywhere in the report"
like "$(cat "$tmp/report.txt")" "estimates for postal code 99999" "the frost-date note names this garden's place instead"
# Unit test: tests/unit/test_plantexts.py (PlanTextsTest.test_the_new_report_says_2028)
