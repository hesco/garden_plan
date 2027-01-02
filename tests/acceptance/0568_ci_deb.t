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
reaper="$code/desktop/reap_build_containers.sh"

plan 4

one_way=$( [ -e "$code/ci/build_desktop_deb.sh" ] && echo "a second script" || echo "one pipeline")
builds=$(grep -c 'docker build --file desktop/Dockerfile' "$pipeline")
is "$one_way $builds" "one pipeline 1" \
   "The package is built by the existing Jenkins pipeline, in desktop/Dockerfile's image, with no second script to keep (@hesco, in chat, 2026-12-25 00:06)"

waits=$(grep -c 'sleep \$((' "$pipeline")
caught=$(grep -c "catchError(buildResult: 'FAILURE'" "$pipeline")
archived=$(grep -c 'allowEmptyArchive: true' "$pipeline")
is "$waits $caught $archived" "0 1 1" \
   "A failed build doesn't hold the job up: it is marked failed, and the later stages still run and archive any .deb (@hesco, in chat, 2027-01-01 14:10)"

told=$(grep -c 'docker exec -it ${env.BUILDER_CONTAINER} bash' "$pipeline")
described=$(grep -c 'currentBuild.description = "container kept' "$pipeline")
is "$told $described" "1 1" \
   "A failed build's container stays up for docker exec; its name and how to keep it are in the console log and the build's description on the job's page (@hesco, in chat, 2026-12-25 00:01)"
# By hand, on Jenkins: build a branch whose desktop/build_deb.sh fails; docker exec into the printed name.

stage=$(grep -c "stage('Garbage collection')" "$pipeline")
hour=$(grep -c 'REAP_AFTER_MINUTES:-60' "$reaper")
week=$(grep -c 'KEEP_DAYS:-7' "$reaper")
sentinel=$(grep -c '^sentinel=/tmp/KEEP$' "$reaper")
is "$stage $hour $week $sentinel" "1 1 1 1" \
   "A garbage collection stage removes this job's build containers over an hour old, unless /tmp/KEEP in one is under a week old (@hesco, in chat, 2027-01-01 14:10)"
# By hand, on the Jenkins host: docker exec NAME touch /tmp/KEEP; back-date it (touch -d '8 days ago') to see it go.
