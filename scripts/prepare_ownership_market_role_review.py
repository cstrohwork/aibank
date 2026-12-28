#!/usr/bin/env python3
"""Validate the existing market publisher's bounded role review input."""
import argparse
from collections import defaultdict
from datetime import date
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

from build_ownership_market import read_firm_role_holds


def verify_reviewed_scopes(reviewed):
    scopes = reviewed["reviewed_scopes"]
    scope_bytes = json.dumps(scopes, sort_keys=True, separators=(",", ":")).encode()
    if sha256(scope_bytes).hexdigest() != reviewed["archive_evidence_sha256"]:
        raise ValueError("role review scope evidence does not match the combined pin")
    names = [scope["id"] for scope in scopes]
    if not names or len(names) != len(set(names)):
        raise ValueError("role review has no scopes or duplicate scopes")
    listings = defaultdict(list)
    for row in reviewed["filings"]:
        listings[row["reviewed_scope"]].append(row)
    if set(listings) != set(names):
        raise ValueError("role review scope filing or row count mismatch")
    for scope in scopes:
        if any(not re.fullmatch(r"[0-9a-f]{64}", scope[key]) for key in
               ("source_evidence_sha256", "hold_input_sha256", "hosted_evidence_sha256")):
            raise ValueError("invalid role review source evidence pin")
        filings = listings[scope["id"]]
        if len(filings) != scope["filing_count"] or sum(row["source_rows"] for row in filings) != scope["source_rows"]:
            raise ValueError("role review scope filing or row count mismatch")
        bound = json.dumps(filings, sort_keys=True, separators=(",", ":")).encode()
        if sha256(bound).hexdigest() != scope["filings_sha256"]:
            raise ValueError("role review scope filings do not match their source binding")


def prepare(receipt, ledger, period, output):
    receipt_bytes = receipt.read_bytes()
    reviewed = json.loads(receipt_bytes)
    if reviewed["scope"] != "bounded_role_hold_review" or reviewed["report_period"] != period.isoformat():
        raise ValueError("role review scope or period mismatch")
    scoped = reviewed["filings"]
    manifest = {
        "schema_version": reviewed["schema_version"],
        "report_period": reviewed["report_period"],
        "archive_evidence_sha256": reviewed["archive_evidence_sha256"],
        "filings": [{k: row[k] for k in ("accession", "normalized_archive_sha256", "source_rows")}
                    for row in scoped],
    }
    manifest_bytes = (json.dumps(manifest, sort_keys=True) + "\n").encode()
    manifest_sha = sha256(manifest_bytes).hexdigest()
    if manifest_sha != reviewed["hold_manifest_sha256"]:
        raise ValueError("role review does not reconstruct the verified hold manifest")
    verify_reviewed_scopes(reviewed)
    ledger_bytes = ledger.read_bytes()
    actual = json.loads(gzip.decompress(ledger_bytes))
    accessions = {row["accession"] for row in scoped}
    ciks = set()
    for row in scoped:
        observed = actual[row["accession"]]
        if (observed["accession"] != row["accession"] or observed["form"] != "13F-HR"
                or observed["status"] != "archived" or observed["sha256"] != row["raw_source_sha256"]
                or observed["filing_date"] < period.isoformat()):
            raise ValueError(f"current archive evidence differs for {row['accession']}")
        ciks.add(observed["cik"])
    related = {accession for accession, row in actual.items()
               if row.get("cik") in ciks and row.get("form") in {"13F-HR", "13F-HR/A"}
               and row.get("filing_date", "") >= period.isoformat()}
    if related != accessions:
        raise ValueError("current ledger has additional filings for the role review reporters")
    with output.open("xb") as candidate:
        candidate.write(manifest_bytes)
    holds, archive_pin = read_firm_role_holds(output, manifest_sha, period)
    return {
        "review_receipt_sha256": sha256(receipt_bytes).hexdigest(),
        "archive_ledger_sha256": sha256(ledger_bytes).hexdigest(),
        "archive_evidence_sha256": archive_pin,
        "hold_manifest_sha256": manifest_sha,
        "held_filings": len(holds),
        "held_source_rows": sum(count for _, count in holds.values()),
    }


def verify(candidate, review, fingerprint, period, prior):
    current = json.loads(candidate.read_bytes())
    expected = {k: review[k] for k in ("archive_evidence_sha256", "hold_manifest_sha256",
                                        "held_filings", "held_source_rows")}
    if (current["build_fingerprint"] != fingerprint or current["report_period"] != period.isoformat()
            or current.get("firm_role_review") != expected
            or current["outcomes_firm"].get("source_manager_role_hold") != expected["held_source_rows"]):
        raise ValueError("market review candidate does not match the pinned role hold")
    if not prior.is_file():
        raise ValueError("market review candidate has no preserved predecessor")
    predecessor = json.loads(prior.read_bytes())
    if predecessor["tag"] == current["tag"]:
        raise ValueError("market review candidate must have a different generation tag")
    return {
        "candidate_tag": current["tag"],
        "candidate_manifest_sha256": sha256(candidate.read_bytes()).hexdigest(),
        "predecessor_tag": predecessor["tag"],
        "predecessor_manifest_sha256": sha256(prior.read_bytes()).hexdigest(),
        **review,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    phases = parser.add_subparsers(dest="phase", required=True)
    stage = phases.add_parser("prepare")
    stage.add_argument("receipt", type=Path)
    stage.add_argument("ledger", type=Path)
    stage.add_argument("period", type=date.fromisoformat)
    stage.add_argument("output", type=Path)
    check = phases.add_parser("verify")
    check.add_argument("candidate", type=Path)
    check.add_argument("review", type=Path)
    check.add_argument("fingerprint")
    check.add_argument("period", type=date.fromisoformat)
    check.add_argument("prior", type=Path)
    args = parser.parse_args()
    if args.phase == "prepare":
        result = prepare(args.receipt, args.ledger, args.period, args.output)
    else:
        result = verify(args.candidate, json.loads(args.review.read_bytes()), args.fingerprint, args.period, args.prior)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
