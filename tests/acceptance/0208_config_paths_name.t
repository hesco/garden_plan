#!/usr/bin/env bash
# Acceptance for #208: `garden config paths NAME` prints one path alone, `--json` all of them, so nothing parses the
# human-readable layout. A path not there yet warns with the next step (Q2).
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0208_config_paths_name.t      or   bash tests/acceptance/0208_config_paths_name.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
python=$(dirname "$GARDEN")/python3
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }
# (journal since #154: the garden log's text)
names="platform code data data_local journal workspace gardens user_config cache backups recommended_gardens recommended_workspace recommended_code recommended_launcher recommended_user_config"

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1

plan 9

is "$("$GARDEN" config paths data 2>/dev/null)" "$tmp/g/data" "garden config paths data prints only the data folder's path"
like "$(g config paths)" "^  data folder +$tmp/g/data " "(the same one garden config paths shows)"

missing=$(for name in $names; do [ -n "$("$GARDEN" config paths "$name" 2>/dev/null)" ] || echo "$name"; done | tr '\n' ' ')
is "$missing" "" "each name prints its path"
unknown=$("$GARDEN" config paths nope 2>&1); status=$?
like "$(printf '%s' "$unknown" | tr '\n' ' ') exit $status" "no path named 'nope'\. The names: .*recommended_user_config .* exit 2$" \
     "an unknown name lists the names, and exits non-zero"

json_names=$("$GARDEN" config paths --json | "$python" -c 'import json, sys; print(" ".join(json.load(sys.stdin)))')
is "$json_names" "$names" "garden config paths --json prints every path as one JSON object that parses, with the same names"

like "$(g config paths | head -1) $(g config paths | grep -c '^  ')" "^In use: 1[0-9]$" \
     "garden config paths without a name prints the layout as before"

is "$(grep -l 'config paths | sed' "$here"/*.t | grep -v '/0208_config_paths_name\.t$' | tr '\n' ' ')" "" "the tests ask for a path by name instead of parsing the layout"
like "$(g config paths --help | tr '\n' ' ')" "data_local.*workspace.*backups" "the names are listed in garden config paths --help (and on its Usage page)"

backups=$("$GARDEN" config paths backups 2>"$tmp/warning"); 
like "$(printf '%s %s %s' "$backups" "$(cat "$tmp/warning")" "$(cd "$tmp" && "$GARDEN" config paths workspace 2>&1; echo "exit $?")" | tr '\n' ' ')" \
     "^$tmp/\.backups/garden WARN  backups: it doesn't exist yet: the first backup makes it .*WARN  workspace: no garden found here .*Next: \`garden init\` makes one.* exit 3 ?$" \
     "a path not there yet is printed with a warning that says the next step; none at all warns and exits 3 (Q2)"
