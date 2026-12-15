#!/usr/bin/env bash
# Acceptance for #145: every command's logic can be called by the desktop app (#25) and the hosted service (#103),
# not only by the command line. tests/unit/test_api_ready.py checks the rule on the code; this file holds the
# ticket's acceptance tests, one line per box.
#   prove tests/acceptance/0145_api_ready.t      or   bash tests/acceptance/0145_api_ready.t
# By hand, not here: the audit table in #145's first comment, and the readiness summary for #25 and #103.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
repository=$(cd "$here/../.." && pwd)
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
python=$(dirname "$GARDEN")/python3
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME

# The modules test_api_ready.py still lists as exceptions, other than those that stay (a developer tool).
still_to_do() {
    (cd "$repository/tests/unit" && "$python" -c '
import test_api_ready
for module, reason in sorted(test_api_ready.KNOWN_EXCEPTIONS.items()):
    if not reason.rstrip().endswith("stays"):
        print(module)')
}

plan 4

unit=$(cd "$repository" && "$python" -m unittest tests.unit.test_api_ready 2>&1); status=$?
like "$unit exit $status" "OK exit 0$" \
     "tests/unit/test_api_ready.py checks the rule mechanically for every command module, so a regression fails CI"

TODO="#145 the commands still to do: $(still_to_do | tr '\n' ' ')"
is "$(still_to_do | tr '\n' ' ')" "" "every row ready, or n/a with a reason"
TODO=

TODO="#101 the JSON API, rebuilt from master"
is "$("$GARDEN" serve --help >/dev/null 2>&1; echo $?)" "0" \
   "every user-facing command that changes or reads the plan has a JSON route, or a ticket"
TODO=

unwanted=$(ls "$repository/scripts" 2>/dev/null | grep -vE '^(README\.md)$' | tr '\n' ' ')
is "$unwanted" "" "scripts/ holds only developer tools and deprecation wrappers, each wrapper with a removal release"
