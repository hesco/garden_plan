#!/usr/bin/env bash
# Acceptance for #172: docs/app/Usage.md split into a page per target, each beginning with garden's own --help, written by
# `garden docs rebuild` from docs/app/templates/. The rebuild writes into the program's folder, so this test runs it on a
# throwaway copy of the code (never your checkout), with the Python that runs this garden.
#   prove tests/acceptance/0172_usage_pages.t      or   bash tests/acceptance/0172_usage_pages.t
# By hand, once, in PR #173's recipe: "nothing in the old docs/app/Usage.md is lost", every line of the pre-split docs/app/Usage.md found
# in the new pages (headings and numbered cross-references apart). Not kept here: later edits would fail it for the
# wrong reason.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
GARDEN=${GARDEN:-garden}
python=$(dirname "$(command -v "$GARDEN" 2>/dev/null || echo /nonexistent/garden)")/python3   # the Python that runs this garden
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
copy="$tmp/code"
mkdir -p "$copy"
(cd "$code" && tar cf - --exclude=.git --exclude='__pycache__' --exclude='data/local' --exclude='data/zones' \
    garden docs .claude README.md) | (cd "$copy" && tar xf -)
g() { (cd "$tmp" && PYTHONPATH="$copy" "$python" -m garden "$@" 2>&1); }
targets=$(g --help | sed -n '/^positional arguments:/,/^options:/p' | grep -oE '^    [a-z]+' | tr -d ' ' \
          | grep -vxE 'crops')

plan 15

# ------------------------------------------------------------------- the pages, from the checkout as it is
like "$(g docs rebuild --check | tail -1)" "^(ok    all $(($(echo "$targets" | wc -l) + 2)) pages are up to date\.|WARN  the pages were built with Python)" \
   "garden docs rebuild --check: every page in the code is up to date with --help and its template (built with another Python: a warning)"
missing=""
for target in $targets; do [ -f "$copy/docs/app/Usage.garden.$target.md" ] || missing="$missing $target"; done
is "$missing" "" "a page for every target in garden --help (docs/app/Usage.garden.<target>.md), plus docs/app/Usage.md and docs/app/Usage.options.md"
like "$(sed -n '1,12p' "$copy/docs/app/Usage.md" | tr '\n' ' ')" '\$ garden --help .*usage: garden' "docs/app/Usage.md begins with the output of garden --help"
is "$(for target in $targets; do grep -q "](Usage.garden.$target.md)" "$copy/docs/app/Usage.md" || echo "$target"; done | tr '\n' ' ')" "" \
   "then links to every page"
data="$copy/docs/app/Usage.garden.data.md"
order=$(grep -n -E '^\$ garden data --help|^\$ garden data dump --help|^## About `garden data`' "$data" | cut -d: -f1 | tr '\n' ' ')
like "$order" '^[0-9]+ [0-9]+ [0-9]+ $' "docs/app/Usage.garden.data.md: garden data --help, then garden data dump --help, then the narrative"
is "$(printf '%s\n' $order | sort -n | tr '\n' ' ')" "$order" "(in that order)"
like "$(sed -n '/^```text/,/^```/p' "$copy/docs/app/Usage.options.md" | tr '\n' ' ')" "--data-dir DIR .*--dry-run .*--no-color" \
     "docs/app/Usage.options.md begins with the options every command takes, as --help prints them"
is "$(grep -L "trust the \`--help\`" "$copy"/docs/app/Usage.md "$copy"/docs/app/Usage.*.md "$copy"/docs/app/templates/*.md.in | tr '\n' ' ')" "" \
   "every page and every template carries the warning: where the narrative and --help disagree, trust --help"
broken=$(cd "$copy" && "$python" - <<'PY'
import glob, os, re
for page in ["README.md"] + glob.glob("docs/**/*.md", recursive=True) + glob.glob(".claude/*.md"):
    if page.startswith("docs/dev/issues/"):                 # the design records: history, as written
        continue
    for link in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", open(page, encoding="utf-8").read()):
        if not link.startswith(("http", "mailto")) and not os.path.exists(os.path.join(os.path.dirname(page), link)):
            print(page, link)
PY
)
is "$broken" "" "links between the pages, and from the other docs into them, resolve"

# ------------------------------------------------------------------- rebuilding, in the copy
g docs rebuild >/dev/null          # for this Python
is "$(grep -l "Documentation for \`garden --version\`" "$copy"/docs/app/Usage.md "$copy"/docs/app/Usage.*.md; grep -l "{{version}}" "$copy"/docs/app/templates/*.md.in)" "" \
   "no page carries a garden version line, and no template asks for one (#187: it conflicted on every merge)"
is "$(g docs rebuild | tail -1)" "0 page(s) written, $(($(echo "$targets" | wc -l) + 2)) unchanged." "rebuilding again changes nothing"
printf '\nA line added to the template.\n' >> "$copy/docs/app/templates/Usage.garden.cal.md.in"
stale=$(g docs rebuild --check; echo "exit $?")
like "$(printf '%s' "$stale" | tr '\n' ' ')" "out of date: .*Usage.garden.cal.md .*FAIL .*exit 4" \
     "after a template changes, --check names the page that is out of date (exit 4) and changes nothing"
sed -i 's/ with Python [0-9.]*\. / with Python 3.9. /' "$copy/docs/app/Usage.garden.cal.md"
like "$(g docs rebuild --check)" "WARN  the pages were built with Python 3.9" "pages built with another Python: a warning, not a failure (argparse's layout differs)"
rm "$copy/docs/app/Usage.garden.cal.md"
like "$(g doctor)" "WARN  1 Usage page\(s\) missing or out of date" "garden doctor warns when a page is missing or out of date (a warning, not a failure)"
rm "$copy/docs/app/templates/Usage.garden.shop.md.in"
rebuilt=$(g docs rebuild)
like "$(printf '%s %s' "$rebuilt" "$(cat "$copy/docs/app/Usage.garden.shop.md")" | tr '\n' ' ')" "WARN  no template for .*Usage.garden.shop.md.*\\\$ garden shop --help.*No narrative yet" \
     "a target with no template still gets a page: its --help alone, and a warning (rule 9)"
