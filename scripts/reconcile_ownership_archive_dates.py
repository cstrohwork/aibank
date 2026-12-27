#!/usr/bin/env python3
"""Reconcile newly archived SEC holdings by the portfolio date in original filings."""

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
import gzip
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import tarfile
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

from sec_history import POSITION_FORMS, documents


REPORT_FIELDS = {
    "firm": {"reportcalendarorquarter", "periodofreport"},
    "fund": {"reppddate", "reportdate", "reportingperiod"},
}
SEC_TIME_ZONE = ZoneInfo("America/New_York")
IMMUTABLE_FIELDS = ("accession", "form", "cik", "source", "sha256", "raw_bytes", "filing_date",
                    "report_date", "portfolio_date")
LOCATION_FIELDS = ("raw_file", "archive_bytes", "release_asset_sha256", "release_asset_url")


def header_value(header, pattern):
    values = re.findall(pattern, header, re.MULTILINE)
    return values[0].decode("ascii") if len(values) == 1 else None


def xml_portfolio_date(node):
    if len(node):
        return None
    value = (node.text or "").strip()
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{8}", value):
            return date.fromisoformat(value).isoformat()
        if re.fullmatch(r"[0-9]{2}(?:-[0-9]{2}-|/[0-9]{2}/)[0-9]{4}", value):
            return datetime.strptime(value.replace("/", "-"), "%m-%d-%Y").date().isoformat()
    except ValueError:
        return None
    return None


def acceptance_instant(value):
    local = datetime.strptime(value, "%Y%m%d%H%M%S")
    if local.strftime("%Y%m%d%H%M%S") != value:
        raise ValueError("invalid SEC acceptance timestamp")
    choices = set()
    for fold in (0, 1):
        candidate = local.replace(tzinfo=SEC_TIME_ZONE, fold=fold)
        utc = candidate.astimezone(timezone.utc)
        if utc.astimezone(SEC_TIME_ZONE).replace(tzinfo=None) == local:
            choices.add(utc)
    if len(choices) != 1:
        raise ValueError("ambiguous SEC acceptance clock time")
    return choices.pop().astimezone(SEC_TIME_ZONE)


def header_date(header, pattern, name, parse, issues, *, required):
    values = {value.strip() for value in re.findall(pattern, header, re.MULTILINE)}
    if not values:
        if required:
            issues.append(f"missing_{name}")
        return None
    if len(values) != 1:
        issues.append(f"ambiguous_{name}")
        return None
    try:
        return parse(values.pop().decode("ascii"))
    except ValueError:
        issues.append(f"invalid_{name}")
        return None


def public_filing_date(value):
    if not re.fullmatch(r"[0-9]{8}", value):
        raise ValueError("invalid official filing date")
    return date.fromisoformat(value)


def check_original(record, raw):
    if len(raw) != record["raw_bytes"] or sha256(raw).hexdigest() != record["sha256"]:
        raise ValueError(f"original submission does not match ledger for {record['accession']}")


