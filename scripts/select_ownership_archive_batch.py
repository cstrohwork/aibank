#!/usr/bin/env python3
"""Plan a bounded ownership archive batch between two pinned intake commits."""

import argparse
from collections import Counter
from datetime import date
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess


ARCHIVE_ROOT = "CapitalSignal/data/history/normalized"
ARCHIVE_PATH = re.compile(rf"{ARCHIVE_ROOT}/(13f|funds)/([0-9]{{10}}-[0-9]{{2}}-[0-9]{{6}})\.json\.gz")
COMMIT = re.compile(r"[0-9a-f]{40}")
FORMS = {"13f": {"13F-HR", "13F-HR/A"}, "funds": {"NPORT-P", "NPORT-P/A"}}


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout


def archive_metadata(repo, commit, path, match):
    family, accession = match.groups()
    raw = gzip.decompress(git(repo, "show", f"{commit}:{path}"))
    doc = json.loads(raw)
    if (doc["accession"] != accession or doc["form"] not in FORMS[family]
            or not isinstance(doc["holdings"], list)):
        raise ValueError(f"path, filing form or holdings differ for {path}")
    return {
        "path": path, "accession": accession, "form": doc["form"],
        "report_period": date.fromisoformat(doc["report_date"]).isoformat(),
        "filing_date": date.fromisoformat(doc["filing_date"]).isoformat(),
        "source_rows": len(doc["holdings"]), "normalized_sha256": sha256(raw).hexdigest(),
    }


def select_batch(repo, baseline, head, period, filed_through, max_filings):
    if not COMMIT.fullmatch(baseline) or not COMMIT.fullmatch(head):
        raise ValueError("expected full source commit IDs")
    if type(max_filings) is not int or max_filings < 1:
        raise ValueError("max filings must be a positive integer")
    if type(period) is not date or type(filed_through) is not date or filed_through < period:
        raise ValueError("filing cutoff must be on or after the reporting period")
    git(repo, "merge-base", "--is-ancestor", baseline, head)
    changes = git(repo, "diff", "--name-status", "--no-renames", "-z", baseline, head,
                  "--", ARCHIVE_ROOT).decode().split("\0")[:-1]
    selected = {}
    deferred = []
    excluded = Counter()
    for status, path in zip(changes[::2], changes[1::2], strict=True):
        match = ARCHIVE_PATH.fullmatch(path)
        if match is None:
            continue
        if status not in {"A", "M", "D"}:
            raise ValueError(f"unsupported normalized archive transition for {path}: {status}")
        versions = [archive_metadata(repo, c, path, match) for c in
                    ({"A": (head,), "M": (baseline, head), "D": (baseline,)}[status])]
        if not any(row["report_period"] == period.isoformat() for row in versions):
            excluded["other_period"] += 1
            continue
        if status != "A":
            raise ValueError(f"review changed or removed current-period archive before continuing: {path}")
        row = versions[0]
        if row["filing_date"] > filed_through.isoformat():
            deferred.append(row)
            continue
        if row["accession"] in selected:
            raise ValueError(f"duplicate normalized accession in the batch: {row['accession']}")
        selected[row["accession"]] = row
        if len(selected) > max_filings:
            raise ValueError("batch exceeds filing budget; use a smaller intake commit range")
    return {
        "baseline_commit": baseline, "source_commit": head, "report_period": period.isoformat(),
        "filed_through": filed_through.isoformat(), "selected": list(selected.values()),
        "deferred_after_cutoff": deferred, "excluded": dict(excluded),
        "next_baseline_commit": None if deferred else head,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline")
    parser.add_argument("head")
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--period", type=date.fromisoformat, required=True)
    parser.add_argument("--filed-through", type=date.fromisoformat, required=True)
    parser.add_argument("--max-filings", type=int, required=True)
    args = parser.parse_args()
    try:
        receipt = select_batch(args.repo, args.baseline, args.head, args.period, args.filed_through,
                               args.max_filings)
    except subprocess.CalledProcessError as error:
        parser.error(f"unable to read the pinned ancestor range: {error.stderr.decode(errors='replace').strip()}")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
