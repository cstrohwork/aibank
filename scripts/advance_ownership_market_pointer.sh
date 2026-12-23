#!/usr/bin/env bash
# Advance the production pointer from the exact blob observed when the release was planned.
set -euo pipefail

if [[ $# -ne 2 ]]; then
  echo "Usage: $0 VERIFIED_MANIFEST EXPECTED_POINTER_BLOB" >&2
  exit 2
fi
manifest=$1
expected=$2
destination=CapitalSignal/data/ownership_market/manifest.json
if [[ ! -s "$manifest" || ! "$expected" =~ ^(absent|[0-9a-f]{40}|[0-9a-f]{64})$ ]]; then
  echo "Expected a verified manifest file and a pinned prior pointer" >&2
  exit 2
fi
if [[ -n "$(git status --porcelain)" ]]; then
  echo "Ownership pointer update requires a clean release checkout" >&2
  exit 2
fi

for attempt in 1 2 3; do
  git fetch --depth=1 origin main
  git reset --hard FETCH_HEAD
  if [[ -L "$destination" ]]; then
    echo "Ownership pointer must be a regular file" >&2
    exit 1
  fi
  # Recover without a new commit if a prior attempt already activated these exact bytes.
  if cmp -s "$manifest" "$destination"; then
    exit 0
  fi
  current=$(git ls-tree --format='%(objectname)' HEAD -- "$destination")
  if [[ "${current:-absent}" != "$expected" ]]; then
    echo "Ownership pointer changed after this build was planned. The active release was preserved." >&2
    exit 1
  fi
  mkdir -p "$(dirname "$destination")"
  cp "$manifest" "$destination"
  git add -- "$destination"
  git commit -m "Activate full-market normalized ownership release"
  if git push origin HEAD:main; then
    exit 0
  fi
  if [[ "$attempt" != 3 ]]; then
    sleep $((attempt * 5))
  fi
done
exit 1
