#!/usr/bin/env python3
"""Compare the pinned ownership pilot with the normalized source and candidate projection."""
import argparse
from datetime import date
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import subprocess

from ownership_change_pages import change_files, verify_change_pages
from ownership_store import open_store
from stage_ownership_product import ISSUERS, allocation_groups, build_fund_payload, build_payload, validate_checkpoint


def verify_ranked_pages(directory, candidate, page_size, candidate_sha256):
    index = json.loads((directory / "index.json").read_bytes())
    metadata = (candidate["ticker"], candidate["period"], candidate["source_commit"], candidate_sha256)
    lane = candidate.get("lane", "firm")
    total_field = "eligible_funds" if lane == "fund" else "eligible_managers"
    coverage = candidate["coverage"] if lane == "fund" else None
    if (index["ticker"], index["report_date"], index["source_commit"], index["candidate_sha256"]) != metadata:
        raise ValueError("ranked page index identifies a different ownership checkpoint")
    if (
        index["page_size"] != page_size or index[total_field] != candidate[total_field]
        or index.get("lane", "firm") != lane or index.get("coverage") != coverage
    ):
        raise ValueError("ranked page index has a different page size or coverage")
    declared = index["pages"]
    all_rows = candidate["positions"]
    names = {f"{i + 1:04}.json" for i in range((len(all_rows) + page_size - 1) // page_size)}
    if set(declared) != names or {path.name for path in directory.iterdir()} != names | {"index.json"}:
        raise ValueError("ranked pages are missing or unexpected")
    for offset in range(0, len(all_rows), page_size):
        number = offset // page_size + 1
        name = f"{number:04}.json"
        payload = (directory / name).read_bytes()
        entry = declared[name]
        if hashlib.sha256(payload).hexdigest() != entry["sha256"]:
            raise ValueError("ranked page checksum differs")
        page = json.loads(payload)
        expected = all_rows[offset:offset + page_size]
        if (
            (page["ticker"], page["report_date"], page["source_commit"], page["candidate_sha256"]) != metadata
            or (page["page"], page["first_rank"], page["last_rank"]) != (number, offset + 1, offset + len(expected))
            or page[total_field] != len(all_rows)
            or page.get("lane", "firm") != lane or page.get("coverage") != coverage
            or entry["rows"] != len(expected)
            or page["positions"] != expected
        ):
            raise ValueError("ranked page does not match the audited projection")


def compare_ticker(db, ticker, pilot, candidate):
    cusip = ISSUERS[ticker][1]
    period = candidate["period"]
    if (pilot["ticker"], pilot["cusip"], pilot["period"]) != (ticker, cusip, period):
        raise ValueError("pilot and candidate identify different coverage")
    staged = {row["manager_cik"]: row for row in candidate["positions"]}
    seen = set()
    results = []
    for pilot_row in pilot["positions"]:
        manager, accession = pilot_row["manager_cik"], pilot_row["accession"]
        if manager in seen or not re.fullmatch(r"[0-9]{10}", manager) or pilot_row["period"] != period:
            raise ValueError("pilot position has a repeated or invalid manager/period")
        seen.add(manager)
        key = ["cusip:" + cusip, "cik:" + manager, period]
        recorded = db.execute("""
            SELECT f.source_url, f.filing_date, s.status, count(*), sum(h.quantity), sum(h.value_usd)
            FROM filings f
            JOIN ownership_revision_status s USING (accession)
            JOIN firm_holdings h USING (accession)
            WHERE h.security_id = ? AND f.reporter_id = ? AND f.report_date = ? AND f.accession = ?
              AND h.quantity_unit = 'SH' AND h.option_side IS NULL
            GROUP BY f.source_url, f.filing_date, s.status
        """, key + [accession]).fetchone()
        effective = db.execute("""
            SELECT count(*), count(DISTINCT accession)
            FROM effective_firm_holdings
            WHERE security_id = ? AND manager_id = ? AND report_date = ?
              AND quantity_unit = 'SH' AND option_side IS NULL
        """, key).fetchone()
        projected = staged.get(manager)
        record = {"manager_cik": manager, "pilot_accession": accession, "effective_lines": effective[0],
                  "effective_accessions": effective[1], "candidate_accession": projected and projected["accession"]}
        if recorded is None:
            record["source_check"] = "pilot_filing_or_position_unavailable"
            record["candidate_treatment"] = "unresolved"
        else:
            url, filed, status, count, shares, value = recorded
            record.update(pilot_source_rows=count, revision_status=status)
            pilot_totals = Decimal(str(pilot_row["shares"])), Decimal(str(pilot_row["value_usd"]))
            provenance_matches = url == pilot_row["source_url"] and filed.isoformat() == pilot_row["filed_at"]
            if not provenance_matches or (shares, value) != pilot_totals:
                record["source_check"] = "pilot_provenance_or_totals_differ"
            else:
                record["source_check"] = "matches_source"
            if projected is not None:
                projected_totals = Decimal(projected["shares"]), Decimal(projected["value_usd"])
                same = projected["accession"] == accession and projected_totals == pilot_totals
                record["candidate_treatment"] = "same_position" if same else "changed_effective_position"
            elif status != "effective":
                record["candidate_treatment"] = status
            elif effective[0] > 1:
                record["candidate_treatment"] = "multiple_effective_lines_excluded"
            else:
                record["candidate_treatment"] = "outside_displayed_projection"
        results.append(record)
    return {"pilot_rows": len(results), "candidate_rows": len(staged), "positions": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("audit", type=Path)
    parser.add_argument("--pilot-ref", required=True)
    parser.add_argument("--period", required=True, type=date.fromisoformat)
    parser.add_argument("--as-of", required=True, type=date.fromisoformat)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--allocation-audit", type=Path)
    parser.add_argument("--allocation-audit-sha256")
    parser.add_argument("--carry-reviewed-allocations", action="store_true")
    parser.add_argument("--ranked-pages", type=Path, help="verify and compare the emitted ranked pages root")
    parser.add_argument("--fund-pages", type=Path, help="verify the separate emitted fund pages root")
    parser.add_argument("--change-pages", type=Path, help="verify the emitted reporting period comparison root")
    parser.add_argument("--prior-period", type=date.fromisoformat)
    args = parser.parse_args()
    if bool(args.change_pages) != bool(args.prior_period):
        parser.error("provide both the change-pages root and its prior reporting period")
    ref = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", args.pilot_ref + "^{commit}"], text=True,
    ).strip()
    audit = json.loads(args.audit.read_bytes())
    if bool(args.allocation_audit) != bool(args.allocation_audit_sha256):
        parser.error("provide both the allocation audit and its SHA-256")
    if args.carry_reviewed_allocations and not args.allocation_audit:
        parser.error("--carry-reviewed-allocations requires a pinned allocation audit")
    groups = None
    if args.allocation_audit:
        groups = allocation_groups(args.allocation_audit.read_bytes(), args.allocation_audit_sha256, audit, args.period,
                                   carry_reviewed=args.carry_reviewed_allocations)
    comparisons = {}
    funds_verified = {}
    changes_verified = {}
    with open_store(args.database, read_only=True) as db:
        validate_checkpoint(db, audit)
        for ticker in ISSUERS:
            pilot = json.loads(subprocess.check_output(
                ["git", "show", f"{ref}:CapitalSignal/ownership/data/{ticker}.json"], stderr=subprocess.PIPE,
            ))
            candidate = build_payload(db, ticker, args.period, args.as_of, args.limit, audit["source_commit"],
                                      groups=groups, collect_all=args.ranked_pages is not None)
            if args.ranked_pages is not None:
                verify_ranked_pages(args.ranked_pages / ticker, candidate, args.limit, audit["database_sha256"])
            if args.fund_pages is not None:
                funds = build_fund_payload(db, ticker, args.period, args.as_of, audit["source_commit"])
                funds["coverage"]["identity_quarantined"] = len(audit.get("identity_quarantine", ()))
                verify_ranked_pages(args.fund_pages / ticker, funds, args.limit, audit["database_sha256"])
                funds_verified[ticker] = {"eligible_funds": funds["eligible_funds"], "coverage": funds["coverage"]}
            if args.change_pages is not None:
                changes_verified[ticker] = {
                    lane: verify_change_pages(
                        args.change_pages / lane / ticker,
                        change_files(db, ticker, ISSUERS[ticker][1], lane, args.period, args.prior_period,
                                     args.limit, audit),
                    )
                    for lane in ("firm", "fund")
                }
            comparisons[ticker] = compare_ticker(db, ticker, pilot, candidate)
    report = {"pilot_commit": ref, "source_commit": audit["source_commit"],
              "candidate_sha256": audit["database_sha256"], "issuers": comparisons}
    if args.fund_pages is not None:
        report["fund_pages_verified"] = funds_verified
    if args.change_pages is not None:
        report["change_pages_verified"] = changes_verified
    print(json.dumps(report, sort_keys=True))
    return int(any(p["source_check"] != "matches_source" or p["candidate_treatment"] != "same_position"
                   for c in comparisons.values() for p in c["positions"]))


if __name__ == "__main__":
    raise SystemExit(main())
