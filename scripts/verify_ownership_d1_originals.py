#!/usr/bin/env python3
"""Match every D1 candidate position to independently pinned SEC XML verification receipts."""

import argparse
from collections import Counter
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re

from verify_ownership_d1_readback import MAX_PAGE_SIZE, audit_pages, read_audit, verify_audit_coverage


DIGEST = re.compile(r"[0-9a-f]{64}")
ACCESSION = re.compile(r"[0-9]{10}-[0-9]{2}-[0-9]{6}")
SEC_ARCHIVE = re.compile(r"https://www\.sec\.gov/Archives/edgar/data/[0-9]+/([A-Za-z0-9._/-]+)")


def source_matches_accession(source, accession):
    match = SEC_ARCHIVE.fullmatch(source)
    if not match or not ACCESSION.fullmatch(accession):
        return False
    document = match[1].split("/")
    if len(document) == 1:
        return document[0] in (f"{accession}.txt", f"{accession}-index.html", f"{accession}-index.htm")
    return document[0] == accession.replace("-", "") and all(
        segment not in {"", ".", ".."} for segment in document[1:]
    )


def verify_originals(audit, receipts):
    audit_pages(audit, MAX_PAGE_SIZE)
    coverage = verify_audit_coverage(audit)
    proofs = {}
    for receipt in receipts:
        accession = receipt["accession"]
        if accession in proofs or accession not in audit["filings"]:
            raise ValueError(f"duplicate or unexpected SEC XML receipt for {accession}")
        if "manager_cik" in receipt:
            lane, reporter = "firm", "cik:" + receipt["manager_cik"]
            digests = (receipt["cover_sha256"], receipt["table_sha256"])
        else:
            lane = "fund"
            if "series_id" in receipt:
                series = receipt["series_id"]
                if not re.fullmatch(r"S[0-9]{9}", series) or series == "S000000000" or "reporter_id" in receipt:
                    raise ValueError(f"invalid SEC series receipt for {accession}")
                reporter = "series:" + series
            else:
                reporter = receipt["reporter_id"]
                if not re.fullmatch(r"fund:(?:lei:(?!0{20})[A-Z0-9]{20}|registrant:(?!0{10})[0-9]{10})", reporter):
                    raise ValueError(f"invalid SEC alternate fund receipt for {accession}")
            digests = (receipt["xml_sha256"],)
        normalized_pin = receipt["normalized_sha256"]
        if (normalized_pin != audit["filings"][accession]
                or any(not DIGEST.fullmatch(pin) for pin in (normalized_pin, *digests))):
            raise ValueError(f"SEC XML or normalized source pin differs for {accession}")
        if receipt["report_date"] != audit["period"]:
            raise ValueError(f"SEC XML receipt belongs to another period for {accession}")

        positions = {}
        for ordinal, cusip, shares, usd in receipt["verified_positions"]:
            if type(ordinal) is not int or ordinal < 1 or ordinal in positions:
                raise ValueError(f"invalid or duplicate source ordinal for {accession}")
            positions[ordinal] = ("cusip:" + cusip, Decimal(shares), Decimal(usd))
        proofs[accession] = (lane, reporter, positions)

    counts = Counter()
    for lane, security, reporter, _, _, shares, usd, accession, ordinal, _, source in audit["rows"]:
        proof = proofs.get(accession)
        if proof is None:
            raise ValueError(f"missing SEC XML receipt for {accession}")
        expected_lane, expected_reporter, positions = proof
        if (lane, reporter) != (expected_lane, expected_reporter) or positions.get(ordinal) != (
            security, Decimal(shares), Decimal(usd)
        ):
            raise ValueError(f"D1 candidate position differs from SEC XML evidence at {accession}:{ordinal}")
        if not source_matches_accession(source, accession):
            raise ValueError(f"SEC source URL does not match accession at {accession}:{ordinal}")
        counts[lane] += 1
    return {"verified_positions": sum(counts.values()), "by_lane": dict(counts), "coverage": coverage}


def verify_pinned_originals(audit, audit_pin, receipt_pins):
    receipts = [read_audit(Path(path), pin) for path, pin in receipt_pins]
    result = verify_originals(audit, receipts)
    return dict(result, release_id="canonical-" + audit_pin, audit_sha256=audit_pin,
                receipt_sha256={doc["accession"]: pin for doc, (_, pin) in zip(receipts, receipt_pins, strict=True)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    parser.add_argument("audit_sha256")
    parser.add_argument("--receipt", required=True, action="append", nargs=2, metavar=("PATH", "SHA256"))
    args = parser.parse_args()
    try:
        audit = read_audit(args.audit, args.audit_sha256)
        result = verify_pinned_originals(audit, args.audit_sha256, args.receipt)
    except (OSError, ValueError, KeyError, TypeError, InvalidOperation) as exc:
        parser.error(str(exc))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
