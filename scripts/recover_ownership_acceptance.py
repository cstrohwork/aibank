#!/usr/bin/env python3
"""Recover immutable SEC filing-date evidence from existing raw archive shards."""

import argparse
from collections import Counter
from datetime import date, datetime
import gzip
from hashlib import file_digest, sha1, sha256
import json
from pathlib import Path
import re
import subprocess

from reconcile_ownership_archive_dates import reconcile
from sec_history import POSITION_FORMS


DATA = "CapitalSignal/data/"
NORMALIZED = DATA + "history/normalized"
LEDGER = DATA + "history/archive_state.json.gz"
ACCESSION = re.compile(r"[0-9]{10}-[0-9]{2}-[0-9]{6}")
REVISION = re.compile(r"[0-9a-f]{40}")


def git(checkout, *args):
    return subprocess.check_output(["git", "-C", str(checkout), *args])


def pinned_inventory(checkout, revision):
    if not REVISION.fullmatch(revision) or git(checkout, "rev-parse", "HEAD").decode().strip() != revision:
        raise ValueError("source checkout HEAD differs from the expected full Git revision")
    if Path(git(checkout, "rev-parse", "--show-toplevel").decode().strip()) != checkout.resolve():
        raise ValueError("source checkout must be the Git worktree root")
    tree = git(checkout, "rev-parse", f"HEAD:{NORMALIZED}").decode().strip()
    blobs = {}
    listing = git(checkout, "ls-tree", "-r", "-z", "HEAD", "--", LEDGER, NORMALIZED)
    for entry in listing.split(b"\0"):
        if entry:
            details, path = entry.split(b"\t", 1)
            mode, kind, oid = details.decode().split()
            if mode == "100644" and kind == "blob":
                blobs[path.decode()] = oid
    return tree, blobs


def pinned_bytes(checkout, blobs, relative):
    path = checkout / relative
    if relative not in blobs or path.is_symlink() or not path.resolve().is_relative_to(checkout.resolve()):
        raise ValueError(f"missing or unsafe pinned source path: {relative}")
    payload = path.read_bytes()
    git_blob = sha1(f"blob {len(payload)}\0".encode() + payload, usedforsecurity=False)
    if git_blob.hexdigest() != blobs[relative]:
        raise ValueError(f"source blob differs from the pinned Git object: {relative}")
    return payload


def recover(checkout, revision, period, shard_paths):
    source_tree, blobs = pinned_inventory(checkout, revision)
    payload = pinned_bytes(checkout, blobs, LEDGER)
    ledger = json.loads(gzip.decompress(payload))
    shards = {}
    for path in shard_paths:
        with path.open("rb") as source:
            shard_id = file_digest(source, "sha256").hexdigest()
        shards[shard_id] = path

    referenced = {entry.get("release_asset_sha256") for entry in ledger.values() if entry["status"] == "archived"}
    if unknown := shards.keys() - referenced:
        raise ValueError(f"raw shards do not match the pinned ledger: {', '.join(sorted(unknown))}")

    candidates, normalized, stages = {}, {}, Counter()
    period_text = period.isoformat()
    for accession, record in sorted(ledger.items()):
        form = record["form"]
        if (record["status"] != "archived" or record.get("release_asset_sha256") not in shards
                or form not in POSITION_FORMS):
            continue
        if accession != record["accession"] or not ACCESSION.fullmatch(accession):
            raise ValueError(f"archive accession mismatch: {accession}")
        family = "firm" if form.startswith("13F") else "fund"
        directory = "13f" if family == "firm" else "funds"
        stages[family, "archive_position_filings"] += 1
        pointers = record.get("normalized_files")
        if not pointers:
            stages[family, "no_normalized_pointer"] += 1
            continue
        expected = f"history/normalized/{directory}/{accession}.json.gz"
        if pointers != [expected]:
            raise ValueError(f"unexpected normalized archive pointer: {accession}")
        raw = gzip.decompress(pinned_bytes(checkout, blobs, DATA + expected))
        document = json.loads(raw)
        if (document["accession"], document["form"], document["source"]) != (accession, form, record["source"]):
            raise ValueError(f"normalized filing identity differs from the ledger: {accession}")
        if document["report_date"] != period_text:
            stages[family, "other_normalized_period"] += 1
            continue
        if document.get("accepted_at") is not None:
            stages[family, "acceptance_already_present"] += 1
            continue
        candidates[accession] = record
        normalized[accession] = {
            "normalized_filing_date": document["filing_date"],
            "normalized_sha256": sha256(raw).hexdigest(),
            "source_position_count": len(document["holdings"]),
        }
        stages[family, "missing_acceptance_candidates"] += 1

    audited = reconcile({}, candidates, shards, period_text, {period_text})["accessions"]
    recovered, holds = {}, {}
    for accession, evidence in sorted(audited.items()):
        family = evidence["family"]
        reasons = []
        if evidence["portfolio_date"] != period_text:
            reasons.append("unverified_or_different_portfolio_date")
        if not evidence["public_filing_date"]:
            reasons.append("missing_official_filing_date")
        if not evidence["accepted_at"]:
            reasons.append("missing_acceptance_timestamp")
        if reasons:
            holds[accession] = dict(evidence, reasons=reasons)
            stages[family, "held"] += 1
            continue
        accepted_day = datetime.fromisoformat(evidence["accepted_at"]).date().isoformat()
        official_day = evidence["public_filing_date"]
        recovered[accession] = dict(evidence, **normalized[accession],
                                    acceptance_date=accepted_day, knowledge_date=max(accepted_day, official_day))
        stages[family, "verified"] += 1
        if accepted_day != official_day:
            direction = "acceptance_day_before_filing_day" if accepted_day < official_day else "acceptance_day_after_filing_day"
            stages[family, direction] += 1
        if normalized[accession]["normalized_filing_date"] != official_day:
            stages[family, "official_date_differs_from_normalized"] += 1

    return {
        "schema_version": 1,
        "source_revision": revision,
        "normalized_tree": source_tree,
        "ledger_sha256": sha256(payload).hexdigest(),
        "portfolio_date": period_text,
        "raw_shard_sha256": sorted(shards),
        "stage_counts": [{"family": lane, "stage": stage, "filings": count}
                         for (lane, stage), count in sorted(stages.items())],
        "recovered": recovered,
        "held": holds,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_checkout", type=Path)
    parser.add_argument("raw_shards", nargs="+", type=Path)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--portfolio-date", required=True, type=date.fromisoformat)
    args = parser.parse_args()
    result = recover(args.source_checkout, args.source_revision, args.portfolio_date, args.raw_shards)
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
