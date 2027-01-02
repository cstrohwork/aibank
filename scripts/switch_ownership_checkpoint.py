#!/usr/bin/env python3
"""Switch an existing local ownership database pointer between reviewed files.

SQLite switches require finalized files in release-writer-owned directories.
All publishers of a pointer and its checkpoints must use the same writer lease.
After process interruption, verify the observed live path and digest before retrying.
"""
import argparse
from contextlib import closing, contextmanager
from datetime import date, datetime
import fcntl
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import sqlite3
from stat import S_ISREG, S_IWGRP, S_IWOTH
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo


def file_version(info):
    if not S_ISREG(info.st_mode):
        raise ValueError("SQLite ownership checkpoint must be a regular file")
    if info.st_uid != os.geteuid() or info.st_mode & (S_IWGRP | S_IWOTH):
        raise ValueError("SQLite ownership files require exclusive release-writer access")
    if info.st_nlink != 1:
        raise ValueError("SQLite ownership checkpoint must not have hard-link aliases")
    return info.st_dev, info.st_ino, info.st_size, info.st_ctime_ns, info.st_mtime_ns


def verify_sqlite_path(path, version):
    if file_version(path.lstat()) != version:
        raise ValueError("SQLite ownership checkpoint changed after it was opened")
    for suffix in ("-wal", "-journal"):
        sidecar = path.with_name(path.name + suffix)
        if sidecar.exists() or sidecar.is_symlink():
            raise ValueError("SQLite ownership checkpoint has a transaction sidecar")


def disclosure_verification(db, *, legacy_approved=False):
    """Return whether raw acceptance and position dates may be published."""
    receipt = db.execute(
        "SELECT type FROM sqlite_schema WHERE name = 'disclosure_stage' COLLATE NOCASE"
    ).fetchone()
    if receipt is None:
        has_disclosures = db.execute(
            "SELECT 1 FROM sqlite_schema WHERE name = 'position_disclosure' COLLATE NOCASE"
        ).fetchone()
        return False, legacy_approved or not has_disclosures
    if receipt != ("table",):
        return False, False
    columns = db.execute(
        'SELECT name, upper(type), "notnull" FROM pragma_table_info(\'disclosure_stage\')'
    ).fetchall()
    legacy_columns = [(name, "TEXT", 1) for name in (
        "parent_review_id", "parent_sha256", "evidence_sha256", "review_evidence_sha256", "as_of",
    )]
    if columns == legacy_columns:
        rows = db.execute("SELECT 1 FROM disclosure_stage LIMIT 2").fetchall()
        return False, legacy_approved and rows == [(1,)]
    if columns != legacy_columns + [
        ("raw_archive_verified", "INTEGER", 1), ("position_lineage_verified", "INTEGER", 1),
    ]:
        return False, False
    rows = db.execute(
        "SELECT raw_archive_verified, position_lineage_verified FROM disclosure_stage LIMIT 2"
    ).fetchall()
    if len(rows) != 1 or any(type(flag) is not int or flag not in (0, 1) for flag in rows[0]):
        return False, False
    raw, lineage = rows[0]
    return bool(raw), bool(raw and lineage)


