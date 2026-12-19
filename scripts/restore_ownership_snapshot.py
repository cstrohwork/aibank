#!/usr/bin/env python3
"""Rebuild and verify a disposable DuckDB candidate from pinned Parquet."""
import argparse
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import perf_counter

from ownership_store import open_store
from verify_ownership_snapshot import (
    check_snapshot_schema,
    checked_snapshot_file,
    read_manifest,
    verify_snapshot,
)


def restore_snapshot(directory, destination, manifest_sha256):
    if not re.fullmatch(r"[0-9a-f]{64}", manifest_sha256):
        raise ValueError("a pinned ownership snapshot manifest SHA-256 is required")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    tables, entries = read_manifest(directory, manifest_sha256)
    paths = {table: checked_snapshot_file(directory, table, entries[table]) for table in tables}
    with TemporaryDirectory(prefix=".ownership-restore-", dir=destination.parent) as temporary:
        staged = Path(temporary) / "restored.duckdb"
        with open_store(staged) as db:
            for table in tables:
                if table == "ownership_revision_status":
                    # Recreate the view from filings. Its saved output is verified below.
                    continue
                path = paths[table]
                check_snapshot_schema(db, table, path)
                db.execute(f"INSERT INTO {table} SELECT * FROM read_parquet(?)", [str(path)])
        with open_store(staged, read_only=True) as db:
            verified = verify_snapshot(db, directory, manifest_sha256=manifest_sha256)
            if "filing_date_evidence" in verified and db.execute("""
                SELECT EXISTS(
                    SELECT 1 FROM filing_date_evidence e JOIN filings f USING (accession)
                    WHERE e.official_filing_date <> f.filing_date
                )
            """).fetchone()[0]:
                raise ValueError("restored filing dates differ from their evidence")
        staged.chmod(0o600)
        # A hard link publishes the completed file without replacing an existing
        # target, including one created while verification was underway.
        destination.hardlink_to(staged)
    return verified


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("database", type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    args = parser.parse_args()
    started = perf_counter()
    tables = restore_snapshot(args.snapshot, args.database, args.manifest_sha256)
    print(json.dumps({
        "tables": tables, "manifest_sha256": args.manifest_sha256,
        "database_bytes": args.database.stat().st_size,
        "elapsed_seconds": round(perf_counter() - started, 3),
    }, sort_keys=True))


if __name__ == "__main__":
    main()
