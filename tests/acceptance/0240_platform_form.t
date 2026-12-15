#!/usr/bin/env bash
# Acceptance for #240: the Works on my platform issue form. One test per checkbox in the ticket's "Anticipated
# acceptance tests", worded as the box is. It checks the form's file and the docs that link to it; GitHub itself checks
# the form when someone opens it.
# By hand, after merging (needs GitHub): Issues -> New issue shows the form, and filling it in makes an issue with those
# fields and the `platform report` label.
#   prove tests/acceptance/0240_platform_form.t      or   bash tests/acceptance/0240_platform_form.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
form="$code/.github/ISSUE_TEMPLATE/4_works_on_my_platform.yml"
python3 -c "import yaml" 2>/dev/null || { echo "1..0 # SKIP no PyYAML (python3-yaml) to read the form"; exit 0; }

field() {       # field ID KEY: one attribute (label, options...) of the form's field ID, as text; "" if missing
    python3 - "$form" "$1" "$2" <<'EOF'
import sys, yaml
form = yaml.safe_load(open(sys.argv[1]))
wanted, key = sys.argv[2], sys.argv[3]
for item in form["body"]:
    if item.get("id") != wanted:
        continue
    if key == "type":
        print(item["type"])
    elif key == "required":
        print(bool(item.get("validations", {}).get("required")))
    elif key == "options":
        print("|".join(option["label"] if isinstance(option, dict) else option for option in item["attributes"]["options"]))
    else:
        print(item["attributes"].get(key, ""))
EOF
}

plan 7

is "$(ls "$code/.github/ISSUE_TEMPLATE"/*.yml | grep -v config.yml | xargs -n1 basename | tr '\n' ' ')" \
   "1_ticket.yml 2_something_broke.yml 3_wrong_for_my_area.yml 4_works_on_my_platform.yml " \
   "New issue offers four forms: Ticket, Something broke, Wrong for my area, Works on my platform"

# #240's platform, client, versions and what-you-tried fields became one: what `garden doctor --report` prints
# (@hesco, 2026-12-15: #269). 0269_doctor_report.t checks that field and the report.
like "$(field outcome type) $(field outcome required) | $(field outcome options)" \
     "^dropdown True \| It works\|It works, with troubles.*\|It didn't work" \
     "outcome: works, works with troubles, didn't work. Required"

is "$(field troubles_encountered type) $(field troubles_encountered required) $(field other_notes type) $(field other_notes required)" \
   "textarea False textarea False" \
   "troubles_encountered and other_notes: text boxes, optional"

like "$(field user_story value) | $(field steps_to_reproduce value | tr '\n' ' ') | $(field anticipated_acceptance_tests value | tr '\n' ' ')" \
     "^As an early adopter, I want .+ \| .+ \| - \[ \] .+" \
     "Like every form, it has the three sections every ticket has, pre-filled"

like "$(grep '^labels:' "$form")" "platform report" \
     "An issue from it is labeled platform report"

like "$(grep -c 'Works on my platform' "$code/docs/app/feedback.md") $(grep -c '4_works_on_my_platform.yml' "$code/docs/app/install.md")" \
     "^[1-9][0-9]* [1-9][0-9]*$" \
     "The docs link to it: docs/app/feedback.md and docs/app/install.md"

like "$(sed -n '/^name:/p' "$form")" "^name: Works on my platform$" \
     "The form's name is the one the docs use"
# By hand, after merging: GitHub's New issue page shows the form, and filling it in makes an issue with those fields
# and that label. The roadmap's note to early adopters (#81) links it too; that note lives on GitHub, not in this tree.
