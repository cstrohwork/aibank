#!/usr/bin/env python3
"""Verify a scoped N-PORT registrant cohort from SEC receipts and a pinned archive."""

import argparse
from collections import Counter
from datetime import date
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re

from build_identity_master import cusip_valid
from build_reported_ownership_view import format_value
from materialize_ownership_d1 import select_positions
from ownership_store import revision_query
from verify_13f_filing_periods import read_pinned_json
from verify_ownership_d1_readback import (
    MAX_PAGE_SIZE, TICKER_BY_SECURITY, audit_pages, signature, verify_audit_coverage,
)
from verify_ownership_snapshot import open_snapshot_reader


def verify_cohort(db, denominator, receipts, cusips):
    cik = denominator["cik"]
    if denominator["family"] != "fund" or not re.fullmatch(r"[0-9]{10}", cik):
        raise ValueError("expected an N-PORT registrant denominator")
    period, start, end = (date.fromisoformat(denominator[field]) for field in
                          ("report_period", "filed_from", "filed_through"))
    target = denominator["target_period"]
    expected = {row["accession"]: (row["form"], row["filing_date"], row["report_date"]) for row in target}
    if not expected or len(expected) != len(target) or start > end:
        raise ValueError("expected a nonempty denominator with unique accessions and a valid window")
    if not cusips or any(not cusip_valid(cusip) or cusip == "000000000" for cusip in cusips):
        raise ValueError("expected CUSIPs with valid check digits")

    filings = db.execute(f"""
        WITH revisions AS ({revision_query(filed_through=True, family="fund")})
        SELECT f.accession, f.form, f.filing_date, f.report_date, f.reporter_id,
               f.normalized_sha256, f.source_position_count, r.status
        FROM filings f JOIN revisions r USING (accession)
        WHERE f.registrant_id = ? AND f.filing_date BETWEEN ? AND ?
        ORDER BY f.accession
    """, [end, period, period, None, None, "cik:" + cik, start, end]).fetchall()
    observed = {accession: (form, filed.isoformat(), reported.isoformat())
                for accession, form, filed, reported, *_ in filings}
    if observed != expected:
        raise ValueError("pinned archive does not match the denominator accessions and filing metadata")
    proofs = {item["accession"]: item for item in receipts}
    if len(proofs) != len(receipts) or proofs.keys() != expected.keys():
        raise ValueError("one SEC XML receipt per denominator accession is required")

    by_accession = {}
    states = Counter()
    effective_counts = dict.fromkeys(sorted(cusips), 0)
    for accession, _, _, _, reporter, normalized, source_count, status in filings:
        proof = proofs[accession]
        identity = "series:" + proof["series_id"] if "series_id" in proof else proof["reporter_id"]
        if (identity, proof["normalized_sha256"], proof["report_date"], proof["filing_position_count"]) != (
            reporter, normalized, period.isoformat(), source_count
        ) or not re.fullmatch(r"[0-9a-f]{64}", proof["xml_sha256"]):
            raise ValueError(f"SEC receipt provenance differs for {accession}")

        positions = db.execute("""
            SELECT source_row, reported_cusip, quantity, value_usd
            FROM fund_holdings
            WHERE accession = ? AND security_id IN (SELECT unnest(?))
                AND asset_category = 'EC' AND quantity_unit = 'NS'
            ORDER BY source_row
        """, [accession, ["cusip:" + cusip for cusip in sorted(cusips)]]).fetchall()
        scoped = [(ordinal, cusip, Decimal(shares), Decimal(value))
                  for ordinal, cusip, shares, value in proof["verified_positions"]]
        counts = dict.fromkeys(effective_counts, 0)
        for _, cusip, _, _ in positions:
            counts[cusip] += 1
        if positions != scoped or counts != proof["scoped_position_counts"]:
            raise ValueError(f"SEC scoped positions differ for {accession}")
        if status == "effective":
            outcome = "effective_with_positions" if positions else "effective_with_verified_zero"
            for cusip, count in counts.items():
                effective_counts[cusip] += count
        else:
            outcome = status
        states[outcome] += 1
        by_accession[accession] = {"reporter_id": reporter, "outcome": outcome, "positions_by_cusip": counts}

    return {"cik": cik, "report_period": period.isoformat(), "filed_from": start.isoformat(),
            "filed_through": end.isoformat(), "verified_accessions": len(expected), "outcomes": dict(states),
            "effective_positions_by_cusip": effective_counts, "by_accession": by_accession}


