#!/usr/bin/env python3
"""Reconcile D1 ownership releases or compare disclosed amounts across periods."""

import argparse
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, Inexact, InvalidOperation, localcontext
import json
from pathlib import Path

from verify_ownership_d1_readback import (
    MAX_PAGE_SIZE, POSITION_COLUMNS, audit_pages, position_key, read_audit, verify_audit_coverage,
)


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


def reporter_groups(positions):
    groups = defaultdict(dict)
    for key, row in positions.items():
        groups[(row[0], row[1], row[2])][key] = row
    return groups


def reporter_totals(positions):
    return (sum((row[5] for row in positions.values()), Decimal(0)),
            sum((row[6] for row in positions.values()), Decimal(0)))


def reported_amounts(totals):
    return dict(zip(("shares", "value_usd"), (format(value, "f") for value in totals), strict=True))


def reporter_changes(baseline, candidate, *, across_periods=False):
    prior, new = reporter_groups(baseline), reporter_groups(candidate)
    results = []
    # Canonical rows have at most 38 digits. Leave room to sum many rows and
    # reject an inexact result if an external audit exceeds that envelope.
    with localcontext() as context:
        context.prec = 60
        context.traps[Inexact] = True
        for lane, security, reporter in sorted(prior.keys() | new.keys()):
            key = lane, security, reporter
            before, after = prior.get(key, {}), new.get(key, {})
            if before == after:
                continue
            prior_totals, new_totals = reporter_totals(before), reporter_totals(after)
            if not before:
                outcome = "coverage_added"
            elif not after:
                outcome = "coverage_removed"
            elif prior_totals != new_totals:
                outcome = "reported_totals_changed"
            else:
                outcome = "reported_totals_unchanged" if across_periods else "source_rows_changed"
            delta = None
            if before and after:
                delta = reported_amounts(tuple(right - left for left, right in zip(prior_totals, new_totals)))
            change = {
                "lane": lane, "security_id": security, "reporter_id": reporter, "outcome": outcome,
                "before": reported_amounts(prior_totals) if before else None,
                "after": reported_amounts(new_totals) if after else None,
                "delta": delta,
            }
            if across_periods:
                change["before_accessions"] = sorted({row[7] for row in before.values()})
                change["after_accessions"] = sorted({row[7] for row in after.values()})
            results.append(change)
    return results


def compare_audits(before, after):
    if before["period"] != after["period"]:
        raise ValueError("release reconciliation requires the same reporting period")
    baseline, candidate = inventory(before), inventory(after)
    prior_groups, new_groups = group(baseline), group(candidate)
    return {
        "period": before["period"],
        "reporter_position_changes": reporter_changes(baseline, candidate),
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


def compare_periods(before, after):
    if date.fromisoformat(before["period"]) >= date.fromisoformat(after["period"]):
        raise ValueError("period comparison requires an earlier baseline reporting period")
    before_coverage, after_coverage = verify_audit_coverage(before), verify_audit_coverage(after)
    if before_coverage.keys() != after_coverage.keys():
        raise ValueError("period comparison requires matching declared issuer and lane scopes")
    baseline, candidate = inventory(before), inventory(after)
    return {
        "before_period": before["period"], "after_period": after["period"],
        "before_coverage": before_coverage, "after_coverage": after_coverage,
        "reporter_position_changes": reporter_changes(baseline, candidate, across_periods=True),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("before_sha256")
    parser.add_argument("after", type=Path)
    parser.add_argument("after_sha256")
    parser.add_argument("--across-periods", action="store_true",
                        help="compare disclosed reporter amounts for matching scopes in two reporting periods")
    args = parser.parse_args()
    compare = compare_periods if args.across_periods else compare_audits
    try:
        result = compare(
            read_audit(args.before, args.before_sha256), read_audit(args.after, args.after_sha256)
        )
    except (OSError, KeyError, TypeError, ValueError, InvalidOperation, Inexact) as error:
        parser.error(str(error))
    result.update(before_audit_sha256=args.before_sha256, after_audit_sha256=args.after_sha256)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
