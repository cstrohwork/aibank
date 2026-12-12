#!/usr/bin/env python3
"""Recover prior-quarter amendment lineage for a pinned ownership shadow."""
import argparse
from collections import Counter, defaultdict
from datetime import date
import gzip
import json
from pathlib import Path
import re
import subprocess
from time import perf_counter

from duckdb import ConstraintException, ConversionException

from audit_ownership_shadow import ROOT, FORMS, decode_document, read_batch, reconcile, write_report
from ownership_store import cik_id, fund_identity, open_store


def missing_chains(db, start, end):
    targets = defaultdict(set)
    rows = db.execute("""
        SELECT DISTINCT f.family, f.registrant_id, f.reporter_id, f.report_date
        FROM ownership_revision_status s JOIN filings f USING (accession)
        WHERE f.filing_date >= ? AND f.filing_date < ? AND s.status = 'missing_baseline'
    """, [start, end]).fetchall()
    for family, registrant, reporter, period in rows:
        targets[family, registrant].add((reporter, period.isoformat()))
    return targets


def prior_sources(archive, targets, start):
    earliest = {key: min(period for _, period in groups) for key, groups in targets.items()}
    earlier = []
    for accession, source in archive.items():
        form = source["form"]
        if form not in FORMS or source.get("status") != "archived":
            continue
        family = "firm" if FORMS[form] == "13f" else "fund"
        registrant = cik_id(source["cik"])
        key = family, registrant
        if key not in earliest or not earliest[key] <= source["filing_date"] < start:
            continue
        if not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession) or accession != source["accession"]:
            raise ValueError("invalid prior accession in archive state")
        path = f"normalized/{FORMS[form]}/{accession}.json.gz"
        if source.get("normalized_files") == ["history/" + path]:
            earlier.append((source, ROOT + path, key))
    return sorted(earlier, key=lambda item: (item[0]["filing_date"], item[0]["accession"]))


def restore(db, process, ref, archive, start, end, apply):
    before = missing_chains(db, start, end)
    candidates = prior_sources(archive, before, start)
    counts = Counter()
    failures = []
    matched_groups = defaultdict(list)
    for source, path, key in candidates:
        family, registrant = key
        try:
            raw = read_batch(process, ref, path)
            doc = decode_document(source, raw)
            period = doc["report_date"]
            if not any(target_period == period for _, target_period in before[key]):
                counts["other_period"] += 1
                continue
            reporter = registrant if family == "firm" else fund_identity(doc, registrant)
            if (reporter, period) not in before[key]:
                counts["other_reporter"] += 1
                continue
            counts["matched_documents"] += 1
            matched_groups[family, reporter, period].append(source["accession"])
            if apply:
                inserted, rows = reconcile(db, source["accession"], source["form"], raw, doc, insert=True)
                counts["inserted"] += int(inserted)
                counts["reconciled_rows"] += rows
        except (ValueError, KeyError, ArithmeticError, EOFError, FileNotFoundError,
                gzip.BadGzipFile, ConstraintException, ConversionException) as exc:
            failures.append({"accession": source["accession"], "reason": str(exc)})
    after = missing_chains(db, start, end)
    # A new earlier filing can supply a baseline but reveal ambiguous ordering.
    # Count as recovered only when the quarter's effective view now admits the chain.
    effective = db.execute("""
        SELECT DISTINCT f.family, f.reporter_id, f.report_date
        FROM ownership_revision_status s JOIN filings f USING (accession)
        WHERE f.filing_date >= ? AND f.filing_date < ? AND s.status = 'effective'
    """, [start, end]).fetchall()
    found = {(family, reporter, period.isoformat()) for family, reporter, period in effective}
    groups_before = {(family, reporter, period)
                     for (family, _), groups in before.items() for reporter, period in groups}
    groups_after = {(family, reporter, period)
                    for (family, _), groups in after.items() for reporter, period in groups}
    recovered = found & groups_before
    changed = groups_before - groups_after - found
    groups = []
    by_family = {"firm": Counter(), "fund": Counter()}
    for key in sorted(groups_before):
        family, reporter, period = key
        matched = matched_groups.get(key, [])
        if key in recovered:
            status = "recovered_effective"
        elif key in changed:
            status = "changed_to_other_status"
        elif not matched:
            status = "no_matching_prior_normalized_filing"
        else:
            status = "still_missing" if apply else "matching_prior_filing_available"
        by_family[family][status] += 1
        groups.append({"family": family, "reporter_id": reporter, "report_date": period,
                       "status": status, "matching_prior_accessions": matched})
    return {
        "missing_chains_before": len(groups_before),
        "candidate_documents": len(candidates),
        "matched_chains": len(matched_groups),
        "missing_chains_after": len(groups_after),
        "recovered_effective_chains": len(recovered),
        "changed_to_other_status": len(changed),
        "chains_by_family": {family: dict(counts) for family, counts in by_family.items()},
        "chains": groups,
        "results": dict(counts),
        "failures": failures,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--ref", required=True)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--apply", action="store_true", help="insert only matching prior documents")
    args = parser.parse_args()
    if not args.database.is_file() or args.start >= args.end:
        parser.error("an existing shadow database and a nonempty filing-date window are required")
    ref = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", args.ref + "^{commit}"], text=True
    ).strip()
    started = perf_counter()
    with subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as process:
        archive = json.loads(read_batch(process, ref, ROOT + "archive_state.json.gz"))
        with open_store(args.database, read_only=not args.apply) as db:
            result = restore(db, process, ref, archive, args.start.isoformat(), args.end.isoformat(), args.apply)
        process.stdin.close()
        if process.wait() != 0:
            raise OSError("git blob reader failed")
    result.update(source_commit=ref, filed_since=args.start.isoformat(),
                  filed_before=args.end.isoformat(), apply=args.apply,
                  elapsed_seconds=round(perf_counter() - started, 3))
    write_report(args.report, result)
    return int(bool(result["failures"]))


if __name__ == "__main__":
    raise SystemExit(main())
