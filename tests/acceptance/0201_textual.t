#!/usr/bin/env bash
# Acceptance for #201: Textual, the viewer behind `garden docs`, comes with garden (`pip install -e .`), and
# `garden doctor` says whether it's there. Without it, or with one too old to have MarkdownViewer, garden docs falls
# back to less (rule 9). A stand-in `textual` package on PYTHONPATH hides or ages the real one, so the fallbacks are
# checked whether or not Textual is installed here.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0201_textual.t      or   bash tests/acceptance/0201_textual.t
# By hand (no script can look at a terminal UI), carried from #193: with Textual installed, `garden docs` at a
# terminal renders headings, emphasis, lists, tables, code blocks and links; a link opens its page, Backspace
# returns, long pages scroll, q quits.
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

# Stand-ins: one that isn't there (importing it fails), one from before MarkdownViewer (Debian 12's 0.1.13).
mkdir -p "$tmp/hidden/textual" "$tmp/old/textual"
echo 'raise ImportError("hidden by 0201_textual.t")' > "$tmp/hidden/textual/__init__.py"
echo '__version__ = "0.1.13"' > "$tmp/old/textual/__init__.py"
echo '# 0.1.13 had no MarkdownViewer' > "$tmp/old/textual/widgets.py"
without() { (cd "$tmp" && PYTHONPATH="$tmp/hidden${PYTHONPATH:+:$PYTHONPATH}" "$GARDEN" "$@" 2>&1); }
too_old() { (cd "$tmp" && PYTHONPATH="$tmp/old${PYTHONPATH:+:$PYTHONPATH}" "$GARDEN" "$@" 2>&1); }
fix=$(cd "$code" && "$python" -c "from garden import docs_read; print(docs_read.TEXTUAL_FIX)")

plan 8

dependencies=$(cd "$code" && "$python" - <<'EOF'
try:
    import tomllib                     # Python 3.11+
except ImportError:
    import tomli as tomllib            # garden's own dependency on older Pythons
with open("pyproject.toml", "rb") as project:
    print(" ".join(tomllib.load(project)["project"]["dependencies"]))
EOF
)
like "$dependencies" "(^| )textual>=1\.0( |$)" "Textual is one of garden's dependencies, so pip install -e . (docs/app/install.md) installs it"

if "$python" -c "from textual.widgets import MarkdownViewer" 2>/dev/null; then
    like "$(g doctor --quick)" "ok +docs viewer: Textual [0-9][^ ]* \(garden docs opens rendered pages\)" \
         "with Textual installed, garden doctor says the docs viewer is ok, and which version"
else
    skip "Textual is not installed here (no network for pip): its ok line is checked where it is (CI installs it)"
fi

missing=$(without doctor --quick)
like "$(printf '%s' "$missing" | tr '\n' ' ')" "WARN +docs viewer: Textual is not installed; garden docs shows the pages as text in less +-> pip install -e \. again" \
     "without Textual, garden doctor warns, with the one command that fixes it"
unlike "$missing" "FAIL +docs viewer" "a WARN, never a FAIL (rule 9)"

like "$(too_old doctor --quick)" "WARN +docs viewer: Textual 0\.1\.13 is too old to have its Markdown viewer" \
     "a Textual too old to have MarkdownViewer (Debian 12's 0.1.13) counts as missing"

if command -v script >/dev/null; then
    aged=$(cd "$tmp" && PYTHONPATH="$tmp/old${PYTHONPATH:+:$PYTHONPATH}" PAGER=cat script -qec "'$GARDEN' docs dev" /dev/null 2>&1 | tr -d '\r')
    like "$(printf '%s' "$aged" | tr '\n' ' ')" "too old to have its Markdown viewer, so the page is shown as text.*# Developing garden" \
         "and garden docs falls back to the pager instead of crashing"
    hidden=$(cd "$tmp" && PYTHONPATH="$tmp/hidden${PYTHONPATH:+:$PYTHONPATH}" PAGER=cat script -qec "'$GARDEN' docs dev" /dev/null 2>&1 | tr -d '\r')
    like "$(printf '%s' "$hidden" | tr '\n' ' ')" "Textual is not installed, so the page is shown as text.*# Developing garden" \
         "without Textual: garden docs says why and how to install it, then shows the page (#193's fallback, kept)"
else
    skip "no 'script' command to give garden a terminal"
    skip "no 'script' command to give garden a terminal"
fi

docs_hint=$(cd "$tmp" && PYTHONPATH="$tmp/hidden${PYTHONPATH:+:$PYTHONPATH}" PAGER=cat script -qec "'$GARDEN' docs dev" /dev/null 2>&1 | tr -d '\r' | head -3)
is "$(printf '%s\n' "$missing" | grep -cF -- "$fix")$(printf '%s\n' "$docs_hint" | grep -cF -- "$fix")" "11" \
   "garden doctor and garden docs give the same install hint"
