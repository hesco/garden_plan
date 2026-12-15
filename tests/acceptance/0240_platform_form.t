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

plan 10

is "$(ls "$code/.github/ISSUE_TEMPLATE"/*.yml | grep -v config.yml | xargs -n1 basename | tr '\n' ' ')" \
   "1_ticket.yml 2_something_broke.yml 3_wrong_for_my_area.yml 4_works_on_my_platform.yml " \
   "New issue offers four forms: Ticket, Something broke, Wrong for my area, Works on my platform"

platforms=$(field platform options)
like "$(field platform type) $(field platform required) | $platforms" \
     "^dropdown True \| Debian 13.*Debian 12.*Ubuntu 26\.04 LTS.*Ubuntu 26\.10.*Ubuntu 24\.04 LTS.*Fedora 45.*Fedora 44.*Raspberry Pi OS.*Arch.*openSUSE.*macOS 27.*macOS 26.*Windows 11, with WSL.*ChromeOS.*Other" \
     "platform: a selector of current platforms, plus Other. Required"

like "$(field client type) $(field client required) | $(field client options)" \
     "^dropdown True \| The command line.*The desktop app.*The phone app" \
     "client: command line, desktop app, phone app. Required"

versions_help=$(field versions description | tr '\n' ' ')
like "$(field versions type) $(field versions required) | $versions_help" \
     "^textarea True \| .*Linux.*cat /etc/os-release.*uname -m.*macOS.*sw_vers.*Windows.*winver.*WSL.*python3 --version.*garden --version.*garden doctor" \
     "versions: a text box whose description gives the commands to collect them, per platform. Required"

like "$(field outcome options) | $(field tried options)" \
     "^It works\|It works, with troubles.*\|It didn't work.* \| garden init\|garden site build.*\|garden report build.*\|garden sheet build.*\|garden upgrade check$" \
     "outcome: works, works with troubles, didn't work; what you tried: a checklist"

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
