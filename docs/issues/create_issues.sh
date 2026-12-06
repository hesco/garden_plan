#!/usr/bin/env bash
# Create one GitHub issue per file. Needs an authenticated gh (gh auth login). Run from the repo root:
#   bash docs/issues/create_issues.sh            # dry run, prints titles
#   bash docs/issues/create_issues.sh --create   # creates the issues
set -euo pipefail
cd "$(dirname "$0")"
for f in [0-9]*.md; do
  title=$(sed -n '1s/^# //p' "$f")
  labels=$(sed -n '2s/^Labels: //p' "$f")
  body=$(sed '1,2d' "$f")
  if [ "${1:-}" = "--create" ]; then
    gh issue create --title "$title" --body "$body" ${labels:+--label "$labels"} || \
      gh issue create --title "$title" --body "$body"   # labels may not exist yet
  else
    echo "$f: $title  [$labels]"
  fi
done
