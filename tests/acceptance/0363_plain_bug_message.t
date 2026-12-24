#!/usr/bin/env bash
# Acceptance for #363: when garden hits a bug, a plain message, the traceback saved to a file, and how to report it.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0363_plain_bug_message.t      or   bash tests/acceptance/0363_plain_bug_message.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/home/.config" XDG_CACHE_HOME="$tmp/home/.cache"
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN GARDEN_TRACEBACK
mkdir -p "$HOME"

garden() {
    PYTHONPATH="$code" python3 -c 'import sys; from garden import cli; sys.exit(cli.main(sys.argv[1:]))' "$@"
}

# The real garden command, with one command (find) swapped for one that raises what garden didn't expect.
broken_garden() {
    PYTHONPATH="$code" python3 -c '
import sys
from garden import cli, find
def broken(*arguments, **keywords):
    raise RuntimeError("something garden did not expect")
find.run = broken
sys.exit(cli.main(sys.argv[1:]))' "$@"
}

garden init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null 2>&1

plan 7

said=$(broken_garden --data-dir "$tmp/g/data" find kale 2>&1)
status=$?
like "$(printf '%s' "$said" | tr '\n' ' ')" "garden hit a bug while running .garden --data-dir .* find kale.\. This is a bug in garden, not something you did\. The error: RuntimeError: something garden did not expect" \
     "An unexpected error prints, instead of a traceback: what garden was doing (the command), that it is a bug in garden and not something you did, and the error's last line"

saved=$(ls "$tmp/g/data/local/crashes/" 2>/dev/null | head -1)
details=$(cat "$tmp/g/data/local/crashes/$saved" 2>/dev/null | grep -c -E "^(garden|python|platform):|find kale|Traceback")
named=$(printf '%s' "$said" | grep -c "local/crashes/$saved")
is "$details $named" "5 1" \
   "The full traceback is saved to a file in the garden's data folder (local/crashes/<UTC time>.txt, with garden's version, Python's, the platform and the command), and the message names it"

like "$said" "2_something_broke.yml and attach that file. Nothing from your garden is sent unless you choose to add it" \
     "The message says how to report it: the Something broke form (.github/ISSUE_TEMPLATE/), with the file to attach, and nothing from the garden itself unless you choose to"

like "$said" "garden doctor. checks your installation and your garden" \
     "Where garden knows a likely way round, it says so (for example: garden doctor, or --force where a command has it)"

verbose=$(broken_garden --data-dir "$tmp/g/data" -v find kale 2>&1 | grep -c "Traceback (most recent call last)")
variable=$(GARDEN_TRACEBACK=1 broken_garden --data-dir "$tmp/g/data" find kale 2>&1 | grep -c "Traceback (most recent call last)")
plain=$(printf '%s' "$said" | grep -c "Traceback (most recent call last)")
is "$verbose $variable $plain" "1 1 0" \
   "-v (or GARDEN_TRACEBACK=1) still prints the traceback itself, for developers and tests"

is "$status" "1" \
   "The exit code is the same as an error's (ERROR), so scripts see a failure"

unit=$(cd "$code" && python3 -m unittest tests.unit.test_crash 2>&1 | tail -1)
is "$unit" "OK" \
   "A test makes a command raise an unexpected exception and checks the message, the file and the exit code (tests/unit/test_crash.py, which also checks the window: a page or an API call that breaks)"
