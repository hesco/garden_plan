#!/usr/bin/env bash
# Acceptance for #568: a failed package build keeps its container up to inspect, in the existing Jenkins pipeline
# (Jenkinsfile.build_garden_packages, CD-13), not a second way to build.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
# Jenkins can't run here: these read the pipeline; running it is a by-hand step on Jenkins.
#   prove -v tests/acceptance/0568_ci_deb.t      or   bash tests/acceptance/0568_ci_deb.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
pipeline="$code/Jenkinsfile.build_garden_packages"

plan 3

one_way=$( [ -e "$code/ci/build_desktop_deb.sh" ] && echo "a second script" || echo "one pipeline")
builds=$(grep -c "filename 'Dockerfile'" "$pipeline")
is "$one_way $builds" "one pipeline 1" \
   "The package is built by the existing Jenkins pipeline, in desktop/Dockerfile's image, with no second script to keep (@hesco, in chat, 2026-12-25 00:06)"

kept=$(grep -c 'sleep $((KEEP_FAILED_MINUTES \* 60))' "$pipeline")
status=$(grep -c '^ *exit $status$' "$pipeline")
told=$(grep -c 'docker exec -it $(hostname) bash' "$pipeline")
is "$kept $status $told" "1 1 1" \
   "A failed build keeps its container up KEEP_FAILED_MINUTES (default 30) for docker exec, says how, then fails the job with the build's status (@hesco, in chat, 2026-12-25 00:01)"
# By hand, on Jenkins: build a branch whose desktop/build_deb.sh fails; while it waits, docker exec into the printed name.

default=$(grep -c "defaultValue: '30'" "$pipeline")
timeout=$(grep -c "timeout(time: 120, unit: 'MINUTES')" "$pipeline")
is "$default $timeout" "1 1" \
   "The wait is a build parameter, and the job's timeout allows for it"
