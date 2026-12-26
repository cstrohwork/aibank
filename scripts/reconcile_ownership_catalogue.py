#!/usr/bin/env python3
"""Compare cached SEC position-form catalogues to a pinned archive ledger."""

import argparse
from collections import Counter
from datetime import date
import gzip
from hashlib import sha256
import json
from pathlib import Path

from sec_history import POSITION_FORMS


def identity(row):
    return row["form"], row["cik"], row["filing_date"]


def catalogue_entries(catalogues):
    entries = {}
    for catalogue in catalogues:
        for row in catalogue:
            if row["form"] not in POSITION_FORMS:
                continue
            accession = row["accession"]
            if accession in entries and identity(entries[accession]) != identity(row):
                raise ValueError(f"conflicting catalogue identity for {accession}")
            entries[accession] = row
    return entries


def archive_stage(row):
    if row is None:
        return "no_ledger_entry"
    status = row["status"]
    if status in {"failed", "deferred"}:
        return status
    if status != "archived":
        return "other_unarchived"
    if row.get("normalization_error"):
        return "archived_normalization_error"
    if row.get("normalized_files"):
        return "archived_with_normalized_pointer"
    return "archived_without_normalized_pointer"


def reconcile(catalogue, ledger, first, last):
    if first > last:
        raise ValueError("filing-date start is after end")

    counts = Counter()
    mismatches = []
    for accession in sorted(catalogue.keys() | ledger.keys()):
        listed = catalogue.get(accession)
        record = ledger.get(accession)
        row = listed if listed is not None else record
        if all(source is None or source["form"] not in POSITION_FORMS for source in (listed, record)):
            continue
        filing_days = {date.fromisoformat(source["filing_date"]) for source in (listed, record) if source is not None}
        if not any(first <= day <= last for day in filing_days):
            continue
        if record is not None and record["accession"] != accession:
            raise ValueError(f"archive key differs from accession {accession}")
        stage = archive_stage(record)
        if listed is not None and record is not None:
            fields = [key for key in ("form", "cik", "filing_date") if listed[key] != record[key]]
            if fields:
                mismatch = {"accession": accession, "fields": fields}
                if "filing_date" in fields:
                    mismatch.update(catalogue_filing_date=listed["filing_date"], ledger_filing_date=record["filing_date"])
                mismatches.append(mismatch)
            if any(key in fields for key in ("form", "cik")):
                stage = "archive_identity_conflict"
            elif "filing_date" in fields:
                stage = "archive_filing_date_conflict"
        source = "catalogue" if listed is not None else "ledger_only"
        month = next(iter(filing_days)).isoformat()[:7] if len(filing_days) == 1 else ""
        counts[month, row["form"], source, stage] += 1

    return {
        "scope": "SEC filing dates; archive status and pointers from the ledger",
        "start_filing_date": first.isoformat(),
        "end_filing_date": last.isoformat(),
        "counts": [
            {"filing_month": month or None, "form": form, "membership": source, "stage": stage,
             "accessions": total}
            for (month, form, source, stage), total in sorted(counts.items())
        ],
        "catalogue_ledger_metadata_mismatches": mismatches,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("catalogues", type=Path, nargs="+")
    parser.add_argument("--from-filing-date", required=True, type=date.fromisoformat)
    parser.add_argument("--through-filing-date", required=True, type=date.fromisoformat)
    args = parser.parse_args()

    input_digests = {}

    def payloads(paths):
        for path in paths:
            compressed = path.read_bytes()
            input_digests[str(path)] = sha256(compressed).hexdigest()
            yield json.loads(gzip.decompress(compressed))

    catalogues = catalogue_entries(payloads(args.catalogues))
    ledger = next(payloads([args.ledger]))
    result = reconcile(catalogues, ledger, args.from_filing_date, args.through_filing_date)
    result["inputs_sha256"] = dict(sorted(input_digests.items()))
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
