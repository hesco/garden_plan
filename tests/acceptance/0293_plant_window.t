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

plan 12

data="$tmp/Documents/garden_plans/pw/data"
(cd "$tmp" && "$GARDEN" init pw --non-interactive --no-link >/dev/null 2>&1)

radish=$(g find "French Breakfast" | grep -o 's[0-9]\{4\}' | head -1)

added=$(g plant window add variety "$radish" --window FFF27 --offset -50 --yes)
like "$(g plant templates "$radish" | flat)" "FFF27 \(fall\), direct: 1 succession.*\(yours, this variety only\).*radishfrenchbreakfast\|FFF27\|-50\|direct" \
     "A command adds a window for a variety (anchor, offset, start method) and lists it in garden plant templates"
like "$(g plant enable "$radish" --window FFF27 --start-method direct --yes)" "Radish 'French Breakfast' — seed +direct sow +#1 FFF27 -50" \
     "... and garden plant enable uses it"

like "$(g plant window add crop "$radish" --window NOW26 --offset 7 --yes | flat)" "Radishes \(variety TBD\) — seed.*NOW26 \+7.*Added" \
     "A window added for the crop goes on the crop the variety borrows from (every variety of it gets it)"

like "$(g plant window edit crop "$radish" --window NOW26 --start-method direct --offset 21 --yes | flat)" \
     "NOW26 \+21.*the old one is deleted" "The same command changes a window the gardener added"
like "$(g plant window delete crop "$radish" --window NOW26 --yes)" "Deleted: it was yours" "... and removes it"

like "$(g plant window delete crop "$radish" --window LSF27 --yes)" "Hidden: it is shipped" \
     "A shipped window is never deleted in place: it is hidden"
unlike "$(g plant templates "$radish" | grep "^\* LSF27")" "LSF27" "... and no longer offered"
like "$(g plant window add crop "$radish" --window LSF27 --offset -56 --yes | flat)" "#3 LSF27 -28 Restored" \
     "... and adding it again brings it back, every succession (rule 4)"

like "$(g plant templates "$radish" | grep "FFF27 (fall)" | flat)" "\(yours" \
     "Windows the gardener added are shown as theirs in the CLI"

TODO="#293: the window's pages are on the garden serve branches (#95, #102), not on master yet"
serve_help=$(g serve --help)
like "$serve_help" "usage: garden serve" "In the window, the Plan page has \"Add a window\" next to the Window selector"
like "$serve_help" "usage: garden serve" \
     "Every view in the window shows the id number (code) of each crop, variety, planting and window it shows"
like "$serve_help" "usage: garden serve" "Windows the gardener added are shown as theirs in the window and the report"
unset TODO

# ---------------------------------------------------------------------------------------------------------------------
# Acceptance for #293: add or change planting windows. One test per checkbox in the ticket's "Anticipated acceptance
# tests", worded as the box is. Runs the real `garden` command in a throwaway HOME.
#   prove tests/acceptance/0293_plant_window.t
# ---------------------------------------------------------------------------------------------------------------------
