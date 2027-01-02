#!/usr/bin/env python3
"""Generate read-only D1 release queries and independently verify their results."""

import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo


POSITION_COLUMNS = (
    "lane", "security_id", "reporter_id", "reporter_name", "report_period",
    "shares", "value_usd", "accession", "source_row", "filing_date", "source_url",
)
MAX_PAGE_SIZE = 250
UTC_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
PHASE_STATUSES = {"staged": ("staged", "active"),
                  "activated": ("active", "retired"),
                  "rolled-back": ("retired", "active")}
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


def readback_queries(release, audit, page_size=MAX_PAGE_SIZE, *, retained=None, phase="staged"):
    if not re.fullmatch(r"canonical-[0-9a-f]{64}", release):
        raise ValueError("expected a canonical staging release ID")
    if phase not in PHASE_STATUSES or (phase != "staged" and retained is None):
        raise ValueError("post-transition readback requires a reviewed retained release")
    retained_filter = ""
    if retained is not None:
        retained_id, retained_audit = retained
        if not re.fullmatch(r"[a-z0-9-]{1,128}", retained_id) or retained_id == release:
            raise ValueError("expected a distinct retained release ID")
        retained_filter = f" OR release_id='{retained_id}'"
    queries = [
        ("SELECT release_id, status, report_period, published_at, source_database_sha256, audit_sha256 "
         f"FROM ownership_releases WHERE status='active' OR release_id='{release}'{retained_filter} "
         "ORDER BY release_id LIMIT 3;"),
    ]
    if phase != "rolled-back":
        queries.extend(position_queries(release, audit_pages(audit, page_size)))
    if retained is not None:
        queries.extend(position_queries(retained_id, audit_pages(retained_audit, page_size)))
    # Wrangler retrieves the pages in separate calls. Recheck the release state
    # after the final page before issuing a receipt for that phase.
    queries.append(queries[0])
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

    report_period = date.fromisoformat(audit["period"])
    release_date = date.fromisoformat(audit["release_date"]) if "release_date" in audit else None
    if release_date is not None and release_date < report_period:
        raise ValueError("audit release date precedes the reporting period")
    cutoff = None
    modes = audit.keys() & {"filed_through", "known_through"}
    if len(modes) > 1:
        raise ValueError("audit mixes filing-date and knowledge-date cutoffs")
    if modes:
        cutoff = date.fromisoformat(audit[next(iter(modes))])
        if release_date is None or not report_period <= cutoff <= release_date:
            raise ValueError("audit filing cutoff is outside the reporting and release dates")

    evidence_fields = {"accepted_at_epoch_us", "missing_acceptance_source_rows"}
    if "known_through" in modes:
        accepted = audit.get("accepted_at_epoch_us")
        missing = audit.get("missing_acceptance_source_rows")
        if (not isinstance(accepted, dict) or accepted.keys() != {row[7] for row in audit["rows"]}
                or any(type(instant) is not int for instant in accepted.values())):
            raise ValueError("audit acceptance evidence differs from published accessions")
        if (not isinstance(missing, dict) or missing.keys() != coverage.keys()
                or any(type(count) is not int or count < 0 for count in missing.values())):
            raise ValueError("invalid missing acceptance coverage")
        try:
            zone = ZoneInfo("America/New_York")
            if any((UTC_EPOCH + timedelta(microseconds=instant)).astimezone(zone).date() > cutoff
                   for instant in accepted.values()):
                raise ValueError("audit position was accepted after the knowledge cutoff")
        except OverflowError as error:
            raise ValueError("audit acceptance instant is outside the supported range") from error
    elif audit.keys() & evidence_fields:
        raise ValueError("audit acceptance evidence requires a knowledge cutoff")

    counts = dict.fromkeys(coverage, 0)
    reporters = {scope: set() for scope in coverage}
    filings = {scope: set() for scope in coverage}
    for row in audit["rows"]:
        lane, security, reporter, _, period, _, _, accession, _, filed, _ = row
        if cutoff is not None and date.fromisoformat(filed) > cutoff:
            raise ValueError("audit position was filed after the cutoff")
        if cutoff is None and release_date is not None and date.fromisoformat(filed) > release_date:
            raise ValueError("audit position was filed after the release date")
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
        optional = {"ambiguous_additive_overlap", "ambiguous_additive_identity_change",
                    "multiple_same_source_instrument_lines", "unverified_share_class"}
        for scope, outcomes in reconciliation.items():
            if (not isinstance(outcomes, dict) or outcomes.keys() - optional != SCOPE_OUTCOMES | {"normalized_rows"}
                    or any(type(count) is not int or count < 0 for count in outcomes.values())
                    or outcomes["published"] != counts[scope]
                    or outcomes["normalized_rows"] != sum(count for key, count in outcomes.items() if key != "normalized_rows")):
                raise ValueError(f"audit reconciliation does not balance for {scope}")
    return counts


