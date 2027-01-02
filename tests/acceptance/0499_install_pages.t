#!/usr/bin/env bash
# Acceptance for #499: one install page for what every platform shares, linking a page each for Windows, macOS,
# Debian (.deb) and .rpm. One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0499_install_pages.t      or   bash tests/acceptance/0499_install_pages.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
pages="$code/docs/app"

plan 6

shared=$(grep -c "^\*\*Two ways to run garden\|^\*\*Your gardens stay on your computer\|^\*\*Postal-code tables\|^\*\*Tell us how it went\|^\*\*Upgrading later\|^## Choose your computer" "$pages/install.md")
is "$shared" "6" \
   "docs/app/install.md is a short narrative of what every installation shares (the desktop app or the command line, where gardens are kept, what leaves the computer, the postal-code tables, telling us how it went, upgrading), then an index of the platforms"

index=$(grep -o "](install_windows.md)\|](install_macos.md)\|](install_debian.md)\|](install_rpm.md)\|](install_git.md)" "$pages/install.md" | sort -u | wc -l)
is "$index" "5" \
   "The index's options are Windows | Mac | Linux (.deb, .rpm) | git, linking install_windows.md, install_macos.md (VirtualBox), install_debian.md (.deb: Debian, Ubuntu, Mint and others), install_rpm.md (.rpm: Fedora and others) and install_git.md (@hesco, in chat, 2026-12-21 23:27)"

debian=$(grep -o "^## The desktop app (.deb)\|^sudo apt install ./Garden_\*_amd64.deb\|](install_git.md)" "$pages/install_debian.md" | sort -u | wc -l)
first_section=$(grep -m1 "^## " "$pages/install_debian.md" "$pages/install_windows.md" "$pages/install_rpm.md" | grep -c "The desktop app")
from_source=$(grep -c "^git clone https://github.com/hesco/garden_plan.git\|^garden doctor --fix-link\|^sudo apt install git python3-venv" "$pages/install_git.md")
is "$debian $first_section $from_source" "3 3 3" \
   "The platform pages lead with the package installs (the Debian page: the desktop app's .deb, installed with apt so its dependencies come too), and the command line from source, what install.md had, is its own page, install_git.md, for every platform (@hesco, in chat, 2026-12-21 23:27)"

comments=$(python3 - "$pages"/install*.md "$pages/different_garden_installed.md" <<'PYTHON'
import sys
found = []
for page in sys.argv[1:]:
    inside = False
    for number, line in enumerate(open(page), 1):
        if line.startswith("```"):
            inside = not inside
            continue
        if inside and (line.lstrip().startswith("#") or "  #" in line or "&&" in line):
            found.append("%s:%d" % (page.rsplit("/", 1)[1], number))
print(found or "none")
PYTHON
)
is "$comments" "none" \
   "Code blocks on these pages hold only the commands to run, one per block: what a command is for goes above it, the output to expect below it (@hesco, in chat, 2026-12-21 23:27)"

links=$(cd "$code" && python3 - "$pages"/install*.md <<'PYTHON'
import os, re, sys
from garden import webview, window_gardens
window = window_gardens.WindowGarden(None)
broken = []
for page in sys.argv[1:]:
    text = open(page).read()
    if "](install.md)" not in text and not page.endswith("/install.md"):
        broken.append(page + ": no link back to the index")
    for target in re.findall(r"\]\(([^)#]+)[^)]*\)", text):
        if target.startswith("http"):
            continue
        if not os.path.exists(os.path.normpath(os.path.join(os.path.dirname(page), target))):
            broken.append("%s -> %s" % (page, target))
    relative = os.path.relpath(page, os.path.join(os.path.dirname(page), "..", ".."))
    status, html = webview.render("/library/" + relative, window)
    for address in set(re.findall(r"href='(/library/[^'#]*)", html)):
        if webview.render(address, window)[0] != 200:
            broken.append("in the window: %s -> %s" % (relative, address))
print(broken or "all resolve")
PYTHON
)
is "$links" "all resolve" \
   "Each page links back to the index, and every link between them resolves (also in the window's library)"

soon=$(grep -l "coming soon" "$pages/install_rpm.md" "$pages/install_windows.md" "$pages/install.md" | wc -l)
is "$soon" "3" \
   "Features not built yet (the .rpm, the Windows installers until #470 merges) are labeled \"(coming soon)\""
