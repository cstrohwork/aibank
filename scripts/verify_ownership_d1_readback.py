#!/usr/bin/env python3
"""Generate read-only D1 staging queries and verify their exact results."""

import argparse
from collections import Counter
from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re


POSITION_COLUMNS = (
    "lane", "security_id", "reporter_id", "reporter_name", "report_period",
    "shares", "value_usd", "accession", "source_row", "filing_date", "source_url",
)
MAX_PAGE_SIZE = 250
# The reviewed public pilot identity contract. An audit cannot redefine these mappings.
TICKER_BY_SECURITY = {
    "cusip:037833100": "AAPL", "cusip:49271V100": "KDP",
    "cusip:67066G104": "NVDA", "cusip:78409V104": "SPGI",
}
SCOPE_OUTCOMES = {
    "published", "superseded", "missing_baseline", "ambiguous_revision",
    "ineligible_instrument", "ineligible_quantity_or_value", "unverified_provenance",
}


def read_audit(path, pin):
    payload = path.read_bytes()
    if not re.fullmatch(r"[0-9a-f]{64}", pin) or hashlib.sha256(payload).hexdigest() != pin:
        raise ValueError("ownership audit checksum differs")
    return json.loads(payload)


def position_key(row):
    return row[0], row[7], row[8]


def audit_pages(audit, page_size):
    if type(page_size) is not int or not 1 <= page_size <= MAX_PAGE_SIZE:
        raise ValueError(f"readback page size must be between 1 and {MAX_PAGE_SIZE}")
    rows = sorted((signature(row) for row in audit["rows"]), key=position_key)
    keys = {position_key(row) for row in rows}
    if not rows or len(keys) != len(rows):
        raise ValueError("expected nonempty audit with unique position keys")
    return [rows[start:start + page_size] for start in range(0, len(rows), page_size)]


def key_literal(row):
    lane, accession, source_row = position_key(row)
    if lane not in {"firm", "fund"} or not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession):
        raise ValueError("invalid audit position key")
    return f"('{lane}','{accession}',{source_row})"


def readback_queries(release, audit, page_size=MAX_PAGE_SIZE, *, retained=None):
    if not re.fullmatch(r"canonical-[0-9a-f]{64}", release):
        raise ValueError("expected a canonical staging release ID")
    queries = [
        ("SELECT release_id, status, report_period, published_at, source_database_sha256, audit_sha256 "
         f"FROM ownership_releases WHERE status='active' OR release_id='{release}' "
         "ORDER BY release_id LIMIT 3;"),
    ]
    queries.extend(position_queries(release, audit_pages(audit, page_size)))
    if retained is not None:
        retained_id, retained_audit = retained
        if not re.fullmatch(r"[a-z0-9-]{1,128}", retained_id) or retained_id == release:
            raise ValueError("expected a distinct retained release ID")
        queries.extend(position_queries(retained_id, audit_pages(retained_audit, page_size)))
    return queries


def position_queries(release, pages):
    key = "(lane, accession, source_row)"
    start = ""
    for index, page in enumerate(pages):
        boundary = key_literal(page[-1])
        # Every key belongs to one range. The final range includes keys beyond the audit.
        end = f" AND {key} <= {boundary}" if index < len(pages) - 1 else ""
        yield (
            "SELECT release_id, " + ", ".join(POSITION_COLUMNS) + " FROM ownership_positions "
            f"WHERE release_id='{release}'{start}{end} "
            f"ORDER BY lane, accession, source_row LIMIT {len(page) + 1};"
        )
        start = f" AND {key} > {boundary}"


def signature(row):
    if len(row) != len(POSITION_COLUMNS) or type(row[8]) is not int or row[8] < 1:
        raise ValueError("invalid position row shape")
    if any(not isinstance(value, str) for i, value in enumerate(row) if i != 8):
        raise ValueError("expected text fields, including exact decimal strings")
    shares, value = Decimal(row[5]), Decimal(row[6])
    if not shares.is_finite() or not value.is_finite():
        raise ValueError("non-finite position value")
    return (*row[:5], shares, value, *row[7:])


def verify_audit_coverage(audit):
    coverage = audit["coverage"]
    allowed = {f"{lane}:{ticker}" for lane in ("firm", "fund") for ticker in TICKER_BY_SECURITY.values()}
    if (not isinstance(coverage, dict) or not coverage or coverage.keys() - allowed
            or any(type(count) is not int or count < 0 for count in coverage.values())):
        raise ValueError("invalid audit coverage scopes or counts")

    cutoff = None
    if "filed_through" in audit:
        cutoff = date.fromisoformat(audit["filed_through"])
        if not date.fromisoformat(audit["period"]) <= cutoff <= date.fromisoformat(audit["release_date"]):
            raise ValueError("audit filing cutoff is outside the reporting and release dates")

    counts = dict.fromkeys(coverage, 0)
    reporters = {scope: set() for scope in coverage}
    filings = {scope: set() for scope in coverage}
    for row in audit["rows"]:
        lane, security, reporter, _, period, _, _, accession, _, filed, _ = row
        if cutoff is not None and date.fromisoformat(filed) > cutoff:
            raise ValueError("audit position was filed after the cutoff")
        scope = f"{lane}:{TICKER_BY_SECURITY.get(security)}"
        if scope not in counts or period != audit["period"]:
            raise ValueError("audit position is outside the declared coverage scope or period")
        counts[scope] += 1
        reporters[scope].add(reporter)
        filings[scope].add(accession)
    if coverage != counts:
        raise ValueError("audit coverage differs from position counts by issuer and lane")

    if "coverage_detail" in audit:
        expected_detail = {
            scope: {"position_rows": count, "distinct_reporters": len(reporters[scope]),
                    "distinct_filings": len(filings[scope])}
            for scope, count in counts.items()
        }
        detail = audit["coverage_detail"]
        if (not isinstance(detail, dict) or detail != expected_detail
                or any(type(count) is not int for row in detail.values() for count in row.values())):
            raise ValueError("audit reporter or filing coverage differs from positions")

    if "scope_reconciliation" in audit:
        reconciliation = audit["scope_reconciliation"]
        if not isinstance(reconciliation, dict) or reconciliation.keys() != counts.keys():
            raise ValueError("audit reconciliation scopes differ from coverage")
        for scope, outcomes in reconciliation.items():
            if (not isinstance(outcomes, dict) or outcomes.keys() - {"ambiguous_additive_overlap"} != SCOPE_OUTCOMES | {"normalized_rows"}
                    or any(type(count) is not int or count < 0 for count in outcomes.values())
                    or outcomes["published"] != counts[scope]
                    or outcomes["normalized_rows"] != sum(count for key, count in outcomes.items() if key != "normalized_rows")):
                raise ValueError(f"audit reconciliation does not balance for {scope}")
    return counts


