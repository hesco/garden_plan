#!/usr/bin/env bash
# Acceptance for #216: release-candidate tags of a pre-release, 0.76.0-alpha-rc01, for the alpha.
# Upgrades run in a throwaway clone of this checkout with made-up versions (90.0.0, 90.1.0-alpha-rc01), never GitHub.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0216_alpha_rc_tags.t      or   bash tests/acceptance/0216_alpha_rc_tags.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
python=$(dirname "$GARDEN")/python3
[ -x "$python" ] || python=python3
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME GARDEN_UPGRADE_SOURCE GIT_CONFIG_GLOBAL
py() { (cd "$code" && "$python" -c "$1"); }

plan 7

is "$(py 'from garden import upgrade; t = upgrade.parse_tag("0.76.0-alpha-rc01"); print(t["stage"], t["candidate"])')" "alpha 1" \
   "0.76.0-alpha-rc01 is a version tag: stage alpha, candidate 1"
is "$(py 'from garden import upgrade
tags = ["0.76.0-alpha1", "0.76.0-alpha", "0.76.0-alpha-rc02", "0.75.0", "0.76.0-alpha1-rc1", "0.76.0-alpha-rc01"]
print(" ".join(sorted(tags, key=upgrade.version_key)))')" "0.75.0 0.76.0-alpha-rc01 0.76.0-alpha-rc02 0.76.0-alpha 0.76.0-alpha1-rc1 0.76.0-alpha1" \
   "it sorts after 0.75.0 and before 0.76.0-alpha; -rc02 after -rc01; -alpha1-rc1 between -alpha and -alpha1"
is "$(py 'from garden import upgrade; print(" ".join(c for c in sorted(upgrade.CHANNELS) if upgrade.in_channel("0.76.0-alpha-rc01", c)))')" "all alpha" \
   "garden upgrade offers it on the alpha channel (and all), not on stable, rc or beta"
is "$(py 'from garden import upgrade, version
print(upgrade.current_version("0.76.0-alpha-rc01-3-gabc1234"), version.pep440("0.76.0-alpha-rc01"), version.pep440("0.76.0-alpha-rc01-3-gabc1234"))')" \
   "0.76.0-alpha-rc01 0.76.0a0.dev1 0.76.0a0.dev1+3.gabc1234" \
   "a checkout on it or past it reports that tag, and pip gets a valid version (0.76.0a0.dev1)"
is "$(py 'from garden import version; print(version.pep440("0.76.0-rc1"), version.pep440("0.76.0-beta.2"), version.pep440("0.76.0-alpha1"))')" "0.76.0rc1 0.76.0b2 0.76.0a1" \
   "the pre-release tags garden already knew give pip a valid version too, not 0+unknown"

if git -C "$code" rev-parse --git-dir >/dev/null 2>&1; then
    export GIT_CONFIG_NOSYSTEM=1 GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.org GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.org
    install="$tmp/install"
    git clone -q "$code" "$install" && git -C "$install" checkout -q "$(git -C "$code" rev-parse HEAD)" && git -C "$install" switch -q -C master
    # Only the made-up tags below: on a tagged commit, a real tag beside 90.0.0 would decide what `git describe` says (#256).
    git -C "$install" tag -l | xargs -r git -C "$install" tag -d >/dev/null
    git -C "$install" tag 90.0.0
    git -C "$install" commit -q --allow-empty -m "the alpha's candidate" && git -C "$install" tag 90.1.0-alpha-rc01 && git -C "$install" checkout -q 90.0.0
    gi() { (cd "$tmp/ig" 2>/dev/null || cd "$tmp"; PYTHONPATH="$install" "$python" -m garden "$@" 2>&1); }
    gi init "$tmp/ig" --non-interactive --no-default --no-link --year 2027 >/dev/null
    gi config set upgrade.channel alpha >/dev/null
    up=$(gi -y upgrade install --source "$install"; gi --version)
    down=$(gi -y upgrade install --source "$install" --version 90.0.0; gi --version)
    like "$(printf '%s' "$up" | tail -1) / $(printf '%s' "$down" | tail -1)" "^garden 90\.1\.0-alpha-rc01 / garden 90\.0\.0$" \
         "on the alpha channel, garden upgrade install takes 90.1.0-alpha-rc01 and goes back again, as between any two versions"
    like "$(gi config set upgrade.channel stable >/dev/null; gi upgrade check --source "$install" --no-notes | tail -1)" "^You have the latest version\.$" \
         "on the stable channel it isn't offered"
else
    skip "not a git checkout: no clone to upgrade"
    skip "not a git checkout: no clone to upgrade"
fi
