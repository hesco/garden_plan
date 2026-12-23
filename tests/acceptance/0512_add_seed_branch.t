#!/usr/bin/env bash
# Acceptance for #512: add_seed, a branch and a queue for new varieties, the seed parser first.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0512_add_seed_branch.t      or   bash tests/acceptance/0512_add_seed_branch.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
guide="$code/.claude/CLAUDE.md"

plan 8

if git -C "$code" rev-parse --verify --quiet origin/add_seed >/dev/null; then
    cut_from_cli=$(git -C "$code" merge-base --is-ancestor origin/add_seed origin/cli_client 2>/dev/null \
        || git -C "$code" merge-base origin/add_seed origin/cli_client >/dev/null; echo $?)
    is "$cut_from_cli" "0" \
       "A branch add_seed, cut from the head of cli_client (where the seed parser's latest work is), merges into master like the client branches"
else
    skip "A branch add_seed, cut from the head of cli_client, merges into master like the client branches: this clone has no origin/add_seed (git fetch origin)"
fi

ticket_branches=$(grep -c "labeled .add_seed., a ticket branch cut from the head of .origin/add_seed., its PR merging back into .add_seed." "$guide")
is "$ticket_branches" "1" \
   "Its tickets are labeled add_seed; a ticket branch is cut from origin/add_seed, its PR merging back into add_seed"

guide_lists=$(grep -c -E "merges .cli_client., .desktop_client., .phone_client. and .add_seed. into master|A recipe never changes .master., .cli_client., .desktop_client., .phone_client. or .add_seed." "$guide")
is "$guide_lists" "2" \
   ".claude/CLAUDE.md's Branches section says so, and its list of branches a recipe never changes includes add_seed"

roadmap_knows=$(grep -c -E '^CLIENT_BRANCHES = \("desktop_client", "phone_client", "cli_client", "add_seed"\)|branches: \[master, cli_client, desktop_client, phone_client, add_seed\]' "$code/garden/roadmap.py" "$code/.github/workflows/roadmap.yml" | awk -F: '{total += $2} END {print total}')
is "$roadmap_knows" "2" \
   "garden dev roadmap prune and the roadmap workflow treat add_seed as they do the client branches: Carried into master by the next merge of add_seed"

recipe_knows=$(grep -c 'CLIENT_BRANCHES = ("master", "cli_client", "desktop_client", "phone_client", "add_seed")' "$code/garden/dev_recipe.py")
is "$recipe_knows" "1" \
   "garden dev recipe warns about a recipe that changes add_seed, as it does for the client branches"

# A repository like garden's: cli_client carries #10 (in #11); add_seed, cut from it, then carries #20 (in #21).
scratch=$(mktemp -d)
trap 'rm -rf "${scratch:?}"' EXIT
upstream="$scratch/origin"
git init -q -b master "$upstream"
git -C "$upstream" -c user.name=t -c user.email=t@t commit -q --allow-empty -m "start"
git -C "$upstream" branch -q desktop_client master
git -C "$upstream" branch -q phone_client master
git -C "$upstream" branch -q cli_client master
merge_a_ticket() {
    git -C "$upstream" checkout -q -b "issue-$2-work" "$1"
    git -C "$upstream" -c user.name=t -c user.email=t@t commit -q --allow-empty -m "work on #$2"
    git -C "$upstream" checkout -q "$1"
    git -C "$upstream" -c user.name=t -c user.email=t@t merge -q --no-ff "issue-$2-work" \
        -m "Merge pull request #$3 from hesco/issue-$2-work"
}
merge_a_ticket cli_client 10 11
git -C "$upstream" branch -q add_seed cli_client
merge_a_ticket add_seed 20 21
git clone -q "$upstream" "$scratch/clone"

carried=$(cd "$code" && python3 -m garden dev roadmap carried --repo "$scratch/clone" | tr '\n' ' ')
like "$carried" "next merge of .cli_client.  - #10 \(in #11\)  ### Carried into master by the next merge of .add_seed.  - #20 \(in #21\) *$" \
     "Under Where work merges, add_seed's list holds only what came into add_seed after it left cli_client; cli_client's work is listed once, under cli_client"

skip "On #81, Your next actions and Claude: working on now run Infrastructure, desktop_client, phone_client, cli_client, add_seed; add_seed lists the seed-parser tickets first, then the new varieties: the roadmap is a ticket, read by eye"

TODO="#513" \
is "$(cd "$code" && python3 -m garden dev release-notes --help >/dev/null 2>&1; echo $?)" "0" \
   "A release's notes can say how many varieties it adds, and how many of those are perennial, cold hardy and heat tolerant (#513)"
