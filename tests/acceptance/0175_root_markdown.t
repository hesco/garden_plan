#!/usr/bin/env bash
# Acceptance for #175: only README.md at the root; CLAUDE.md and a trimmed HANDOFF.md in .claude/; the rest in docs/.
# The move is tests/docs_layout_move.py (git mv, then a scripted link rewrite), done once with #184.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0175_root_markdown.t      or   bash tests/acceptance/0175_root_markdown.t
# By hand: on GitHub, a new issue or pull request still offers the "contributing guidelines" link (docs/CONTRIBUTING.md).
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
python=$(dirname "$GARDEN")/python3
[ -x "$python" ] || python=python3
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { (cd "$tmp" && "$GARDEN" "$@" 2>&1); }
follows() { git -C "$code" log --follow --format=%h -- "$1" 2>/dev/null | wc -l; }   # commits, across the move

plan 8

is "$(cd "$code" && ls *.md)" "README.md" "the root holds README.md and no other Markdown"

like "$(head -1 "$code/.claude/CLAUDE.md")" "project guide for Claude" "CLAUDE.md is .claude/CLAUDE.md"
if git -C "$code" rev-parse --git-dir >/dev/null 2>&1; then
    like "$(follows .claude/CLAUDE.md)" "^[2-9]|^[1-9][0-9]+" "(moved with git mv: git log --follow shows its history from before the move)"
else
    skip "not a git checkout: no history to follow"
fi

ok "$([ -f "$code/docs/CONTRIBUTING.md" ] && [ -f "$code/docs/dev/Package.md" ] && echo 0 || echo 1)" \
   "CONTRIBUTING.md is in docs/ (where GitHub finds it) and Package.md in docs/dev/"
like "$(wc -l < "$code/.claude/HANDOFF.md") $(grep -c '^## Update' "$code/.claude/HANDOFF.md")" "^ *[1-5]?[0-9] 0$" \
     "HANDOFF.md is .claude/HANDOFF.md, its stale status trimmed (no dated updates; status lives in the roadmap)"

ok "$([ -f "$code/docs/app/Usage.md" ] && echo 0 || echo 1)" "Usage.md is docs/app/Usage.md"
like "$(g --help | tr '\n' ' ')" "See docs/app/Usage\.md, and docs/app/Usage\.garden\.TARGET\.md" \
     "and garden --help points to it"

broken=$(cd "$code" && "$python" - <<'PY'
import glob, os, re
from garden import docs_read
unreached, broken = docs_read.unreachable_and_broken(".")
pages = ["README.md", ".github/pull_request_template.md"] + glob.glob(".claude/*.md") + glob.glob("docs/**/*.md", recursive=True)
for page in pages:
    if page.startswith("docs/dev/issues/"):
        continue
    for link in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", open(page, encoding="utf-8").read()):
        if not re.match(r"^[a-z]+:", link) and not os.path.exists(os.path.join(os.path.dirname(page), link)):
            broken.append("%s -> %s" % (page, link))
print("\n".join(sorted(set(broken)) + ["unreached: " + page for page in unreached]))
PY
)
is "$broken" "" "every link resolves: README, the docs, .claude/, the PR template; every page reached from docs/INDEX.md"
