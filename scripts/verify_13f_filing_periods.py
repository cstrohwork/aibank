#!/usr/bin/env python3
"""Reconcile a filer's archived 13F catalogue window with SEC report periods."""

import argparse
from datetime import date
import gzip
import hashlib
import json
from pathlib import Path
import re


FORMS = {"13F-HR", "13F-HR/A"}
ACCESSION = re.compile(r"[0-9]{10}-[0-9]{2}-[0-9]{6}")


def read_pinned_json(path, digest):
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != digest:
        raise ValueError(f"checksum differs for {path.name}")
    if path.suffix == ".gz":
        payload = gzip.decompress(payload)
    return json.loads(payload)


def reconcile_periods(catalogue, submissions, *, cik, period, start, end):
    if not re.fullmatch(r"[0-9]{1,10}", cik) or not int(cik) or start > end:
        raise ValueError("expected a valid filer CIK and filing date window")
    cik = cik.zfill(10)
    if str(submissions["cik"]).zfill(10) != cik:
        raise ValueError("SEC submissions belong to a different filer")
    recent = submissions["filings"]["recent"]
    filing_dates = [date.fromisoformat(value) for value in recent["filingDate"]]
    if not filing_dates or min(filing_dates) > start:
        raise ValueError("SEC recent submissions do not cover the start of the filing window")

    expected = {}
    for record in catalogue:
        form = record["form"]
        if form not in FORMS or str(record["cik"]).zfill(10) != cik:
            continue
        filed = date.fromisoformat(record["filing_date"])
        if start <= filed <= end:
            accession = record["accession"]
            if not ACCESSION.fullmatch(accession) or accession in expected:
                raise ValueError("invalid or duplicate catalogue accession")
            expected[accession] = (form, filed)

    official = {}
    for accession, form, filed, report_date in zip(
        recent["accessionNumber"], recent["form"], filing_dates, recent["reportDate"], strict=True
    ):
        if form in FORMS and start <= filed <= end:
            if not ACCESSION.fullmatch(accession) or accession in official:
                raise ValueError("invalid or duplicate SEC accession")
            if not report_date:
                raise ValueError(f"SEC report period is missing for {accession}")
            official[accession] = (form, filed, date.fromisoformat(report_date))
    if not official or expected.keys() != official.keys():
        missing = sorted(official.keys() - expected.keys())
        unverified = sorted(expected.keys() - official.keys())
        raise ValueError(f"13F accession sets differ. Missing from catalogue: {missing}. Unverified by SEC: {unverified}.")

    target, other = [], []
    for accession, (form, filed, reported) in sorted(official.items()):
        if (form, filed) != expected[accession]:
            raise ValueError(f"filing date or form differs for {accession}")
        record = {"accession": accession, "form": form, "filing_date": filed.isoformat(),
                  "report_date": reported.isoformat()}
        (target if reported == period else other).append(record)
    return {"cik": cik, "report_period": period.isoformat(), "filed_from": start.isoformat(),
            "filed_through": end.isoformat(), "verified_filings": len(official),
            "target_period": target, "other_periods": other}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalogue", type=Path)
    parser.add_argument("catalogue_sha256")
    parser.add_argument("submissions", type=Path)
    parser.add_argument("submissions_sha256")
    parser.add_argument("--cik", required=True)
    parser.add_argument("--period", required=True, type=date.fromisoformat)
    parser.add_argument("--filed-from", required=True, type=date.fromisoformat)
    parser.add_argument("--filed-through", required=True, type=date.fromisoformat)
    args = parser.parse_args()
    try:
        receipt = reconcile_periods(
            read_pinned_json(args.catalogue, args.catalogue_sha256),
            read_pinned_json(args.submissions, args.submissions_sha256),
            cik=args.cik, period=args.period, start=args.filed_from, end=args.filed_through,
        )
    except (OSError, TypeError, KeyError, ValueError) as exc:
        parser.error(str(exc))
    receipt.update(catalogue_sha256=args.catalogue_sha256, submissions_sha256=args.submissions_sha256)
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
