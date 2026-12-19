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


def read_audit(path, pin):
    payload = path.read_bytes()
    if not re.fullmatch(r"[0-9a-f]{64}", pin) or hashlib.sha256(payload).hexdigest() != pin:
        raise ValueError("ownership audit checksum differs")
    return json.loads(payload)


def readback_queries(release):
    if not re.fullmatch(r"canonical-[0-9a-f]{64}", release):
        raise ValueError("expected a canonical staging release ID")
    return [
        ("SELECT release_id, status, report_period, published_at FROM ownership_releases "
         f"WHERE status='active' OR release_id='{release}' ORDER BY release_id;"),
        ("SELECT " + ", ".join(POSITION_COLUMNS) + " FROM ownership_positions "
         f"WHERE release_id='{release}' ORDER BY lane, security_id, accession, source_row;"),
    ]


def signature(row):
    if len(row) != len(POSITION_COLUMNS) or type(row[8]) is not int or row[8] < 1:
        raise ValueError("invalid position row shape")
    if any(not isinstance(value, str) for i, value in enumerate(row) if i != 8):
        raise ValueError("expected text fields, including exact decimal strings")
    shares, value = Decimal(row[5]), Decimal(row[6])
    if not shares.is_finite() or not value.is_finite():
        raise ValueError("non-finite position value")
    return (*row[:5], shares, value, *row[7:])


def verify_readback(audit, pin, expected_active, observed):
    release = "canonical-" + pin
    if not expected_active or expected_active == release:
        raise ValueError("an independent active rollback release ID is required")
    if not isinstance(observed, list) or len(observed) != 2 or any(
        not isinstance(item, dict) or item.get("success") is not True
        or not isinstance(item.get("results"), list)
        or any(not isinstance(row, dict) for row in item["results"])
        for item in observed
    ):
        raise ValueError("expected two successful D1 readback results")
    releases, positions = (item["results"] for item in observed)

    active = [item.get("release_id") for item in releases if item.get("status") == "active"]
    if active != [expected_active]:
        raise ValueError("active release does not match the reviewed rollback pin")
    staged = [item for item in releases if item.get("release_id") == release]
    if len(releases) != 2 or staged != [{
        "release_id": release, "status": "staged",
        "report_period": audit["period"], "published_at": audit["release_date"],
    }]:
        raise ValueError("staged release metadata does not match the audit")

    expected = Counter(signature(row) for row in audit["rows"])
    actual = Counter(signature([row[column] for column in POSITION_COLUMNS]) for row in positions)
    if not expected or expected != actual:
        raise ValueError(
            f"staged positions differ: {sum((expected - actual).values())} missing, "
            f"{sum((actual - expected).values())} unexpected"
        )
    return {"release_id": release, "retained_release_id": expected_active,
            "audit_sha256": pin, "verified_rows": len(positions), "coverage": audit["coverage"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    parser.add_argument("audit_sha256")
    parser.add_argument("expected_active")
    parser.add_argument("--readback", type=Path, help="Wrangler D1 execute --json output")
    args = parser.parse_args()
    try:
        audit = read_audit(args.audit, args.audit_sha256)
        if args.readback is None:
            print("\n".join(readback_queries("canonical-" + args.audit_sha256)))
        else:
            receipt = verify_readback(
                audit, args.audit_sha256, args.expected_active, json.loads(args.readback.read_bytes())
            )
            print(json.dumps(receipt, sort_keys=True))
    except (OSError, KeyError, TypeError, ValueError, InvalidOperation) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
