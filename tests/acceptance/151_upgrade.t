#!/usr/bin/env bash
# Acceptance for #151 (garden upgrade, the CLI part): steps 1 (#158) and 2. Runs the real `garden` command
# (GARDEN=/path/to/garden to choose one) in a throwaway HOME and cache, on a fresh garden; never your own garden.
# Newer versions come from a stand-in: a bare git repository in the test's folder, with tags, a merged pull request
# and annotated release notes (--source or GARDEN_UPGRADE_SOURCE), never GitHub. "Offline" is a source that can't be
# reached. Checking GitHub itself runs only with GARDEN_TEST_NETWORK=1.
#   prove tests/acceptance/151_upgrade.t      or   bash tests/acceptance/151_upgrade.t
# By hand: on GitHub, the release notes' "diff against the previous version" link opens the compare page.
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
bump() { "$python" -c 'import sys; parts = sys.argv[1].split("."); parts[-2] = str(int(parts[-2]) + int(sys.argv[2])); parts[-1] = "0"; print(".".join(parts))' "$current" "$1"; }
newer_one=$(bump 1)
newer_two=$(bump 2)

# The stand-in: the version you run; a pull request merged; a release candidate, then the release, with its notes;
# then a beta of the next; and a tag that isn't a version.
stand_in="$tmp/stand-in.git"
work="$tmp/work"
git init -q --bare "$stand_in"
git init -q -b master "$work"
in_work() { git -C "$work" -c user.email=test@example.org -c user.name=test "$@"; }
in_work commit -q --allow-empty -m start
in_work tag "$current"
in_work checkout -q -b feature
in_work commit -q --allow-empty -m "the work"
in_work checkout -q master
in_work merge -q --no-ff feature -m "Merge pull request #158 from hesco/issue-151-upgrade

garden upgrade check and backup"
in_work tag "$newer_one-rc1"
in_work tag -a "$newer_one" -m "Upgrades you can check for, and back up before."
in_work commit -q --allow-empty -m next
in_work tag "$newer_two-beta1"
in_work tag nightly
git -C "$work" push -q "$stand_in" --tags 2>/dev/null

plan 31

# ---------------------------------------------------------------- step 1 (#158): check, offline, backup
checked=$(g upgrade check --source "$stand_in"; echo "exit $?")
like "$checked" "^You run garden $current \(a git checkout; newer tags from $stand_in; channel stable\)" \
     "garden upgrade check says what you run, where it looks, and on which channel"
like "$checked" "^The latest is $newer_one\. Before upgrading: garden upgrade backup" "and names the latest newer version"
is "$(g upgrade check --source "$stand_in" --all-versions --no-notes --channel rc | sed -n '/^Newer versions/,/^The latest/p' | sed -n '2,3p' | tr -d ' ' | tr '\n' ' ')" \
   "$newer_one-rc1 $newer_one " "--all-versions lists each newer one, oldest first"
git init -q --bare "$tmp/latest.git"
git -C "$work" push -q "$tmp/latest.git" "refs/tags/$current" 2>/dev/null
like "$({ g upgrade check --source "$tmp/latest.git"; echo "exit $?"; } | tail -2 | tr '\n' ' ')" "^You have the latest version\. exit 3 $" \
     "or says you have the latest (exit 3: nothing to do)"

offline=$(g upgrade check --source "$tmp/no-such-place.git" --timeout 1; echo "exit $?")
like "$offline" "^WARN  .*no-such-place\.git.*couldn't check" "offline, check says it couldn't check within the timeout"
like "$offline" "^exit 0$" "and exits without an error (rule 9)"

backed_up=$(g upgrade backup)
backups="$HOME/.backups/garden/$(date +%Y/%m)"
like "$backed_up" "^database: $backups/garden\.g\.v[^ ]+\.schema[0-9]+\.$(date +%Y%m%d)-[0-9]{6}(-[0-9]+)?\.before-upgrade\.sqlite$" \
     "garden upgrade backup copies the database into upgrade.backup_dir (~/.backups/garden/YYYY/MM/), named for the garden, version, schema and time"
like "$backed_up" "^text: +$backups/garden\.g\.v[^ ]+\.schema[0-9]+\.[0-9-]+\.before-upgrade\.text\.tar\.gz$" "and archives the text there"
is "$(tar tzf "$backups"/garden.g.*.text.tar.gz | grep -c 'local/backup\|garden\.sqlite')" 0 \
   "(the archive leaves out earlier backups and the database, which is copied on its own)"

like "$("$python" -c 'import sys; from garden import upgrade; found = upgrade.check(source=sys.argv[1]); print(sorted(found), found["latest"])' "$stand_in")" \
     "^\['channel', 'checked', 'checked_at', 'current', 'kind', 'latest', 'newer', 'note', 'notes', 'source'\] $newer_one$" \
     "each target's logic is an importable function returning data (upgrade.check, upgrade.backup), for the GUI (#152)"

