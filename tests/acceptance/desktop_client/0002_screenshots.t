#!/usr/bin/env bash
# #334: each page looks as it did, against the approved screenshots for this platform.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/desktop.sh"

platform=$(platform_name)
baselines="$here/$platform/baselines"
plan 1

reason=$(cannot_run_because)
[ -z "$reason" ] || skip_all 1 "$reason"
[ -d "$baselines" ] || skip_all 1 "no baselines folder for this platform ($platform)"
serve_a_garden

pictures="$tmp_desktop/pictures"
mkdir -p "$pictures"
results=""
for name in $(browser screenshots "$server_url" "$pictures" "$tmp_desktop"); do
    result=$("$(desktop_python)" "$here/compare.py" "$baselines/$name.png" "$pictures/$name.png" "$baselines/$name.diff.png")
    results="$results$name: $result"$'\n'
    [ "$result" = "recorded" ] && diag "$name: baseline recorded in $platform/baselines/$name.png; look at it, then commit it"
    case "$result" in differs*) diag "$name: $result; see $platform/baselines/$name.diff.png" ;; esac
done

unlike "$results" "differs" \
       "Each page looks as it did: its screenshot matches the approved one for $platform (a first run records them)"
