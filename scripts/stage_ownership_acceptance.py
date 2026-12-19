#!/usr/bin/env python3
"""Stage a Parquet generation using pinned, reviewed SEC acceptance evidence."""
import argparse
from datetime import datetime
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import shutil

from duckdb import Error

from ownership_store import revision_query
from verify_ownership_snapshot import ACCEPTANCE_EVIDENCE_FILE, checked_snapshot_file, open_snapshot_reader

SHA256 = re.compile(r"[0-9a-f]{64}")
ACCESSION = re.compile(r"[0-9]{10}-[0-9]{2}-[0-9]{6}")
RECOMPUTED = {"filings", "ownership_revision_status"}


def stage_acceptance(source, target, source_pin, evidence_file, evidence_pin):
    if not all(SHA256.fullmatch(pin) for pin in (source_pin, evidence_pin)):
        raise ValueError("snapshot and evidence SHA-256 pins are required")
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    payload = evidence_file.read_bytes()
    if sha256(payload).hexdigest() != evidence_pin:
        raise ValueError("acceptance evidence checksum differs")
    evidence = json.loads(payload)
    if not isinstance(evidence, list) or not evidence:
        raise ValueError("provide a nonempty acceptance evidence list")
    records = {}
    for record in evidence:
        accession = record["accession"]
        normalized = record["normalized_sha256"]
        accepted = datetime.fromisoformat(record["accepted_at"])
        if (not ACCESSION.fullmatch(accession) or accession in records or accepted.utcoffset() is None
                or not all(SHA256.fullmatch(digest) for digest in (
                    normalized, record["raw_sha256"], record["release_sha256"],
                ))):
            raise ValueError("invalid or repeated acceptance evidence")
        records[accession] = (accession, normalized, accepted)
    baseline = (source / "manifest.json").read_bytes()
    if sha256(baseline).hexdigest() != source_pin:
        raise ValueError("ownership snapshot manifest checksum differs")
    manifest = json.loads(baseline)
    tables = manifest["tables"]
    with open_snapshot_reader(source, source_pin) as db:
        db.execute("CREATE TEMP TABLE acceptance(accession VARCHAR, normalized_sha256 VARCHAR, accepted_at TIMESTAMPTZ)")
        db.executemany("INSERT INTO acceptance VALUES (?, ?, ?)", list(records.values()))
        invalid, changes = db.execute("""
            SELECT count(*) FILTER (WHERE f.accession IS NULL OR
                (f.accepted_at IS NOT NULL AND f.accepted_at <> e.accepted_at)),
                count(*) FILTER (WHERE f.accession IS NOT NULL AND f.accepted_at IS NULL)
            FROM acceptance e LEFT JOIN filings f USING (accession, normalized_sha256)
        """).fetchone()
        if invalid:
            raise ValueError("acceptance evidence conflicts with the source filing or stored timestamp")
        if not changes:
            return {"changed_filings": 0, "manifest_sha256": source_pin}
        db.execute("""CREATE TEMP VIEW accepted_filings AS
            SELECT f.* REPLACE (coalesce(f.accepted_at,e.accepted_at) AS accepted_at)
            FROM filings f LEFT JOIN acceptance e USING(accession,normalized_sha256)""")
        db.execute("CREATE TEMP VIEW corrected_revisions AS " + revision_query().replace("FROM filings", "FROM accepted_filings", 1))
        target.mkdir(mode=0o700)
        try:
            for table in tables:
                path = target / f"{table}.parquet"
                if table in RECOMPUTED:
                    relation = "corrected_revisions" if table == "ownership_revision_status" else "accepted_filings"
                    order = " ORDER BY accession" if table == "ownership_revision_status" else ""
                    db.execute(f"COPY (SELECT * FROM {relation}{order}) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)", [str(path)])
                    count = db.execute("SELECT count(*) FROM read_parquet(?)", [str(path)]).fetchone()[0]
                    if count != tables[table]["rows"]:
                        raise ValueError(f"acceptance correction changed row count for {table}")
                    with path.open("rb") as stream:
                        digest = file_digest(stream, "sha256").hexdigest()
                    tables[table] = {"bytes": path.stat().st_size, "rows": count, "sha256": digest}
                else:
                    shutil.copyfile(source / path.name, path)
                    checked_snapshot_file(target, table, tables[table])
            (target / ACCEPTANCE_EVIDENCE_FILE).write_bytes(payload)
            manifest.update(tables=tables, acceptance_evidence_sha256=evidence_pin, parent_manifest_sha256=source_pin)
            final = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
            pending = target / "manifest.json.tmp"
            pending.write_bytes(final)
            pending.rename(target / "manifest.json")
        except BaseException:
            shutil.rmtree(target)
            raise
    return {"changed_filings": changes, "manifest_sha256": sha256(final).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--evidence-sha256", required=True)
    options = parser.parse_args()
    try:
        receipt = stage_acceptance(options.source, options.target, options.source_sha256,
                                   options.evidence, options.evidence_sha256)
    except (Error, OSError, KeyError, ValueError, TypeError) as error:
        parser.error(str(error))
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
