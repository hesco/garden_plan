#!/usr/bin/env bash
# The desktop package's version, from `git describe --tags`, in the semver form Tauri requires:
# 0.87.0 on a tag, 0.87.0-post.18 eighteen commits after it. Printed on stdout.
set -euo pipefail

described=$(git describe --tags --abbrev=0 2>/dev/null || echo 0.0.0)
commits_since=$(git rev-list --count "${described}..HEAD" 2>/dev/null || echo 0)
release=${described#v}

if [ "$commits_since" -eq 0 ]; then
    echo "$release"
else
    echo "${release}-post.${commits_since}"
fi
