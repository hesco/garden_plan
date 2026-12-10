#!/usr/bin/env bash
# Acceptance for #36 (the garden command link). Closed; its acceptance derived from what was built (see the ticket's comment). Links are made in a throwaway folder.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/36_launcher.t      or   bash tests/acceptance/36_launcher.t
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

mkdir -p "$tmp/bin"
program="$tmp/venv-garden"
printf '#!/bin/sh\n' > "$program"; chmod +x "$program"
link="$tmp/bin/garden"
state() { "$python" -c 'import sys; from garden import launcher; print(launcher.state(sys.argv[1], sys.argv[2]))' "$link" "$program"; }

plan 6

is "$(state)" missing "no link: missing"
"$python" -c 'import sys; from garden import launcher; launcher.fix(sys.argv[1], sys.argv[2])' "$link" "$program"
is "$(state)" ok "fix() makes it: ok"
rm "$link"; ln -s /nonexistent "$link"
is "$(state)" dangling "a link to nothing: dangling"
rm "$link"; ln -s /bin/sh "$link"
is "$(state)" wrong "a link to another program: wrong"
rm "$link"; printf 'x' > "$link"
is "$(state)" not-a-link "a real file there: not-a-link, never touched"
like "$(g doctor)" "the garden command" "garden doctor reports the link"
