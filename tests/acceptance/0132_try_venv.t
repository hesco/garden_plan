#!/usr/bin/env bash
# Acceptance for #132 (the try shell sees your venv's packages), now `garden dev try` (#176). Closed.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0132_try_venv.t      or   bash tests/acceptance/0132_try_venv.t
# By hand (#133's recipe): in a try shell, `garden report build` works with your Playwright, and
# `python3 -c 'import garden; print(garden.__file__)'` is under the try's code/.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
python=$(dirname "$GARDEN")/python3
[ -x "$python" ] || python=python3
code=$(cd "$here/../.." && pwd)
git -C "$code" rev-parse --git-dir >/dev/null 2>&1 || { echo "1..0 # SKIP not a git checkout"; exit 0; }

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" GIT_CONFIG_NOSYSTEM=1
export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.org GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.org
unset GARDEN_HOME GARDEN_TRY_PR GARDEN_TRY_FOLDER GARDEN_TRY_YOUR_VENV
git init -q --bare "$tmp/github.git"
git clone -q "$code" "$tmp/checkout" && git -C "$tmp/checkout" checkout -q "$(git -C "$code" rev-parse HEAD)"
git -C "$tmp/checkout" remote set-url origin "$tmp/github.git"
git -C "$tmp/checkout" push -q origin HEAD:refs/pull/7/head
"$python" -m venv "$tmp/yours"                       # a venv of yours, standing in for the one with Playwright
export GARDEN_REPO="$tmp/checkout" GARDEN_TRY_ROOT="$tmp/tries" VIRTUAL_ENV="$tmp/yours"

plan 3

made=$(cd "$tmp" && PYTHONPATH="$tmp/checkout" "$python" -m garden dev try 7 --no-shell 2>&1)
like "$made" "with your venv's packages too .*: $tmp/yours" "garden dev try links the try's venv to the venv you run it from"
pth=$(ls "$tmp"/tries/garden-try-7-*/venv/lib/python*/site-packages/your-venv.pth 2>/dev/null)
like "$(cat "$pth" 2>/dev/null)" "^$tmp/yours/lib/python.*/site-packages$" "with a .pth file, after the try's own packages"
like "$(cd "$tmp" && PYTHONPATH="$tmp/checkout" "$python" -m garden dev try --help | tr -s ' \n' '  ')" "the packages of the venv you run it from" \
     "(the help says so)"