def disclosure_generation(domain, inputs, *, raw, as_of=None):
    if raw:
        inputs += ("complete-sec-submission", as_of)
    digest = sha256(json.dumps(inputs, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()
    return domain + "-review-" + digest


def disclosure_day(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("raw disclosure requires canonical calendar dates")
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError("raw disclosure requires canonical calendar dates")
    return day


def verify_raw_disclosure_binding(db, domain):
    receipt = db.execute("""
        SELECT parent_review_id, parent_sha256, evidence_sha256, review_evidence_sha256, as_of
        FROM disclosure_stage
    """).fetchone()
    inputs, as_of = receipt[:4], receipt[4]
    cutoff = disclosure_day(as_of)
    review_id, period = db.execute("SELECT review_id, period FROM generation").fetchone()
    portfolio = disclosure_day(period)
    if (not isinstance(inputs[0], str) or not re.fullmatch(domain + r"-review-[a-f0-9]{64}", inputs[0])
            or not all(isinstance(pin, str) and re.fullmatch(r"[a-f0-9]{64}", pin) for pin in inputs[1:])
            or review_id != disclosure_generation(domain, inputs, raw=True, as_of=as_of)
            or cutoff < portfolio):
        raise ValueError("raw disclosure receipt is not bound to this checkpoint generation and period")
    columns = db.execute(
        'SELECT name, upper(type), "notnull", pk FROM pragma_table_info(\'position_disclosure\')'
    ).fetchall()
    if columns != [
        ("accession", "TEXT", 1, 1), ("source_row", "INTEGER", 1, 2),
        ("first_public_filed_on", "TEXT", 0, 0), ("latest_public_update_on", "TEXT", 0, 0),
        ("sec_accepted_at", "TEXT", 0, 0), ("native_currency", "TEXT", 0, 0),
        ("native_currency_raw_verified", "INTEGER", 1, 0),
        ("raw_filing_sha256", "TEXT", 1, 0), ("normalized_archive_sha256", "TEXT", 1, 0),
    ]:
        raise ValueError("raw disclosure checkpoint has an invalid position disclosure schema")
    counts = db.execute("""
        SELECT (SELECT count(*) FROM positions INDEXED BY source_key),
               (SELECT count(*) FROM position_disclosure)
    """).fetchone()
    if not counts[0] or counts[0] != counts[1] or db.execute("""
        SELECT 1 FROM position_disclosure AS d
        WHERE NOT EXISTS (SELECT 1 FROM positions AS p INDEXED BY source_key
                          WHERE p.accession = d.accession AND p.source_row = d.source_row)
        LIMIT 1
    """).fetchone():
        raise ValueError("raw disclosure source keys do not cover the checkpoint")

    east = ZoneInfo("America/New_York")
    hex_pin = re.compile(r"[a-f0-9]{64}")
    utc_clock = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
    currency_code = re.compile(r"[A-Z]{3}")
    rows = db.execute("""
        SELECT d.accession, p.report_period, p.filing_date, p.reporter_id, p.source_url,
               d.sec_accepted_at, d.raw_filing_sha256, d.normalized_archive_sha256,
               d.first_public_filed_on, d.latest_public_update_on, d.native_currency, d.native_currency_raw_verified
        FROM position_disclosure AS d
        JOIN positions AS p INDEXED BY source_key ON p.accession = d.accession AND p.source_row = d.source_row
        ORDER BY d.accession, d.source_row
    """)
    previous_filing = None
    for row in rows:
        accession, row_period, filed, reporter, source, stamp, raw, normalized, first, latest, currency, verified = row
        filing_evidence = (accession, row_period, filed, reporter, source, stamp, raw, normalized)
        if previous_filing is not None and accession == previous_filing[0] and filing_evidence != previous_filing:
            raise ValueError("raw disclosure positions disagree on accession metadata")
        previous_filing = filing_evidence
        if not all(isinstance(pin, str) and hex_pin.fullmatch(pin) for pin in (raw, normalized)):
            raise ValueError("raw disclosure position provenance must use SHA-256")
        if not isinstance(stamp, str) or not utc_clock.fullmatch(stamp):
            raise ValueError("raw disclosure requires a canonical SEC acceptance timestamp")
        filing = disclosure_day(filed)
        acceptance = datetime.fromisoformat(stamp).astimezone(east).date()
        if (row_period != period or not portfolio <= acceptance <= filing
                or not portfolio <= disclosure_day(first) <= disclosure_day(latest) <= filing <= cutoff):
            raise ValueError("raw disclosure position clocks are outside the verified filing period")
        if (type(verified) is not int
                or verified != int(currency is not None)
                or (currency is not None
                    and (domain != "fund" or not isinstance(currency, str) or not currency_code.fullmatch(currency)))):
            raise ValueError("raw disclosure position has inconsistent native currency verification")


@contextmanager
def pinned_checkpoint(path, sqlite_domain, *, require_disclosure_lineage=False,
                      verify_raw_disclosure=False, legacy_disclosure_sha256=None):
    if sqlite_domain is None:
        from ownership_store import candidate_digest, open_store

        with open_store(path, read_only=True) as db:
            yield candidate_digest(db), None
        return

    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as file:
        version = file_version(os.fstat(file.fileno()))
        verify_sqlite_path(path, version)
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            try:
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("BEGIN")
                if db.execute("SELECT domain FROM generation LIMIT 2").fetchall() != [(sqlite_domain,)]:
                    raise ValueError("SQLite ownership checkpoint has a different or ambiguous domain")
                verify_sqlite_path(path, version)
                digest = file_digest(file, "sha256").hexdigest()
                if require_disclosure_lineage or verify_raw_disclosure:
                    raw, lineage = disclosure_verification(db, legacy_approved=digest == legacy_disclosure_sha256)
                    if require_disclosure_lineage and not lineage:
                        raise ValueError("replacement checkpoint has unverified position lineage")
                    if raw:
                        verify_raw_disclosure_binding(db, sqlite_domain)
            except sqlite3.DatabaseError as error:
                raise ValueError("invalid SQLite ownership checkpoint") from error
            verify_sqlite_path(path, version)
            yield digest, version


def replace_pointer(active, target, expected_link):
    with TemporaryDirectory(prefix=".ownership-switch-", dir=active.parent) as temporary:
        next_link = Path(temporary) / "next"
        next_link.symlink_to(target)
        if active.readlink() != expected_link:
            raise ValueError("ownership pointer changed during switch")
        next_link.replace(active)
    dir_fd = os.open(active.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def verify_pointer(active, link, path, version):
    if active.readlink() != link or active.resolve(strict=True) != path:
        raise ValueError("ownership pointer differs from the verified checkpoint")
    verify_sqlite_path(path, version)


def switch_sqlite_pointer(active, previous_link, previous, prior_version,
                          next_link, candidate, candidate_version):
    verify_pointer(active, previous_link, previous, prior_version)
    verify_sqlite_path(candidate, candidate_version)
    try:
        replace_pointer(active, next_link, previous_link)
        verify_pointer(active, next_link, candidate, candidate_version)
    except (OSError, ValueError):
        try:
            if active.readlink() == next_link:
                verify_sqlite_path(previous, prior_version)
                replace_pointer(active, previous_link, next_link)
            verify_pointer(active, previous_link, previous, prior_version)
        except (OSError, ValueError) as recovery_error:
            raise OSError("SQLite switch recovery uncertain; verify the active pointer and digest") from recovery_error
        raise


def switch_checkpoint(active, destination, expected_sha, destination_sha, *, sqlite_domain=None,
                      legacy_disclosure_sha256=None):
    if not all(re.fullmatch(r"[a-f0-9]{64}", digest) for digest in (expected_sha, destination_sha)):
        raise ValueError("both checkpoint SHA-256 digests must be supplied")
    if sqlite_domain is not None and sqlite_domain not in ("firm", "fund"):
        raise ValueError("expected the firm or fund SQLite ownership domain")
    if legacy_disclosure_sha256 is not None and (sqlite_domain is None or legacy_disclosure_sha256 != destination_sha):
        raise ValueError("legacy disclosure approval must name the exact SQLite destination digest")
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
        if sqlite_domain:
            for directory in {active.parent, previous.parent, candidate.parent}:
                info = directory.stat()
                if info.st_uid != os.geteuid() or info.st_mode & (S_IWGRP | S_IWOTH):
                    raise ValueError("SQLite ownership directories require exclusive release-writer access")
        with (pinned_checkpoint(previous, sqlite_domain) as prior,
              pinned_checkpoint(candidate, sqlite_domain, require_disclosure_lineage=True,
                                legacy_disclosure_sha256=legacy_disclosure_sha256) as new):
            prior_digest, prior_version = prior
            candidate_digest, candidate_version = new
            if prior_digest != expected_sha:
                raise ValueError("active ownership checkpoint differs from the expected digest")
            if candidate_digest != destination_sha:
                raise ValueError("replacement ownership checkpoint differs from the reviewed digest")
            changed = previous != candidate
            if changed:
                next_link = Path(os.path.relpath(candidate, active.parent))
                if sqlite_domain:
                    switch_sqlite_pointer(active, previous_link, previous, prior_version,
                                          next_link, candidate, candidate_version)
                else:
                    replace_pointer(active, next_link, previous_link)
            elif sqlite_domain:
                verify_pointer(active, previous_link, previous, prior_version)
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
    parser.add_argument("--legacy-disclosure-sha256",
                        help="separately reviewed legacy disclosure digest for the exact SQLite destination")
    args = parser.parse_args()
    try:
        result = switch_checkpoint(args.active, args.destination, args.expected_sha256, args.destination_sha256,
                                   sqlite_domain=args.sqlite_domain,
                                   legacy_disclosure_sha256=args.legacy_disclosure_sha256)
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.error(str(error))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
