#!/usr/bin/env python3
"""Summarize local throughput from paired ownership load and verification reports."""
import argparse
import json
import math
from pathlib import Path


def measure(load, verify):
    fields = (
        "source_commit", "previous_source_commit", "quarter", "audit_scope",
        "sample_per_form", "sample_offset_per_form", "selected", "selected_by_form",
    )
    if any(load.get(field) != verify.get(field) for field in fields):
        raise ValueError("benchmark reports cover different filing selections")
    filings = load["selected"]
    if (load.get("schema_version") != 2 or verify.get("schema_version") != 2
            or filings < 1 or load.get("verify_only") is not False or verify.get("verify_only") is not True
            or load.get("failures") or verify.get("failures")):
        raise ValueError("benchmark requires successful paired load and read-only verification")
    inserted, checked = load["results"], verify["results"]
    if (inserted.get("inserted"), inserted.get("reconciled"),
            checked.get("reconciled"), checked.get("inserted", 0)) != (filings, filings, filings, 0):
        raise ValueError("benchmark load must insert the whole selection and verify must reconcile it without writes")
    position_rows = {}
    for lane, key in (("firm", "13f_rows"), ("fund", "funds_rows")):
        if inserted.get(key, 0) != checked.get(key, 0):
            raise ValueError(f"benchmark position counts differ for {lane}")
        position_rows[lane] = checked.get(key, 0)
    load_seconds, verify_seconds = load["elapsed_seconds"], verify["elapsed_seconds"]
    if not all(math.isfinite(value) and value > 0 for value in (load_seconds, verify_seconds)):
        raise ValueError("benchmark reports require positive elapsed times")
    return {
        "source_commit": load["source_commit"], "previous_source_commit": load.get("previous_source_commit"),
        "quarter": load["quarter"], "filings": filings, "position_rows": position_rows,
        "local_load_seconds": load_seconds, "local_verify_seconds": verify_seconds,
        "local_load_and_verify_seconds_per_filing": round((load_seconds + verify_seconds) / filings, 6),
        "scope": "local load and read-only verification of prefetched normalized filings",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("load_report", type=Path)
    parser.add_argument("verify_report", type=Path)
    args = parser.parse_args()
    result = measure(json.loads(args.load_report.read_bytes()), json.loads(args.verify_report.read_bytes()))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
