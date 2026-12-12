#!/usr/bin/env bash
# Acceptance for #126 (the report's values against the frozen legacy report). Wraps tests/acceptance_report.sh, which takes a minute or two.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/126_report_values.t      or   bash tests/acceptance/126_report_values.t
# By hand, and done (2026-12-09): the diagnosis of the maintainer's Kale pages. They match master in every value;
# the 7 "missing" values came from the old legacy build, which the test no longer makes.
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
code=$(g config paths | sed -n 's/^ *program (code) *//p')

plan 1

if ! "$python" -c 'import uno' 2>/dev/null || ! command -v soffice >/dev/null || ! command -v pdftotext >/dev/null; then
    skip "needs LibreOffice, python3-uno and pdftotext (and Chromium for the report)"
else
    like "$(PYTHON="$python" sh "$code/tests/acceptance_report.sh" "$fixture" "$tmp/accept" 2>&1 | tail -3)" "PASSED" \
         "sh tests/acceptance_report.sh passes, against the frozen legacy values"
fi
