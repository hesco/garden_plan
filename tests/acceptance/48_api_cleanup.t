#!/usr/bin/env bash
# Acceptance for #48 (API clean-up: init questions, doctor findings, link check as data). Closed; its acceptance derived from what was built (see the ticket's comment).
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/48_api_cleanup.t      or   bash tests/acceptance/48_api_cleanup.t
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

plan 3

like "$("$python" -c 'from garden import init; print(len(init.QUESTIONS), init.QUESTIONS[0].key, init.QUESTIONS[0].flag)')" "^1[0-9] plan\.year --year$" \
     "garden init's questions are data: key, flag, label"
like "$("$python" -c 'from garden import doctor; findings = doctor.diagnose(quick=True); print(type(findings[0]).__name__, findings[0].level)')" "^Finding (ok|warn|fail)$" \
     "doctor's checks return findings (level, text, how to fix)"
like "$("$python" -c 'from garden import launcher; print(sorted(launcher.survey()))' 2>&1)" "command" \
     "the command-link check is in launcher, returning what it found"
