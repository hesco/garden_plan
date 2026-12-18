#!/usr/bin/env bash
# #342: the garden log from phone to desktop with no network. Its design note now; each part's checks join as built
# (#343 to #349), and stay TODO until then.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
note="$code/docs/dev/log_transfer.md"
flat() { tr '\n' ' '; }

plan 16

like "$(flat <"$note")" "What moves: a bundle.*Its name.*How it moves.*How it's imported.*Duplicates, in layers.*The parts" \
     "docs/dev/log_transfer.md answers what moves, its name, how it moves, how it's imported, and duplicates"

like "$(grep -oE '#34[3-9]' "$note" | sort -u | flat)" "^#343 #344 #345 #346 #347 #348 #349 $" \
     "It names every part of #342"

like "$(grep -c 'log_transfer.md' "$code/docs/dev/README.md")" "^1$" \
     "The developers' index links it"

# #342's acceptance tests, each carried by its part: TODO until that part is built (its own .t file then).
TODO="#343: not built yet" like "" "built" \
     "garden log export --bundle writes one .gardenlog file named by the convention, with the manifest, the entries and their photos"
TODO="#344: not built yet" like "" "built" \
     "garden log import FILE.gardenlog checks every checksum, takes the bundle in whole or not at all, and says so"
TODO="#344: not built yet" like "" "built" \
     "Importing the same bundle again says when it was imported and changes nothing"
TODO="#344: not built yet" like "" "built" \
     "A bundle from a device not seen before is accepted once, by name"
TODO="#344: not built yet" like "" "built" \
     "A missing bundle number from a device is warned about, and the rest imports"
TODO="#345: not built yet" like "" "built" \
     "garden log import --from FOLDER takes in every new bundle on a mounted phone or card and writes a receipt beside them"
TODO="#345: not built yet" like "" "built" \
     "A how-to page says how to move the log by cable, card and the rest, for Android and iPhone, on Linux, macOS and Windows"
TODO="#346: not built yet" like "" "built" \
     "The same harvest recorded on two devices is flagged as a likely duplicate, with the command to retract one; nothing is dropped"
TODO="#346: not built yet" like "" "built" \
     "An entry whose id is already here with different content is reported, and both are kept"
TODO="#346: not built yet" like "" "built" \
     "Two corrections of the same entry from different devices are both kept, the later shown, with a warning"
TODO="#347: not built yet" like "" "built" \
     "A .gardenplan bundle carries the plantings, their codes and the log types to the phone"
TODO="#348: not built yet" like "" "built" \
     "The phone app records entries offline, writes bundles to its outbox, reads receipts and plan bundles"
TODO="#349: not built yet" like "" "built" \
     "(If Q3 says so) a bundle moves by animated QR codes, phone screen to desktop webcam"