# ---------------------------------------------------------------- step 2: GitHub, install kinds, channel, notes, doctor
if [ "${GARDEN_TEST_NETWORK:-}" = 1 ]; then
    like "$({ g upgrade check --source https://github.com/hesco/garden_plan --no-notes; echo "exit $?"; } | tail -1)" "^exit [03]$" \
         "check asks GitHub's rate_limit endpoint first, and answers (0 newer, 3 latest)"
else
    skip "check asks GitHub's rate_limit endpoint first: reaches the web, set GARDEN_TEST_NETWORK=1"
fi
like "$(mkdir -p "$tmp/tarball" && "$python" -c 'import sys; from garden import upgrade; print(upgrade.install_kind(sys.argv[1]))' "$tmp/tarball")" "^tarball$" \
     "a copy that's neither a checkout nor a package is a tarball install, checked against GitHub releases"
TODO="#38: a Debian package to detect (dpkg -S)"
like "$(g upgrade check --source "$stand_in" --no-notes)" "installed as a Debian package" "a Debian package is detected and reported"
TODO=""

like "$(g upgrade check --source "$stand_in" --channel beta --no-notes)" "^The latest is $newer_two-beta1\." \
     "upgrade.channel decides which tags count: beta offers the next beta"
unlike "$(g upgrade check --source "$stand_in" --channel stable --all-versions --no-notes)" "rc1|beta1|nightly" \
       "stable offers releases only"
like "$(g config set upgrade.channel alpha; g config get upgrade.channel)" "^alpha$" "upgrade.channel is a garden.toml setting"
g config set upgrade.channel stable >/dev/null

notes=$(g upgrade check --source "$stand_in")
like "$notes" "^$newer_one: release notes$" "check shows each newer version's release notes"
like "$notes" "^  Upgrades you can check for, and back up before\.$" "(the release's own notes)"
like "$notes" "^    \* #158 garden upgrade check and backup$" "and its pull requests"

rm -f "$XDG_CACHE_HOME/garden/upgrade-check.json"
like "$(GARDEN_UPGRADE_SOURCE="$stand_in" g doctor --quick)" "^ok +upgrades: not checked yet" \
     "garden doctor --quick never reaches the network: it says when there's no answer yet"
like "$(GARDEN_UPGRADE_SOURCE="$stand_in" g doctor)" "^WARN  garden $newer_one is available; you run $current \(checked [0-9-]+\)" \
     "a full garden doctor checks when upgrade.check_frequency says it's due (daily), and reports a pending upgrade"
like "$(g config set upgrade.check_frequency never; GARDEN_UPGRADE_SOURCE="$tmp/no-such-place.git" g doctor --quick)" \
     "^WARN  garden $newer_one is available" "with check_frequency never, doctor still reports a pending upgrade from the cache"
like "$(g config set upgrade.check_frequency hourly)" "not valid" "check_frequency takes manually, never, daily, weekly or monthly"

# ---------------------------------------------------------------- step 3: the backup folder, listing, purge, doctor
g upgrade backup >/dev/null; g upgrade backup >/dev/null; g upgrade backup --backup-dir "$tmp/elsewhere" >/dev/null
listed=$(g upgrade backups)
like "$listed" "^3 backup set\(s\) of garden g in $HOME/\.backups/garden" \
     "garden upgrade backups lists this garden's backup sets (two made in the same second don't overwrite each other)"
like "$listed" "^      $backups/garden\.g\.v" "with full paths"
is "$(ls "$tmp"/elsewhere/*/*/ | wc -l)" 2 "--backup-dir puts a backup elsewhere"
like "$(g config set upgrade.backup_dir "$tmp/configured" && g upgrade backup | head -1)" "^database: $tmp/configured/" \
     "upgrade.backup_dir in garden.toml moves them"
g config set upgrade.backup_dir "~/.backups/garden" >/dev/null
like "$(g upgrade backups --purge --keep 1 </dev/null)" "pass --yes to apply" "--purge asks first"
like "$(g -y upgrade backups --purge --keep 1 | tail -1)" "^ok    removed 4 file\(s\)" "and with --yes keeps the newest --keep sets of each garden"
like "$(g doctor --quick)" "ok    1 garden backup\(s\) using [0-9.]+ MB of disk in $HOME/\.backups/garden" "garden doctor reports how many backups and how much disk"
TODO="#151 step 4: download and install"
like "$(g upgrade download --source "$stand_in" --dry-run)" "$newer_one" \
     "garden upgrade download defaults to the latest; install backs up, installs, migrates, refreshes the shared data, runs doctor; downgrades and dirty checkouts handled"
