#!/usr/bin/env bash
# Acceptance for #50: colored status lines on a terminal, in the color-blind-safe Okabe-Ito palette (the
# maintainer, 2026-12-08), never into a pipe or with NO_COLOR / --no-color / TERM=dumb; GARDEN_COLORS overrides.
# `script` gives garden a real (pseudo) terminal, so its color codes can be counted. Runs the real `garden` command
# (GARDEN=/path/to/garden to choose one) in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0050_colour.t      or   bash tests/acceptance/0050_colour.t
# By hand only (named here so the gap shows): whether the colors are easy to tell apart for your own eyes;
# docs/app/colors.md has a printf that shows all three.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
command -v script >/dev/null || { echo "1..0 # SKIP no \`script\` command (util-linux) to make a terminal"; exit 0; }

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME GARDEN_COLORS GARDEN_COLOURS NO_COLOR
export TERM=xterm-256color
ESC=$'\e'

on_terminal() {   # on_terminal "ENV=… ARGS…": run garden in a pseudo-terminal, output with codes intact
    script -qc "$1" /dev/null 2>&1 | tr -d '\r'
}
codes_in() {      # how many color codes the text holds
    printf '%s' "$1" | grep -c "$ESC\["
}

"$GARDEN" init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null 2>&1
cd "$tmp/g" || exit 1
quoted_garden=$(printf '%q' "$GARDEN")
no_such="plant status 'no|such|planting' --set done"

plan 14

# ---------------------------------------------------------------- the Okabe-Ito defaults (256 colors)
doctor=$(on_terminal "COLORTERM= $quoted_garden doctor --quick")
like "$doctor" "$ESC\[38;5;74mok " "on a terminal, ok lines are sky blue (256-color 74)"
like "$doctor" "$ESC\[38;5;214mWARN" "WARN lines are orange (256-color 214)"
error=$(on_terminal "COLORTERM= $quoted_garden $no_such")
like "$error" "$ESC\[1;38;5;166mgarden: " "error messages are bold vermillion (256-color 166)"

# ---------------------------------------------------------------- exact colors where the terminal has them
doctor=$(on_terminal "COLORTERM=truecolor $quoted_garden doctor --quick")
like "$doctor" "$ESC\[38;2;86;180;233mok " "COLORTERM=truecolor: ok is sky blue 86,180,233"
like "$doctor" "$ESC\[38;2;230;159;0mWARN" "COLORTERM=truecolor: WARN is orange 230,159,0"
error=$(on_terminal "COLORTERM=truecolor $quoted_garden $no_such")
like "$error" "$ESC\[1;38;2;213;94;0mgarden: " "COLORTERM=truecolor: errors are bold vermillion 213,94,0"

# ---------------------------------------------------------------- the words carry the meaning too
plain=$("$GARDEN" doctor --quick 2>&1)
like "$plain" "^ok " "without color, lines still start with ok / WARN / FAIL"

# ---------------------------------------------------------------- no codes where they don't belong
is "$(codes_in "$("$GARDEN" doctor --quick 2>&1)")" 0 "into a pipe: no codes"
is "$(codes_in "$(on_terminal "$quoted_garden doctor --quick --no-color")")" 0 "--no-color: no codes"
is "$(codes_in "$(on_terminal "NO_COLOR=1 $quoted_garden doctor --quick")")" 0 "NO_COLOR=1: no codes"
is "$(codes_in "$(on_terminal "TERM=dumb $quoted_garden doctor --quick")")" 0 "TERM=dumb: no codes"

# ---------------------------------------------------------------- GARDEN_COLORS
chosen=$(on_terminal "GARDEN_COLORS='fail=1;7' $quoted_garden $no_such")
like "$chosen" "$ESC\[1;7mgarden: " "GARDEN_COLORS='fail=1;7': errors as a reversed block"
typo=$(on_terminal "COLORTERM= GARDEN_COLORS='warn=banana' $quoted_garden doctor --quick")
like "$typo" "$ESC\[38;5;214mWARN" "a malformed GARDEN_COLORS entry is ignored: WARN stays orange (rule 9)"
older=$(on_terminal "GARDEN_COLOURS='fail=1;7' $quoted_garden $no_such")
like "$older" "$ESC\[1;7mgarden: " "the earlier spelling, GARDEN_COLOURS, still works (#165)"
