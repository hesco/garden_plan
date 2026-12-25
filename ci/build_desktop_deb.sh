#!/usr/bin/env bash
# Build the desktop app's .deb in the image desktop/Dockerfile makes, for a Jenkins job (or by hand); see the end.
set -euo pipefail

repository=$(cd "$(dirname "$0")/.." && pwd)
image=${GARDEN_DEB_IMAGE:-garden-deb}
keep_minutes=${GARDEN_DEB_KEEP_MINUTES:-30}
container=${GARDEN_DEB_CONTAINER:-garden-deb-${BUILD_TAG:-by-hand-$(date +%Y%m%d-%H%M%S)}}
container=$(printf '%s' "$container" | tr -c 'A-Za-z0-9_.-' '-')
builder_uid=$(id -u)
builder_gid=$(id -g)
result_file="$repository/desktop/out/.build_result"


build_image() {
    # Docker's layer cache makes this quick when desktop/Dockerfile hasn't changed, and a rebuild when it has.
    docker build --pull --tag "$image" --file "$repository/desktop/Dockerfile" "$repository/desktop"
}


inside_the_container() {
    cat <<EOF
cd /src
status=0
desktop/build_deb.sh || status=\$?
chown -R $builder_uid:$builder_gid desktop/out desktop/src-tauri/target desktop/src-tauri/python 2>/dev/null || true
mkdir -p desktop/out
echo "\$status" > desktop/out/.build_result
if [ "\$status" -ne 0 ]; then
    echo "build_desktop_deb: the build failed (exit \$status); this container stays up $keep_minutes minute(s) to look inside."
    sleep $((keep_minutes * 60))
fi
exit "\$status"
EOF
}


run_the_build() {
    docker run --detach --name "$container" --label garden-deb=1 \
        --volume "$repository":/src \
        "$image" bash -c "$(inside_the_container)" >/dev/null
    echo "build_desktop_deb: building in container $container"

    docker logs --follow "$container" &
    local follower=$!
    local status
    status=$(build_result)
    kill "$follower" 2>/dev/null || true
    return "$status"
}


build_result() {
    # The container writes its build's exit status before it waits for inspection, so a failure ends this job at once
    # while the container stays up; a container that stops without writing one failed before the build began.
    while [ ! -s "$result_file" ]; do
        if [ "$(docker inspect --format '{{.State.Running}}' "$container" 2>/dev/null)" != "true" ]; then
            [ -s "$result_file" ] || { docker wait "$container"; return; }
        fi
        sleep 5
    done
    cat "$result_file"
}


say_how_to_look() {
    cat >&2 <<EOF
build_desktop_deb: FAILED. The container is kept for inspection:
  docker exec -it $container bash          (for $keep_minutes minute(s), while it waits)
  docker logs $container                   (after, too)
  docker cp $container:/src/desktop ./desktop-from-container
  docker rm $container                     (when done)
EOF
}


forget_old_failures() {
    # failed builds' containers older than a day: by then they've been looked at, or won't be
    docker container prune --force --filter label=garden-deb=1 --filter until=24h >/dev/null || true
}


main() {
    forget_old_failures
    rm -f "$result_file"
    build_image

    local status=0
    run_the_build || status=$?
    if [ "$status" -eq 0 ]; then
        docker rm "$container" >/dev/null
        ls -l "$repository"/desktop/out/*.deb
        return 0
    fi

    say_how_to_look
    return "$status"
}

main "$@"

# ---------------------------------------------------------------------------------------------------------------------
# ci/build_desktop_deb.sh: the desktop .deb, built in Docker, kept for inspection when it fails (GI-3; @hesco, in chat,
# 2026-12-25 00:01: "if things do not end successfully, I need that container to hang around for a moment to allow for
# its inspection").
#
# Jenkins             a job that checks out the branch and runs `ci/build_desktop_deb.sh`, keeping
#                     desktop/out/*.deb as its artifact. The Jenkins user needs the Docker socket
#                     (/var/run/docker.sock).
# The workspace       is mounted into the container by its own path, so Jenkins must run on the machine whose Docker
#                     engine it uses (not in a container of its own, nor against a remote engine): the .deb lands in
#                     the job's workspace.
# GARDEN_DEB_IMAGE    the image to build and use; default garden-deb. A registry's name (REGISTRY/garden-deb) works:
#                     `docker build --pull` refreshes the base, and the layer cache skips what hasn't changed.
# GARDEN_DEB_KEEP_MINUTES
#                     how long a failed build's container stays up for `docker exec`; default 30. After that it
#                     stops, and is still there for `docker logs` and `docker cp`, until removed.
# GARDEN_DEB_CONTAINER
#                     the container's name; default garden-deb-$BUILD_TAG (Jenkins sets BUILD_TAG), or
#                     garden-deb-by-hand-DATE.
# Old failures        containers labeled garden-deb=1 older than a day are removed at the start of the next build.
# File owners         the container builds as root; it hands desktop/out and the build folders back to the user who
#                     ran this script, so the next checkout can clean them.
# Exit status         build_deb.sh's: 0 with the .deb in desktop/out/, else the build's own status, as soon as the build
#                     ends (desktop/out/.build_result), while a failed build's container waits on for inspection.
