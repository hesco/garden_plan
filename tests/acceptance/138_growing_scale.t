#!/usr/bin/env bash
# Acceptance for #138 (garden init asks your growing scale). Not built yet: every line is TODO.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/138_growing_scale.t      or   bash tests/acceptance/138_growing_scale.t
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

plan 4
TODO="#138: the growing scale (waiting on its Questions on Design)"

like "$(g init --help)" "--scale" \
     "garden init asks at what scale you grow food (--scale answers it), recorded as growing.scale"
g init "$tmp/scaled" --non-interactive --no-default --no-link --year 2027 --scale "weekend warrior" >/dev/null
like "$(cd "$tmp/scaled" && g config get growing.scale)" "^weekend warrior$" "each answer sets defaults for settings with no value yet, never overwriting yours"
like "$(cd "$tmp/scaled" && g config set growing.scale "homestead operator")" "Saved" "garden config set changes any of them afterwards"
like "$(cd "$tmp/scaled" && g config show)" "from the scale" "garden config show says which values came from the scale's defaults"
