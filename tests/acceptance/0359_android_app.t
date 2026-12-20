#!/usr/bin/env bash
# #359: the Android app, built with BeeWare around garden's own Python. The APK itself is built by GitHub Actions
# (.github/workflows/phone_android.yml); this file checks what can be checked without the Android SDK.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
python=${PYTHON:-python3}
flat() { tr '\n' ' '; }

plan 7

like "$(flat <"$code/phone/pyproject.toml")" 'sources = \[ +"src/garden_phone", +"\.\./garden", +"\.\./data", +\]' \
     "phone/pyproject.toml describes the app for Briefcase; its sources are phone/src/garden_phone and the repository's own garden/ and data/, not copies"

workflow=$(flat <"$code/.github/workflows/phone_android.yml")
like "$workflow" "branches: \[phone_client\].*branches: \[phone_client\].*briefcase package android --packaging-format debug-apk.*name: garden-android-apk" \
     "GitHub Actions builds a debug APK on every push to phone_client and its pull requests, and keeps it as a downloadable artifact"

if ! "$python" -c "import pytest" 2>/dev/null; then
    skip "pytest isn't installed for $python (pip install pytest)"
    skip "pytest isn't installed for $python (pip install pytest)"
else
    like "$workflow" "briefcase run android --test" \
         "The app's tests run on an Android emulator in that build (briefcase run android --test)"
    results=$(cd "$code" && TOGA_BACKEND=toga_dummy "$python" -m pytest -q -p no:cacheprovider phone/tests 2>&1 | tail -1)
    like "$results" "^[0-9]+ passed" \
         "With no network, the notebook makes its garden, records an entry, lists the entries, and exports the log as garden log import reads it (on the desktop: $results)"
fi

like "$(flat <"$code/docs/app/install_phone.md")" "## 1\. Download the app.*## 2\. Put it on the phone, and install it.*Install unknown apps.*adb install.*Android's developer verification.*2027" \
     "docs/app/install_phone.md says how to install the APK without a Play Store account, and what Google's developer verification (2027 in the US) will change"

like "$(flat <"$code/docs/dev/phone_client.md")" "## Building and testing.*On your computer.*On a Jenkins agent.*Emulators and test tools" \
     "docs/dev/phone_client.md says how to build and test on your own computer and on a Jenkins agent, with the emulators that are available"

# By hand: the APK installed on @hesco's phone records an entry in airplane mode (docs/app/install_phone.md).
skip "By hand: the APK installed on a phone records an entry in airplane mode"
