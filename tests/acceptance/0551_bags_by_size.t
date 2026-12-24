#!/usr/bin/env bash
# Acceptance for #551: the Shopping list's bags by size, smallest first; no size with nothing needed.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove -v tests/acceptance/0551_bags_by_size.t      or   bash tests/acceptance/0551_bags_by_size.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/home/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN GARDEN_OPEN_NAME
mkdir -p "$HOME"
garden() { PYTHONPATH="$code" python3 -m garden "$@"; }

garden gardens sample spring >/dev/null 2>&1
sample="$HOME/Documents/garden_plans/sample_spring"

plan 2

sizes=$(garden --data-dir "$sample/data" shop 2>/dev/null \
  | awk '/^  size /{in_bags=1; next} in_bags && /^  [0-9]/{print $1} in_bags && /^$/{exit}')
in_order=$(printf '%s\n' $sizes | sort -n | tr '\n' ' ')
size_count=$(printf '%s\n' $sizes | grep -c .)
is "$(printf '%s ' $sizes)| at least two: $([ "$size_count" -ge 2 ] && echo yes)" "$in_order| at least two: yes" \
   "The Shopping list lists bags by size in gallons, smallest first, in the window and in garden shop (@hesco, in chat, 2026-12-24 14:42)"
# By eye: Shopping list in the window, the Bags table's Size (gal) column reads smallest to largest.

never_zero=$(cd "$code" && python3 -m unittest tests.unit.test_shopping.ShoppingTest.test_a_size_with_nothing_needed_is_never_listed_even_when_owned 2>&1 | tail -1)
is "$never_zero" "OK" \
   "A size whose Needed is 0 is never listed, even when bags of that size are owned; a size needed but already owned in full stays, with To buy 0"
