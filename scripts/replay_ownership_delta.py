#!/usr/bin/env python3
"""Replay a pinned current-quarter SEC delta into a new ownership snapshot."""
import argparse
from base64 import b64decode
from datetime import date
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from duckdb import Error

from audit_ownership_shadow import expected_totals, reconcile
from ownership_store import candidate_digest, export_snapshot, open_store
from stage_ownership_acceptance import stage_acceptance
from verify_ownership_snapshot import open_snapshot_reader


def reconcile_addition(db, addition):
    compressed = b64decode(addition["normalized_gzip_base64"], validate=True)
    if sha256(compressed).hexdigest() != addition["gzip_sha256"]:
        raise ValueError("ownership delta compressed filing checksum differs")
    raw = gzip.decompress(compressed)
    doc = json.loads(raw, parse_float=Decimal)
    accession, form = addition["accession"], addition["form"]
    expected = (addition["normalized_sha256"], addition["position_count"],
                Decimal(addition["reported_usd"]))
    if accession != doc["accession"] or form != doc["form"] or expected != expected_totals(
        raw, doc, form.startswith("13F")
    ):
        raise ValueError("ownership delta filing or source totals differ")
    changed, count = reconcile(db, accession, form, raw, doc, insert=True)
    if count != expected[1] or reconcile(db, accession, form, raw, doc, insert=True) != (False, count):
        raise ValueError("ownership delta did not reconcile on replay")
    return doc, changed


def replay(source, destination, receipt, receipt_sha256):
    payload = receipt.read_bytes()
    if not re.fullmatch(r"[0-9a-f]{64}", receipt_sha256) or sha256(payload).hexdigest() != receipt_sha256:
        raise ValueError("ownership delta receipt checksum differs")
    delta = json.loads(payload)
    if delta.get("schema_version") != 1:
        raise ValueError("unsupported ownership delta receipt")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    with TemporaryDirectory(prefix=".ownership-replay-", dir=destination.parent) as workspace:
        work = Path(workspace)
        database = work / "candidate.duckdb"
        shutil.copyfile(source, database)
        with open_store(database, read_only=True) as db:
            if candidate_digest(db) != delta["parent"]["restored_database_sha256"]:
                raise ValueError("ownership delta requires its pinned parent database")
        snapshot = work / "parent"
        corrected = work / "corrected"
        inserted = 0
        added_years = set()
        with open_store(database) as db:
            for addition in delta["additions"]:
                doc, changed = reconcile_addition(db, addition)
                filed = date.fromisoformat(doc["filing_date"])
                if filed.month < 10:
                    raise ValueError("ownership delta v1 requires fourth-quarter filings")
                added_years.add(filed.year)
                inserted += int(changed)
            if len(added_years) != 1:
                raise ValueError("ownership delta v1 must cover a single fourth quarter")
            baseline_filings = 0
            quarter_accessions = {row["accession"] for row in delta["additions"]}
            for dependency in delta.get("baseline_dependencies", []):
                amendment = dependency["for_accession"]
                if amendment not in quarter_accessions or dependency["accession"] in quarter_accessions:
                    raise ValueError("ownership baseline must support a filing in the Q4 delta")
                baseline, changed = reconcile_addition(db, dependency)
                match = db.execute("""
                    SELECT count(*)
                    FROM filings b JOIN filings a
                      ON a.reporter_id = b.reporter_id AND a.report_date = b.report_date
                    JOIN ownership_revision_status earlier ON earlier.accession = b.accession
                    JOIN ownership_revision_status later ON later.accession = a.accession
                    WHERE b.accession = ? AND a.accession = ?
                      AND b.form = '13F-HR' AND b.revision = 'original'
                      AND a.form = '13F-HR/A' AND a.revision = 'add'
                      AND b.filing_date < a.filing_date
                      AND earlier.status = 'effective' AND later.status = 'effective'
                """, [baseline["accession"], amendment]).fetchone()
                if match != (1,):
                    raise ValueError("ownership baseline does not resolve its linked 13F amendment")
                baseline_filings += int(changed)
            export_snapshot(db, snapshot)
        parent_manifest = sha256((snapshot / "manifest.json").read_bytes()).hexdigest()
        evidence = work / "acceptance.json"
        evidence.write_text(json.dumps(delta["acceptance_evidence"], sort_keys=True))
        evidence_pin = sha256(evidence.read_bytes()).hexdigest()
        correction = stage_acceptance(snapshot, corrected, parent_manifest, evidence, evidence_pin)
        staged = corrected if correction["changed_filings"] else snapshot
        pin = correction["manifest_sha256"]
        expected = delta["expected"]
        year, = added_years
        with open_snapshot_reader(staged, pin) as db:
            scoped, = db.execute("""
                SELECT count(*) FROM filings WHERE filing_date >= ? AND filing_date < ?
            """, [date(year, 10, 1), date(year + 1, 1, 1)]).fetchone()
            amendment = db.execute("""
                SELECT count(*), sum(value_usd) FROM effective_fund_holdings WHERE accession = ?
            """, [expected["amended_accession"]]).fetchone()
            if scoped != expected["eligible_q4"] or amendment != (
                expected["amended_positions"], Decimal(expected["amended_reported_usd"])
            ):
                raise ValueError("ownership delta output differs from the reviewed totals")
        destination.mkdir(mode=0o700)
        try:
            for path in staged.iterdir():
                if path.name != "manifest.json":
                    path.rename(destination / path.name)
            (staged / "manifest.json").rename(destination / "manifest.json")
        except BaseException:
            shutil.rmtree(destination)
            raise
    return {"new_filings": inserted, "baseline_filings": baseline_filings,
            "acceptance_updates": correction["changed_filings"],
            "eligible_q4": scoped, "snapshot_manifest_sha256": pin}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--receipt-sha256", required=True)
    args = parser.parse_args()
    try:
        result = replay(args.source, args.destination, args.receipt, args.receipt_sha256)
    except (ArithmeticError, Error, KeyError, OSError, TypeError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
