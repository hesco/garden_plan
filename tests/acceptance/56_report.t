#!/usr/bin/env bash
# Acceptance for #56 (the report from the database, without LibreOffice). Closed; tested as it behaves on master.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/56_report.t      or   bash tests/acceptance/56_report.t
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
g -y -q data import-ods "$fixture" >/dev/null
code=$(g config paths | sed -n 's/^ *program (code) *//p')

mkdir -p "$tmp/no-uno" "$tmp/no-lo-bin"
printf 'raise ImportError("uno hidden by the acceptance test")\n' > "$tmp/no-uno/uno.py"
for tool in sh git env dirname basename uname; do
    found=$(command -v "$tool") && ln -s "$found" "$tmp/no-lo-bin/$tool"
done

plan 3

started=$(date +%s)
built=$(PYTHONPATH="$tmp/no-uno${PYTHONPATH:+:$PYTHONPATH}" PATH="$tmp/no-lo-bin" "$GARDEN" report build 2>&1)
seconds=$(( $(date +%s) - started ))
if printf '%s' "$built" | grep -qi "chromium\|playwright"; then
    skip "the report needs Chromium (playwright install chromium)"
else
    like "$(ls data/local/out/report/*.pdf 2>/dev/null) in ${seconds}s" "\.pdf in ([0-9]|[1-5][0-9])s$" \
         "garden report build writes the PDF in seconds with LibreOffice uninstalled"
fi
like "$(cd "$code" && "$python" -m unittest tests.unit.test_report 2>&1 | tail -1)" "^OK" "python3 -m unittest tests.unit.test_report"
# Changed on purpose after this closed: --legacy was removed after 0.29.0 (#56 phase 6). 53_scripts_audit.t checks it
# says so; every value of the legacy report is checked against its frozen values in 126_report_values.t.
like "$({ g report build --legacy; echo "exit $?"; } | tr '\n' ' ')" "removed after 0\.29\.0.*exit 1" \
     "garden report build --legacy: removed since (#56 phase 6), and says so"
