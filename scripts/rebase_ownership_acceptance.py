#!/usr/bin/env python3
"""Revalidate saved acceptance evidence against a newer pinned ownership archive."""

import argparse
from collections import Counter
from datetime import date
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

from recover_ownership_acceptance import (
    ACCESSION, DATA, LEDGER, REVISION, git_blob_reader, pinned_inventory, read_prior_receipt,
)

SHA256 = re.compile(r"[0-9a-f]{64}")
FORM_FAMILY = {"13F-HR": "firm", "13F-HR/A": "firm", "NPORT-P": "fund", "NPORT-P/A": "fund"}


def collect_evidence(receipt_inputs, period):
    """Preserve exact origin receipts and reject conflicting accession evidence."""
    origins, statuses, evidence = {}, {}, {}
    for path, digest in receipt_inputs:
        if not SHA256.fullmatch(digest):
            raise ValueError("a full receipt SHA-256 is required")
        receipt = read_prior_receipt(path, digest)
        if (receipt["schema_version"] != 1 or receipt["portfolio_date"] != period
                or not REVISION.fullmatch(receipt["source_revision"])
                or not REVISION.fullmatch(receipt["normalized_tree"])
                or not SHA256.fullmatch(receipt["ledger_sha256"])):
            raise ValueError("prior evidence has a different portfolio date or invalid source pin")
        origins[digest] = {k: receipt[k] for k in ("source_revision", "normalized_tree", "ledger_sha256")}
        declared_shards = set(receipt["raw_shard_sha256"])
        for status in ("recovered", "held"):
            for accession, row in sorted(receipt[status].items()):
                if (not ACCESSION.fullmatch(accession) or FORM_FAMILY.get(row["form"]) != row["family"]
                        or not SHA256.fullmatch(row["source_sha256"])
                        or not SHA256.fullmatch(row["shard_sha256"]) or row["shard_sha256"] not in declared_shards):
                    raise ValueError(f"invalid accession provenance in prior receipt: {accession}")
                if accession in evidence and (row != evidence[accession] or status != statuses[accession]):
                    raise ValueError(f"conflicting prior receipt evidence: {accession}")
                evidence[accession], statuses[accession] = row, status
    if not evidence:
        raise ValueError("no saved accession evidence to revalidate")
    return origins, statuses, evidence


def target_paths(ledger, objects, evidence, statuses):
    paths = {}
    for accession, row in evidence.items():
        entry = ledger.get(accession, {})
        if (entry.get("status") != "archived" or entry.get("accession") != accession
                or entry.get("form") != row["form"] or entry.get("source") != row["source"]
                or entry.get("sha256") != row["source_sha256"]
                or entry.get("release_asset_sha256") != row["shard_sha256"]):
            raise ValueError(f"target raw provenance changed: {accession}")
        if statuses[accession] == "held":
            continue
        lane = "13f" if row["family"] == "firm" else "funds"
        relative = f"history/normalized/{lane}/{accession}.json.gz"
        if entry.get("normalized_files") != [relative] or DATA + relative not in objects:
            raise ValueError(f"target normalized archive pointer changed: {accession}")
        paths[accession] = DATA + relative
    return paths


def rebase(repo, revision, period, receipt_inputs, *, plan=False):
    period = period.isoformat()
    origins, statuses, evidence = collect_evidence(receipt_inputs, period)
    tree, objects = pinned_inventory(repo, revision, git_objects=True)
    with git_blob_reader(repo, objects) as read:
        ledger_bytes = read(LEDGER)
        ledger = json.loads(gzip.decompress(ledger_bytes))
        paths = target_paths(ledger, objects, evidence, statuses)
        pins = {"schema_version": 1, "source_revision": revision, "normalized_tree": tree,
                "ledger_sha256": sha256(ledger_bytes).hexdigest(), "portfolio_date": period}
        if plan:
            return {**pins, "normalized_paths": len(paths),
                    "required_blobs": sorted({objects[path] for path in paths.values()})}
        for accession, path in sorted(paths.items()):
            content = gzip.decompress(read(path))
            row = evidence[accession]
            if sha256(content).hexdigest() != row["normalized_sha256"]:
                raise ValueError(f"target normalized filing bytes changed: {accession}")
            doc = json.loads(content)
            if ((doc["accession"], doc["form"], doc["source"], doc["report_date"], doc["filing_date"])
                    != (accession, row["form"], row["source"], period, row["normalized_filing_date"])
                    or len(doc["holdings"]) != row["source_position_count"]):
                raise ValueError(f"target normalized filing metadata differs: {accession}")
    recovered = {a: evidence[a] for a in sorted(evidence) if statuses[a] == "recovered"}
    held = {a: evidence[a] for a in sorted(evidence) if statuses[a] == "held"}
    counts = Counter((row["family"], statuses[accession]) for accession, row in evidence.items())
    return {**pins, "rebased_from": origins,
            "raw_shard_sha256": sorted({row["shard_sha256"] for row in evidence.values()}),
            "stage_counts": [{"family": family, "stage": "verified" if status == "recovered" else "held",
                              "filings": n} for (family, status), n in sorted(counts.items())],
            "recovered": recovered, "held": held}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_objects", type=Path)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--portfolio-date", type=date.fromisoformat, required=True)
    parser.add_argument("--receipt", action="append", nargs=2, required=True, metavar=("PATH", "SHA256"))
    parser.add_argument("--plan-git-objects", action="store_true",
                        help="list local Git blobs to prefill before a verified rebase")
    args = parser.parse_args()
    result = rebase(args.source_objects, args.source_revision, args.portfolio_date, args.receipt,
                    plan=args.plan_git_objects)
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
