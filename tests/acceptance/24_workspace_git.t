#!/usr/bin/env bash
# Acceptance for #24 (a garden is its own git repository; PR #67): init makes the repository, save commits it (and
# pushes when asked, never forced), the database stays out, doctor reports it. The #92 part (save as a function that
# returns what it did) is tests/unit/test_workspace_git.py. Runs the real `garden` command (GARDEN=/path/to/garden to
# choose one) in a throwaway HOME; never your own garden.
#   prove tests/acceptance/24_workspace_git.t      or   bash tests/acceptance/24_workspace_git.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
command -v git >/dev/null || { echo "1..0 # SKIP no git (garden falls back to archives without it)"; exit 0; }
fixture="$here/../fixtures/garden_plan_2027.ods"

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.org GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.org
unset GARDEN_HOME GIT_CONFIG_GLOBAL
g() { "$GARDEN" "$@" 2>&1; }

plan 10

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
like "$(git log --oneline 2>&1)" "garden init" "init makes the garden a repository, with a first commit"
is "$(git ls-files | grep -c sqlite)" 0 "the database is not committed"

g -y -q data import-ods "$fixture" >/dev/null
like "$(g save -m 'the 2027 plan')" "Committed in $tmp/g: [0-9a-f]+ the 2027 plan" "save makes one commit of the whole garden"
out=$(g save); status=$?
like "$out" "Nothing to commit" "save again: nothing to commit"
is "$status" 3 "and says so with exit 3"
is "$(git ls-files | grep -c sqlite)" 0 "still no database in the repository after a save"

git init -q --bare "$tmp/remote.git" && git remote add origin "$tmp/remote.git"
g config set save.push true >/dev/null
g plant enable "Kale 'Dwarf Siberian'" --bags 1 -y >/dev/null
like "$(g save -m kale)" "pushed [A-Za-z0-9_-]+ to origin" "with save.push = true it pushes to save.remote"
like "$(git -C "$tmp/remote.git" log --oneline -1)" "kale" "the remote has the commit"
like "$(g doctor)" "garden is a git repository \(branch [A-Za-z0-9_-]+\), all saved" "doctor reports the repository's state"

g init "$tmp/nogit" --no-git --non-interactive --no-default --no-link >/dev/null
ok $([ ! -d "$tmp/nogit/.git" ]; echo $?) "--no-git makes no repository"
