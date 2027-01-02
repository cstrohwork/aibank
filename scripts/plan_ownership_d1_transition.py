#!/usr/bin/env python3
"""Build guarded D1 batches after exact staged readback and SEC original verification."""

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import date
from decimal import InvalidOperation
import json
from pathlib import Path
import re

from verify_ownership_d1_originals import verify_pinned_originals
from verify_ownership_d1_readback import (
    MAX_PAGE_SIZE, POSITION_COLUMNS, TICKER_BY_SECURITY, audit_pages, read_audit, verify_audit_coverage,
)


@dataclass(frozen=True)
class ReleasePin:
    release_id: str
    audit_sha256: str
    source_database_sha256: str
    rows: int
    report_period: str | None = None
    published_at: str | None = None

    def check(self, status, *, check_dates):
        sql = """EXISTS (SELECT 1 FROM ownership_releases
            WHERE release_id=? AND status=? AND audit_sha256=? AND source_database_sha256=?"""
        params = [self.release_id, status, self.audit_sha256, self.source_database_sha256]
        if check_dates and self.report_period is not None:
            sql += " AND report_period=?"
            params.append(self.report_period)
        if check_dates and self.published_at is not None:
            sql += " AND published_at=?"
            params.append(self.published_at)
        return sql + ")", params


def require(condition, params, failure):
    # A failed guard must raise inside the batch so D1 rolls back prior writes.
    return {
        "sql": f"SELECT CASE WHEN {condition} THEN 1 ELSE json('{failure}') END AS verified",
        "params": params,
    }


def row_checks(release, rows):
    # Match via the release/lane/accession/ordinal primary key. Values and source
    # metadata are included so that equal row counts cannot hide a changed record.
    columns = " AND ".join(
        f"p.{column} IS json_extract(a.value, '$[{index}]')"
        for index, column in enumerate(POSITION_COLUMNS)
    )
    condition = f"""NOT EXISTS (
        SELECT 1 FROM json_each(?) a WHERE NOT EXISTS (
            SELECT 1 FROM ownership_positions p WHERE p.release_id=? AND {columns}
        )
    )"""
    rows_per_check = 20
    for start in range(0, len(rows), rows_per_check):
        yield require(condition, [json.dumps(rows[start:start + rows_per_check], separators=(",", ":")), release],
                      "ownership position precondition failed")


def transition(source, target, target_status, *, source_rows=(), target_rows=()):
    forward = target_status == "staged"
    if (forward and source.report_period is not None and target.report_period is not None
            and date.fromisoformat(target.report_period) < date.fromisoformat(source.report_period)):
        raise ValueError("candidate report period predates the current release; keep it staged for historical review")
    source_check, source_params = source.check("active", check_dates=forward)
    target_check, target_params = target.check(target_status, check_dates=True)
    sole_active = "(SELECT count(*) FROM ownership_releases WHERE status='active') = 1"
    count_check = " AND (SELECT count(*) FROM ownership_positions WHERE release_id=?) = ?"
    before = " AND ".join((sole_active, source_check, target_check)) + count_check
    params = [*source_params, *target_params, target.release_id, target.rows]
    if forward:
        # Forward activation requires an intact rollback source. During rollback
        # the candidate may have damaged data while its release identity is intact.
        before += count_check
        params.extend((source.release_id, source.rows))
    active_check, active_params = target.check("active", check_dates=True)
    retired_check, retired_params = source.check("retired", check_dates=forward)
    after = " AND ".join((sole_active, active_check, retired_check))
    return [
        require(before, params, "ownership transition precondition failed"),
        *row_checks(source.release_id, source_rows),
        *row_checks(target.release_id, target_rows),
        {"sql": "UPDATE ownership_releases SET status='retired' WHERE release_id=? AND status='active'",
         "params": [source.release_id]},
        {"sql": "UPDATE ownership_releases SET status='active' WHERE release_id=? AND status=?",
         "params": [target.release_id, target_status]},
        require(after, [*active_params, *retired_params], "ownership transition postcondition failed"),
    ]


