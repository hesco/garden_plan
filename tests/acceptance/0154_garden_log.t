#!/usr/bin/env bash
# Acceptance for #154: the garden log, `garden log TYPE`: what you did, measured and harvested, append-only, in one
# narrow journal table and the tables only some entry types need; its text in data/local/journal/, written by save.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is; TODO where not built yet.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0154_garden_log.t      or   bash tests/acceptance/0154_garden_log.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" XDG_DOCUMENTS_DIR="$tmp/Documents"
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN
garden_dir="$tmp/Documents/garden_plans/plot"
g() { (cd "$garden_dir" && "$GARDEN" "$@" 2>&1 </dev/null); }

(cd "$tmp" && "$GARDEN" init plot --non-interactive --no-link >/dev/null 2>&1)
g plant enable "Kale (variety TBD)" --bags 2 --yes >/dev/null
kale='kale|NOW26|0|transplant'

plan 27

# ---------------------------------------------------------------- 1. where the log lives; import merges by id
g log harvest 6 oz --variety Kale >/dev/null
g save --no-commit >/dev/null
journal=$(g config paths journal 2>/dev/null)
like "$journal $(ls "$journal" | tr '\n' ' ')" "^$garden_dir/data/local/journal counts.csv journal.csv purchases.csv readings.csv seed_lots.csv uses.csv $" \
     "the journal's text is in \${data}/local/journal/, one CSV per table, written by garden save (garden config paths journal prints the folder)"
g log export "$tmp/phone.json" >/dev/null
twice=$(g log import "$tmp/phone.json"; g log import "$tmp/phone.json"; g log list | grep -c harvest)
like "$(printf '%s' "$twice" | tr '\n' ' ')" "added 0 entries, skipped 1 already here .*added 0 entries, skipped 1 already here 1$" \
     "garden log import FILE merges a device's entries, skipping any whose id is already there, so importing a file twice changes nothing"
python3 - "$tmp/phone.json" "$tmp/other.json" <<'EOF'
import json, sys, uuid
document = json.load(open(sys.argv[1]))
entry = dict(document["entries"][0], id=str(uuid.uuid4()), source=None, quantity=8, quantity_g=226.796, related={})
json.dump({"format": "garden-log", "version": 1, "entries": [entry]}, open(sys.argv[2], "w"))
EOF
g log import "$tmp/other.json" >/dev/null
like "$(g log list --json | grep '"source"' | sort | uniq -c | tr -s ' ' | tr '\n' ' ')" '1 "source": "cli@.*1 "source": "file:other.json"' \
     "each entry's source says which device or file it came from"

# ---------------------------------------------------------------- 2. a planting recorded moves the plan along
g plant status "$kale" --set transplanted --date 2026-12-09 >/dev/null
by_status=$(g log list --type plant-out)
like "$(g log plant-out --planting "$kale" --date 2026-12-10 --space '15 gal bags'; g plant list --enabled | tail -1; echo "$by_status")" \
     "status transplanted, planted 2026-12-10.*$kale,2.0,transplanted,2026-12-10.*2026-12-09 +plant-out +$kale" \
     "recording a planting (plant status, or a log entry) is one dated log entry, and it updates the plan's dates as planted_date_actual does"

# ---------------------------------------------------------------- 3. harvests, by weight and unit; totals
g log harvest 1.5 lb --planting "$kale" --date 2026-12-11 >/dev/null
g log harvest 3 heads --variety "Lettuce 'Buttercrunch'" --date 2027-01-05 >/dev/null
totals="$(g log totals; echo '|'; g log totals --by species; echo '|'; g log totals --by season; echo '|'; g log totals --by planting)"
like "$(printf '%s' "$totals" | tr -s ' ' | tr '\n' ' ')" \
     "Kale 0.38 lb \(170.1 g\) 1 harvest .*Kale \(variety TBD\) — starts 1.50 lb .*Lettuce 'Buttercrunch' 3 heads .*\| .*Lettuce 3 heads .*\| 2026 1.88 lb .* 2027 3 heads .*\| .*$kale 1.50 lb" \
     "a harvest is recorded with its weight and unit, by variety (and planting where known); totals per planting, species and season come from the database"

# ---------------------------------------------------------------- 4. care, dated, per planting or space
g log water 2 gal --space '15 gal bags' --date 2026-12-12 >/dev/null
g log feed "fish emulsion" 1 tbsp --planting "$kale" --date 2026-12-12 >/dev/null
g log pest aphids --planting "$kale" --note "sprayed with soapy water" --date 2026-12-13 >/dev/null
like "$(g log list --since 2026-12-12 --until 2026-12-13 | tr -s ' ' | tr '\n' ' ')" \
     "2026-12-12 water 15 gal bags; 2 gal .*2026-12-12 feed $kale; fish emulsion; 1 tbsp .*2026-12-13 pest $kale; aphids; \"sprayed with soapy water\"" \
     "watering, feeding and pest entries are dated, per planting or per space"

