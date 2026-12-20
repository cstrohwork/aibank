#!/usr/bin/env python3
"""Generate read-only D1 staging queries and verify their exact results."""

import argparse
from collections import Counter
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


def readback_queries(release, audit, page_size=MAX_PAGE_SIZE):
    if not re.fullmatch(r"canonical-[0-9a-f]{64}", release):
        raise ValueError("expected a canonical staging release ID")
    pages = audit_pages(audit, page_size)
    queries = [
        ("SELECT release_id, status, report_period, published_at, source_database_sha256, audit_sha256 "
         f"FROM ownership_releases WHERE status='active' OR release_id='{release}' "
         "ORDER BY release_id LIMIT 3;"),
    ]
    key = "(lane, accession, source_row)"
    start = ""
    for index, page in enumerate(pages):
        boundary = key_literal(page[-1])
        # Every key belongs to one range. The final range includes keys beyond the audit.
        end = f" AND {key} <= {boundary}" if index < len(pages) - 1 else ""
        queries.append(
            "SELECT " + ", ".join(POSITION_COLUMNS) + " FROM ownership_positions "
            f"WHERE release_id='{release}'{start}{end} "
            f"ORDER BY lane, accession, source_row LIMIT {len(page) + 1};"
        )
        start = f" AND {key} > {boundary}"
    return queries


def signature(row):
    if len(row) != len(POSITION_COLUMNS) or type(row[8]) is not int or row[8] < 1:
        raise ValueError("invalid position row shape")
    if any(not isinstance(value, str) for i, value in enumerate(row) if i != 8):
        raise ValueError("expected text fields, including exact decimal strings")
    shares, value = Decimal(row[5]), Decimal(row[6])
    if not shares.is_finite() or not value.is_finite():
        raise ValueError("non-finite position value")
    return (*row[:5], shares, value, *row[7:])


def verify_readback(audit, pin, expected_active, observed, page_size=MAX_PAGE_SIZE):
    release = "canonical-" + pin
    if not expected_active or expected_active == release:
        raise ValueError("an independent active rollback release ID is required")
    pages = audit_pages(audit, page_size)
    if not isinstance(observed, list) or len(observed) != len(pages) + 1 or any(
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

    for index, (page, result) in enumerate(zip(pages, observed[1:]), start=1):
        expected = Counter(page)
        actual = Counter(signature([row[column] for column in POSITION_COLUMNS]) for row in result["results"])
        if expected != actual:
            raise ValueError(
                f"staged positions differ on page {index}: {sum((expected - actual).values())} missing, "
                f"{sum((actual - expected).values())} unexpected"
            )
    return {"release_id": release, "retained_release_id": expected_active,
            "audit_sha256": pin, "source_database_sha256": audit["manifest_sha256"],
            "retained_audit_sha256": retained["audit_sha256"],
            "retained_source_database_sha256": retained["source_database_sha256"],
            "verified_rows": sum(map(len, pages)), "coverage": audit["coverage"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    parser.add_argument("audit_sha256")
    parser.add_argument("expected_active")
    parser.add_argument("--page-size", type=int, default=MAX_PAGE_SIZE)
    parser.add_argument("--readback", type=Path, help="Ordered results from Wrangler D1 execute --json")
    args = parser.parse_args()
    try:
        audit = read_audit(args.audit, args.audit_sha256)
        if args.readback is None:
            print("\n".join(readback_queries("canonical-" + args.audit_sha256, audit, args.page_size)))
        else:
            receipt = verify_readback(
                audit, args.audit_sha256, args.expected_active, json.loads(args.readback.read_bytes()), args.page_size
            )
            print(json.dumps(receipt, sort_keys=True))
    except (OSError, KeyError, TypeError, ValueError, InvalidOperation) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
