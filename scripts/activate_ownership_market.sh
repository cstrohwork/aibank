#!/usr/bin/env bash
# Update only the active ownership manifest after exact candidate and predecessor checks.
set -euo pipefail

manifest=$1
candidate_pin=$2
predecessor_pin=$3
destination=CapitalSignal/data/ownership_market/manifest.json

if [[ ! "$candidate_pin" =~ ^[0-9a-f]{64}$ ]] ||
   [[ "$predecessor_pin" != absent && ! "$predecessor_pin" =~ ^[0-9a-f]{64}$ ]]; then
  echo "Invalid ownership release manifest pin." >&2
  exit 1
fi
if [[ "$(sha256sum -- "$manifest" | cut -d' ' -f1)" != "$candidate_pin" ]]; then
  echo "Ownership candidate digest does not match the verified build." >&2
  exit 1
fi

remote_pointer_digest() {
  if [[ -n "$(git ls-tree FETCH_HEAD -- "$destination")" ]]; then
    git show "FETCH_HEAD:$destination" | sha256sum | cut -d' ' -f1
  else
    echo absent
  fi
}

for attempt in 1 2 3; do
  git fetch --depth=1 origin main
  active_pin=$(remote_pointer_digest)
  if [[ "$active_pin" == "$candidate_pin" ]]; then
    echo "Verified ownership candidate is already active."
    exit 0
  fi
  if [[ "$active_pin" != "$predecessor_pin" ]]; then
    echo "Active ownership predecessor changed. Reconcile the current release before activation." >&2
    exit 1
  fi

  git reset --hard FETCH_HEAD
  mkdir -p "$(dirname "$destination")"
  cp -- "$manifest" "$destination"
  if [[ "$(sha256sum -- "$destination" | cut -d' ' -f1)" != "$candidate_pin" ]]; then
    echo "Ownership candidate changed while preparing the pointer." >&2
    exit 1
  fi
  git add -- "$destination"
  git commit -m "Activate full-market normalized ownership release"
  # Fast-forward only. If another commit wins the race, re-check the pointer.
  if git push origin HEAD:main; then
    git fetch --depth=1 origin main
    if [[ "$(remote_pointer_digest)" != "$candidate_pin" ]]; then
      echo "Ownership activation readback differs from the verified candidate." >&2
      exit 1
    fi
    echo "Verified exact ownership release pointer after activation."
    exit 0
  fi
  sleep "$((attempt * 5))"
done

echo "Ownership activation could not acquire the current main revision." >&2
exit 1
