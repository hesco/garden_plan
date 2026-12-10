#!/usr/bin/env bash
# Acceptance for #30 (default paths per platform). Closed; its acceptance derived from what was built (see the ticket's comment).
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/30_platform_paths.t      or   bash tests/acceptance/30_platform_paths.t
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

recommend() { "$python" -c 'import sys; from garden import paths; print(paths.recommend(sys.argv[1])[sys.argv[2]][0])' "$1" "$2"; }

plan 4

like "$(g config paths)" "^Recommended:" "garden config paths recommends locations for this platform"
like "$(recommend windows code)" "AppData.Local.Programs.garden$" "on Windows, the program under AppData\\Local\\Programs"
like "$(recommend macos code)" "Library/Application Support/garden/program$" "on macOS, under Library/Application Support"
is "$(recommend linux code)" "/usr/local/garden" "on Linux, /usr/local/garden"
