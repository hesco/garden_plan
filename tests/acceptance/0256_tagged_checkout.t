#!/usr/bin/env bash
# Acceptance for #256: the acceptance tests that tag a throwaway clone pass on a checkout sitting exactly on a release
# tag, as well as one commit past it.
# Runs 0130, 0151 and 0216 again from a throwaway clone of this checkout, first with a made-up release tag on its HEAD
# (1.0.0, so `git describe` prints a bare tag; older than the tests' made-up 90.x versions), then one commit later. Never touches your own tags or garden.
#   prove tests/acceptance/0256_tagged_checkout.t      or   bash tests/acceptance/0256_tagged_checkout.t
set -u
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"

GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
code=$(cd "$here/../.." && pwd)
git -C "$code" rev-parse --git-dir >/dev/null 2>&1 || { echo "1..0 # SKIP not a git checkout"; exit 0; }
[ "$(git -C "$code" rev-parse --is-shallow-repository)" = false ] \
    || { echo "1..0 # SKIP a shallow clone: 0130 pushes this history to a stand-in, which git refuses from a shallow one"; exit 0; }

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export GIT_CONFIG_NOSYSTEM=1 GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.org GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.org
unset PYTHONUNBUFFERED

tagged="$tmp/tagged"
git clone -q "$code" "$tagged"
git -C "$tagged" checkout -q "$(git -C "$code" rev-parse HEAD)"
git -C "$tagged" switch -q -C master
git -C "$tagged" tag -l | xargs -r git -C "$tagged" tag -d >/dev/null   # its own tag alone on HEAD
git -C "$tagged" tag 1.0.0

# Prints the failures of one test file run from the clone, TODO lines left out; nothing when it passes.
failures_of() {
    (cd "$tagged" && bash "tests/acceptance/$1" 2>&1) \
        | grep -E '^not ok' \
        | grep -v '# TODO'
}

plan 7

is "$(git -C "$tagged" describe --tags)" "1.0.0" "the clone sits exactly on a release tag"
is "$(failures_of 0151_upgrade.t)" "" "on a checkout at a release tag, 0151_upgrade.t passes"
is "$(failures_of 0216_alpha_rc_tags.t)" "" "on a checkout at a release tag, 0216_alpha_rc_tags.t passes"
is "$(failures_of 0130_garden_try.t | grep "runs the PR's code")" "" \
   "on a checkout at a release tag, 0130_garden_try.t test 3 (the try's garden runs the PR's code) passes"

git -C "$tagged" commit -q --allow-empty -m "one commit past the tag"
is "$(failures_of 0151_upgrade.t)" "" "one commit past a tag, 0151_upgrade.t still passes"
is "$(failures_of 0216_alpha_rc_tags.t)" "" "one commit past a tag, 0216_alpha_rc_tags.t still passes"
is "$(failures_of 0130_garden_try.t | grep "runs the PR's code")" "" "one commit past a tag, 0130_garden_try.t test 3 still passes"

# The fifth acceptance test (the throwaway clones carry only the made-up tags) is the fix itself, in 0151 and 0216:
# a real tag left beside 90.0.0 is what made the tests above fail (checked: with master's three files, tests 2-4 fail).
