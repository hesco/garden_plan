# Moving the garden log from phone to desktop with no network (#342)

A design note for #342 and its parts (#343 to #349). @hesco, in chat, 2026-12-18 13:59: "architectural options for
transferring `garden log` data from a phone to a desktop installation, without using the internet, or even a local
network. What files get transferred? how are they moved? how are they imported? what is their naming convention?
how do we protect against duplicates?" Its open questions are #342's Q1 to Q4; the parts are built meanwhile on
Claude's leans, as each says.


## Almost there

The log was built for this (#154):

- **Each entry has a UUID** (`journal.new_entry_id`), so entries made on different devices never clash.
- **Nothing is edited in place.** A correction or a retraction is a new entry naming the one it replaces
  (`supersedes`), so two devices never fight over one row.
- **Each entry says who and where:** `recorded_by` and `source`.
- **`garden log export FILE`** writes the log as JSON; **`garden log import FILE`** merges one, skipping ids already
  present, so importing twice changes nothing.

What's missing: one file to carry with the photos in it, a name that says where it came from, a record of what was
imported, word back to the phone, and a warning when the same harvest arrives twice from two devices.


## What moves: a bundle

One file per transfer, a zip with the extension `.gardenlog` (#343; #342 Q1):

| In the bundle | What it holds |
|---|---|
| `manifest.json` | format version; garden; device id and name; recorded by; bundle id (a UUID); the device's bundle number (1, 2, 3 …) and the id of the bundle before it; the date range; the counts; a sha256 for every other file |
| `entries.json` | the entries, exactly as `garden log export` writes them today |
| `photos/<sha256>.<ext>` | each photo named by the hash of its bytes, so one photo is stored once however often it travels; entries refer to it by that hash |

The other way, a `.gardenplan` bundle (#347) carries what the phone needs to record entries the desktop understands:
the plantings, their short codes and the log types, with a manifest and checksums of its own.

A zip is one file to carry, checksummed, and read by Python's standard library (`zipfile`); nothing new to install.


## Its name

```
garden-log_<garden>_<device>_<bundle number>_<UTC time>.gardenlog
garden-log_backyard_pixel-7_0007_20261218T190312Z.gardenlog
garden-plan_<garden>_<UTC time>.gardenplan
garden-receipt_<garden>_<device>.json
```

- Lowercase letters, digits, `_` and `-` only: no spaces, and no colons, which Windows doesn't allow in a file name.
- A folder listing sorts the bundles in the order they were made, and a gap in the numbers shows.
- The extension lets the desktop app open a bundle on a double-click.


## How it moves

One format, carried any way that works. The first two work on every platform; the rest are conveniences.

| Route | Android | iPhone | Desktop |
|---|---|---|---|
| USB cable | appears as storage (MTP); the app writes to a shared `Documents/garden/outbox/` (recent Android restricts app-private folders over MTP) | no mass storage: the app's Documents folder, shared through Finder (macOS) or the Apple Devices app (Windows) | Linux: `ifuse --documents` for an iPhone, the file manager for Android |
| SD card or USB stick | over USB OTG | the Files app reads and writes USB drives | any card reader or port |
| Animated QR codes (#349) | the phone shows a stream of codes | the same | a webcam reads them; text only, no photos |
| AirDrop, Quick Share, Bluetooth | Quick Share, Bluetooth | AirDrop (to a Mac) | where the platform has it |

Animated QR codes need no cable and no radio: nothing plugged in, nothing transmitted. A fountain code (as air-gapped
cryptocurrency wallets use) lets the webcam miss frames and still assemble the whole. #342's Q3 asks whether this
belongs in the first version; Claude's lean is later.


## How it's imported

`garden log import FILE.gardenlog` (#344), or `garden log import --from FOLDER` for every new bundle on a mounted
phone or card (#345):

1. **Check:** every checksum in the manifest, before anything is read into the database.
2. **Recognize:** a bundle already imported (by its id, in the new `imported_bundles` table) says when, and stops.
3. **Accept the device:** a device never seen before is accepted once, by name (`cli.confirm`; `--yes` accepts).
4. **Import:** one short transaction, all or nothing (another process may have the database open).
5. **Warn:** a gap in the device's bundle numbers (number 8 arrived, 7 never did), and the duplicates below.
6. **Receipt** (#342 Q2): `garden-receipt_<garden>_<device>.json` beside the bundles, with the highest bundle number
   taken in. The phone reads it next time and clears its outbox. The desktop never deletes anything on the phone.

The phone can always send everything again: importing is safe to repeat, so a full re-send is the recovery from any
lost bundle.


## Duplicates, in layers

| What | How it's caught | What garden does |
|---|---|---|
| The same entry twice | its id | skipped, as today |
| The same bundle twice | its id, in `imported_bundles` | says when it was imported; nothing changes |
| The same id, different content | the entry's content, compared | reported; both kept (it means a damaged or edited file) |
| A lost bundle | a gap in the device's numbers | warned; the rest imports |
| The same harvest on two devices | same type, day, planting and amount, from different devices or people | flagged as a likely duplicate, with the `garden log retract` to drop one (#346) |
| Two corrections of one entry | both supersede it | both kept, the later shown, with a warning (#346) |

Nothing is dropped on a guess (rule 9): garden warns, and the gardener decides.


## Not in the first version

- **Encryption** (#342 Q4): an SD card can be lost. If wanted, its own ticket: a passphrase per garden, with an
  open-source tool such as age.
- **Sync over a network**: #104 and the API (#101) cover the case where a phone reaches a garden; this note is for
  when it can't.


## The parts

| Part | What | Branch |
|---|---|---|
| #343 | `garden log export --bundle`: the `.gardenlog` file | `cli_client` |
| #344 | `garden log import` of a bundle: checksums, all or nothing, remembered, devices, gaps | `cli_client` |
| #345 | `garden log import --from FOLDER`, receipts, and the how-to page | `cli_client` |
| #346 | likely duplicates, conflicting content, competing corrections | `cli_client` |
| #347 | the `.gardenplan` bundle for the phone | `cli_client` |
| #348 | the phone app's notebook, outbox and receipts | `phone_client` (after #341) |
| #349 | animated QR codes (if #342 Q3 says so) | `phone_client`, `cli_client` |
