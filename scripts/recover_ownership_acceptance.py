#!/usr/bin/env python3
"""Recover immutable SEC filing-date evidence from existing raw archive shards."""

import argparse
from collections import Counter
from contextlib import contextmanager, nullcontext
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


def pinned_inventory(checkout, revision, *, git_objects=False):
    if not REVISION.fullmatch(revision):
        raise ValueError("a full lowercase Git commit SHA is required")
    if git_objects:
        resolved = git(checkout, "--no-lazy-fetch", "rev-parse", "--verify", f"{revision}^{{commit}}")
        if resolved.decode().strip() != revision:
            raise ValueError("source revision must name a commit")
    else:
        if git(checkout, "rev-parse", "HEAD").decode().strip() != revision:
            raise ValueError("source checkout HEAD differs from the expected full Git revision")
        if Path(git(checkout, "rev-parse", "--show-toplevel").decode().strip()) != checkout.resolve():
            raise ValueError("source checkout must be the Git worktree root")
    tree = git(checkout, "--no-lazy-fetch", "rev-parse", f"{revision}:{NORMALIZED}").decode().strip()
    blobs = {}
    listing = git(checkout, "--no-lazy-fetch", "ls-tree", "-r", "-z", revision, "--", LEDGER, NORMALIZED)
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
    return verify_blob(path.read_bytes(), blobs[relative], relative)


def verify_blob(payload, oid, relative):
    git_blob = sha1(f"blob {len(payload)}\0".encode() + payload, usedforsecurity=False)
    if git_blob.hexdigest() != oid:
        raise ValueError(f"source blob differs from the pinned Git object: {relative}")
    return payload


@contextmanager
def git_blob_reader(checkout, blobs):
    """Read only enumerated objects already present in the local Git cache."""
    command = ["git", "-C", str(checkout), "--no-lazy-fetch", "cat-file", "--batch"]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        def read(relative):
            if relative not in blobs:
                raise ValueError(f"missing or unsafe pinned source path: {relative}")
            oid = blobs[relative]
            process.stdin.write(f"{oid}\n".encode())
            process.stdin.flush()
            header = process.stdout.readline().split()
            if len(header) != 3 or header[0] != oid.encode() or header[1] != b"blob":
                raise ValueError(f"pinned Git blob is unavailable locally: {relative} ({oid})")
            size = int(header[2])
            payload = process.stdout.read(size)
            if len(payload) != size or process.stdout.read(1) != b"\n":
                raise ValueError(f"truncated pinned Git blob: {relative}")
            return verify_blob(payload, oid, relative)

        yield read
        process.stdin.close()
        if process.wait() != 0:
            raise ValueError("pinned Git object reader failed")


def verified_shards(ledger, shard_paths):
    shards = {}
    for path in shard_paths:
        with path.open("rb") as source:
            shard_id = file_digest(source, "sha256").hexdigest()
        shards[shard_id] = path

    referenced = {entry.get("release_asset_sha256") for entry in ledger.values() if entry["status"] == "archived"}
    if unknown := shards.keys() - referenced:
        raise ValueError(f"raw shards do not match the pinned ledger: {', '.join(sorted(unknown))}")
    return shards


def selected_archive_entries(ledger, shards):
    for accession, record in sorted(ledger.items()):
        form = record["form"]
        if (record["status"] != "archived" or record.get("release_asset_sha256") not in shards
                or form not in POSITION_FORMS):
            continue
        if accession != record["accession"] or not ACCESSION.fullmatch(accession):
            raise ValueError(f"archive accession mismatch: {accession}")
        family = "firm" if form.startswith("13F") else "fund"
        directory = "13f" if family == "firm" else "funds"
        pointers = record.get("normalized_files")
        if not pointers:
            yield accession, record, family, None
            continue
        expected = f"history/normalized/{directory}/{accession}.json.gz"
        if pointers != [expected]:
            raise ValueError(f"unexpected normalized archive pointer: {accession}")
        yield accession, record, family, DATA + expected


