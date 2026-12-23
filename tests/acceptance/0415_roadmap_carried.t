#!/usr/bin/env bash
# #415: a ticket merged into a client branch leaves the to-do lists; the master queue is generated from git.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT

plan 8

# A repository like garden's: master, and cli_client with two pull requests merged into it.
repo="$tmp/origin"
git init -q -b master "$repo"
git -C "$repo" -c user.name=t -c user.email=t@t commit -q --allow-empty -m "start"
git -C "$repo" checkout -q -b cli_client
for pr in "411 issue-317-gh-auth" "500 tidy-docs"; do
    set -- $pr
    git -C "$repo" checkout -q -b "$2" cli_client
    git -C "$repo" -c user.name=t -c user.email=t@t commit -q --allow-empty -m "work on $2"
    git -C "$repo" checkout -q cli_client
    git -C "$repo" -c user.name=t -c user.email=t@t merge -q --no-ff "$2" -m "Merge pull request #$1 from hesco/$2"
done
git -C "$repo" branch -q desktop_client master
git -C "$repo" branch -q phone_client master
clone="$tmp/clone"
git clone -q "$repo" "$clone"

body="$tmp/roadmap.md"
cat >"$body" <<'MD'
<a id="next"></a>
## Your next actions
1. **#411** (#317: gh-auth).
2. **#600** (still open).
3. **#317** (gh-auth, its ticket).

<a id="merges"></a>
## Where work merges
### Carried into master by the next merge of `cli_client`
- #1 (stale)

<a id="story"></a>
MD

result=$(cd "$code" && python3 -c "
import sys
from garden import dev_roadmap, roadmap
body = open('$body').read()
carried = roadmap.carried_into_master('$clone')
new_body, removed = dev_roadmap.prune(81, body, closed=set(), write=False, carried=carried, waits_on_you=False)
print(new_body)
print('REMOVED', removed)")
next_actions=$(printf '%s' "$result" | sed -n '/id="next"/,/id="merges"/p')
merges=$(printf '%s' "$result" | sed -n '/id="merges"/,/id="story"/p' | tr '\n' ' ')

unlike "$next_actions" "#411|#317" \
       "A ticket whose pull request is merged into cli_client (and not yet master) leaves Your next actions, as a closed one does; so does that pull request"
like "$next_actions" "#600" "Open work that isn't merged anywhere stays"
like "$merges" "next merge of .cli_client.  - #317 \(in #411\) - #500 \(no ticket\)" \
     "Carried into master by the next merge of cli_client is generated from git: every pull request merged into the branch since master, with the ticket its branch names"
like "$merges" "next merge of .phone_client.  - \(nothing yet\)" "A branch with nothing waiting says so"

listed=$(cd "$code" && python3 -m garden dev roadmap carried --repo "$clone" | tr '\n' ' ')
like "$listed" "next merge of .phone_client.  - \(nothing yet\) .*next merge of .cli_client.  - #317 \(in #411\) - #500 \(no ticket\)" \
     "garden dev roadmap carried prints the same lists, from git, without touching the roadmap"

git -C "$repo" checkout -q -b issue-501-more cli_client
git -C "$repo" -c user.name=t -c user.email=t@t commit -q --allow-empty -m "work on issue-501-more"
git -C "$repo" checkout -q cli_client
git -C "$repo" -c user.name=t -c user.email=t@t merge -q --no-ff issue-501-more -m "Merge pull request #502 from hesco/issue-501-more"
fetched=$(cd "$code" && python3 -m garden dev roadmap carried --repo "$clone" --fetch | tr '\n' ' ')
like "$fetched" "- #501 \(in #502\)" "With --fetch it fetches origin first, so what was merged since shows"

git -C "$repo" checkout -q master
git -C "$repo" merge -q --ff-only cli_client
git -C "$clone" fetch -q
after=$(cd "$code" && python3 -c "
from garden import roadmap
print('\n'.join(roadmap.carried_lines('cli_client', roadmap.carried_into_master('$clone')['cli_client'])))")
like "$(printf '%s' "$after" | tr '\n' ' ')" "cli_client.  - \(nothing yet\)" \
     "When the branch merges into master, its list empties by itself"

said=$(cd "$code" && python3 -c "
from garden import dev_roadmap, roadmap
from garden.db import GardenError
said = []
def no_git(repo, remote='origin'):
    raise GardenError('git not found')
roadmap.carried_into_master = no_git
dev_roadmap.prune(81, open('$body').read(), closed={600}, write=False, waits_on_you=False, say=said.append)
print(said[0])")
like "$said" "weren't rebuilt: git not found" \
     "Without git, or without the branch, prune works as before and says why the carried lists weren't rebuilt"
