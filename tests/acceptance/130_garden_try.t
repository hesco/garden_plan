#!/usr/bin/env bash
# Acceptance for #130 (garden-try opens the try shell itself). Closed; offline parts only.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/130_garden_try.t      or   bash tests/acceptance/130_garden_try.t
# Not run here: a real try needs the PR from GitHub. By hand (#131's recipe): open a try, `exit`, re-enter it, and
# check up-arrow finds another try's commands while your own tab's history is as you left it.
# NEVER run `garden-try --clean` here: it removes every /tmp/garden-try-* folder on the machine, including the try
# shell this test may be running in (it did, 2026-12-09). Only --help and a refused PR number are run; neither touches
# a folder or a repository.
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

try="$code/scripts/garden-try"
[ -x "$try" ] || { echo "1..0 # SKIP no scripts/garden-try in $code"; exit 0; }

plan 5

like "$("$try" --help)" "garden-try 82 +# again \(after .exit.\): back into the same try, no setup" \
     "garden-try N sets up the try and opens its shell; again, it re-enters it (--new for a fresh one)"
bad=$(cd "$tmp" && "$try" abc 2>&1; echo "exit $?")    # refused before any git operation or folder
like "$bad" "'abc' is not a pull request number\. usage: garden-try" "a bad entry fails gracefully, from your own shell"
like "$bad" "exit 2" "(with a non-zero exit)"
like "$("$try" --help)" "~/\.garden_try_history, saved after each command and kept by --clean" \
     "one history file for every try shell, kept by --clean"
like "$(cd "$code" && "$python" -m unittest tests.unit.test_garden_try 2>&1 | tail -1)" "^OK" \
     "python3 -m unittest tests.unit.test_garden_try (history saved after each command; your own history intact after exit)"
