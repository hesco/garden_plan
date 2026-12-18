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


## Claude's lean (#341 Q1, for @hesco)

**BeeWare**, with a web view over pages like the desktop's and garden's own Python behind it: the log's rules and
the bundle are the same code on the phone as on the desktop, in the project's one language, and the pages can be
shared with the desktop app. **Flutter** is the fallback if a first build on BeeWare falls short.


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