def recover(checkout, revision, period, shard_paths, *, git_objects=False, plan=False):
    source_tree, blobs = pinned_inventory(checkout, revision, git_objects=git_objects or plan)
    reader = git_blob_reader(checkout, blobs) if git_objects or plan else nullcontext(
        lambda relative: pinned_bytes(checkout, blobs, relative)
    )
    with reader as read:
        payload = read(LEDGER)
        ledger = json.loads(gzip.decompress(payload))
        shards = verified_shards(ledger, shard_paths)
        if plan:
            paths = {path for _, _, _, path in selected_archive_entries(ledger, shards) if path}
            if missing := paths - blobs.keys():
                raise ValueError(f"missing pinned normalized archive path: {min(missing)}")
            return {"source_revision": revision, "normalized_tree": source_tree,
                    "ledger_blob": blobs[LEDGER], "ledger_sha256": sha256(payload).hexdigest(),
                    "raw_shard_sha256": sorted(shards), "normalized_paths": len(paths),
                    "required_blobs": sorted({blobs[path] for path in paths})}
        return recover_dates(revision, source_tree, payload, period, ledger, shards, read)


def recover_dates(revision, source_tree, payload, period, ledger, shards, read):
    candidates, normalized, stages = {}, {}, Counter()
    period_text = period.isoformat()
    for accession, record, family, path in selected_archive_entries(ledger, shards):
        stages[family, "archive_position_filings"] += 1
        if path is None:
            stages[family, "no_normalized_pointer"] += 1
            continue
        raw = gzip.decompress(read(path))
        document = json.loads(raw)
        if (document["accession"], document["form"], document["source"]) != (accession, record["form"], record["source"]):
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


def merge_receipts(batch, prior_receipts):
    """Combine disjoint shards at the same pin without double counting a replay."""
    keys = ("schema_version", "source_revision", "normalized_tree", "ledger_sha256", "portfolio_date")
    pins = {key: batch[key] for key in keys}
    accepted_batches, shard_ids, accessions = [], set(), set()
    counts, recovered, held = Counter(), {}, {}
    for receipt in [batch, *prior_receipts]:
        if any(receipt[key] != value for key, value in pins.items()):
            raise ValueError("acceptance receipt source or portfolio pin differs")
        if receipt in accepted_batches:
            continue
        receipt_shards = set(receipt["raw_shard_sha256"])
        if shard_ids & receipt_shards:
            raise ValueError("acceptance receipts overlap raw shards")
        approved, quarantined = receipt["recovered"], receipt["held"]
        receipt_accessions = approved.keys() | quarantined.keys()
        if approved.keys() & quarantined.keys() or accessions & receipt_accessions:
            raise ValueError("acceptance receipts contain conflicting accession dispositions")
        for row in receipt["stage_counts"]:
            counts[row["family"], row["stage"]] += row["filings"]
        accepted_batches.append(receipt)
        shard_ids.update(receipt_shards)
        accessions.update(receipt_accessions)
        recovered.update(approved)
        held.update(quarantined)
    return dict(pins, raw_shard_sha256=sorted(shard_ids), recovered=recovered, held=held,
                stage_counts=[{"family": lane, "stage": stage, "filings": count}
                              for (lane, stage), count in sorted(counts.items())])


def read_prior_receipt(path, expected_sha256):
    data = Path(path).read_bytes()
    if sha256(data).hexdigest() != expected_sha256:
        raise ValueError(f"acceptance receipt digest differs: {path}")
    return json.loads(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_checkout", type=Path, help="pinned worktree or a local Git object cache")
    parser.add_argument("raw_shards", nargs="+", type=Path)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--portfolio-date", required=True, type=date.fromisoformat)
    parser.add_argument("--prior-receipt", action="append", nargs=2, default=[],
                        metavar=("PATH", "SHA256"), help="merge a verified disjoint batch from the same source pin")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--git-objects", action="store_true", help="use local Git objects without a checkout or lazy fetch")
    inputs.add_argument("--plan-git-objects", action="store_true",
                        help="emit exact normalized object IDs for explicitly cached raw shards")
    args = parser.parse_args()
    if args.plan_git_objects and args.prior_receipt:
        parser.error("object planning does not merge receipts")
    prior_receipts = [read_prior_receipt(path, digest) for path, digest in args.prior_receipt]
    result = recover(args.source_checkout, args.source_revision, args.portfolio_date, args.raw_shards,
                     git_objects=args.git_objects, plan=args.plan_git_objects)
    if prior_receipts:
        result = merge_receipts(result, prior_receipts)
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
