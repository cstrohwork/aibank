#!/usr/bin/env python3
"""Reconcile a filer's 13F or N-PORT catalogue window with SEC report periods."""

import argparse
from collections import Counter
from datetime import date
import gzip
import hashlib
import json
from pathlib import Path
import re


FORMS = {
    "firm": {"13F-HR", "13F-HR/A"},
    "fund": {"NPORT-P", "NPORT-P/A"},
}
NORMALIZED_FOLDERS = {"firm": "13f", "fund": "funds"}
ACCESSION = re.compile(r"[0-9]{10}-[0-9]{2}-[0-9]{6}")


def read_pinned_json(path, digest):
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != digest:
        raise ValueError(f"checksum differs for {path.name}")
    if path.suffix == ".gz":
        payload = gzip.decompress(payload)
    return json.loads(payload)


def reconcile_periods(catalogue, submissions, *, cik, period, start, end, family="firm", archive_state=None):
    if family not in FORMS:
        raise ValueError("expected a firm or fund filing family")
    forms = FORMS[family]
    if not re.fullmatch(r"[0-9]{1,10}", cik) or not int(cik) or start > end:
        raise ValueError("expected a valid filer CIK and filing date window")
    cik = cik.zfill(10)
    if str(submissions["cik"]).zfill(10) != cik:
        raise ValueError("SEC submissions belong to a different filer")
    recent = submissions["filings"]["recent"]
    filing_dates = [date.fromisoformat(value) for value in recent["filingDate"]]
    if not filing_dates or min(filing_dates) > start:
        raise ValueError("SEC recent submissions do not cover the start of the filing window")

    discovery = window_accessions(catalogue, cik, forms, start, end)
    expected = discovery.copy()
    archive_only = set()
    if archive_state is not None:
        durable = window_accessions(
            (record for record in archive_state.values() if record["status"] == "archived"),
            cik, forms, start, end,
        )
        for accession, metadata in durable.items():
            if accession in discovery and metadata != discovery[accession]:
                raise ValueError(f"archive and catalogue metadata differ for {accession}")
            if accession not in discovery:
                archive_only.add(accession)
                expected[accession] = metadata

    official = {}
    for accession, form, filed, report_date in zip(
        recent["accessionNumber"], recent["form"], filing_dates, recent["reportDate"], strict=True
    ):
        if form in forms and start <= filed <= end:
            if not ACCESSION.fullmatch(accession) or accession in official:
                raise ValueError("invalid or duplicate SEC accession")
            if not report_date:
                raise ValueError(f"SEC report period is missing for {accession}")
            official[accession] = (form, filed, date.fromisoformat(report_date))
    if not official or expected.keys() != official.keys():
        missing = sorted(official.keys() - expected.keys())
        unverified = sorted(expected.keys() - official.keys())
        raise ValueError(f"{family} accession sets differ. Missing from catalogue and archive: {missing}. "
                         f"Unverified by SEC: {unverified}.")

    target, other = [], []
    for accession, (form, filed, reported) in sorted(official.items()):
        if (form, filed) != expected[accession]:
            raise ValueError(f"filing date or form differs for {accession}")
        record = {"accession": accession, "form": form, "filing_date": filed.isoformat(),
                  "report_date": reported.isoformat()}
        (target if reported == period else other).append(record)
    receipt = {"cik": cik, "report_period": period.isoformat(), "filed_from": start.isoformat(),
               "filed_through": end.isoformat(), "verified_filings": len(official),
               "target_period": target, "other_periods": other}
    if family != "firm":
        receipt["family"] = family
    if archive_state is not None:
        receipt["discovery_catalogue_filings"] = len(discovery)
        receipt["archive_only_accessions"] = sorted(archive_only)
        by_accession = {record["accession"]: archive_stage(record, archive_state, cik, family) for record in target}
        counts = Counter(by_accession.values())
        receipt["target_archive_coverage"] = {
            "denominator": len(target),
            "normalized_recorded": counts["normalized_recorded"],
            "archived_without_normalized_file": counts["archived_without_normalized_file"],
            "not_archived": counts["not_archived"],
            "by_accession": by_accession,
        }
    return receipt


def window_accessions(catalogue, cik, forms, start, end):
    expected = {}
    for record in catalogue:
        form = record["form"]
        if form not in forms or str(record["cik"]).zfill(10) != cik:
            continue
        filed = date.fromisoformat(record["filing_date"])
        if start <= filed <= end:
            accession = record["accession"]
            if not ACCESSION.fullmatch(accession) or accession in expected:
                raise ValueError("invalid or duplicate catalogue accession")
            expected[accession] = (form, filed)

    return expected


def archive_stage(record, archive_state, cik, family):
    accession = record["accession"]
    archived = archive_state.get(accession)
    if archived is None:
        return "not_archived"
    if (archived["accession"], str(archived["cik"]).zfill(10), archived["form"], archived["filing_date"]) != (
            accession, cik, record["form"], record["filing_date"]):
        raise ValueError(f"archive metadata differs for {accession}")
    files = archived.get("normalized_files") or []
    if archived["status"] != "archived" and not files:
        return "not_archived"
    if not files:
        return "archived_without_normalized_file"
    expected_path = f"history/normalized/{NORMALIZED_FOLDERS[family]}/{accession}.json.gz"
    if archived["status"] != "archived" or files != [expected_path]:
        raise ValueError(f"archive status or normalized path differs for {accession}")
    return "normalized_recorded"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalogue", type=Path)
    parser.add_argument("catalogue_sha256")
    parser.add_argument("submissions", type=Path)
    parser.add_argument("submissions_sha256")
    parser.add_argument("--cik", required=True)
    parser.add_argument("--family", choices=FORMS, default="firm")
    parser.add_argument("--archive-state", nargs=2, metavar=("PATH", "SHA256"),
                        help="compare the verified denominator with checksum-pinned intake status")
    parser.add_argument("--period", required=True, type=date.fromisoformat)
    parser.add_argument("--filed-from", required=True, type=date.fromisoformat)
    parser.add_argument("--filed-through", required=True, type=date.fromisoformat)
    args = parser.parse_args()
    try:
        archive_state = None
        if args.archive_state:
            archive_path, archive_pin = args.archive_state
            archive_state = read_pinned_json(Path(archive_path), archive_pin)
            if not isinstance(archive_state, dict):
                raise ValueError("expected archive state keyed by accession")
        receipt = reconcile_periods(
            read_pinned_json(args.catalogue, args.catalogue_sha256),
            read_pinned_json(args.submissions, args.submissions_sha256),
            cik=args.cik, period=args.period, start=args.filed_from, end=args.filed_through,
            family=args.family, archive_state=archive_state,
        )
    except (OSError, TypeError, KeyError, ValueError) as exc:
        parser.error(str(exc))
    receipt.update(catalogue_sha256=args.catalogue_sha256, submissions_sha256=args.submissions_sha256)
    if args.archive_state:
        receipt["archive_state_sha256"] = archive_pin
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
