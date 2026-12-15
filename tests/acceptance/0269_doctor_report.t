#!/usr/bin/env bash
# Acceptance for #269: garden doctor opens with the versions, and garden doctor --report is the one report the Works on
# my platform form (#240) asks for. One test per checkbox in the ticket's "Anticipated acceptance tests".
#   prove tests/acceptance/0269_doctor_report.t      or   bash tests/acceptance/0269_doctor_report.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
form="$code/.github/ISSUE_TEMPLATE/4_works_on_my_platform.yml"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/home/.config" XDG_CACHE_HOME="$tmp/home/.cache"
unset GARDEN_HOME
mkdir -p "$HOME"
"$GARDEN" init "$HOME/backyard" --non-interactive --no-default --no-link --year 2027 >/dev/null 2>&1
cd "$HOME/backyard" || exit 1
export GARDEN_UPGRADE_SOURCE="$tmp/no-such-place.git"          # no network: the upgrade check says it couldn't

plan 6

doctor=$("$GARDEN" doctor --quick 2>&1)
sections=$(printf '%s\n' "$doctor" | grep '^== ' | tr '\n' ' ')
versions=$(printf '%s\n' "$doctor" | sed -n '/^== Versions/,/^== Checks/p' | tr '\n' ' ')
like "$sections | $versions" \
     "^== Versions == Checks  \| == Versions ok +operating system: .* machine: .* SQLite .* Python .* garden-plan .* (git|python3-uno|LibreOffice|report modules).*== Checks" \
     "garden doctor opens with a Versions section (the operating system, the machine, SQLite, Python, garden, git, LibreOffice, python3-uno, the report modules, Chromium, the docs viewer); a Checks section follows"

report=$("$GARDEN" doctor --report 2>&1); report_status=$?
headings=$(printf '%s\n' "$report" | grep -E '^(garden doctor --report|== )' | sed 's/, [0-9-]*$//' | tr '\n' '|')
like "$headings | $(printf '%s\n' "$report" | sed -n '/^== Tried here/,$p' | tr '\n' ' ')" \
     "^garden doctor --report\|== Installed from\|== Versions\|== Checks\|== Tried here\| \| == Tried here +garden init: .* garden site build: .* garden report build: .* garden sheet build: .* garden upgrade check: " \
     "garden doctor --report prints one report: the date, how garden was installed, the Versions and Checks sections, and what has been tried here"

like "$(printf '%s\n' "$report" | grep -c "$HOME") $(printf '%s\n' "$report" | grep -c '~/backyard')" "^0 [1-9]" \
     "--report shows your home folder as ~, so a public issue doesn't carry your user name"

"$GARDEN" doctor >/dev/null 2>&1; doctor_status=$?
quick_report=$("$GARDEN" doctor --report --quick 2>&1)
like "exit $report_status/$doctor_status | $(printf '%s\n' "$quick_report" | grep -c 'Usage pages')" "^exit ([0-9]+)/\1 \| [1-9]" \
     "--report runs every check, even with --quick, and exits as garden doctor does"

python3 -c "import yaml" 2>/dev/null && fields=$(python3 - "$form" <<'PYTHON'
import sys, yaml
form = yaml.safe_load(open(sys.argv[1]))
print(" ".join(item["id"] for item in form["body"] if item.get("id")))
PYTHON
)
if [ -n "${fields:-}" ]; then
    is "$fields" "doctor_report outcome troubles_encountered other_notes user_story steps_to_reproduce anticipated_acceptance_tests" \
       "The Works on my platform form asks for the report (one field), how it went, the troubles and other notes, and nothing the report already says"
else
    skip "no PyYAML (python3-yaml) to read the form"
fi

like "$(grep -c 'garden doctor --report' "$code/docs/app/install.md")" "^[1-9]" \
     "docs/app/install.md's \"Tell us how it went\" names garden doctor --report"
