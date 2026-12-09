#!/usr/bin/env bash
# Acceptance for #23 (install apart from the workspace). Closed; its acceptance derived from what was built (see the ticket's comment).
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/23_install_apart.t      or   bash tests/acceptance/23_install_apart.t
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
g -y -q data import-ods "$fixture" >/dev/null
code=$(g config paths | sed -n 's/^ *program (code) *//p')

plan 5

paths=$(g config paths)
like "$paths" "^  program \(code\) +$code$" "the program lives in one place"
like "$paths" "^  data folder +$tmp/g/data +\[garden.toml in $tmp/g\]" "and the garden in another, found by its garden.toml"
steps=$(g plant list --enabled | wc -l)
mkdir -p "$tmp/g/notes"
is "$(cd "$tmp/g/notes" && g plant list --enabled | wc -l)" "$steps" "garden runs from anywhere inside the garden folder"
is "$(cd "$tmp" && g --data-dir "$tmp/g/data" plant list --enabled | wc -l)" "$steps" "or from anywhere with --data-dir"
is "$(cd "$tmp" && GARDEN_HOME="$tmp/g/data" "$GARDEN" plant list --enabled 2>&1 | wc -l)" "$steps" "or with GARDEN_HOME"
