#!/usr/bin/env bash
# Acceptance for #259: 0154_garden_log.t test 17 counted entries from a date onward, so it failed on any day after
# the one it was written: entries logged without --date carry the day the test runs. It now lists one day.
#   prove tests/acceptance/0259_log_test_any_day.t      or   bash tests/acceptance/0259_log_test_any_day.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }

plan 1

like "$(bash "$here/0154_garden_log.t" 2>&1 | grep -E '^(not )?ok 17 ')" "^ok 17 " \
     "0154_garden_log.t test 17 passes on any date: it lists one day (--since 2026-12-14 --until 2026-12-14)"
