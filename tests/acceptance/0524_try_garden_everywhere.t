#!/usr/bin/env bash
# Acceptance for #524: in a try shell, garden uses the try garden from any folder, ../code included. The rc file
# garden dev try writes is run in an interactive bash, which then asks garden which garden it would use.
#   prove tests/acceptance/0524_try_garden_everywhere.t      or   bash tests/acceptance/0524_try_garden_everywhere.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
repository=$(cd "$here/../.." && pwd)
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
python=$(dirname "$GARDEN")/python3
[ -x "$python" ] || python=python3

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
real_home="$tmp/you"
folder="$tmp/garden-try-999-test"
mkdir -p "$real_home" "$folder/venv/bin" "$folder/home" "$folder/garden" "$folder/code"
: > "$real_home/.bashrc"
ln -s "$GARDEN" "$folder/venv/bin/garden"
(cd "$folder/garden" && "$GARDEN" init --postal-code 66044 -y -q >/dev/null 2>&1 || : > garden.toml)

(cd "$repository" && "$python" -c '
import sys
from garden import dev_try
sys.stdout.write(dev_try.env_text(sys.argv[1], "999", sys.argv[2], None))' "$folder" "$real_home") > "$folder/env"

# What `garden gardens which` says, run from FOLDER inside the try shell.
which_garden_from() {
    printf 'cd "%s"\ngarden gardens which\nexit\n' "$1" \
        | env -i PATH="/usr/bin:/bin" HOME="$real_home" TERM=dumb bash --rcfile "$folder/env" -i 2>/dev/null
}

plan 2

like "$(which_garden_from "$folder/code")" "$folder/garden" \
     "In a try shell, garden uses the try garden from any folder, ../code included: the shell opens it as garden gardens open would (GARDEN_OPEN), named \"try #N\""

mkdir -p "$tmp/another"
(cd "$tmp/another" && "$GARDEN" init --postal-code 66044 -y -q >/dev/null 2>&1 || : > garden.toml)
like "$(which_garden_from "$tmp/another")" "$tmp/another" \
     "A garden.toml in or above the current folder still wins, as anywhere else"

# By hand: docs/dev/recovery.md's entry "garden serve in a try shell: No database at …/code/data/local" is read
# through once, and its way back works.
