#!/usr/bin/env bash
# #289: a planting whose date has passed warns; red a third of the way into its days to harvest. Runs the real
# `garden` on a 2026 garden, with `plant list --date` standing in for the day it is run.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
python=$(dirname "$GARDEN")/python3
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" XDG_DOCUMENTS_DIR="$tmp/Documents"
unset GARDEN_HOME GARDEN_OPEN GARDEN_OPEN_NAME NO_COLOR GARDEN_COLORS GARDEN_COLOURS
g() { "$GARDEN" "$@" 2>&1 </dev/null; }
flat() { tr '\n' ' '; }
days_after() { "$python" -c "import datetime, sys; print(datetime.date.fromisoformat(sys.argv[1]) + datetime.timedelta(days=int(sys.argv[2])))" "$1" "$2"; }

g init "$tmp/g" --yes --year 2026 >/dev/null
cd "$tmp/g" || exit 1
g plant enable "Sweet potato (slips, variety TBD)" --bags 1 --yes >/dev/null
g plant enable "Spinach (variety TBD)" --window FFF26 --bags 1 --yes >/dev/null

# Sweet potato's planting date and days to harvest, as the plan has them.
planted=$("$GARDEN" plant list --enabled --dates 2>/dev/null | grep '^"Sweet potato' | cut -d, -f9)
late_day=$(days_after "$planted" 5)
red_day=$(days_after "$planted" 31)
sweet_potato_row() { "$GARDEN" plant list --enabled --dates --date "$1" 2>/dev/null | grep '^"Sweet potato'; }
sweet_potato_warning() { "$GARDEN" plant list --enabled --dates --date "$1" 2>&1 >/dev/null | grep -A1 'Sweet potato'; }

plan 9

like "$(sweet_potato_row "$late_day") | $(sweet_potato_warning "$late_day" | flat)" \
     ",late 5 days \| WARN .*Sweet potato .* on $planted: late 5 days: expect a shorter or later harvest than planned\." \
     "Late, a warning: a planting not yet done whose date has passed says how many days late, and what that costs"

like "$(sweet_potato_row "$red_day") | $(sweet_potato_warning "$red_day" | flat)" \
     ",very late 31 days \| WARN .*Sweet potato .*: very late 31 days: a third or more of its 90 days to harvest have gone by: in the open it likely won't make a harvest" \
     "Very late, red: a third of the way into its days to harvest, the warning turns red"

like "$(sweet_potato_warning "$late_day" | flat) | $(sweet_potato_warning "$red_day" | flat)" \
     "Plant now and accept a shorter harvest; use cover \(not modelled\); or wait for this window next year, 2027-.* \| .*Plant now only under cover .*or wait for this window next year" \
     "Advice, not refusal: plant now and accept a shorter harvest, use cover, or wait for the next window, with its date"

# Samples are made for the season coming up from today, so which crops are late depends on the day: the check
# looks at every seasonal sample. tests/unit/test_samples.py checks a kept late crop on a fixed date.
graded=""
kept_red=0
for kind in winter spring summer fall; do
    made=$(g gardens sample "$kind" --replace)
    graded+=$(sed -n '/Too late for this/,/For them, ask/p' <<<"$made" | grep -E '^  [su][0-9]{4} ')
    kept_red=$((kept_red + $(sed -n '/^  code  *one bag each/,/^$/p' <<<"$made" | grep -c 'very late')))
    kept_red=$((kept_red + $(grep -c '^  WARN .*: very late' <<<"$made")))
done
if [[ -n $graded ]]; then
    like "$(grep -cvE '(late|very late) [0-9]+ days?$' <<<"$graded") $kept_red" "^0 0$" \
         "In a sample: a red crop stays out, on the too-late list, graded as late or very late; none in the sample is red"
else
    skip "no sample for the seasons coming up has a too-late crop today; tests/unit/test_samples.py checks it on a fixed date"
fi

caveat=$("$GARDEN" plant list --enabled --dates --date "$late_day" 2>&1 >/dev/null | flat)
like "$caveat" \
     "Cover is your call: .*row cover, a cold frame, a tunnel.* Cold-hardy crops, succession sowing and cover.* https://ucanr\.edu/node/115929.* https://smallfarms\.cornell\.edu/" \
     "The caveat shares our research: protection is the gardener's call, with the advice gathered and its sources"

built=$(g report build --force)
pdf=$(ls data/local/out/report/*.pdf 2>/dev/null | head -1)
if [ -z "$pdf" ]; then
    skip "the report needs Chromium (playwright install chromium): $built"
else
    report=$("$python" - "$pdf" <<'PYTHON'
import sys
from pypdf import PdfReader
print(" ".join(" ".join(page.extract_text().split()) for page in PdfReader(sys.argv[1]).pages))
PYTHON
)
    like "$report" "Heads-up: [0-9]+ planting steps past their date \([0-9]+ very late\).* LATE: [0-9]+ planting steps .* VERY LATE [0-9]+" \
         "Everywhere a planting date shows: the report's cover notes and Appendix D's rows (plant list and samples: above)"
fi

coloured=$(script -qec "'$GARDEN' plant list --enabled --dates --date '$red_day' >/dev/null" /dev/null | grep -m1 'Sweet potato' | cat -v)
chosen=$(GARDEN_COLORS="fail=1;7" script -qec "'$GARDEN' plant list --enabled --dates --date '$red_day' >/dev/null" /dev/null | grep -m1 'Sweet potato' | cat -v)
plain=$(NO_COLOR=1 script -qec "'$GARDEN' plant list --enabled --dates --date '$red_day' >/dev/null" /dev/null | grep -m1 'Sweet potato' | cat -v)
like "$coloured | $chosen | $plain" '^\^\[\[1;38;[0-9;]+mWARN .* \| \^\[\[1;7mWARN .* \| WARN ' \
     "Colours as garden already does them: the fail style when red, GARDEN_COLORS changes it, NO_COLOR turns it off (the words say late and very late)"

g plant status "sweetpotato|LSF26|50|slip" --set transplanted --date "$planted" --yes >/dev/null
like "$(sweet_potato_row "$red_day" | flat)" ",${planted//-/\\-},.*,u[0-9]{4}, *$" \
     "Done plantings never warn: a planting marked transplanted, with its date, shows no lateness"

api=$(cd "$(g config paths code)" && "$python" - "$tmp/g/data" 2026-12-18 <<'PYTHON'
import datetime, sqlite3, sys
from garden import lateness, model
connection = sqlite3.connect(sys.argv[1] + "/local/garden.sqlite")
connection.row_factory = sqlite3.Row
inputs = model.plan_inputs.read_inputs(connection)
results = model.calculate_from_inputs(inputs)
for late in lateness.plan_lateness(inputs.plantings, results.plantings, datetime.date.fromisoformat(sys.argv[2])):
    print(late.variety, late.days_late, late.grade, late.next_window)
PYTHON
)
like "$api" "^Spinach \(variety TBD\) [0-9]+ (late|very late) 2027-[0-9-]+" \
     "For the API: lateness.plan_lateness gives each planting's days late, its grade and the next window"
