#!/usr/bin/env bash
# Acceptance for #130 (the try opens its own shell), now `garden dev try` (#176). Closed.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0130_garden_try.t      or   bash tests/acceptance/0130_garden_try.t
# Tries are made under GARDEN_TRY_ROOT in this test's own folder, from a clone whose "GitHub" is a local bare
# repository, so it runs offline and --clean here only ever sees this test's tries (#156).
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
python=$(dirname "$GARDEN")/python3                 # the Python that runs this garden
[ -x "$python" ] || python=python3
code=$(cd "$here/../.." && pwd)
git -C "$code" rev-parse --git-dir >/dev/null 2>&1 || { echo "1..0 # SKIP not a git checkout"; exit 0; }

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" GIT_CONFIG_NOSYSTEM=1
export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.org GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.org
unset GARDEN_HOME GARDEN_TRY_PR GARDEN_TRY_FOLDER
git init -q --bare "$tmp/github.git"
git clone -q "$code" "$tmp/checkout" && git -C "$tmp/checkout" checkout -q "$(git -C "$code" rev-parse HEAD)"
git -C "$tmp/checkout" remote set-url origin "$tmp/github.git"
git -C "$tmp/checkout" push -q origin HEAD:refs/heads/master HEAD:refs/pull/7/head
export GARDEN_REPO="$tmp/checkout" GARDEN_TRY_ROOT="$tmp/tries"
dev() { (cd "$tmp" && PYTHONPATH="$tmp/checkout" "$python" -m garden dev "$@" 2>&1); }

plan 9

made=$(dev try 7 --no-shell)
folder=$(ls -d "$tmp"/tries/garden-try-7-* 2>/dev/null | head -1)
like "$made" "^Ready\. Open its shell with:  garden dev try 7" "garden dev try N sets up a try for pull request N"
is "$(cd "$folder" && ls | tr '\n' ' ')" "code env garden home repository venv " \
   "its own worktree of the PR's code, venv, HOME and garden"
# The version names a commit either way: a bare tag on a tagged commit, or TAG-N-gHASH past one (#256).
try_version=$(env -u PYTHONPATH "$folder/venv/bin/garden" --version | sed 's/^garden //; s/-dirty$//')
is "$(git -C "$code" rev-parse --short=7 "$try_version^{commit}" 2>&1)" "$(git -C "$code" rev-parse --short=7 HEAD)" \
   "and the try's garden runs the PR's code"
ok "$([ -f "$folder/garden/data/local/garden.sqlite" ]; echo $?)" "the 2027 fixture garden is loaded"
like "$(dev try 7 --no-shell)" "the try for #7 made earlier: $folder" "garden dev try N again re-enters it, without setup"
like "$(grep -c 'PS1="(try #7) \$PS1"' "$folder/env")" "^1$" "the try shell's prompt starts (try #N)"
like "$(cat "$folder/env")" "HISTFILE=\"$HOME/\.garden_try_history\"" "every try shell shares one history (~/.garden_try_history)"

bad=$(dev try abc; echo "exit $?")
like "$bad" "'abc' is not a pull request number" "a bad entry fails gracefully, from your own shell"
like "$(dev try --clean | tr '\n' ' ')" "^Removed 1 try folder\(s\).*\.garden_try_history\) is kept\." \
     "--clean removes this checkout's tries and keeps the history"
