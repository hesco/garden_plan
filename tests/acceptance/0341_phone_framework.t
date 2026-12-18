#!/usr/bin/env bash
# #341: the phone framework's research is in docs/dev/phone_client.md, with sources; the choice waits on Q1.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
page="$code/docs/dev/phone_client.md"
flat() { tr '\n' ' '; }

plan 4

like "$(flat <"$page")" "BeeWare.*Tauri 2.*Flutter.*React Native.*Kotlin Multiplatform.*installable web app.*Native \(Swift, Kotlin\)" \
     "docs/dev/phone_client.md on phone_client compares the options against garden's needs, with sources"

like "$(grep -cE '^ ?[0-9]+\. .*https://' "$page")" "^([5-9]|[1-9][0-9])$" \
     "Every claim's source is listed with its address (five or more)"

like "$(grep -c 'phone_client.md' "$code/docs/dev/README.md")" "^1$" \
     "The developers' index links the page"

TODO="#341 Q1: the framework is chosen by @hesco" \
like "$(flat <"$page")" "Chosen \(#341 Q1\)" \
     "The chosen framework (Q1) is recorded there, and in #104"
