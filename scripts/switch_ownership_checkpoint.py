#!/usr/bin/env python3
"""Switch an existing local ownership database pointer between reviewed files."""
import argparse
from contextlib import closing, contextmanager
import fcntl
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory

@contextmanager
def pinned_checkpoint(path, sqlite_domain):
    if sqlite_domain is None:
        from ownership_store import candidate_digest, open_store

        with open_store(path, read_only=True) as db:
            yield candidate_digest(db)
        return

    sidecars = tuple(path.with_name(path.name + suffix) for suffix in ("-wal", "-journal"))
    if any(sidecar.exists() for sidecar in sidecars):
        raise ValueError("SQLite ownership checkpoint has a transaction sidecar")

    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        try:
            db.execute("BEGIN")
            if db.execute("SELECT domain FROM generation LIMIT 2").fetchall() != [(sqlite_domain,)]:
                raise ValueError("SQLite ownership checkpoint has a different or ambiguous domain")
        except sqlite3.DatabaseError as error:
            raise ValueError("invalid SQLite ownership checkpoint") from error
        with path.open("rb") as file:
            digest = file_digest(file, "sha256").hexdigest()
        if any(sidecar.exists() for sidecar in sidecars):
            raise ValueError("SQLite ownership checkpoint has a transaction sidecar")
        yield digest


def switch_checkpoint(active, destination, expected_sha, destination_sha, *, sqlite_domain=None):
    if not all(re.fullmatch(r"[a-f0-9]{64}", digest) for digest in (expected_sha, destination_sha)):
        raise ValueError("both checkpoint SHA-256 digests must be supplied")
    if sqlite_domain is not None and sqlite_domain not in ("firm", "fund"):
        raise ValueError("expected the firm or fund SQLite ownership domain")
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
        with pinned_checkpoint(previous, sqlite_domain) as prior_digest, \
                pinned_checkpoint(candidate, sqlite_domain) as candidate_digest:
            if prior_digest != expected_sha:
                raise ValueError("active ownership checkpoint differs from the expected digest")
            if candidate_digest != destination_sha:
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
    parser.add_argument("--sqlite-domain", choices=("firm", "fund"),
                        help="require an immutable SQLite checkpoint in this ownership domain")
    args = parser.parse_args()
    try:
        result = switch_checkpoint(args.active, args.destination, args.expected_sha256, args.destination_sha256,
                                   sqlite_domain=args.sqlite_domain)
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.error(str(error))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
