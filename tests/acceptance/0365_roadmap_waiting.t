#!/usr/bin/env bash
# Acceptance for #365: "Waiting on you" on the roadmap (#81) lists only tickets with open questions, kept by the tool.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0365_roadmap_waiting.t      or   bash tests/acceptance/0365_roadmap_waiting.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN
g() { (cd "$tmp" && "$GARDEN" "$@" 2>&1 </dev/null); }

cat > "$tmp/roadmap.md" <<'EOF'
**Last updated:** 2026-12-18, 20:00 ET.

[the phone_client_ios tickets](https://github.com/hesco/garden_plan/issues?q=is%3Aopen+label%3Aphone_client_ios)

<a id="waiting"></a>

## 🔴 Waiting on you

**New today**

- #366 (the desktop epic: Q4)
- #336 (off-site backups: Q8)

**Samples and the report**

- #283 (samples grouped: Q2 to Q4)

**The garden log, reminders and records**

- #251 (reminders: Q1)

<a id="tickets"></a>

## Open tickets
EOF

# 366: every question answered; 336, 283: still open; 373: new; 360: iOS; 359: both phone labels.
cat > "$tmp/tickets.json" <<'EOF'
[
 {"number": 366, "body": "- [x] **Q1.** platforms\n- [x] **Q4.** signing", "labels": ["epic"], "assignees": ["hesco"]},
 {"number": 336, "body": "- [x] **Q1.** what\n- [ ] **Q8.** photos", "labels": ["epic"], "assignees": ["hesco"]},
 {"number": 283, "body": "- [ ] **Q2. Groups:** by question", "labels": [], "assignees": ["hesco"]},
 {"number": 373, "body": "- [ ] **Q1.** that space\n- [ ] **Q2 (lead times).** buying", "labels": [], "assignees": []},
 {"number": 360, "body": "- [ ] **Q1.** TestFlight", "labels": ["phone_client", "phone_client_ios"], "assignees": []},
 {"number": 359, "body": "- [x] **Q1.** done", "labels": ["phone_client_android", "phone_client_ios"], "assignees": []},
 {"number": 200, "body": "- [ ] an acceptance test, not a question", "labels": [], "assignees": ["hesco"]}
]
EOF

plan 8

said=$(g dev roadmap --body "$tmp/roadmap.md" waiting --tickets "$tmp/tickets.json" --dry-run)
body=$(g dev roadmap --body "$tmp/roadmap.md" waiting --tickets "$tmp/tickets.json")
listed=$(printf '%s\n' "$body" | sed -n '/<a id="waiting">/,/<a id="tickets">/p' | grep -oE '^- #[0-9]+' | tr '\n' ' ')

like "$listed | $(printf '%s' "$body" | grep -c '^- #373 (open: Q1, Q2)$') | $(printf '%s\n' "$said" | grep -E '^ +#[0-9]+' | tr -s ' ' | tr '\n' '|')" \
     "^(- #[0-9]+ ){3} *\| 1 \| +#373 Q1, Q2 \| #336 Q8 \| #283 Q2 \|$" \
     "garden dev roadmap waiting --dry-run lists every open ticket with an unchecked Questions on Design box, with the open question numbers, and nothing else"

like "$(printf '%s' "$said" | tr '\n' ' ')" "Would take off Waiting on you: #251, #366 .*Would unassign @hesco: #366" \
     "A ticket whose questions are all checked is taken off \"Waiting on you\" and @hesco is unassigned from it"

like "$said" "Would assign @hesco: #373" \
     "A ticket with a new unchecked question is added to \"Waiting on you\" and assigned to @hesco"

groups=$(printf '%s\n' "$body" | grep -E '^\*\*[^*]+\*\*$' | tr '\n' '|')
like "$groups | $(printf '%s\n' "$body" | grep -A2 '^\*\*Samples and the report\*\*$' | tail -1)" \
     "^\*\*New today\*\*\|\*\*Samples and the report\*\*\|  ?\| - #283 \(samples grouped: Q2 to Q4\)$" \
     "The headings @hesco sees (New today, Samples and the report, and the rest) are kept; a ticket keeps its group, new ones go under \"New today\""

workflow="$code/.github/workflows/roadmap.yml"
like "$(tr '\n' ' ' < "$workflow") | $(printf '%s\n' "$body" | grep '^\*\*Last updated:\*\*')" \
     "types: \[opened, edited, closed, reopened.*garden dev roadmap waiting.* \| \*\*Last updated:\*\* 20[0-9-]+, [0-9:]+ (ET|UTC)\.$" \
     "The workflow runs it on every ticket opened, edited, closed or reopened, and \"Last updated\" changes with it"
# By hand: tick the last open question on a ticket; within a minute the Actions run takes it off #81 and unassigns
# @hesco. The workflow runs from master, so this works once the change has reached master.

like "$(tr '\n' ' ' < "$code/.claude/CLAUDE.md")" "\"Waiting on you\" is generated.*Don't add or remove its tickets +by hand" \
     "The roadmap protocol in .claude/CLAUDE.md says the list is generated and must not be edited by hand"

like "$(printf '%s' "$body" | grep -c '#360') | $(printf '%s' "$body" | grep -c 'label%3Aphone_client_ios')" "^0 \| 1$" \
     "A ticket labeled phone_client_ios never appears anywhere on #81, not even when it has open questions; #81 carries only the one masthead link to the label's list"

like "$said" "#359 carries both phone_client_android and phone_client_ios" \
     "A ticket never carries both phone_client_android and phone_client_ios; garden dev roadmap waiting warns when one does"