def verify_release_rows(db, cohort, cusips, audit, manifest_pin):
    audit_pages(audit, MAX_PAGE_SIZE)
    coverage = verify_audit_coverage(audit)
    if (audit["manifest_sha256"], audit["period"], audit.get("filed_through", audit["release_date"])) != (
        manifest_pin, cohort["report_period"], cohort["filed_through"]
    ):
        raise ValueError("D1 audit and verified cohort must use the same snapshot, period and filing cutoff")
    securities = sorted("cusip:" + cusip for cusip in cusips)
    if {f"fund:{TICKER_BY_SECURITY.get(security)}" for security in securities} != {
        scope for scope in coverage if scope.startswith("fund:")
    }:
        raise ValueError("D1 audit and verified cohort have different fund security scopes")

    accessions = sorted(cohort["by_accession"])
    scoped_source_count = sum(cohort["effective_positions_by_cusip"].values())
    positions, _ = select_positions(
        db, "fund", date.fromisoformat(cohort["report_period"]), securities, scoped_source_count,
        filed_through=date.fromisoformat(cohort["filed_through"]), fund_accessions=accessions,
    )
    expected = Counter()
    for security, reporter, name, period, quantity, usd, accession, ordinal, filed, url, source_hash in positions:
        if audit["filings"].get(accession) != source_hash:
            raise ValueError(f"D1 audit source digest differs for cohort accession {accession}")
        expected[signature(["fund", security, reporter, name, period.isoformat(), format_value(quantity),
                            format_value(usd), accession, ordinal, filed.isoformat(), url])] += 1

    observed = Counter(signature(row) for row in audit["rows"] if row[7] in cohort["by_accession"])
    if expected != observed:
        raise ValueError(f"D1 audit cohort positions differ: {sum((expected - observed).values())} missing, "
                         f"{sum((observed - expected).values())} unexpected")
    return sum(expected.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("manifest_sha256")
    parser.add_argument("denominator", type=Path)
    parser.add_argument("denominator_sha256")
    parser.add_argument("--receipt", required=True, action="append", nargs=2, metavar=("PATH", "SHA256"))
    parser.add_argument("--cusip", required=True, action="append")
    parser.add_argument("--release-audit", nargs=2, metavar=("PATH", "SHA256"),
                        help="verify the cohort's complete eligible row set in a pinned D1 release audit")
    args = parser.parse_args()
    try:
        denominator = read_pinned_json(args.denominator, args.denominator_sha256)
        receipts = [read_pinned_json(Path(path), pin) for path, pin in args.receipt]
        with open_snapshot_reader(args.snapshot, args.manifest_sha256) as db:
            cusips = set(args.cusip)
            result = verify_cohort(db, denominator, receipts, cusips)
            if args.release_audit:
                audit_path, audit_pin = args.release_audit
                audit = read_pinned_json(Path(audit_path), audit_pin)
                result["verified_release_rows"] = verify_release_rows(db, result, cusips, audit, args.manifest_sha256)
                result["release_audit_sha256"] = audit_pin
    except (OSError, ValueError, KeyError, TypeError, InvalidOperation) as error:
        parser.error(str(error))
    result.update(manifest_sha256=args.manifest_sha256, denominator_sha256=args.denominator_sha256,
                  receipt_sha256={doc["accession"]: pin for doc, (_, pin) in zip(receipts, args.receipt, strict=True)})
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
