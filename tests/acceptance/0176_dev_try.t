#!/usr/bin/env bash
# Acceptance for #176: `garden dev try` and `garden dev recipe` replace scripts/, which is gone.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0176_dev_try.t      or   bash tests/acceptance/0176_dev_try.t
# Tries are made under GARDEN_TRY_ROOT in this test's own folder, from a clone whose "GitHub" is a local bare
# repository: offline, and --clean only ever sees this test's tries.
# By hand: in a real try shell, the prompt reads (try #N) and its first line is "ok 1 - `which garden` found ...".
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
unset GARDEN_HOME GARDEN_TRY_PR GARDEN_TRY_FOLDER
git init -q --bare "$tmp/github.git"
git clone -q "$code" "$tmp/checkout" && git -C "$tmp/checkout" checkout -q "$(git -C "$code" rev-parse HEAD)"
git -C "$tmp/checkout" remote set-url origin "$tmp/github.git"
git -C "$tmp/checkout" push -q origin HEAD:refs/heads/master HEAD:refs/pull/7/head
export GARDEN_TRY_ROOT="$tmp/tries"
dev() { (cd "$tmp" && GARDEN_REPO="$tmp/checkout" PYTHONPATH="$tmp/checkout" "$python" -m garden dev "$@" 2>&1); }
outside_history() {   # tracked files that mention $1, apart from the project's history and the tests that check it
    git -C "$code" grep -l "$1" -- ':!docs/dev/issues' ':!docs/dev/development_history.md' ':!.claude/HANDOFF.md' \
        ':!tests/acceptance/0176_dev_try.t' ':!tests/acceptance/0165_docs_as_it_is.t' ':!tests/acceptance/0029_images.t' \
        | xargs -r grep -L "replaced \`*scripts/\|ported from scripts/" | tr '\n' ' '
}

plan 13

like "$(dev try 7 --no-shell)" "^Ready\. Open its shell with:  garden dev try 7" \
     "garden dev try N does what scripts/garden-try did: a worktree, venv, HOME and garden for PR N (0130_garden_try.t has the rest)"
outside=$(mkdir -p "$tmp/not-a-checkout" && cd "$tmp" && GARDEN_REPO="$tmp/not-a-checkout" PYTHONPATH="$tmp/checkout" \
          "$python" -m garden dev try 7 2>&1; echo "exit $?")
like "$outside" "needs a git checkout of garden: git clone https://github.com/hesco/garden_plan" \
     "outside a git checkout of garden, it says it needs one and how to make one"
like "$outside" "^exit 3$" "and exits 3 (a message, not a crash)"

like "$(dev recipe --help | tr -s ' \n' '  ')" "usage: garden dev recipe .*N CHECKS\.md" "the PR recipe tool is garden dev recipe (Q2)"
is "$(grep -l 'garden dev recipe' "$code/.claude/CLAUDE.md" "$code/docs/CONTRIBUTING.md" "$code/docs/app/Usage.garden.dev.md" | wc -l)" 3 \
   ".claude/CLAUDE.md, docs/CONTRIBUTING.md and its Usage page name it"
is "$(git -C "$code" ls-files scripts | wc -l)" 0 "scripts/ is gone"
is "$(outside_history 'scripts/garden-try\|scripts/pr-test-recipe\|pr-test-recipe\b\|scripts/README')" "" \
   "and no file, doc, test, template or CI step refers to it (apart from saying what replaced it)"
like "$(sed -n '/1\. Set up/,/2\. Check/p' "$code/.github/pull_request_template.md" | tr '\n' ' ')" "garden dev try NN" \
     "the PR template's step 1 reads garden dev try N"
like "$(cat "$code/docs/app/feedback.md")" "garden dev try 123 .*the pull request's number" \
     "docs/app/feedback.md tells whoever reported a problem how to try its fix before it's merged"

echo "# a new commit on the pull request" >> "$tmp/checkout/README.md"
git -C "$tmp/checkout" commit -qam "a new commit on the PR" && git -C "$tmp/checkout" push -q origin HEAD:refs/pull/7/head
like "$(dev try 7 --no-shell | tr '\n' ' ')" "#7 has new commits since this try: .*garden dev try 7 --new" \
     "re-entering a try whose pull request has moved on says so"
folder=$(ls -d "$tmp"/tries/garden-try-7-* | head -1)
pulled=$(cd "$folder/code" && git pull -q 2>&1; tail -1 README.md)
is "$pulled" "# a new commit on the pull request" "and a plain git pull in the try brings those commits (its branch follows pull/N/head)"
like "$(grep -c 'PS1="(try #7) \$PS1"' "$folder/env")" "^1$" "the try shell marks its prompt (try #N)"
like "$(cat "$folder/env")" "which garden.*found" "and its first line checks that garden on PATH is the try's own"
