#!/usr/bin/env bash
# Add a .deb to the aptly repository and republish it. Settings come from the environment, never from this file:
#   APTLY_API_URL        the aptly API's address, such as https://apt3.example.org/api
#   APTLY_USER           user for the API (from a Jenkins credential)
#   APTLY_PASSWORD       its password (from the same credential; read here, never put on a command line)
#   APTLY_REPO           the local repository to add to (default: garden-desktop)
#   APTLY_PREFIX         the published prefix, aptly's URL form (default: ":." , the root)
#   APTLY_DISTRIBUTION   the published distribution (default: stable)
set -euo pipefail

package=${1:?usage: desktop/publish_deb.sh PACKAGE.deb}
api=${APTLY_API_URL:?set APTLY_API_URL}
repo=${APTLY_REPO:-garden-desktop}
prefix=${APTLY_PREFIX:-:.}
distribution=${APTLY_DISTRIBUTION:-stable}
upload_folder="garden-desktop-$(date +%Y%m%d%H%M%S)-$$"


aptly() {
    printf 'user = "%s:%s"\n' "${APTLY_USER:?set APTLY_USER}" "${APTLY_PASSWORD:?set APTLY_PASSWORD}" \
        | curl --config - --fail-with-body --silent --show-error "$@"
    echo
}


echo "publish_deb: uploading $(basename "$package")"
aptly -X POST -F "file=@$package" "$api/files/$upload_folder"

echo "publish_deb: adding it to $repo"
aptly -X POST "$api/repos/$repo/file/$upload_folder"

echo "publish_deb: republishing $prefix/$distribution"
aptly -X PUT -H 'Content-Type: application/json' \
    --data '{"Signing": {"Batch": true}}' \
    "$api/publish/$prefix/$distribution"

# ---------------------------------------------------------------------------------------------------------------------
# Only vetted builds come here: Jenkins runs it for tagged releases (Jenkinsfile.build_garden_packages).
# The user and password travel to curl on its standard input (--config -), so they never show in `ps`.
# The aptly server signs the published repository with its own GPG key ("Batch": no prompt).