def inspect_original(record, raw):
    check_original(record, raw)
    header = re.split(rb"<DOCUMENT>", raw, maxsplit=1, flags=re.IGNORECASE)[0]
    accession = header_value(header, rb"^ACCESSION NUMBER:[ \t]*(\S+)")
    form = header_value(header, rb"^CONFORMED SUBMISSION TYPE:[ \t]*(\S+)")
    if (accession, form) != (record["accession"], record["form"]):
        raise ValueError(f"original accession or form differs for {record['accession']}")
    family = "firm" if form.startswith("13F-") else "fund"
    issues = []
    # Include malformed copies in the cardinality check, even when a valid date is also present.
    header_periods = re.findall(rb"^CONFORMED PERIOD OF REPORT:[ \t]*([^\r\n]*)", header, re.MULTILINE)
    period = None
    if len(header_periods) == 1 and re.fullmatch(rb"[0-9]{8}", header_periods[0].strip()):
        try:
            period = date.fromisoformat(header_periods[0].strip().decode("ascii")).isoformat()
        except ValueError:
            pass
    filed = header_date(header, rb"^FILED AS OF DATE:[ \t]*([^\r\n<]*)", "public_filing_date",
                        public_filing_date, issues, required=True)
    accepted = header_date(header, rb"<ACCEPTANCE-DATETIME>[ \t]*([^\r\n<]*)", "acceptance",
                           acceptance_instant, issues, required=False)
    primary_documents = 0
    repeated_xml_field = False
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
        seen = set()
        declared = []
        for node in tree.iter():
            name = node.tag.rsplit("}", 1)[-1].lower()
            if name in REPORT_FIELDS[family]:
                # Distinct aliases can corroborate the date. A repeated field is ambiguous.
                repeated_xml_field |= name in seen
                seen.add(name)
                declared.append(xml_portfolio_date(node))
        periods.extend(declared or [None])
    periods = list(dict.fromkeys(periods))
    verified_period = primary_documents == 1 and not repeated_xml_field and period is not None and periods == [period]
    if verified_period:
        if filed is not None and filed.isoformat() < period:
            issues.append("public_filing_before_portfolio")
        if accepted is not None and accepted.date().isoformat() < period:
            issues.append("acceptance_before_portfolio")
    filed = filed.isoformat() if filed is not None else None
    acceptance_day = accepted.date().isoformat() if accepted is not None else None
    # Some ledger timestamps are indexed by the acceptance day. The header still owns the filing day.
    if filed is not None and record["filing_date"] not in (None, filed, acceptance_day):
        issues.append("ledger_public_filing_date_differs")
    return {
        "form": form,
        "family": family,
        "portfolio_date": period if verified_period else None,
        "portfolio_date_header": period,
        "portfolio_dates_xml": periods,
        "public_filing_date": filed,
        "ledger_filing_date": record["filing_date"],
        "accepted_at": accepted.isoformat() if accepted is not None else None,
        "chronology_issues": issues,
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


def archived_member(artifact, record):
    member = artifact.getmember(record["raw_file"])
    if not member.isfile() or member.size != record["archive_bytes"]:
        raise ValueError(f"archive member does not match ledger for {record['accession']}")
    with artifact.extractfile(member) as original, gzip.GzipFile(fileobj=original) as source:
        return source.read(record["raw_bytes"] + 1)


def reconcile(before, after, shards, start, priority_dates):
    old = archived(before)
    new = archived(after)
    if old - new:
        raise ValueError("archive ledger lost previously archived accessions")
    additions = new - old
    grouped = defaultdict(list)
    relocations = {}
    for accession in old:
        previous, current = before[accession], after[accession]
        if previous.get("accession") != accession or current.get("accession") != accession:
            raise ValueError(f"archive key differs from accession {accession}")
        fields = [field for field in IMMUTABLE_FIELDS if previous.get(field) != current.get(field)]
        if fields:
            raise ValueError(f"immutable archive metadata differs for {accession}: {', '.join(fields)}")
        if any(previous.get(field) != current.get(field) for field in LOCATION_FIELDS):
            grouped[current["release_asset_sha256"]].append(current)
            relocations[accession] = current["release_asset_sha256"]
    for accession in sorted(additions):
        row = after[accession]
        if row["form"] in POSITION_FORMS:
            if accession != row["accession"]:
                raise ValueError(f"archive key differs from accession {accession}")
            grouped[row["release_asset_sha256"]].append(row)
    results = {}
    for expected, group in sorted(grouped.items()):
        if expected not in shards:
            raise ValueError(f"missing pinned shard for archive verification: {expected}")
        path = shards[expected]
        with path.open("rb") as stream:
            actual = file_digest(stream, "sha256").hexdigest()
        if actual != expected:
            raise ValueError(f"shard digest differs for {path.name}")
        with tarfile.open(path, "r:") as artifact:
            for record in group:
                raw = archived_member(artifact, record)
                if record["accession"] in relocations:
                    check_original(record, raw)
                else:
                    results[record["accession"]] = inspect_original(record, raw)

    summary = Counter()
    for row in results.values():
        portfolio = row["portfolio_date"]
        if portfolio is None:
            scope = "unresolved_portfolio_date"
        elif row["chronology_issues"]:
            scope = "unresolved_filing_chronology"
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
        "verified_archive_relocations": relocations,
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
