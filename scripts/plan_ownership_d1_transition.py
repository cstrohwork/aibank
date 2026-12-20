#!/usr/bin/env python3
"""Build guarded D1 batch plans from a verified ownership readback receipt."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re


@dataclass(frozen=True)
class ReleasePin:
    release_id: str
    audit_sha256: str
    source_database_sha256: str
    rows: int

    def bind(self, status):
        return [self.release_id, status, self.audit_sha256, self.source_database_sha256]


def require(condition, params, failure):
    # A failed guard must raise inside the batch so D1 rolls back prior writes.
    return {
        "sql": f"SELECT CASE WHEN {condition} THEN 1 ELSE json('{failure}') END AS verified",
        "params": params,
    }


def transition(source, target, target_status):
    release_check = """EXISTS (SELECT 1 FROM ownership_releases
        WHERE release_id=? AND status=? AND audit_sha256=? AND source_database_sha256=?)"""
    states = "(SELECT count(*) FROM ownership_releases WHERE status='active') = 1"
    states += " AND " + release_check + " AND " + release_check
    before = states + """
        AND (SELECT count(*) FROM ownership_positions WHERE release_id=?) = ?
        AND (SELECT count(*) FROM ownership_positions WHERE release_id=?) = ?
    """
    return [
        require(before, [*source.bind("active"), *target.bind(target_status),
                         source.release_id, source.rows, target.release_id, target.rows],
                "ownership transition precondition failed"),
        {"sql": "UPDATE ownership_releases SET status='retired' WHERE release_id=? AND status='active'",
         "params": [source.release_id]},
        {"sql": "UPDATE ownership_releases SET status='active' WHERE release_id=? AND status=?",
         "params": [target.release_id, target_status]},
        require(states, [*target.bind("active"), *source.bind("retired")],
                "ownership transition postcondition failed"),
    ]


def plan_transitions(receipt, retained_rows):
    pin = receipt["audit_sha256"]
    candidate = receipt["release_id"]
    retained = receipt["retained_release_id"]
    new_rows = receipt["verified_rows"]
    if not re.fullmatch(r"[0-9a-f]{64}", pin) or candidate != "canonical-" + pin:
        raise ValueError("expected a verified canonical release receipt")
    if not re.fullmatch(r"[a-z0-9-]{1,128}", retained) or retained == candidate:
        raise ValueError("expected a distinct retained release")
    if any(type(count) is not int or count < 1 for count in (retained_rows, new_rows)):
        raise ValueError("both release row counts must be positive integers")
    candidate_pin = ReleasePin(candidate, pin, receipt["source_database_sha256"], new_rows)
    retained_pin = ReleasePin(retained, receipt["retained_audit_sha256"],
                              receipt["retained_source_database_sha256"], retained_rows)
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
        "activate": transition(retained_pin, candidate_pin, "staged"),
        "rollback": transition(candidate_pin, retained_pin, "retired"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("readback_receipt", type=Path)
    parser.add_argument("--retained-rows", type=int, required=True,
                        help="independently verified position count of the active release")
    args = parser.parse_args()
    try:
        plan = plan_transitions(json.loads(args.readback_receipt.read_bytes()), args.retained_rows)
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(plan, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
