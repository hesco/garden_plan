#!/usr/bin/env bash
# Acceptance for #226: every --help ends with the version that's running, as `garden --version` prints it, while the
# Usage pages (which begin with that same --help) still carry no version, so rebuilt pages don't conflict on every
# merge (#187). The pages are rebuilt in a throwaway copy of the code (never your checkout).
#   prove tests/acceptance/0226_help_version.t      or   bash tests/acceptance/0226_help_version.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
python=$(dirname "$GARDEN")/python3
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME

plan 3

version=$(cd "$tmp" && "$GARDEN" --version)
last_lines=$(cd "$tmp" && for words in "" "gardens" "gardens open"; do "$GARDEN" $words --help | tail -1; done | sort -u)
is "$last_lines" "$version (garden --version)" \
   "garden --help, a target's --help and a subcommand's --help each end with the version, as garden --version prints it"

copy="$tmp/code"
mkdir -p "$copy"
(cd "$code" && tar cf - --exclude=.git --exclude='__pycache__' --exclude='data/local' --exclude='data/zones' \
    garden docs .claude README.md) | (cd "$copy" && tar xf -)
g() { (cd "$tmp" && PYTHONPATH="$copy" "$python" -m garden "$@" 2>&1); }
g docs rebuild >/dev/null
is "$(grep -l '(garden --version)' "$copy"/docs/app/Usage.md "$copy"/docs/app/Usage.*.md)" "" \
   "the Usage pages, rebuilt from that --help, carry no version line (#187)"
g docs rebuild --check >/dev/null; is "$?" 0 "garden docs rebuild --check passes"
