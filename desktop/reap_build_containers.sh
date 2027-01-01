#!/usr/bin/env bash
# Remove the package pipeline's build containers more than an hour old, unless one holds a sentinel under a week old.
set -euo pipefail

label=${BUILDER_LABEL:-garden.builder=build_garden_packages}
reap_after_minutes=${REAP_AFTER_MINUTES:-60}
keep_days=${KEEP_DAYS:-7}
sentinel=/tmp/KEEP


age_in_seconds() {
    local container=$1
    local created

    created=$(docker inspect --format '{{.Created}}' "$container")
    echo $(( $(date +%s) - $(date --date "$created" +%s) ))
}


kept_by_sentinel() {
    local container=$1

    docker exec "$container" find "$sentinel" -maxdepth 0 -mtime "-$keep_days" 2>/dev/null | grep -q .
}


main() {
    local container
    local name
    local age

    for container in $(docker ps --all --quiet --filter "label=$label"); do
        name=$(docker inspect --format '{{.Name}}' "$container")
        name=${name#/}
        age=$(age_in_seconds "$container")

        if [ "$age" -lt $(( reap_after_minutes * 60 )) ]; then
            echo "reap_build_containers: $name is $(( age / 60 )) minute(s) old: kept"
        elif kept_by_sentinel "$container"; then
            echo "reap_build_containers: $name has $sentinel, touched under $keep_days day(s) ago: kept"
        else
            echo "reap_build_containers: $name is $(( age / 3600 )) hour(s) old: removed"
            docker rm --force "$container" >/dev/null
        fi
    done
}

main "$@"

# ---------------------------------------------------------------------------------------------------------------------
# desktop/reap_build_containers.sh: the garbage collection stage of Jenkinsfile.build_garden_packages; it runs the same
# way by hand on the Jenkins host.
#
# label               the containers Jenkinsfile.build_garden_packages starts, from any branch or tag of the job.
# reap_after_minutes  younger containers are always kept (default 60; REAP_AFTER_MINUTES to change it).
# kept_by_sentinel    `docker exec CONTAINER touch /tmp/KEEP` keeps a container for a week from the touch (KEEP_DAYS);
#                     touch it again to keep it longer. A stopped container can't be asked, so it is removed.
