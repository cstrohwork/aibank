#!/usr/bin/env python3
"""Reconcile newly archived SEC holdings by the portfolio date in original filings."""

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime
import gzip
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import tarfile
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

from sec_history import POSITION_FORMS, documents, report_date


REPORT_FIELDS = {
    "firm": {"reportcalendarorquarter", "periodofreport"},
    "fund": {"reppddate", "reportdate", "reportingperiod"},
}


def header_value(header, pattern):
    values = re.findall(pattern, header, re.MULTILINE)
    return values[0].decode("ascii") if len(values) == 1 else None


def portfolio_date_or_none(value):
    try:
        return report_date(value) if value is not None else None
    except ValueError:
        return None


def inspect_original(record, raw):
    if len(raw) != record["raw_bytes"] or sha256(raw).hexdigest() != record["sha256"]:
        raise ValueError(f"original submission does not match ledger for {record['accession']}")
    header = re.split(rb"<DOCUMENT>", raw, maxsplit=1, flags=re.IGNORECASE)[0]
    accession = header_value(header, rb"^ACCESSION NUMBER:[ \t]*(\S+)")
    form = header_value(header, rb"^CONFORMED SUBMISSION TYPE:[ \t]*(\S+)")
    if (accession, form) != (record["accession"], record["form"]):
        raise ValueError(f"original accession or form differs for {record['accession']}")
    family = "firm" if form.startswith("13F-") else "fund"
    period = header_value(header, rb"^CONFORMED PERIOD OF REPORT:[ \t]*(\d{8})\b")
    filed = header_value(header, rb"^FILED AS OF DATE:[ \t]*(\d{8})\b")
    accepted = header_value(header, rb"<ACCEPTANCE-DATETIME>(\d{14})\b")
    filed = date.fromisoformat(filed).isoformat() if filed is not None else None
    period = portfolio_date_or_none(period)
    if accepted is not None:
        accepted = datetime.strptime(accepted, "%Y%m%d%H%M%S").replace(
            tzinfo=ZoneInfo("America/New_York")
        ).isoformat()
    primary_documents = 0
    periods = []
    for kind, xml in documents(raw):
        if kind != form:
            continue
        primary_documents += 1
        try:
            tree = ElementTree.fromstring(xml)
        except ElementTree.ParseError:
            periods.append(None)
            continue
        declared = [
            node.text.strip() for node in tree.iter()
            if (
                node.tag.rsplit("}", 1)[-1].lower() in REPORT_FIELDS[family]
                and node.text and node.text.strip()
            )
        ]
        periods.extend(portfolio_date_or_none(value) for value in declared or [None])
    periods = list(dict.fromkeys(periods))
    verified_period = (
        primary_documents == 1 and period is not None and periods == [period]
        and (filed is None or period <= filed)
    )
    return {
        "form": form,
        "family": family,
        "portfolio_date": period if verified_period else None,
        "portfolio_date_header": period,
        "portfolio_dates_xml": periods,
        "public_filing_date": filed,
        "ledger_filing_date": record["filing_date"],
        "accepted_at": accepted,
        "normalized_state": (
            "pointer_present" if record.get("normalized_files") else
            "error" if record.get("normalization_error") else "pointer_absent"
        ),
        "source": record["source"],
        "source_sha256": record["sha256"],
        "shard_sha256": record["release_asset_sha256"],
    }


def archived(ledger):
    return {accession for accession, row in ledger.items() if row["status"] == "archived"}


def reconcile(before, after, shards, start, priority_dates):
    old = archived(before)
    new = archived(after)
    if old - new:
        raise ValueError("archive ledger lost previously archived accessions")
    additions = new - old
    grouped = defaultdict(list)
    for accession in sorted(additions):
        row = after[accession]
        if row["form"] in POSITION_FORMS:
            if accession != row["accession"]:
                raise ValueError(f"archive key differs from accession {accession}")
            grouped[row["release_asset_sha256"]].append(row)
    results = {}
    for expected, group in sorted(grouped.items()):
        path = shards[expected]
        with path.open("rb") as stream:
            actual = file_digest(stream, "sha256").hexdigest()
        if actual != expected:
            raise ValueError(f"shard digest differs for {path.name}")
        with tarfile.open(path, "r:") as artifact:
            for record in group:
                member = artifact.getmember(record["raw_file"])
                if not member.isfile() or member.size != record["archive_bytes"]:
                    raise ValueError(f"archive member does not match ledger for {record['accession']}")
                with artifact.extractfile(member) as original, gzip.GzipFile(fileobj=original) as source:
                    raw = source.read(record["raw_bytes"] + 1)
                results[record["accession"]] = inspect_original(record, raw)

    summary = Counter()
    for row in results.values():
        portfolio = row["portfolio_date"]
        if portfolio is None:
            scope = "unresolved_portfolio_date"
        elif portfolio in priority_dates:
            scope = "priority_portfolio_date"
        elif portfolio >= start:
            scope = "other_in_scope_portfolio_date"
        else:
            scope = "deferred_older_portfolio_date"
        row["scope"] = scope
        summary[scope, portfolio or "", row["family"], row["normalized_state"]] += 1
    return {
        "archived_before": len(old),
        "archived_after": len(new),
        "new_archived": len(additions),
        "new_position_forms": len(results),
        "portfolio_floor": start,
        "priority_dates": sorted(priority_dates),
        "summary": [
            {"scope": scope, "portfolio_date": day or None, "family": family, "normalized_state": norm, "filings": count}
            for (scope, day, family, norm), count in sorted(summary.items())
        ],
        "accessions": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("shards", type=Path, nargs="+")
    parser.add_argument("--from-portfolio-date", required=True, type=date.fromisoformat)
    parser.add_argument("--portfolio-date", action="append", default=[], type=date.fromisoformat)
    args = parser.parse_args()
    if any(period < args.from_portfolio_date for period in args.portfolio_date):
        parser.error("priority portfolio dates must fall within the portfolio floor")
    payloads = [path.read_bytes() for path in (args.before, args.after)]
    shards = {}
    for path in args.shards:
        with path.open("rb") as stream:
            shards[file_digest(stream, "sha256").hexdigest()] = path
    result = reconcile(*(json.loads(gzip.decompress(data)) for data in payloads), shards,
                       args.from_portfolio_date.isoformat(), {day.isoformat() for day in args.portfolio_date})
    result["ledger_sha256"] = dict(zip(("before", "after"), (sha256(data).hexdigest() for data in payloads)))
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
