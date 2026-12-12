#!/usr/bin/env bash
# Acceptance for #134 (docs: choosing your own colors). Closed; runs the page's own command lines.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/134_colour_docs.t      or   bash tests/acceptance/134_colour_docs.t
# GARDEN_COLORS itself is tested in 50_colour.t. By hand: the page reads well, and the colors suit your eyes.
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

command -v script >/dev/null || { echo "1..0 # SKIP no \`script\` command (util-linux) to make a terminal"; exit 0; }
page="$code/docs/app/colors.md"
export TERM=xterm-256color COLORTERM=truecolor
unset GARDEN_COLORS NO_COLOR
ESC=$'\e'
on_terminal() { script -qc "$1" /dev/null 2>&1 | tr -d '\r'; }
quoted_garden=$(printf '%q' "$GARDEN")

plan 9

like "$(cat "$page" 2>/dev/null | head -1)" "GARDEN_COLORS" "a page in docs/ on choosing your own colors"
# Since #159 the README is a table of contents; the first-run page carries the link it had.
like "$(grep -l 'colors.md' "$code/docs/app/getting_started.md" "$code/docs/app/Usage.options.md" | wc -l)" "^2$" \
     "linked from the first-run page (README.md before #159) and from the --no-color line on the options page (docs/app/Usage.md before #172)"
like "$(cat "$page")" "Okabe" "why these defaults: the Okabe-Ito palette"
like "$(cat "$page")" "38;2;R;G;B" "the codes, in plain words"
like "$(cat "$page")" "NO_COLOR=1" "ready-made choices, down to no color at all"
like "$(sed -n 's/^\(printf .*\)$/\1/p' "$page" | head -1 | bash)" "$ESC\[38;2;86;180;233mok" "the printf that shows all three works"
like "$(on_terminal "GARDEN_COLORS='ok=1;38;2;0;114;178' $quoted_garden doctor --quick")" "$ESC\[1;38;2;0;114;178mok " \
     "trying a color for one command: GARDEN_COLORS=\"ok=1;38;2;0;114;178\" garden doctor --quick"
like "$(on_terminal "GARDEN_COLORS='fail=1;7' $quoted_garden plant status 'no|such|planting' --set done")" "$ESC\[1;7mgarden: " \
     "failures as a solid reversed block"
like "$(on_terminal "GARDEN_COLORS='warn=banana' $quoted_garden doctor --quick")" "$ESC\[38;2;230;159;0mWARN" \
     "a typo in GARDEN_COLORS is ignored: warn stays orange"
