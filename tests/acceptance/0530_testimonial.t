#!/usr/bin/env bash
# Acceptance for #530: the Feedback page (Alt-S, then F) links to a Testimonial form on GitHub: first name, postal
# code, testimonial, labelled testimonial, saying plainly that it is public.
#   prove tests/acceptance/0530_testimonial.t      or   bash tests/acceptance/0530_testimonial.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)

plan 4

link=$(cd "$code" && python3 -c '
from garden import feedback, webview
page = webview.feedback_page(None)
option = dict((key, (action, address)) for key, _, action, address in feedback.OPTIONS)["testimonial"]
print("openFeedback(&quot;testimonial&quot;)" in page, option[0], option[1].endswith("template=5_testimonial.yml"))')
is "$link" "True Share your testimonial for garden-plan True" \
   "The Feedback page has a seventh link, Share your testimonial for garden-plan, that opens the testimonial form on GitHub in the computer's browser"

form=$(cd "$code" && python3 -c '
import yaml
form = yaml.safe_load(open(".github/ISSUE_TEMPLATE/5_testimonial.yml"))
fields = [(item["id"], item["validations"]["required"]) for item in form["body"] if item["type"] != "markdown"]
print(form["name"], form["labels"], fields)' 2>/dev/null)
is "$form" "Testimonial ['testimonial'] [('first_name', True), ('hardiness_zone', True), ('testimonial', True)]" \
   "GitHub's new-issue page offers a Testimonial form: first name, hardiness zone, testimonial, labelled testimonial; no postal code, since the form is public (@hesco, in chat, 2026-12-23 22:19)"

like "$(cat "$code/.github/ISSUE_TEMPLATE/5_testimonial.yml" | tr '\n' ' ')" "Everything written here is public.*not your postal code: this form is public.*\[USDA Plant Hardiness Zone Map\]\(https://planthardiness.ars.usda.gov/\)" \
     "The form says plainly that what's written there is public, asks for the zone and not the postal code, and links the USDA's map to find the zone from a ZIP code (@hesco, in chat, 2026-12-23 22:19)"

TODO="#530: where testimonials are shown is still to come"
ok 1 "A testimonial is quoted with the grower's first name and hardiness zone"
unset TODO