def verify_readback(audit, pin, retained_id, observed, page_size=MAX_PAGE_SIZE, *,
                    retained_audit=None, phase="staged"):
    release = "canonical-" + pin
    if not retained_id or retained_id == release:
        raise ValueError("an independent active rollback release ID is required")
    if phase not in PHASE_STATUSES or (phase != "staged" and retained_audit is None):
        raise ValueError("post-transition readback requires a reviewed retained release")
    candidate_status, retained_status = PHASE_STATUSES[phase]
    active_id = release if phase == "activated" else retained_id
    pages = audit_pages(audit, page_size) if phase != "rolled-back" else []
    retained_pages = audit_pages(retained_audit, page_size) if retained_audit is not None else []
    if not isinstance(observed, list) or len(observed) != len(pages) + len(retained_pages) + 2 or any(
        not isinstance(item, dict) or item.get("success") is not True
        or not isinstance(item.get("results"), list)
        or any(not isinstance(row, dict) for row in item["results"])
        for item in observed
    ):
        raise ValueError("expected successful D1 metadata checks and all ordered position pages")
    releases = observed[0]["results"]
    active = [item for item in releases if item.get("status") == "active"]
    if len(active) != 1 or active[0].get("release_id") != active_id:
        raise ValueError("active release does not match the reviewed phase")
    by_id = {item.get("release_id"): item for item in releases}
    if len(releases) != 2 or by_id.keys() != {release, retained_id}:
        raise ValueError("expected exactly the candidate and retained release metadata")
    retained = by_id[retained_id]
    if retained.get("status") != retained_status:
        raise ValueError("retained release status does not match the reviewed phase")
    if retained_audit is not None:
        if retained.get("report_period") != retained_audit["period"]:
            raise ValueError("retained release period does not match the retained audit")
        if "release_date" in retained_audit and retained.get("published_at") != retained_audit["release_date"]:
            raise ValueError("retained publication date does not match the retained audit")
    if any(not re.fullmatch(r"[0-9a-f]{64}", retained.get(field) or "")
           for field in ("source_database_sha256", "audit_sha256")):
        raise ValueError("active release is missing valid snapshot or audit digests" if retained_status == "active"
                         else "retained release is missing valid snapshot or audit digests")
    expected_candidate = {
        "status": candidate_status, "source_database_sha256": audit["manifest_sha256"], "audit_sha256": pin,
    }
    if phase != "rolled-back":
        expected_candidate.update(report_period=audit["period"], published_at=audit["release_date"])
    if any(by_id[release].get(key) != value for key, value in expected_candidate.items()):
        raise ValueError(f"{candidate_status} release metadata does not match the audit")
    if observed[-1]["results"] != releases:
        raise ValueError("release metadata changed during D1 readback")

    verify_pages(candidate_status, release, pages, observed[1:len(pages) + 1])
    verify_pages("retained", retained_id, retained_pages, observed[len(pages) + 1:-1])
    receipt = {"release_id": release, "retained_release_id": retained_id,
               "audit_sha256": pin, "source_database_sha256": audit["manifest_sha256"],
               "retained_audit_sha256": retained["audit_sha256"],
               "retained_source_database_sha256": retained["source_database_sha256"]}
    if phase != "rolled-back":
        receipt.update(verified_rows=sum(map(len, pages)), coverage=verify_audit_coverage(audit))
    if retained_audit is not None:
        receipt["verified_retained_rows"] = sum(map(len, retained_pages))
    if phase != "staged":
        receipt.update(phase=phase, active_release_id=active_id)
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


def verify_staging_identity(receipt, staged):
    if not isinstance(staged, dict) or staged.get("phase", "staged") != "staged":
        raise ValueError("expected a staging receipt for post-transition verification")
    fields = (
        "release_id", "retained_release_id", "audit_sha256", "source_database_sha256",
        "retained_audit_sha256", "retained_source_database_sha256",
        "reviewed_retained_audit_sha256", "verified_retained_rows",
    )
    if receipt["phase"] == "activated":
        fields += ("verified_rows", "coverage")
    for field in fields:
        if field not in staged or staged[field] != receipt[field]:
            raise ValueError(f"post-transition readback differs from staging receipt: {field}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    parser.add_argument("audit_sha256")
    parser.add_argument("retained_release")
    parser.add_argument("--phase", choices=PHASE_STATUSES, default="staged")
    parser.add_argument("--retained-audit", type=Path, required=True)
    parser.add_argument("--retained-audit-sha256", required=True)
    parser.add_argument("--page-size", type=int, default=MAX_PAGE_SIZE)
    parser.add_argument("--readback", type=Path, help="Ordered results from Wrangler D1 execute --json")
    parser.add_argument("--staging-receipt", nargs=2, metavar=("PATH", "SHA256"),
                        help="required when verifying activated or rolled-back results")
    args = parser.parse_args()
    try:
        audit = read_audit(args.audit, args.audit_sha256)
        retained = read_audit(args.retained_audit, args.retained_audit_sha256)
        if args.readback is None:
            print("\n".join(readback_queries("canonical-" + args.audit_sha256, audit, args.page_size,
                                             retained=(args.retained_release, retained), phase=args.phase)))
        else:
            receipt = verify_readback(
                audit, args.audit_sha256, args.retained_release, json.loads(args.readback.read_bytes()),
                args.page_size, retained_audit=retained, phase=args.phase
            )
            receipt["reviewed_retained_audit_sha256"] = args.retained_audit_sha256
            if args.phase != "staged":
                if args.staging_receipt is None:
                    raise ValueError("post-transition verification requires --staging-receipt PATH SHA256")
                staging_path, staging_pin = args.staging_receipt
                verify_staging_identity(receipt, read_audit(Path(staging_path), staging_pin))
                receipt["staging_receipt_sha256"] = staging_pin
            print(json.dumps(receipt, sort_keys=True))
    except (OSError, KeyError, TypeError, ValueError, InvalidOperation) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
