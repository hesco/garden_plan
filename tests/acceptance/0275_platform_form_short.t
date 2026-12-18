#!/usr/bin/env bash
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
form="$code/.github/ISSUE_TEMPLATE/4_works_on_my_platform.yml"
python3 -c "import yaml" 2>/dev/null || { echo "1..0 # SKIP no PyYAML (python3-yaml) to read the form"; exit 0; }

# The form's fields, one per line: "type id required".
fields=$(python3 - "$form" <<'PYTHON'
import sys, yaml
form = yaml.safe_load(open(sys.argv[1]))
for item in form["body"]:
    if item["type"] == "markdown":
        continue
    print(item["type"], item["id"], bool(item.get("validations", {}).get("required")))
PYTHON
)

# Everything the form shows that isn't a field.
markdown=$(python3 - "$form" <<'PYTHON'
import sys, yaml
form = yaml.safe_load(open(sys.argv[1]))
print("\n".join(item["attributes"]["value"] for item in form["body"] if item["type"] == "markdown"))
PYTHON
)

outcome_options=$(python3 - "$form" <<'PYTHON'
import sys, yaml
form = yaml.safe_load(open(sys.argv[1]))
outcome = next(item for item in form["body"] if item.get("id") == "outcome")
print("|".join(outcome["attributes"]["options"]))
PYTHON
)

recipe=$(printf '%s\n' "$markdown" | sed -n '/^```/,/^```/p' | grep -v '^```')

plan 7

is "$(printf '%s\n' "$fields" | tr '\n' ';')" "textarea doctor_report True;dropdown outcome True;" \
   "Two fields, both required: the garden doctor --report output, and How it went"

unlike "$fields" "troubles_encountered|other_notes|user_story|steps_to_reproduce|anticipated_acceptance_tests" \
       "Nothing else to fill in: troubles, notes and the three ticket sections are gone"

like "$markdown" "press Create to" \
     "Create is the way out: the text above it says press Create to share your experience"

like "$(printf '%s\n' "$recipe" | head -n 2 | tail -n 1) | $(printf '%s\n' "$recipe" | tail -n 1) | $(printf '%s\n' "$markdown" | grep -c 'docs/app/install.md')" \
     "^git clone https://github.com/hesco/garden_plan.git \| garden doctor --report \| [1-9]" \
     "The short recipe at the top: git clone to garden doctor --report, with a link to docs/app/install.md"

unlike "$outcome_options" "below" \
       "How it went no longer points below to fields that are gone"

like "$(grep -c '#275' "$code/.github/ISSUE_TEMPLATE/config.yml")" "^[1-9]" \
     "The exception is recorded in config.yml's note"

like "$(grep -c 'press Create' "$code/docs/app/feedback.md") $(grep -c 'press Create' "$code/docs/app/install.md")" \
     "^[1-9][0-9]* [1-9][0-9]*$" \
     "The docs agree: docs/app/feedback.md and docs/app/install.md describe the shorter form"

# By hand, after merging (needs GitHub): the form shows the recipe and two fields; Create makes an issue labeled
# platform report.

# ---------------------------------------------------------------------------------------------------------------------
# Acceptance for #275: the Works on my platform form, cut to the report and how it went. One test per checkbox in the
# ticket's "Anticipated acceptance tests", worded as the box is. It reads the form's file; GitHub checks the form itself
# when someone opens it.
#   prove tests/acceptance/0275_platform_form_short.t
# ---------------------------------------------------------------------------------------------------------------------
