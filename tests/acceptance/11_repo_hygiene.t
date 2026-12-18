#!/usr/bin/env bash
# Acceptance for #11 (repo hygiene). Checks the code checkout garden runs from.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/11_repo_hygiene.t      or   bash tests/acceptance/11_repo_hygiene.t
# By hand: "a decision on history is recorded here" is the maintainer's, on the ticket.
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

if ! git -C "$code" rev-parse --git-dir >/dev/null 2>&1; then
    for i in 1 2; do skip "garden is not running from a git checkout"; done
else
    is "$(git -C "$code" ls-files | grep -E '\.(ods|pdf|sqlite)$' | grep -vx -e tests/fixtures/garden_plan_2027.ods -e data/templates/workbook.ods)" "" \
       "git ls-files lists no generated .ods, .pdf or .sqlite other than the test fixture (and the workbook template)"
    is "$(cd "$code" && git check-ignore garden_plan_2028.ods data/local/garden.sqlite)" "garden_plan_2028.ods
data/local/garden.sqlite" "git check-ignore garden_plan_2028.ods data/local/garden.sqlite ignores both"
fi
