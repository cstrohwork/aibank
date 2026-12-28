#!/usr/bin/env python3
"""Export verified acceptance evidence beside an immutable ownership warehouse."""

import argparse
from datetime import date, datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from materialize_ownership_d1 import publish_stage
from ownership_store import candidate_digest, open_store
from recover_ownership_acceptance import ACCESSION, REVISION, read_prior_receipt


SHA256 = re.compile(r"[0-9a-f]{64}")
NEW_YORK = ZoneInfo("America/New_York")
FORM_FAMILY = {"13F-HR": "firm", "13F-HR/A": "firm", "NPORT-P": "fund", "NPORT-P/A": "fund"}


def evidence_rows(receipt):
    source_revision = receipt["source_revision"]
    normalized_tree = receipt["normalized_tree"]
    if (type(receipt["schema_version"]) is not int or receipt["schema_version"] != 1
            or not REVISION.fullmatch(source_revision) or not REVISION.fullmatch(normalized_tree)
            or not SHA256.fullmatch(receipt["ledger_sha256"])):
        raise ValueError("unsupported or unpinned acceptance receipt")
    report_period = date.fromisoformat(receipt["portfolio_date"])
    recovered, held = receipt["recovered"], receipt["held"]
    if not recovered or recovered.keys() & held.keys():
        raise ValueError("empty or conflicting verified acceptance evidence")

    shards = set(receipt["raw_shard_sha256"])
    rows = []
    for accession, evidence in sorted(recovered.items()):
        form = evidence["form"]
        family = evidence["family"]
        normalized_date = date.fromisoformat(evidence["normalized_filing_date"])
        official_date = date.fromisoformat(evidence["public_filing_date"])
        accepted = datetime.fromisoformat(evidence["accepted_at"])
        if accepted.utcoffset() is None:
            raise ValueError(f"acceptance timestamp needs an explicit timezone: {accession}")
        accepted_day = accepted.astimezone(NEW_YORK).date()
        knowledge_day = max(official_date, accepted_day)
        source_position_count = evidence["source_position_count"]
        if (not ACCESSION.fullmatch(accession) or FORM_FAMILY.get(form) != family
                or evidence["portfolio_date"] != report_period.isoformat()
                or min(normalized_date, official_date, accepted_day) < report_period
                or evidence["acceptance_date"] != accepted_day.isoformat()
                or evidence["knowledge_date"] != knowledge_day.isoformat()
                or not SHA256.fullmatch(evidence["normalized_sha256"])
                or not SHA256.fullmatch(evidence["source_sha256"])
                or not SHA256.fullmatch(evidence["shard_sha256"])
                or evidence["shard_sha256"] not in shards
                or type(source_position_count) is not int or source_position_count < 0):
            raise ValueError(f"acceptance evidence does not reconcile: {accession}")
        rows.append((accession, family, form, report_period, normalized_date, official_date, accepted,
                     knowledge_day, evidence["normalized_sha256"], source_position_count, evidence["source"],
                     evidence["source_sha256"], evidence["shard_sha256"]))
    return rows


def stage(warehouse, warehouse_sha256, receipt_file, receipt_sha256, output):
    receipt = read_prior_receipt(receipt_file, receipt_sha256)
    rows = evidence_rows(receipt)
    with TemporaryDirectory(prefix=".ownership-acceptance-", dir=output.parent) as staging:
        path = Path(staging) / "acceptance.parquet"
        with open_store(warehouse, read_only=True) as db:
            if candidate_digest(db) != warehouse_sha256:
                raise ValueError("ownership warehouse differs from its expected pin")
            db.execute("""CREATE TEMP TABLE acceptance_stage(
                accession VARCHAR PRIMARY KEY, family VARCHAR, form VARCHAR, report_date DATE,
                normalized_filing_date DATE, official_filing_date DATE, accepted_at TIMESTAMPTZ,
                knowledge_date DATE, normalized_sha256 VARCHAR, source_position_count INTEGER,
                source_url VARCHAR, raw_sha256 VARCHAR, raw_shard_sha256 VARCHAR)""")
            db.executemany("INSERT INTO acceptance_stage VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
            unmatched = db.execute("""
                SELECT e.accession FROM acceptance_stage e ANTI JOIN filings f ON
                    e.accession=f.accession AND e.family=f.family AND e.form=f.form
                    AND e.report_date=f.report_date AND e.source_url=f.source_url
                    AND e.normalized_sha256=f.normalized_sha256
                    AND e.source_position_count=f.source_position_count
                    AND ((f.accepted_at IS NULL AND f.filing_date=e.normalized_filing_date)
                         OR (f.accepted_at=e.accepted_at AND f.filing_date=e.official_filing_date))
                ORDER BY e.accession LIMIT 1
            """).fetchone()
            if unmatched:
                raise ValueError(f"acceptance evidence differs from the pinned warehouse: {unmatched[0]}")
            db.execute("""COPY (SELECT * FROM acceptance_stage ORDER BY accession) TO ?
                          (FORMAT PARQUET, COMPRESSION ZSTD)""", [str(path)])
            if db.execute("""
                (SELECT * FROM acceptance_stage EXCEPT ALL SELECT * FROM read_parquet(?))
                UNION ALL
                (SELECT * FROM read_parquet(?) EXCEPT ALL SELECT * FROM acceptance_stage)
                LIMIT 1
            """, [str(path), str(path)]).fetchone():
                raise ValueError("reopened acceptance Parquet differs from the verified stage")
            summary = db.execute("""
                SELECT family, count(*), coalesce(sum(source_position_count), 0)
                FROM read_parquet(?) GROUP BY family ORDER BY family
            """, [str(path)]).fetchall()
            if candidate_digest(db) != warehouse_sha256:
                raise ValueError("ownership warehouse changed while staging acceptance")
        parquet = path.read_bytes()
    manifest = {
        "schema_version": 1,
        "warehouse_sha256": warehouse_sha256,
        "acceptance_receipt_sha256": receipt_sha256,
        "source_revision": receipt["source_revision"],
        "normalized_tree": receipt["normalized_tree"],
        "ledger_sha256": receipt["ledger_sha256"],
        "portfolio_date": receipt["portfolio_date"],
        "held_accessions": len(receipt["held"]),
        "accepted": {family: {"filings": count, "source_position_lines": lines} for family, count, lines in summary},
        "parquet_sha256": sha256(parquet).hexdigest(),
        "parquet_bytes": len(parquet),
    }
    contents = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    publish_stage(output, {"manifest.json": contents, "acceptance.parquet": parquet})
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("warehouse", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--warehouse-sha256", required=True)
    parser.add_argument("--receipt-sha256", required=True)
    args = parser.parse_args()
    result = stage(args.warehouse, args.warehouse_sha256, args.receipt, args.receipt_sha256, args.output)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