# ---------------------------------------------------------------- 5-7. the entry types, the schema, the controller
types="seed-start direct-sow plant-out germinate thin pot-up harden-off fail water feed amend mulch prune cover uncover pest weed move soil-temp air-temp rain sun soil-test harvest use purchase save-seed note"
missing=$(for type in $types; do g log "$type" --help >/dev/null 2>&1 || echo "$type"; done)
is "$missing" "" "each entry type in Q1's answer is a garden log ENTRY_TYPE subcommand"
tables=$(g log types --json | python3 -c 'import json,sys; t=json.load(sys.stdin); print(t["water"]["tables"], t["germinate"]["tables"], t["purchase"]["tables"])')
is "$tables" "['journal'] ['journal', 'journal_counts'] ['journal', 'journal_purchases', 'journal_seed_lots']" \
   "entries are stored normalized: one narrow journal table; data only some types need in related tables by foreign key (water: the row alone; germinate: one more; a seed purchase: two)"
g log purchase "seed packet" --vendor "Baker Creek" --cost 4.25 --variety "Tomato 'Cherokee Purple'" >/dev/null
like "$(g data sql "SELECT j.entry_type, p.vendor, s.variety FROM journal j JOIN journal_purchases p ON p.journal_id = j.id JOIN journal_seed_lots s ON s.journal_id = j.id" 2>&1 | tr '\n' ' ')" \
     "purchase.*Baker Creek.*Tomato 'Cherokee Purple'" "(the related rows join to their journal row by its id)"
warned=$(g -y log harvest --variety Chard)
like "$(printf '%s' "$warned" | tr '\n' ' ')" "ok +logged harvest.*WARN +no quantity.*--supersedes .*WARN +no unit" \
     "the command asks for what the type needs; with --yes a missing detail is a warning, and the entry is recorded (rule 9)"

# ---------------------------------------------------------------- 8. soil temperature
like "$(g log soil-temp 48 --depth 4 --space '15 gal bags')" "soil_temp 48 F at 4 in" \
     "garden log soil-temp takes #181's readings (°F, at a depth)"
sed -n '/^date,time,where/,/^```/p' "$here/../../docs/ag_science/soil_temp.md" | grep -v '^```' > "$tmp/readings.csv"
like "$( (g log import "$tmp/readings.csv"; g log import "$tmp/readings.csv"; g log list --since 2027-11-15 --until 2027-11-15) | tr -s ' ' | tr '\n' ' ')" \
     "added 4 readings, skipped 0.*added 0 readings, skipped 4.*soil-temp 5 gal bag \(south wall\); soil_temp 41 F at 2 in; \"frost on the lid\".*air-temp air \(shade\); air_temp 36 F" \
     "garden log soil-temp's readings import from docs/ag_science/soil_temp.md's CSV layout (garden log import FILE.csv), once"

# ---------------------------------------------------------------- 9. purchases
g log purchase "15 gal grow bags" 4 each --category containers --vendor "Lowe's" --cost 23.96 >/dev/null
g log purchase "potting mix, 2 cu ft" 3 bags --category soil --vendor "Lowe's" --cost 38.97 >/dev/null
like "$(g log list --type purchase | tr '\n' ' '; g log spending | tr -s ' ' | tr '\n' ' ')" \
     "seed packet \(seed\) \\\$4.25 at Baker Creek.*15 gal grow bags \(containers\) \\\$23.96 at Lowe's; 4 each.*containers \\\$ 23.96 1 purchase seed \\\$ 4.25 1 purchase soil \\\$ 38.97 1 purchase total \\\$ 67.18" \
     "garden log purchase records anything bought (seed, soil, bags, tools ...): what, from whom, for how much; garden log spending adds it up by category"
TODO="#206: the report's budget against what was bought (garden shop)"
ok 1 "the report's budget compares spending with the plan's"
TODO=""

# ---------------------------------------------------------------- 10. offline entries merge
id=$(g log list --json | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')
like "$(g log export - | grep -c "\"id\": \"$id\"") $(g log import "$tmp/phone.json")" "^1 .*skipped 1 already here" \
     "an entry made offline (with its own id) and loaded later merges with the rest, without duplicates"

# ---------------------------------------------------------------- 11. next season
TODO="#14: rollover (PR #87) shows these notes when next year's plan is made"
like "$(g log note "start kale two weeks earlier" --next-season >/dev/null; g log list --next-season)" "start kale two weeks earlier" \
     "an insight for next season is kept, and shown again when next year's plan is made (rollover)"
TODO=""

