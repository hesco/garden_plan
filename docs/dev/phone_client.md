# The phone apps: choosing a framework (#341)

Notes for the Android and iOS apps, which are built on the `phone_client` branch. Gathered 2026-12-18 from
@hesco's questions in chat (14:25): "curious to know what frameworks for phone app development are best suited to
producing apps for both platforms. are there any compelling reasons why we might abandon those cross platform options
for a platform-specific SDK?" The choice itself is #341's Q1, for @hesco.


## What garden asks of a phone

The phone is a garden notebook first: it records harvests, sowings, care and notes in the beds, and carries them to
the desktop **without the internet or a local network** (#342). That sets the requirements:

- **Offline first.** Entries stay on the phone for weeks, and are never lost to the system clearing storage.
- **Files.** The phone writes a bundle the desktop can reach (by USB cable, an SD card, the Files app), and reads a
  plan bundle and a receipt back (`docs/dev/log_transfer.md`, on `cli_client`).
- **Camera.** Photos for entries, and QR codes if the log is to move by camera (#349).
- **The same rules as garden.** Log types, their fields and their validation, and the plan's plantings and codes.
  garden's logic is Python (`garden/journal.py`, `garden/log_types.py`); a second copy kept in step by hand would
  drift.
- **Open source, buildable on Debian** (rule 6), by a small team: one codebase, one language where possible.


## The options

| Framework | Language | UI | garden's Python on the phone | Notes |
|---|---|---|---|---|
| BeeWare (Briefcase, Toga) | Python | Native widgets (Toga), or a WebView | Yes: the same modules | Smaller community; widgets less polished |
| Tauri 2 (mobile) | Rust, with web pages | A WebView | No: `garden serve` doesn't run on a phone | The desktop app's shell; mobile not yet first-class |
| Flutter | Dart | Draws its own | No: rewritten in Dart | The most widely used |
| React Native | JavaScript, TypeScript | Native widgets | No: rewritten | Large ecosystem |
| Kotlin Multiplatform | Kotlin | Native, or Compose Multiplatform | No: rewritten | Shares logic, not necessarily UI |
| An installable web app (#104) | JavaScript | The browser | No | No app store; weak offline on iOS |
| Native (Swift, Kotlin) | Two | Native | No | Two codebases |

**BeeWare** builds native apps from Python. Since Python 3.13, iOS and Android are official (Tier 3) platforms in
CPython, and BeeWare's Briefcase packages a Python project as an Xcode project for iOS and a Gradle project for
Android (1, 2). Briefcase can also make the equivalent of an Electron app, a web view with Python behind it, that works
on iOS and Android (3): garden's desktop design (a window over `garden serve`'s pages), carried to the phone with its
Python intact. Packages with compiled parts need iOS and Android builds; garden's phone side needs none of the heavy
ones (no matplotlib, no LibreOffice), and NumPy is now supported on both (4).

**Tauri 2** added iOS and Android to the toolkit garden's desktop app already uses (5). Its maintainers say production
mobile apps can be built with it, but that 2.0 is not yet the release where mobile is first-class, and that not every
desktop plugin is available on mobile (6). The desktop's pages would carry over; its Python backend would not, so log
storage and the bundle would be rewritten in Rust or JavaScript.

**Flutter, React Native and Kotlin Multiplatform** are the mainstream choices. Kotlin Multiplatform shares Kotlin
code and keeps the native platform underneath; Flutter draws every pixel itself; Flutter shares the most code by
default, React Native most of it, Kotlin Multiplatform as much as you choose (7). Each would mean garden's log rules
written again in Dart, JavaScript or Kotlin. A JSON schema generated from `garden/log_types.py` would keep the two in
step, but it is a second implementation to test and maintain.

**An installable web app**, #104's first choice, needs no app store. On iOS it is a weak home for an offline log:
Safari can clear a web app's stored data after seven days without use, and it offers no background sync and no
file-system access (8, 9). It suits the case where the phone reaches a garden over a network (#104, #101), not this one.


## Is there a reason to go platform-specific?

Not yet. The reasons people give are home-screen widgets, watch apps, Siri and App Intents, background work and the
last degree of polish. Each is reached from a cross-platform app by a small native extension: an iOS home-screen
widget is a WidgetKit extension even in a Flutter app, and Flutter's widget packages exchange data with it rather
than draw it (10, 11). So these are islands of Swift or Kotlin beside the shared app (#341's Q3), not a reason to
write the whole app twice.

The reasons that would change this: a framework that can't do what the notebook needs (keep data for weeks, write
the bundle where a cable or card reaches it), or one that stops being maintained. A first build on the chosen
framework tests the first; choosing an open-source project with steady releases guards against the second.


## Chosen (#341 Q1): BeeWare

@hesco, in chat, 2026-12-18 15:02: "so tauri gives us an app dependent on the hosted service, but beeware gives us the
entire cli under the hood, allowing it to operate independent of a network? ... if so we want to go with beeware."
Tauri could keep data offline too, but with the log's rules rewritten; BeeWare runs garden's own Python package on the
phone, offline (the database, the plan, the log), without the parts that need desktop programs (the PDF report needs
Chromium, the workbook LibreOffice). The app is in `phone/` (#359).


## Claude's lean, before the choice

**BeeWare**, with a web view over pages like the desktop's and garden's own Python behind it: the log's rules and
the bundle are the same code on the phone as on the desktop, in the project's one language, and the pages can be
shared with the desktop app. **Flutter** is the fallback if a first build on BeeWare falls short.


## Building and testing (#359)

The app is in `phone/`: `phone/pyproject.toml` (Briefcase's settings), `phone/src/garden_phone/` (the window,
`app.py`, and the notebook, `notebook.py`) and `phone/tests/`. Its sources include the repository's own `garden/` and
`data/`, so the phone runs the same code as the command line.

**On GitHub** (`.github/workflows/phone_android.yml`), on every push to `phone_client` and its pull requests: the
tests on the desktop, then Briefcase creates the Android project, builds it with its tests, runs them on an Android
emulator, and packages a debug APK, kept as the run's artifact `garden-android-apk` (how to install it:
`docs/app/install_phone.md`). Free for a public repository.

**On your computer**, from `phone/` (Python 3.12, and a JDK 17: `sudo apt install openjdk-17-jdk`):

```
python3 -m venv .venv
```

```
. .venv/bin/activate
```

```
pip install briefcase pytest "toga-core~=0.6.0" "toga-dummy~=0.6.0"
```

```
TOGA_BACKEND=toga_dummy python -m pytest -v tests
```

```
briefcase run android
```

The last one downloads the Android SDK, an emulator and a system image into `~/.cache/briefcase` (several GB, the
first time), makes an emulator called `beePhone`, and starts the app in it. `briefcase run android -d` lists the
emulators and any phone plugged in with USB debugging on; `briefcase run android --test` runs the tests there
instead of the app.

**On a Jenkins agent:** the same commands as the workflow, on a Linux agent with Python 3.12, a JDK 17, about 10 GB
of disk for Briefcase's cache, and KVM for the emulator (`/dev/kvm` readable and writable by the agent's user; in a
container, `--device /dev/kvm`). The emulator runs headless with
`--Xemulator=-no-window --Xemulator=-no-audio --Xemulator=-no-boot-anim --shutdown-on-exit`. A debug APK needs no
secrets; a release build needs the signing key, from the credentials store, never the repository.

**Emulators and test tools:**

| For | What | Runs on | Notes |
|---|---|---|---|
| Android | Android Emulator (an AVD, from the Android SDK) | Linux, macOS, Windows; Jenkins with KVM | What Briefcase uses; open source |
| Android | Waydroid | Linux | Android in a container; quick to try by hand, not what CI uses |
| Android | a real phone over USB (`adb`) | anywhere | `briefcase run android -d`, then pick it |
| iOS | the iOS Simulator (Xcode) | macOS only | GitHub's macOS runners, or a Mac as a Jenkins agent (#360); none for Linux |
| Both | Briefcase's test mode (`--test`) | the emulator, the simulator, a phone | pytest over `phone/tests` on the device |
| Both | Toga's test backend (`toga_dummy`) | any desktop | the window's logic, with no screen |
| Both | Appium | Linux, macOS | drives the app's screens like a person; for later, when there are screens to click through |

## Putting a build on your own phone: three ways, the surest first

From @hesco's first installs on a Samsung Galaxy S21 FE, from a Debian 13 desktop with KDE (2026-12-18 and 19).

**Over your own Wi-Fi, from the desktop (worked first time).** Python's built-in web server, no venv and nothing to
install. Serve a folder that holds only the app: while the server runs, anyone on the Wi-Fi can fetch any file in
the folder it serves.

```
mkdir -p ~/apk_share
cp Garden-0.1.0.debug.apk ~/apk_share/
hostname -I
python3 -m http.server 8000 --directory ~/apk_share
```

On the phone, on the same Wi-Fi, open Chrome at `http://DESKTOP_ADDRESS:8000/` (the first address `hostname -I`
printed) and tap the `.apk`. Chrome downloads it whole: no zip, no sign-in. Stop the server with Ctrl+C. If the phone
can't reach it, the desktop's firewall is in the way: `sudo ufw allow 8000/tcp`, and `sudo ufw delete allow 8000/tcp`
afterwards.

**From GitHub on the phone (didn't work here).** The build's download (`garden-android-apk`) needs a signed-in
GitHub, and GitHub's download button on a phone copied the link instead of downloading, in Chrome and a second
browser. Long-pressing the link and choosing "Download link", or Chrome's "Desktop site", may get round it. The zip
then opens in Samsung's My Files (Extract).

**By USB cable (unreliable here).** Over MTP the phone mounted in Dolphin, but:

- Android starts every connection as "charging only"; choose "File transfer", and tap Allow on Samsung's
  "Allow access to phone data?".
- Copying over a file of the same name failed ("Could not write to …"), and Dolphin couldn't rename or delete files
  on the phone; deleting on the phone worked.
- `adb install` (with USB debugging on) saw the phone, then lost it mid-install, with no reason printed. Samsung's
  Auto Blocker (Settings, Security and privacy) blocks installs over USB; Dolphin holding the phone may also drop it.
- KDE reaches phones through KIO (`mtp:/`), so nothing appears under `/run/user/UID/gvfs/` as it would on GNOME.

What this means for the cable import is on #345.

**Telling builds apart.** Every build's file is `Garden-0.1.0.debug.apk`. The build number is in the download's
page, and the time inside the zip (`unzip -l`) is the build's, in UTC: `unzip` writes it as if it were local time,
so `ls` may show a file "from the future" with its year instead of its time (`ls -l --time-style=full-iso` shows it
all). Builds will carry their build number in their version and name (#362).

**Installing over an earlier build** doesn't work yet: each build is signed with a new key, so the old app has to be
uninstalled first (Settings, Apps, Garden, Uninstall), which deletes its entries. Export the log first. A fixed
signing key ends this (#362).

## Acceptance tests on your own phone, over adb

`phone/tools/phone_acceptance.py` drives the installed app through its own screens and prints TAP, so the
coverage is something you read in code rather than days of tapping. It takes its list of kinds from garden itself
(`garden/journal.py`, the same list as `garden log types`), and each kind's extra fields from the same function the
app draws them with, so a new kind is tested without touching the script.

For each kind it:

- taps **Kind**, the kind's group, then the kind
- fills every field the kind adds (text "test", numbers 1, the first of any choices)
- types "kale" into **Crop** and taps the first suggestion, for kinds that take a crop
- fills **Amount** and **Note** (the note carries a marker, `acceptance HHMMSS`)
- taps **Save**, and checks the status says "Saved: KIND" and the entry is under Latest entries

Then it checks that a choice page leads with Back and its arrow, Correct it, Copy it and Export the log, and at the
end withdraws every entry the run made. Withdrawn entries leave the log but stay in its history, as any withdrawal
does; `--keep` leaves them in the log.

### Once, on the phone

1. Settings, About phone, Software information: tap **Build number** seven times (Developer options).
2. Settings, Developer options: turn on **USB debugging**, and **Stay awake** (the screen stays on while charging).
3. Settings, Security and privacy: turn **Auto Blocker** off while you test (it blocks USB commands).
4. Plug the phone in, and allow this computer when the phone asks.

### Once, on the desktop

```
sudo apt install adb
```

Close any Dolphin window showing the phone: it holds the connection, and `adb devices` then shows nothing.

### Without the cable: wireless debugging

Over USB, touching the phone can drop the connection (@hesco, 2026-12-20: "every time i touch phone, I lose the adb
device connection"). Android 11 and later can debug over Wi-Fi instead; the phone and the desktop need the same
network.

Once, to pair: on the phone, Settings, Developer options, **Wireless debugging**: turn it on, then tap **Pair device
with pairing code**. It shows an address, a port and a six-digit code. On the desktop, with that address and port:

```
adb pair 192.168.1.37:41234
```

Type the code when asked. Expect `Successfully paired to 192.168.1.37:41234`.

Each time: the **Wireless debugging** screen itself shows **IP address & Port**, a different port from the pairing
one, and a new one each time wireless debugging is turned on. Connect to that:

```
adb connect 192.168.1.37:38765
```

Expect `connected to 192.168.1.37:38765`, and `adb devices` lists the phone by that address. Everything below then
works as over the cable. The addresses here are examples: use the ones your phone shows.

If the phone sleeps or leaves the network, connect again; if the screen says pairing is gone, pair again. Wireless
debugging turns itself off when the phone leaves the network it was turned on in.

### Each time

```
adb devices
```

Expect one line ending in `device` (not `unauthorized`: answer the prompt on the phone).

From a checkout of the branch the APK was built from, with the phone unlocked:

```
python3 phone/tools/phone_acceptance.py
```

Expect `1..44`, then a line per check: `ok 12 - seed-start: made through the app, saved, listed`; the menu's pages come first (`ok 3 - menu, Due this week: its page leads with Back, which returns to the form`). A `not ok` line
says what it couldn't find or what the status said instead. About ten minutes for every kind.

Other ways to run it:

```
python3 phone/tools/phone_acceptance.py --list
```

The plan (each kind, its group and the fields it adds), touching nothing.

```
python3 phone/tools/phone_acceptance.py --only purchase,soil-test
```

Only those kinds.

With `prove` (as the other acceptance tests run):

```
prove --exec python3 phone/tools/phone_acceptance.py
```

### Finding the desktop (#390)

The Sync page asks every address of the phone's network (x.x.x.1 to 254) on the sync port, 8000 unless changed
on Configuration: `GET /api/v1/garden`, one ordinary HTTP request each, 64 at a time, about 3 to 4 seconds in all
(`phone/src/garden_phone/discovery.py`). Until `garden server run` exists, a stub answers as it will:

```
python3 phone/tools/garden_identity_stub.py --port 8000
```

With it running on your desktop, the phone on the same Wi-Fi finds "Emulator test garden, on the test runner".
An emulator reaches the computer it runs on at 10.0.2.2, on its own /24, so the emulator job runs the stub and
`phone_acceptance.py --expect-garden "Emulator test garden"`.

### How it sees the screen

`adb shell uiautomator dump` lists every view with its text and place. A field is the text box on its label's row; a
choice is a button by its text. Long pages are scrolled until the view is on screen. If a run fails on a page, the
screen as it was is easiest to see with `adb exec-out screencap -p > screen.png`.

## Sources

1. Anaconda, "Bringing Python to iOS and Android": https://anaconda.com/blog/bringing-python-to-ios-and-android
2. Briefcase documentation: https://briefcase.beeware.org/
3. BeeWare, March 2025 status update: https://beeware.org/news/buzz/
4. BeeWare, July 2026 status update: https://beeware.org/news/buzz/2026/july-2026-status-update/
5. Tauri, "Announcing the Tauri v2 Beta Release": https://v2.tauri.app/blog/tauri-2-0-0-beta/
6. Tauri, "Tauri 2.0 Release Candidate": https://v2.tauri.app/blog/tauri-2-0-0-release-candidate/
7. Tech Insider, "Kotlin Multiplatform vs Flutter vs React Native (2026)":
   https://tech-insider.org/kotlin-multiplatform-vs-flutter-vs-react-native-2026/
8. Swoff, "iOS Safari Limitations": https://swoff.netlify.app/docs/concepts/ios-safari-limitations
9. "Safari PWA Limitations on iOS" (2026-03-12): https://docs.bswen.com/blog/2026-03-12-safari-pwa-limitations-ios
10. Flutter, "Adding iOS app extensions": https://docs.flutter.dev/platform-integration/ios/app-extensions
11. Google codelab, "Adding a Home Screen widget to your Flutter App":
    https://codelabs.developers.google.com/flutter-home-screen-widgets

## The documentation inside the app (#391)

`phone/tools/build_docs.py` writes every `.md` in `docs/` as a page of HTML into
`phone/src/garden_phone/resources/docs/` (git-ignored), and the Android build runs it before Briefcase packs the app,
so a page added to `docs/` is in the next build. The phone's index is `docs/app/phone/INDEX.md`: its own pages first,
then, under its marker line, every other page by section; deleting the marker culls that list. It needs Python's
`markdown` (Debian: `python3-markdown`). To build them for a local `briefcase run`:

```
python3 phone/tools/build_docs.py
```

The app shows a page in a web view, which wraps its text, scrolls wide code and tables on their own, and follows
links between pages; Back retraces the links followed, then returns to the page the documentation was opened from.

