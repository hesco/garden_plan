#!/usr/bin/env bash
# Acceptance for #49 (alpha readiness: README quick start, issue forms). Closed; checks the files.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0049_alpha_readiness.t      or   bash tests/acceptance/0049_alpha_readiness.t
# By hand: following docs/app/install.md and docs/app/getting_started.md (README "Try it" before #159) on a fresh Debian install gets to a report, each step printing what the README
# says. The forms' required fields are checked by GitHub.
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
code=$(g config paths code)

templates="$code/.github/ISSUE_TEMPLATE"

plan 4

# Since #159 the quick start is its own page, linked from the README's contents (changed on purpose, 2026-12-09).
like "$(grep -c "^\*\*[0-9]\. " "$code/docs/app/getting_started.md") $(grep -c "docs/app/getting_started.md" "$code/README.md")" "^[4-9] 1$" \
     "README has a Try it quick start (docs/app/getting_started.md, linked from the README)"
is "$(ls "$templates"/*.yml | grep -v config.yml | xargs -n1 basename | tr '\n' ' ')" "1_ticket.yml 2_something_broke.yml 3_wrong_for_my_area.yml 4_works_on_my_platform.yml " \
   "new issue offers four forms: Ticket, Something broke, Wrong for my area, Works on my platform (#240)"
like "$(cat "$templates/config.yml")" "^blank_issues_enabled: false" "blank issues are off"
like "$(head -15 "$code/README.md")" "zone 8b" "the README says up front that templates and estimates are tuned for zone 8b"
