#!/usr/bin/env bash
# Acceptance for #44 (garden as an installable package; PR #69): a non-editable copy, as a package manager would
# install it, works on its own: its version, and its own copy of the shipped data. Builds the copy from this checkout
# into a throwaway venv (a minute or so). Runs in a throwaway HOME; never your own garden or venv.
#   prove tests/acceptance/44_packaging.t      or   bash tests/acceptance/44_packaging.t
# Not here: doctor calling a package-manager install "packaged" needs a real /usr/bin/garden; the unit test
# (tests/unit/test_packaging.py) covers it, and #38's .deb shows it for real.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)                  # this checkout: what gets packaged
[ -f "$code/install.sh" ] || { echo "1..0 # SKIP no install.sh (not run from a checkout)"; exit 0; }

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME VIRTUAL_ENV

plan 5

out=$(cd "$tmp" && sh "$code/install.sh" --copy --venv "$tmp/venv" 2>&1)
ok $? "install.sh --copy makes a non-editable install in a new venv"
garden="$tmp/venv/bin/garden"
expected=$(git -C "$code" describe --tags 2>/dev/null)
like "$("$garden" --version 2>&1)" "${expected:-[0-9]+\.[0-9]+}" "garden --version prints the checkout's tagged version"
shipped=$(cd "$tmp" && "$tmp/venv/bin/python" -c 'from garden import paths; print(paths.shipped_data())')   # not from the checkout, which would import its garden
like "$shipped" "^$tmp/venv/lib/python3[0-9.]*/site-packages/garden/_data$" "the copy has its own shipped data, not the checkout's"
init=$("$garden" init "$tmp/g" --non-interactive --no-default --no-link 2>&1)
like "$init" "shipped file\(s\) copied" "garden init finds the crop reference and templates in the copy"
ok $([ -f "$tmp/g/data/crops/crop_reference.json" ]; echo $?) "the new garden has the crop reference"
