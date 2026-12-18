#!/usr/bin/env bash
# Acceptance for #266: the try shell's first line checks that `garden` on PATH is the try's own. It used
# `command -v garden`, which names the shell function `garden gardens shell-init` defines (#211), so every try shell
# said "not ok 1". Here the rc file garden dev try writes is run in an interactive bash, with the real shell function.
#   prove tests/acceptance/0266_try_shell_check.t      or   bash tests/acceptance/0266_try_shell_check.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
repository=$(cd "$here/../.." && pwd)
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
python=$(dirname "$GARDEN")/python3
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
real_home="$tmp/you"
folder="$tmp/garden-try-999-test"
mkdir -p "$real_home" "$folder/venv/bin" "$folder/home" "$folder/garden"
: > "$real_home/.bashrc"

# The rc file garden dev try writes for a try in $folder, and the first line an interactive bash prints with it.
first_line() {
    (cd "$repository" && "$python" -c '
import sys
from garden import dev_try
sys.stdout.write(dev_try.env_text(sys.argv[1], "999", sys.argv[2], None))' "$folder" "$real_home") > "$folder/env"
    env -i PATH="/usr/bin:/bin" HOME="$real_home" TERM=dumb bash --rcfile "$folder/env" -i </dev/null 2>/dev/null \
        | grep -m1 -E '^(not )?ok 1 '
}

plan 2

ln -s "$GARDEN" "$folder/venv/bin/garden"
like "$(first_line)" "^ok 1 - .*found expect path: $folder/venv/bin/garden$" \
     "In a try shell whose garden defines the garden shell function, the first line says ok 1 and names the try's own garden"

rm "$folder/venv/bin/garden"
mkdir -p "$tmp/elsewhere"
ln -s "$GARDEN" "$tmp/elsewhere/garden"
echo "export PATH=\"$tmp/elsewhere:\$PATH\"" > "$real_home/.bashrc"
like "$(first_line)" "^not ok 1 - .*found $tmp/elsewhere/garden, expected $folder/venv/bin/garden" \
     "When the try's own garden isn't first on PATH, the first line still says not ok 1, naming what was found instead"