def plan_transitions(receipt, *, candidate_rows=(), retained_rows=(),
                     candidate_dates=(None, None), retained_dates=(None, None)):
    if receipt.get("phase", "staged") != "staged":
        raise ValueError("a staging readback receipt is required to plan a transition")
    pin = receipt["audit_sha256"]
    candidate = receipt["release_id"]
    retained = receipt["retained_release_id"]
    new_rows = receipt["verified_rows"]
    retained_count = receipt.get("verified_retained_rows")
    if not re.fullmatch(r"[0-9a-f]{64}", pin) or candidate != "canonical-" + pin:
        raise ValueError("expected a verified canonical release receipt")
    if not re.fullmatch(r"[a-z0-9-]{1,128}", retained) or retained == candidate:
        raise ValueError("expected a distinct retained release")
    if any(type(count) is not int or count < 1 for count in (retained_count, new_rows)):
        raise ValueError("exact readback must verify both release row counts")
    candidate_pin = ReleasePin(candidate, pin, receipt["source_database_sha256"], new_rows, *candidate_dates)
    retained_pin = ReleasePin(retained, receipt["retained_audit_sha256"],
                              receipt["retained_source_database_sha256"], retained_count, *retained_dates)
    if any(not re.fullmatch(r"[0-9a-f]{64}", digest) for digest in (
        candidate_pin.source_database_sha256, retained_pin.audit_sha256, retained_pin.source_database_sha256
    )):
        raise ValueError("expected valid snapshot and retained audit digests")
    coverage = receipt["coverage"]
    if (
        not isinstance(coverage, dict)
        or any(type(count) is not int or count < 0 for count in coverage.values())
        or sum(coverage.values()) != new_rows
    ):
        raise ValueError("verified coverage does not match the candidate row count")
    return {
        "audit_sha256": pin,
        "candidate_release_id": candidate,
        "retained_release_id": retained,
        "activate": transition(retained_pin, candidate_pin, "staged",
                               source_rows=retained_rows, target_rows=candidate_rows),
        "rollback": transition(candidate_pin, retained_pin, "retired", target_rows=retained_rows),
    }


def plan_verified_transitions(readback, audit_path, audit_pin, retained_audit_path, retained_audit_pin, receipt_pins,
                              *, reviewed_empty_scopes=()):
    audit = read_audit(audit_path, audit_pin)
    if (
        readback["audit_sha256"] != audit_pin
        or readback["release_id"] != "canonical-" + audit_pin
        or readback["source_database_sha256"] != audit["manifest_sha256"]
        or readback["verified_rows"] != len(audit["rows"])
        or readback["coverage"] != verify_audit_coverage(audit)
    ):
        raise ValueError("readback does not match the reviewed candidate audit")
    if "filed_through" in audit or "known_through" in audit:
        raise ValueError("candidate uses a historical cutoff; keep it staged for historical review")
    if (
        not re.fullmatch(r"[0-9a-f]{64}", retained_audit_pin)
        or readback.get("reviewed_retained_audit_sha256") != retained_audit_pin
    ):
        raise ValueError("readback does not match the reviewed retained audit")

    retained = read_audit(retained_audit_path, retained_audit_pin)
    audit_pages(retained, MAX_PAGE_SIZE)
    if readback["verified_retained_rows"] != len(retained["rows"]):
        raise ValueError("readback row count does not match the reviewed retained audit")
    retained_coverage = Counter(f"{lane}:{TICKER_BY_SECURITY[security]}" for lane, security, *_ in retained["rows"])
    omitted = retained_coverage.keys() - audit["coverage"].keys()
    if omitted:
        raise ValueError("candidate omits active ownership scopes: " + ", ".join(sorted(omitted)))
    emptied = {scope for scope in retained_coverage if audit["coverage"][scope] == 0}
    reviewed = set(reviewed_empty_scopes)
    unexpected = reviewed - emptied
    if unexpected:
        raise ValueError("reviewed scopes are not newly empty: " + ", ".join(sorted(unexpected)))
    unreviewed = emptied - reviewed
    if unreviewed:
        raise ValueError("candidate empties active ownership scopes without review: " + ", ".join(sorted(unreviewed)))
    original_evidence = verify_pinned_originals(audit, audit_pin, receipt_pins)
    plan = plan_transitions(
        readback, candidate_rows=audit["rows"], retained_rows=retained["rows"],
        candidate_dates=(audit["period"], audit["release_date"]),
        retained_dates=(retained["period"], retained.get("release_date")),
    )
    return dict(plan, reviewed_retained_audit_sha256=retained_audit_pin, original_evidence=original_evidence,
                issuer_lane_coverage={"retained": dict(retained_coverage), "candidate": audit["coverage"],
                                      "reviewed_empty_scopes": sorted(reviewed)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("readback_receipt", type=Path)
    parser.add_argument("audit", type=Path)
    parser.add_argument("audit_sha256")
    parser.add_argument("retained_audit", type=Path)
    parser.add_argument("retained_audit_sha256")
    parser.add_argument("--receipt", required=True, action="append", nargs=2, metavar=("PATH", "SHA256"))
    parser.add_argument("--reviewed-empty-scope", action="append", default=[], metavar="LANE:TICKER",
                        help="acknowledge a previously populated scope with a reviewed zero in the candidate")
    args = parser.parse_args()
    try:
        plan = plan_verified_transitions(
            json.loads(args.readback_receipt.read_bytes()), args.audit, args.audit_sha256,
            args.retained_audit, args.retained_audit_sha256, args.receipt,
            reviewed_empty_scopes=args.reviewed_empty_scope,
        )
    except (OSError, KeyError, TypeError, ValueError, InvalidOperation) as error:
        parser.error(str(error))
    print(json.dumps(plan, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