# ---------------------------------------------------------------- 12. list filters; the text in git diff
g save --no-commit >/dev/null
before=$(wc -l < "$journal/journal.csv")
g log harvest 2 lb --variety Kale --date 2026-12-14 >/dev/null
g save --no-commit >/dev/null
like "$(( $(wc -l < "$journal/journal.csv") - before )) $(g log list --type harvest --variety Kale --since 2026-12-14 --until 2026-12-14 | wc -l)" "^1 1$" \
     "garden log list filters by date, variety and kind; the log is in the text dump, so git diff shows each entry"

# ---------------------------------------------------------------- 13. the API underneath
like "$(g log list --json | head -3 | tr -d ' \n') $(cd "$garden_dir" && "$(dirname "$GARDEN")/python3" -c 'from garden import journal; print(callable(journal.record), callable(journal.entries))' 2>&1)" \
     '^\[\{"recorded_at":.* True True$' \
     "each command's logic is an importable function returning data (garden/journal.py; --json prints it)"
TODO="#101: the JSON route (garden serve), so the phone (#104) and the GUI record the same way"
ok 1 "a JSON route to follow, so the phone and the GUI record the same way"
TODO=""

# ---------------------------------------------------------------- the log survives a workbook import
g -y -q data import-ods "$here/../fixtures/garden_plan_2027.ods" >/dev/null 2>&1
like "$(g log list --type harvest | wc -l)" "^ *[1-9]" "(the log survives garden data import-ods: a workbook doesn't hold it, so the import keeps it)"

# ---------------------------------------------------------------- the controller keeps references clean (the maintainer, 2026-12-12)
like "$(g log harvest 1 lb --variety Kael --date 2026-06-14 | tr '\n' ' ')" \
     "logged harvest, 2026-06-14: Kael.*WARN +'Kael' isn't a variety in this garden \(kept as typed; .garden find kae. shows the names\)" \
     "(a variety or planting the garden doesn't know is kept as typed, with a warning that says how to find the right one; --date backdates)"

# ---------------------------------------------------------------- transcribing notes: garden log import [TYPE] FILE.csv (the maintainer, 2026-12-12)
is "$(g log import harvest --columns)" "date,planting,variety,quantity,unit,note,by" \
   "(garden log import TYPE --columns prints the spreadsheet columns for that kind of entry)"
printf 'date,variety,quantity,unit,note\n2026-05-02,Kale,6,oz,first cut\n2026-05-09,Kale,10,oz,\n' > "$tmp/harvests.csv"
printf 'date,type,item,category,cost,vendor,quantity,unit\n2026-03-01,purchase,15 gal grow bags,containers,23.96,Lowe'"'"'s,4,each\n2026-04-02,water,,,,,2,gal\n' > "$tmp/mixed.csv"
like "$( (g log import harvest "$tmp/harvests.csv"; g log import harvest "$tmp/harvests.csv"; g log import "$tmp/mixed.csv"; g log list --since 2026-03-01 --until 2026-05-31) | tr '\n' ' ' | tr -s ' ')" \
     "added 2 entries, skipped 0 .*added 0 entries, skipped 2 .*added 2 entries.*2026-03-01 purchase 15 gal grow bags \(containers\) \\\$23.96 at Lowe's.*2026-04-02 water 2 gal.*2026-05-02 harvest Kale; 6 oz .*\"first cut\".*2026-05-09 harvest Kale; 10 oz" \
     "(garden log import [TYPE] FILE.csv brings in a spreadsheet of transcribed notes, each on its own date, once)"
like "$(g report log spending | tr -s ' ' | tr '\n' ' ')" "containers \\\$ 47.92 2 purchases .*total" \
     "(garden report log spending is the same report as garden log spending)"
is "$(g report log harvests --by species)" "$(g log totals --by species)" \
   "(garden report log harvests is the same report as garden log totals)"

# ---------------------------------------------------------------- the log's tables revert (the maintainer, 2026-12-12: every migration ships with its revert)
plantings_before=$(g plant list | md5sum)
reverted=$(g -y data migrate --to 3; g data sql 'SELECT COUNT(*) FROM journal'; g data migrate; g log list)
like "$(printf '%s' "$reverted" | tr '\n' ' ')" \
     "Reverting .* from v[0-9]+ to v3 \(undoing [v0-9, ]*v4\) drops what those versions added.*before-revert.*Reverted to v3.*v3, this garden needs v[0-9]+.*Migrated to v[0-9]+ \(v4[v0-9, ]*\).* harvest " \
     "the migration that adds the log's tables reverts (garden data migrate --to 3: a backup first, the tables gone), and migrates back (what garden save wrote comes back from the text, #229)"
is "$(g plant list | md5sum)" "$plantings_before" "(and the plan, which v3 has too, is untouched by going down and up)"
