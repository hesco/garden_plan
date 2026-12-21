#!/usr/bin/env bash
# Screenshots of the installed app on an Android emulator, for reading the screen as a gardener sees it (#359).
set -euo pipefail

apk=$(ls dist/*.apk | head -1)
package="io.github.hesco.garden_phone"
shots="screenshots"
sdk="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-${HOME}/.cache/briefcase/tools/android_sdk}}"
adb="${sdk}/platform-tools/adb"
mkdir -p "$shots"

"${sdk}/emulator/emulator" -avd beePhone -no-window -no-snapshot -no-audio -no-boot-anim >"$shots/emulator.log" 2>&1 &
"$adb" wait-for-device
until [ "$("$adb" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = "1" ]; do
    sleep 2
done

# The emulator still has the test build from `briefcase run android --test`; installed over it, the debug APK
# found that build's unpacked Python and died at start ("failed to get the Python codec of the filesystem
# encoding"). A clean install, as on a phone.
"$adb" uninstall "$package" || true
"$adb" install "$apk"
"$adb" shell monkey -p "$package" -c android.intent.category.LAUNCHER 1
sleep 30
"$adb" exec-out screencap -p >"$shots/1_start.png"

# The layout dump fails while the app is still drawing its first screen; try a few times, and go on without it.
for attempt in 1 2 3 4 5; do
    if "$adb" shell uiautomator dump /sdcard/screen.xml && "$adb" pull /sdcard/screen.xml "$shots/screen.xml"; then
        break
    fi
    sleep 10
done
touch "$shots/screen.xml"

first_menu=$(python3 - "$shots/screen.xml" <<'PY'
import re
import sys

screen = open(sys.argv[1], encoding="utf-8").read()
menu = re.search(r'text="harvest"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', screen)
if menu:
    left, top, right, bottom = (int(number) for number in menu.groups())
    print((left + right) // 2, (top + bottom) // 2)
PY
)

if [ -n "$first_menu" ]; then
    "$adb" shell input tap $first_menu
    sleep 3
    "$adb" exec-out screencap -p >"$shots/2_kind_choices.png"
fi

"$adb" exec-out screencap -p >"$shots/3_last.png"

# The three-dot menu open (#388).
"$adb" shell input keyevent 4
sleep 2
"$adb" shell input keyevent 82
sleep 2
"$adb" exec-out screencap -p >"$shots/4_menu.png"
"$adb" shell input keyevent 4

# The acceptance tests through the app's own screens (phone_acceptance.py, #359, #388); the workflow's next step
# reads their result, so a failure here still leaves the screenshots and the log.
set +e
# A garden answering as the desktop's server will (#390), at 10.0.2.2:8000 as the emulator sees it.
python3 tools/garden_identity_stub.py --port 8000 &
stub=$!
ADB="$adb" python3 tools/phone_acceptance.py --expect-garden "Emulator test garden" >"$shots/acceptance.tap" 2>&1
echo $? >"$shots/acceptance.status"
kill "$stub" || true
set -e
cat "$shots/acceptance.tap"
"$adb" exec-out screencap -p >"$shots/5_after_acceptance.png"
"$adb" logcat -d >"$shots/logcat.txt"
grep -iE "python|toga|font|textview|garden" "$shots/logcat.txt" | tail -60 || true
"$adb" emu kill || true

# android_screenshots.sh: run from phone/ after `briefcase package android`; leaves screenshots/ for the workflow
# to keep as an artifact.
#
# apk, package
#   The debug APK Briefcase packaged, and the app's Android package name (bundle + app name in pyproject.toml).
# sdk, adb
#   The Android SDK Briefcase used: ANDROID_HOME when set (GitHub's runners set it), else Briefcase's own download.
#   The beePhone emulator Briefcase made for the test run is in ~/.android/avd either way.
# Boot
#   Starts the emulator with no window and waits until Android says it has finished booting.
# Screenshots
#   1_start.png: the app's first screen, 30 seconds after launch (its Python takes a while to start).
#   2_kind_choices.png: the page of kinds, opened by tapping the Kind button (found by its text, harvest).
#   3_last.png: the screen at the end, whatever happened before.
# logcat.txt
#   Android's log, for any font or rendering warning behind unreadable text; its Python, Toga and font lines are
#   also printed in the run's log.
