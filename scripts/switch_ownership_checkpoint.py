#!/usr/bin/env python3
"""Switch an existing local ownership database pointer between reviewed files."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from ownership_store import candidate_digest, open_store


def switch_checkpoint(active, destination, expected_sha, destination_sha):
    if not all(re.fullmatch(r"[a-f0-9]{64}", digest) for digest in (expected_sha, destination_sha)):
        raise ValueError("both checkpoint SHA-256 digests must be supplied")
    active = active.parent.resolve(strict=True) / active.name
    lock = active.with_name(f".{active.name}.lock")
    with os.fdopen(os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600), "w") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        if not active.is_symlink():
            raise ValueError("the active ownership pointer must be an existing symlink")
        previous_link = active.readlink()
        previous = (active.parent / previous_link).resolve(strict=True)
        candidate = destination.resolve(strict=True)
        if not previous.is_file() or not candidate.is_file():
            raise ValueError("both ownership checkpoints must be existing files")
        with open_store(previous, read_only=True) as prior_db, open_store(candidate, read_only=True) as next_db:
            if candidate_digest(prior_db) != expected_sha:
                raise ValueError("active ownership checkpoint differs from the expected digest")
            if candidate_digest(next_db) != destination_sha:
                raise ValueError("replacement ownership checkpoint differs from the reviewed digest")
            changed = previous != candidate
            if changed:
                with TemporaryDirectory(prefix=".ownership-switch-", dir=active.parent) as temporary:
                    next_link = Path(temporary) / "next"
                    next_link.symlink_to(os.path.relpath(candidate, active.parent))
                    if active.readlink() != previous_link:
                        raise ValueError("ownership pointer changed during switch")
                    next_link.replace(active)
                dir_fd = os.open(active.parent, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
        return {
            "changed": changed,
            "previous": {"path": str(previous), "sha256": expected_sha},
            "active": {"path": str(candidate), "sha256": destination_sha},
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("active", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--destination-sha256", required=True)
    args = parser.parse_args()
    try:
        result = switch_checkpoint(args.active, args.destination, args.expected_sha256, args.destination_sha256)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