def verify_readback(audit, pin, expected_active, observed, page_size=MAX_PAGE_SIZE, *, retained_audit=None):
    release = "canonical-" + pin
    if not expected_active or expected_active == release:
        raise ValueError("an independent active rollback release ID is required")
    pages = audit_pages(audit, page_size)
    retained_pages = audit_pages(retained_audit, page_size) if retained_audit is not None else []
    if not isinstance(observed, list) or len(observed) != len(pages) + len(retained_pages) + 1 or any(
        not isinstance(item, dict) or item.get("success") is not True
        or not isinstance(item.get("results"), list)
        or any(not isinstance(row, dict) for row in item["results"])
        for item in observed
    ):
        raise ValueError("expected one successful D1 metadata result and all ordered position pages")
    releases = observed[0]["results"]

    active = [item for item in releases if item.get("status") == "active"]
    if len(active) != 1 or active[0].get("release_id") != expected_active:
        raise ValueError("active release does not match the reviewed rollback pin")
    retained = active[0]
    if retained_audit is not None and retained.get("report_period") != retained_audit["period"]:
        raise ValueError("active release period does not match the retained audit")
    if any(not re.fullmatch(r"[0-9a-f]{64}", retained.get(field) or "")
           for field in ("source_database_sha256", "audit_sha256")):
        raise ValueError("active release is missing valid snapshot or audit digests")
    staged = [item for item in releases if item.get("release_id") == release]
    if len(releases) != 2 or staged != [{
        "release_id": release, "status": "staged",
        "report_period": audit["period"], "published_at": audit["release_date"],
        "source_database_sha256": audit["manifest_sha256"], "audit_sha256": pin,
    }]:
        raise ValueError("staged release metadata does not match the audit")

    verify_pages("staged", release, pages, observed[1:len(pages) + 1])
    verify_pages("retained", expected_active, retained_pages, observed[len(pages) + 1:])
    coverage = verify_audit_coverage(audit)
    receipt = {"release_id": release, "retained_release_id": expected_active,
               "audit_sha256": pin, "source_database_sha256": audit["manifest_sha256"],
               "retained_audit_sha256": retained["audit_sha256"],
               "retained_source_database_sha256": retained["source_database_sha256"],
               "verified_rows": sum(map(len, pages)), "coverage": coverage}
    if retained_audit is not None:
        receipt["verified_retained_rows"] = sum(map(len, retained_pages))
    return receipt


def verify_pages(label, release, pages, results):
    for index, (page, result) in enumerate(zip(pages, results), start=1):
        if any(row.get("release_id") != release for row in result["results"]):
            raise ValueError(f"{label} readback page {index} belongs to another release")
        expected = Counter(page)
        actual = Counter(signature([row[column] for column in POSITION_COLUMNS]) for row in result["results"])
        if expected != actual:
            raise ValueError(
                f"{label} positions differ on page {index}: {sum((expected - actual).values())} missing, "
                f"{sum((actual - expected).values())} unexpected"
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    parser.add_argument("audit_sha256")
    parser.add_argument("expected_active")
    parser.add_argument("--retained-audit", type=Path, required=True)
    parser.add_argument("--retained-audit-sha256", required=True)
    parser.add_argument("--page-size", type=int, default=MAX_PAGE_SIZE)
    parser.add_argument("--readback", type=Path, help="Ordered results from Wrangler D1 execute --json")
    args = parser.parse_args()
    try:
        audit = read_audit(args.audit, args.audit_sha256)
        retained = read_audit(args.retained_audit, args.retained_audit_sha256)
        if args.readback is None:
            print("\n".join(readback_queries("canonical-" + args.audit_sha256, audit, args.page_size,
                                             retained=(args.expected_active, retained))))
        else:
            receipt = verify_readback(
                audit, args.audit_sha256, args.expected_active, json.loads(args.readback.read_bytes()),
                args.page_size, retained_audit=retained
            )
            receipt["reviewed_retained_audit_sha256"] = args.retained_audit_sha256
            print(json.dumps(receipt, sort_keys=True))
    except (OSError, KeyError, TypeError, ValueError, InvalidOperation) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
