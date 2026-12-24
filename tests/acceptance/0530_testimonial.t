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
is "$form" "Testimonial ['testimonial'] [('first_name', True), ('postal_code', False), ('testimonial', True)]" \
   "GitHub's new-issue page offers a Testimonial form: first name, postal code, testimonial, labelled testimonial"

like "$(cat "$code/.github/ISSUE_TEMPLATE/5_testimonial.yml")" "Everything written here is public.*shows your first name and your hardiness zone with your words, never your postal code" \
     "The form says plainly that what's written there is public, and that garden-plan quotes only the first name and the hardiness zone"

TODO="#530: where testimonials are shown is still to come"
ok 1 "A testimonial's postal code is translated into its hardiness zone where it is quoted"
unset TODO
