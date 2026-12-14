#!/usr/bin/env python3
"""Verify a local ownership Parquet snapshot against its DuckDB candidate."""
import argparse
import hashlib
import json
from pathlib import Path

import duckdb

from ownership_store import LEGACY_SNAPSHOT_TABLES, SNAPSHOT_TABLES, open_store


ACCEPTANCE_EVIDENCE_FILE = "acceptance_evidence.json"


def read_manifest(directory, expected_sha256=None):
    payload = (directory / "manifest.json").read_bytes()
    if expected_sha256 is not None and hashlib.sha256(payload).hexdigest() != expected_sha256:
        raise ValueError("ownership snapshot manifest checksum differs")
    manifest = json.loads(payload)
    entries = manifest.get("tables")
    tables = {1: LEGACY_SNAPSHOT_TABLES, 2: SNAPSHOT_TABLES}.get(manifest.get("schema_version"))
    if tables is None or not isinstance(entries, dict) or set(entries) != set(tables):
        raise ValueError("invalid ownership snapshot manifest")
    evidence = directory / ACCEPTANCE_EVIDENCE_FILE
    if "acceptance_evidence_sha256" in manifest:
        if evidence.is_symlink() or not evidence.is_file():
            raise ValueError("snapshot acceptance evidence is missing or indirect")
        with evidence.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != manifest["acceptance_evidence_sha256"]:
                raise ValueError("snapshot acceptance evidence checksum differs")
    elif evidence.exists() or evidence.is_symlink():
        raise ValueError("snapshot acceptance evidence is unpinned")
    return tables, entries


def checked_snapshot_file(directory, table, entry):
    path = directory / (table + ".parquet")
    if path.stat().st_size != entry["bytes"]:
        raise ValueError(f"snapshot size differs for {table}")
    with path.open("rb") as source:
        actual = hashlib.file_digest(source, "sha256").hexdigest()
    if actual != entry["sha256"]:
        raise ValueError(f"snapshot hash differs for {table}")
    return path


def open_snapshot_reader(directory, manifest_sha256):
    """Open reviewed, immutable Parquet files without restoring a database."""
    if not manifest_sha256:
        raise ValueError("ownership snapshot reads require a pinned manifest")
    directory = directory.resolve(strict=True)
    tables, entries = read_manifest(directory, manifest_sha256)
    paths = {table: checked_snapshot_file(directory, table, entries[table]) for table in tables}
    db = duckdb.connect()
    try:
        db.execute("SET TimeZone = 'UTC'")
        for table, path in paths.items():
            escaped_path = str(path).replace("'", "''")
            db.execute(f"CREATE VIEW {table} AS SELECT * FROM read_parquet('{escaped_path}')")
        for lane, entity in (("firm", "manager_id"), ("fund", "fund_id")):
            db.execute(f"""
                CREATE VIEW effective_{lane}_holdings AS
                SELECT f.reporter_id AS {entity}, f.report_date, h.*
                FROM {lane}_holdings h JOIN ownership_revision_status f USING (accession)
                WHERE f.status = 'effective'
            """)
    except Exception:
        db.close()
        raise
    return db


def check_snapshot_schema(db, table, path):
    parquet_schema = db.execute("DESCRIBE SELECT * FROM read_parquet(?)", [str(path)]).fetchall()
    stored_schema = db.execute(f"DESCRIBE SELECT * FROM {table}").fetchall()
    if [column[:2] for column in parquet_schema] != [column[:2] for column in stored_schema]:
        raise ValueError(f"snapshot schema differs for {table}")
    return stored_schema


def verify_snapshot(db, directory, *, manifest_sha256=None):
    tables, entries = read_manifest(directory, manifest_sha256)
    if tables == LEGACY_SNAPSHOT_TABLES and db.execute("""
        SELECT count(*) FROM information_schema.tables
        WHERE table_schema = 'main' AND table_name = 'filing_date_evidence'
    """).fetchone()[0] and db.execute("SELECT EXISTS(SELECT 1 FROM filing_date_evidence)").fetchone()[0]:
        raise ValueError("legacy snapshot omits filing-date evidence")
    verified = {}
    for table in tables:
        entry = entries[table]
        path = checked_snapshot_file(directory, table, entry)
        stored_schema = check_snapshot_schema(db, table, path)
        counts = db.execute(f"""
            SELECT (SELECT count(*) FROM {table}),
                   (SELECT count(*) FROM read_parquet(?))
        """, [str(path)]).fetchone()
        if counts != (entry["rows"], entry["rows"]):
            raise ValueError(f"snapshot row count differs for {table}")
        if table in {"firm_holdings", "fund_holdings"}:
            # Holdings have unique accession/row keys. A join detects changed
            # positions without materializing wide EXCEPT ALL intermediates.
            aliases = [column[0] for column in stored_schema if column[0] not in {"accession", "source_row"}]
            escaped = [name.replace('"', '""') for name in aliases]
            comparisons = " OR ".join(f'd."{name}" IS DISTINCT FROM p."{name}"' for name in escaped)
            mismatch = db.execute(f"""
                SELECT EXISTS(
                    SELECT 1 FROM {table} d
                    FULL JOIN read_parquet(?) p USING (accession, source_row)
                    WHERE d.accession IS NULL OR p.accession IS NULL OR {comparisons}
                )
            """, [str(path)]).fetchone()[0]
            # Cardinality parity and a full join are sufficient because the
            # source primary key is unique and all columns must match.
        else:
            mismatch = db.execute(f"""
                SELECT EXISTS(
                    SELECT * FROM {table} EXCEPT ALL SELECT * FROM read_parquet(?)
                )
            """, [str(path)]).fetchone()[0]
        if mismatch:
            raise ValueError(f"snapshot rows differ for {table}")
        verified[table] = counts[0]
    return verified


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    with open_store(args.database, read_only=True) as db:
        print(json.dumps(verify_snapshot(db, args.snapshot), sort_keys=True))


if __name__ == "__main__":
    main()
