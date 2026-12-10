#!/usr/bin/env bash
# Acceptance for #151 (garden upgrade, the CLI part). Runs the real `garden` command (GARDEN=/path/to/garden to choose
# one) in a throwaway HOME, on a fresh garden; never your own garden. Newer versions come from a stand-in: a bare git
# repository in the test's folder, with tags (--source), never GitHub. "Offline" is a source that can't be reached.
#   prove tests/acceptance/151_upgrade.t      or   bash tests/acceptance/151_upgrade.t
# A release or package install isn't checked yet (#151 Q2); `check` says so and points to the releases page.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
command -v git >/dev/null || { echo "1..0 # SKIP needs git"; exit 0; }
GARDEN=$(command -v "$GARDEN")
python=$(dirname "$GARDEN")/python3                 # the Python that runs this garden
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME GARDEN_UPGRADE_SOURCE
g() { "$GARDEN" "$@" 2>&1; }

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
current=$(g --version | sed 's/^garden //; s/-[0-9]*-g[0-9a-f]*//; s/-dirty$//')

# The stand-in: the version you run, two newer ones, and a tag that isn't a version.
git init -q --bare "$tmp/stand-in.git"
git init -q "$tmp/work"
git -C "$tmp/work" -c user.email=test@example.org -c user.name=test commit -q --allow-empty -m stand-in
newer_one=$("$python" -c 'import sys; parts = sys.argv[1].split("."); parts[-2] = str(int(parts[-2]) + 1); parts[-1] = "0"; print(".".join(parts))' "$current")
newer_two=$("$python" -c 'import sys; parts = sys.argv[1].split("."); parts[-2] = str(int(parts[-2]) + 2); parts[-1] = "0"; print(".".join(parts))' "$current")
for tag in "$current" "$newer_one" "$newer_two" nightly; do git -C "$tmp/work" tag "$tag"; done
git -C "$tmp/work" push -q "$tmp/stand-in.git" --tags 2>/dev/null

plan 11

checked=$(g upgrade check --source "$tmp/stand-in.git"; echo "exit $?")
like "$checked" "^You run garden $current \(a git checkout; newer tags from $tmp/stand-in.git\)" \
     "garden upgrade check says what you run and where it looks"
like "$checked" "^The latest is $newer_two\. Before upgrading: garden upgrade backup" "and names the latest newer version"
is "$(g upgrade check --source "$tmp/stand-in.git" --all-versions | sed -n '/^Newer versions/,/^The latest/p' | sed -n '2,3p' | tr -d ' ' | tr '\n' ' ')" \
   "$newer_one $newer_two " "--all-versions lists each newer one, oldest first"
git init -q --bare "$tmp/latest.git"
git -C "$tmp/work" push -q "$tmp/latest.git" "refs/tags/$current" 2>/dev/null
like "$({ g upgrade check --source "$tmp/latest.git"; echo "exit $?"; } | tail -2 | tr '\n' ' ')" "^You have the latest version\. exit 3 $" \
     "or says you have the latest (exit 3: nothing to do)"

offline=$(g upgrade check --source "$tmp/no-such-place.git" --timeout 1; echo "exit $?")
like "$offline" "^WARN  no answer from $tmp/no-such-place\.git within 1 s: couldn't check" "offline, check says it couldn't check within the timeout"
like "$offline" "^exit 0$" "and exits without an error (rule 9)"

backed_up=$(g upgrade backup)
like "$backed_up" "^database: $tmp/g/data/local/backup/garden\.sqlite\.[0-9-]+\.before-upgrade$" \
     "garden upgrade backup copies the database, timestamped, under data/local/backup/"
like "$backed_up" "^text: +$tmp/g/data/local/backup/text\.[0-9-]+\.before-upgrade\.tar\.gz$" "and archives the text"
is "$(tar tzf "$tmp"/g/data/local/backup/text.*.tar.gz | grep -c 'local/backup\|garden\.sqlite')" 0 \
   "(the archive leaves out earlier backups and the database, which is copied on its own)"

like "$("$python" -c 'import sys; from garden import upgrade; found = upgrade.check(source=sys.argv[1]); print(sorted(found), found["latest"])' "$tmp/stand-in.git")" \
     "^\['checked', 'current', 'kind', 'latest', 'newer', 'note', 'source'\] $newer_two$" \
     "each target's logic is an importable function returning data (upgrade.check, upgrade.backup), for the GUI (#152)"

TODO="#151: garden upgrade download and install"
like "$(g upgrade download --source "$tmp/stand-in.git" --dry-run)" "$newer_two" \
     "garden upgrade download defaults to the latest, --version V fetches V; install backs up, installs, migrates, runs doctor"
