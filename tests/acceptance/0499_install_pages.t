#!/usr/bin/env bash
# Acceptance for #499: one install page for what every platform shares, linking a page each for Windows, macOS,
# Debian (.deb) and .rpm. One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0499_install_pages.t      or   bash tests/acceptance/0499_install_pages.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
pages="$code/docs/app"

plan 5

shared=$(grep -c "^\*\*Two ways to run garden\|^\*\*Your gardens stay on your computer\|^\*\*Postal-code tables\|^\*\*Tell us how it went\|^\*\*Upgrading later\|^## Choose your computer" "$pages/install.md")
is "$shared" "6" \
   "docs/app/install.md is a short narrative of what every installation shares (the desktop app or the command line, where gardens are kept, what leaves the computer, the postal-code tables, telling us how it went, upgrading), then an index of the platforms"

index=$(grep -o "](install_windows.md)\|](install_macos.md)\|](install_debian.md)\|](install_rpm.md)" "$pages/install.md" | sort -u | wc -l)
is "$index" "4" \
   "The index links install_windows.md, install_macos.md (VirtualBox), install_debian.md (.deb: Debian, Ubuntu, Mint and others) and install_rpm.md (.rpm: Fedora and others)"

debian=$(grep -c "^## The desktop app (.deb)\|^sudo apt install ./Garden_\*_amd64.deb\|^## The command line, from source\|^garden doctor --fix-link" "$pages/install_debian.md")
is "$debian" "4" \
   "The Debian page has what install.md had, plus the desktop app's .deb, installed with apt so its dependencies come too"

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
