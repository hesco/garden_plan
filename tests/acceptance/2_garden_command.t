#!/usr/bin/env bash
# Acceptance for #2 (the garden command). Closed; its acceptance derived from what was built (see the ticket's comment).
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/2_garden_command.t      or   bash tests/acceptance/2_garden_command.t
# One interface: the old seed_ingest script wrapper was removed (#165); 165_docs_as_it_is.t checks it stays gone.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
fixture="$here/../fixtures/garden_plan_2027.ods"
python=$(dirname "$GARDEN")/python3                 # the Python that runs this garden
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
g -y -q data import-ods "$fixture" >/dev/null
code=$(g config paths | sed -n 's/^ *program (code) *//p')

plan 7

help=$(g --help)
for target in init config data seed plant sheet report save doctor; do
    printf '%s\n' "$help" | grep -q "^    $target " || missing="$missing $target"
done
is "${missing:-}" "" "garden --help lists the targets (init, config, data, seed, plant, sheet, report, save, doctor)"
like "$(printf '%s\n' "$help" | tr '\n' ' ')" "--data-dir.*--dry-run.*-y, --yes.*-v, --verbose.*-q, --quiet.*--no-color" \
     "global switches: --data-dir, --dry-run, --yes, --verbose, --quiet, --no-color"
is "$(g nosuch >/dev/null; echo $?)" 2 "a usage error exits 2"
backups=$(ls data/local/backup 2>/dev/null | wc -l)
like "$(g plant cleanup)" "Dry run" "a destructive command defaults to a dry run"
is "$(ls data/local/backup 2>/dev/null | wc -l)" "$backups" "(and writes nothing)"
like "$(g plant cleanup -y)" "^backup: .*/data/local/backup/garden\.sqlite\.[0-9-]+\.before-cleanup" "with --yes it writes a timestamped backup first"
like "$(g doctor)" "database schema v[0-9]+" "garden doctor checks dependencies, the schema version and the data"
