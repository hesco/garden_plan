# Install garden's phone app (Android), without the Play Store

The phone app is a garden notebook: it records harvests, sowings, care and notes with no network, and exports the log
as a file that `garden log import` reads on your computer. It runs garden's own Python (#359). It is an early build:
not in the Play Store, and not yet for iPhone (#360).


## 1. Download the app

Each change to the app is built on GitHub, which keeps the result for 90 days.

1. Sign in to GitHub (the download needs it), and open the Android builds:
   <https://github.com/hesco/garden_plan/actions/workflows/phone_android.yml>
2. Each line there is one build. They often look alike: every build of a pull request is named after the pull
   request, so three pushes to one pull request make three lines with the same name. Tell them apart by:
   - the mark at the left: a green tick built, a red cross failed (skip those);
   - the number after the name (#1, #2, #3): the higher, the newer;
   - the branch beside it: `phone_client` once the app is merged, a pull request's branch before then.

   Take the **top line with a green tick**: the newest build that worked.
3. Open it. At the bottom of its page, under **Artifacts**, click **garden-android-apk**. It downloads as a zip of about
   25 MB; inside is the app, `Garden-0.1.0.debug.apk`, about 50 MB. Builds are kept for 90 days.

## 2. Put it on the phone, and install it

The surest way, if the cable gives trouble: serve the file to the phone over your own Wi-Fi from the desktop, as
`docs/dev/phone_client.md` describes ("Putting a build on your own phone").

Either way works; the first needs nothing but a cable or a card.

**By the phone's own Files app:**

1. Copy the `.apk` to the phone: over a USB cable (the phone appears as a drive; choose "File transfer" on the
   phone's notification) into `Download`, or on an SD card.
2. On the phone, open **Files**, find the `.apk`, and tap it.
3. The first time, Android asks to allow **Install unknown apps** for Files: allow it, go back, and tap the file
   again. You can turn it off afterwards, in Settings (on most phones: Apps, Special app access,
   Install unknown apps).
4. Play Protect may warn that it doesn't recognize the app, or say it's blocked. **Install anyway** is hidden at
   first: open the warning's small **More details** or **Advanced** link, and the option appears under it. It is
   easy to miss (@hesco missed it twice, 2026-12-19). On Samsung phones, also check **Settings, Security and
   privacy, Auto Blocker**: while it's on, it refuses every app from outside the Galaxy and Play stores.

**By `adb` from your computer** (Debian: `sudo apt install adb`):

1. On the phone, turn on **Developer options** (Settings, About phone, tap **Build number** seven times), then
   **USB debugging** in Developer options.
2. Connect the cable, and accept the phone's prompt to trust the computer.
3. On the computer:

```
adb install Garden-0.1.0.debug.apk
```

## 3. Updating it, and keeping your entries

**Export your log before updating.** These early builds are signed with a key made fresh on each build, so Android
won't install a new one over an old one ("App not installed"): uninstall the old one first, and uninstalling deletes
the app's entries. Export the log first (the menu's **Sync desktop with phone**, then **Export the log**), and import it on your computer:

```
garden log import garden-log_phone_20261218T190312Z.json
```

A fixed signing key, so updates install over the top and keep your entries, comes before anyone outside @hesco's
circle uses the app.

## If it won't install, or won't start

**"App not installed", or "conflicts with an existing package".** An older build is still on the phone, signed with
a different key. Export its log first (the menu, **Export the log**), then press and hold Garden's icon, **App info**,
**Uninstall**, and install the new one.

**"Install blocked", or nothing happens when you tap the file.** Settings, Apps, the browser you downloaded it with
(Chrome), **Install unknown apps**: allow it. On a Samsung, **Auto Blocker** (Settings, Security and privacy) also
blocks it: turn it off while you install.

**"Play Protect" warns about an unknown app.** Tap **More details**, then **Install anyway**.

**It installs, but closes as soon as it opens.** Uninstall it, restart the phone, and install it again. If it still
closes, plug the phone into your computer and send what Android says (USB debugging on, see `docs/dev/phone_client.md`):

```
adb logcat -d | grep -iE "python|garden" | tail -60 > garden_start.txt
```

and attach `garden_start.txt` to an issue (docs/app/feedback.md).

## Where the exported log goes

**Export the log**, on the Sync page, writes `garden-log_phone_<time>.json` to `Documents/garden/outbox/` on the phone, which a USB
cable reaches. If Android doesn't allow that folder, the app says where it put the file instead. Moving the log by
cable, card or QR code, with receipts back to the phone, is #342's work.

## Android's developer verification

Google now requires apps on "certified" Android phones (those with the Play Store) to come from a developer who has
registered with Google, even when installed outside the Play Store. It is enforced since 30 September 2026 in Brazil,
Indonesia, Singapore and Thailand, and Google plans to extend it to every country, the United States included, in
2027. Until then nothing changes here. Before then, the app will be registered (a free account for limited
distribution exists), and Android keeps an "advanced" way to install apps from developers who haven't registered.

Sources: Google's verification timeline, as reported by Ostorlab
(<https://blog.ostorlab.co/android-requires-developer-verification-starting-from-2026.html>), WhistleOut
(<https://www.whistleout.com/CellPhones/Guides/how-to-sideload-apps-on-android>) and DevPro Journal
(<https://www.devprojournal.com/technology-trends/operating-systems/sideloading-your-android-app-register-it-before-2027/>).
