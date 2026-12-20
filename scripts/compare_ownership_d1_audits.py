#!/usr/bin/env python3
"""Reconcile two reviewed D1 ownership releases for the same reporting period."""

import argparse
from collections import Counter, defaultdict
from datetime import date
from decimal import InvalidOperation
import json
from pathlib import Path

from verify_ownership_d1_readback import MAX_PAGE_SIZE, POSITION_COLUMNS, audit_pages, position_key, read_audit


def inventory(audit):
    period = date.fromisoformat(audit["period"]).isoformat()
    positions = {}
    for page in audit_pages(audit, MAX_PAGE_SIZE):
        for row in page:
            if row[0] not in {"firm", "fund"} or row[4] != period:
                raise ValueError("audit position lane or reporting period differs")
            positions[position_key(row)] = row
    return positions


def coverage(positions):
    return {
        "rows": len(positions),
        "distinct_reporters": len({row[2] for row in positions.values()}),
        "distinct_filings": len({row[7] for row in positions.values()}),
    }


def changes(before, after):
    shared = before.keys() & after.keys()
    fields = Counter(
        name for key in shared
        for name, old, new in zip(POSITION_COLUMNS, before[key], after[key])
        if old != new
    )
    changed = sum(before[key] != after[key] for key in shared)
    return {
        "before": coverage(before), "after": coverage(after),
        "added": len(after.keys() - before.keys()), "removed": len(before.keys() - after.keys()),
        "changed": changed, "unchanged": len(shared) - changed,
        "changed_fields": dict(fields),
    }


def group(positions):
    groups = defaultdict(dict)
    for key, row in positions.items():
        groups[(row[0], row[1])][key] = row
    return groups


def compare_audits(before, after):
    if before["period"] != after["period"]:
        raise ValueError("release reconciliation requires the same reporting period")
    baseline, candidate = inventory(before), inventory(after)
    prior_groups, new_groups = group(baseline), group(candidate)
    return {
        "period": before["period"],
        "by_lane": {
            lane: changes(
                {key: row for key, row in baseline.items() if key[0] == lane},
                {key: row for key, row in candidate.items() if key[0] == lane},
            )
            for lane in ("firm", "fund")
        },
        "by_security_and_lane": {
            lane + ":" + security: changes(
                prior_groups.get((lane, security), {}), new_groups.get((lane, security), {})
            )
            for lane, security in sorted(prior_groups.keys() | new_groups.keys())
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("before_sha256")
    parser.add_argument("after", type=Path)
    parser.add_argument("after_sha256")
    args = parser.parse_args()
    try:
        result = compare_audits(
            read_audit(args.before, args.before_sha256), read_audit(args.after, args.after_sha256)
        )
    except (OSError, KeyError, TypeError, ValueError, InvalidOperation) as error:
        parser.error(str(error))
    result.update(before_audit_sha256=args.before_sha256, after_audit_sha256=args.after_sha256)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
