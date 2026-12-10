#!/usr/bin/env python3
"""Rebuild a disposable ownership shadow without checksum-verified identity exceptions."""
import argparse
from datetime import date
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from audit_ownership_shadow import ROOT, identity_quarantine, inventory, quarantine_totals, read_batch
from ownership_store import assert_totals, candidate_digest, filing_totals, open_store


def quarantine_copy(source, destination, source_digest, excluded):
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    with TemporaryDirectory(prefix=".ownership-quarantine-", dir=destination.parent) as temporary:
        staged = Path(temporary) / "shadow.duckdb"
        with open_store(source, read_only=True) as db:
            if candidate_digest(db) != source_digest:
                raise ValueError("source shadow checksum differs")
            for accession, expected in excluded.items():
                assert_totals(expected, filing_totals(db, accession, "fund"))
            shutil.copyfile(source, staged)
        with open_store(staged) as db:
            accessions = sorted(excluded)
            # The temporary copy is inaccessible to consumers until verification.
            # Separate commits allow DuckDB to see the removed foreign-key references.
            for table in ("fund_holdings", "entity_observations", "filing_date_evidence", "filings"):
                db.execute(f"DELETE FROM {table} WHERE accession IN (SELECT unnest(?))", [accessions])
        with open_store(staged, read_only=True) as db:
            for accession in excluded:
                if db.execute("SELECT 1 FROM filings WHERE accession = ?", [accession]).fetchone():
                    raise ValueError(f"quarantined accession remains: {accession}")
            digest = candidate_digest(db)
        staged.chmod(0o600)
        destination.hardlink_to(staged)
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("identity_audit", type=Path)
    parser.add_argument("--identity-audit-sha256", required=True)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--ref", required=True)
    parser.add_argument("--quarter", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[1-9][0-9]{3}Q[1-4]", args.quarter):
        parser.error("--quarter must be YYYYQ1 through YYYYQ4")
    ref = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", args.ref + "^{commit}"], text=True,
    ).strip()
    year, quarter = int(args.quarter[:4]), int(args.quarter[-1])
    start = date(year, 3 * quarter - 2, 1)
    end = date(year, 3 * quarter + 1, 1) if quarter < 4 else date(year + 1, 1, 1)
    accessions = identity_quarantine(args.identity_audit.read_bytes(), args.identity_audit_sha256, ref, args.quarter)
    with subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as process:
        catalogue = json.loads(read_batch(process, ref, ROOT + f"catalogue/{args.quarter}.json.gz"))
        archive = json.loads(read_batch(process, ref, ROOT + "archive_state.json.gz"))
        _, candidates = inventory(catalogue, archive, start.isoformat(), end.isoformat())
        excluded = quarantine_totals(process, ref, candidates, accessions)
        process.stdin.close()
        if process.wait() != 0:
            raise OSError("git blob reader failed")
    digest = quarantine_copy(args.source, args.destination, args.source_sha256, excluded)
    print(json.dumps({"candidate_sha256": digest, "quarantined": sorted(accessions)}, sort_keys=True))


if __name__ == "__main__":
    main()
