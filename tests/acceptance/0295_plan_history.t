#!/usr/bin/env bash
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" XDG_DOCUMENTS_DIR="$tmp/Documents"
unset GARDEN_HOME GARDEN_OPEN GARDEN_OPEN_NAME
g() { (cd "$tmp" && "$GARDEN" --data-dir "$data" "$@" 2>&1 </dev/null); }
flat() { tr '\n' ' '; }

python3 -c "import dulwich" 2>/dev/null || { echo "1..0 # SKIP dulwich is not installed (apt install python3-dulwich)"; exit 0; }

plan 9

data="$tmp/Documents/garden_plans/history/data"
(cd "$tmp" && "$GARDEN" init history --non-interactive --no-link >/dev/null 2>&1)

kale=$(g find "Dwarf Siberian" | grep -o 's[0-9]\{4\}' | head -1)
g plant enable "$kale" --yes >/dev/null
planting=$(g plant list | grep "Dwarf Siberian" | grep -o 'u[0-9]\{4\}' | head -1)
g plant bags "$planting" 4 --yes >/dev/null
g plant bags "$planting" 0 --yes >/dev/null

like "$(g history | head -1)" "Kale 'Dwarf Siberian' — starts #1: bags_to_plant 4.0 → 0.0" \
     "Every change made through garden (command line, window, API) is saved as a snapshot of the plan's text dump, with a message in plain words"

store="$data/local/history.git"
if command -v git >/dev/null; then
    like "$(git --git-dir "$store" log --format=%s | flat)" "bags_to_plant 4.0 → 0.0.*bags_to_plant 0 → 4.0" \
         "The history is a standard git repository, readable by git itself, but written by a library inside garden"
else
    skip "git is not installed here, so nothing can show git reading it"
fi

like "$(g history | flat)" "[0-9-]* [0-9:]*  [0-9a-f]{8}  Kale.*The plan when garden began keeping its history" \
     "garden history lists the snapshots by date"

four=$(g history | grep "0 → 4.0" | awk '{print $3}')
g history restore "$four" --yes >/dev/null
like "$(g plant list | grep "Dwarf Siberian" | flat)" ",4.0,new," \
     "garden history restore DATE|ID brings a plan back"
like "$(g history | head -3 | flat)" "Restored the plan as it was on.*($four).*4.0 → 0.0" \
     "... itself saved as a new snapshot (nothing is lost, rule 4)"

if command -v git >/dev/null; then
    planned="$tmp/Documents/garden_plans/planrepo/data"
    (cd "$tmp" && "$GARDEN" init planrepo --non-interactive --no-link >/dev/null 2>&1)
    (cd "$tmp" && "$GARDEN" --data-dir "$planned" save --init-local --yes >/dev/null 2>&1 </dev/null)
    (cd "$tmp" && "$GARDEN" --data-dir "$planned" plant enable "$kale" --yes >/dev/null 2>&1 </dev/null)
    like "$(git -C "$planned/local" log -1 --format='%an: %s') clean:$(git -C "$planned/local" status --porcelain | wc -l)" \
         "garden: Kale 'Dwarf Siberian' — starts #1: added clean:0" \
         "A garden that is already a git repository (GH#24) keeps working as it does: garden commits there"
else
    skip "git is not installed here, so there is no garden that is a git repository"
fi

TODO="#295: the window's pages are on the garden serve branches (#95, #102), not on master yet"
like "$(g serve --help)" "usage: garden serve" "In the window: an \"Undo\" for the last change and a History page"
unset TODO

fake="$tmp/no-dulwich"
mkdir -p "$fake/dulwich"
echo 'raise ImportError("dulwich hidden by the test")' > "$fake/dulwich/__init__.py"
without() { (cd "$tmp" && PYTHONPATH="$fake${PYTHONPATH:+:$PYTHONPATH}" "$GARDEN" --data-dir "$data" "$@" 2>&1 </dev/null); }
first=$(without plant bags "$planting" 2 --yes | flat)
second=$(without plant bags "$planting" 3 --yes | flat)
like "$first" "Saved.*history of this plan isn't being kept.*shown once" \
     "Without the library installed, garden warns once and carries on (rule 9)"
unlike "$second" "isn't being kept" "... once: the next change says nothing more"

# ---------------------------------------------------------------------------------------------------------------------
# Acceptance for #295: the plan's history, kept by garden after every change. One test per checkbox in the ticket's
# "Anticipated acceptance tests", worded as the box is. Runs the real `garden` command in a throwaway HOME.
#   prove tests/acceptance/0295_plan_history.t
#
# The window's Undo and History page wait for the window's pages to reach master: TODO.
# ---------------------------------------------------------------------------------------------------------------------
