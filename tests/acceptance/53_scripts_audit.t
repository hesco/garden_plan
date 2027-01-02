#!/usr/bin/env bash
# Acceptance for #53 (scripts/ tools to garden targets). 
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/53_scripts_audit.t      or   bash tests/acceptance/53_scripts_audit.t
# By hand: "every script in the audit is marked done, a wrapper, or legacy-only" is the ticket's table.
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

plan 2

like "$({ g report build --legacy; echo "exit $?"; } | tr '\n' ' ')" "was removed after 0\.29\.0.*exit [1-9]" "garden report build --legacy is gone (it says so, and stops)"

# A wrapper hands over to the garden command and says so; developer tools (garden-try, pr-test-recipe) are not .py.
TODO="#29 (PR #77): scripts/fetch_photos.py becomes garden images"
is "$(for script in "$code"/scripts/*.py; do head -40 "$script" | grep -qi "wrapper" || basename "$script"; done)" "" \
   "after #56 phase 6, scripts/ holds only wrappers"
