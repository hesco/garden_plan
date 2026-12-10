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
# The history kept by --clean can't be checked here (see the NOTE above), so every run says how to check it by hand.
# To standard error, so prove shows it even without -v.
by_hand() { diag "$@" >&2; }
by_hand "BY HAND: the try history across tries and --clean is not checked by this script (--clean deletes every try)."
by_hand "Inside a try shell, ~ is the try's own home; your shared history is \$HISTFILE (your real ~/.garden_try_history)."
by_hand "  [your shell] 1. history | tail -2                    # note your last command"
by_hand "  [your shell] 2. scripts/garden-try 148               # any open PR: opens a try shell"
by_hand "  [try shell]  3. echo try-history-check            # one command line ..."
by_hand "  [try shell]  4. grep -c try-history-check \"\$HISTFILE\"   # ... then this one: 1 or more (saved at each prompt)"
by_hand "  [try shell]  5. exit"
by_hand "  [your shell] 6. history | tail -2                    # as in 1, plus the garden-try line: yours is intact"
by_hand "  [your shell] 7. grep -c try-history-check ~/.garden_try_history     # 1 or more"
by_hand "  [your shell] 8. cp ~/.garden_try_history /tmp/try-history.bak; scripts/garden-try --clean"
by_hand "                                                        # says: Your try history (/home/you/.garden_try_history) is kept"
by_hand "  [your shell] 9. grep -c try-history-check ~/.garden_try_history     # still 1 or more"
by_hand "  [your shell] 10. scripts/garden-try 148, then up-arrow in the try  # finds echo try-history-check"
by_hand "Lost it? Restore the copy from step 8: cp /tmp/try-history.bak ~/.garden_try_history"

like "$(cd "$code" && "$python" -m unittest tests.unit.test_garden_try 2>&1 | tail -1)" "^OK" \
     "python3 -m unittest tests.unit.test_garden_try (history saved after each command; your own history intact after exit)"
