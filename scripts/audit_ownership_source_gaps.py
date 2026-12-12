#!/usr/bin/env python3
"""Classify ownership checkpoint gaps using checksum-verified archived submissions."""
import argparse
from collections import Counter, defaultdict
from datetime import date
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tarfile
import urllib.error
import xml.etree.ElementTree as ET

from audit_ownership_shadow import FORMS, ROOT, decode_document, read_batch, write_report
from sec_history import documents, field, read_original, report_date


RELEASE_URL = re.compile(
    r"https://github\.com/cstrohwork/aibank/releases/download/sec-history-raw-[0-9-]+/"
    r"sec-[0-9a-f]+\.tar"
)


def gap_inventory(catalogue, archive, start, end):
    catalogued = {row["accession"]: row for row in catalogue}
    counts = Counter()
    selected = defaultdict(list)
    for accession in sorted(catalogued.keys() | archive.keys()):
        cat, arc = catalogued.get(accession), archive.get(accession)
        sources = [row for row in (cat, arc) if row is not None]
        if not any(row["form"] in FORMS and start <= row["filing_date"] < end for row in sources):
            continue
        if arc is None or arc.get("status") != "archived":
            counts["not_archived"] += 1
            continue
        if cat and (cat["filing_date"], cat["form"], cat["cik"]) != (arc["filing_date"], arc["form"], arc["cik"]):
            kind = "metadata_conflict"
        elif not arc.get("normalized_files"):
            kind = "no_normalized_document"
        else:
            continue
        counts[kind] += 1
        selected[arc.get("release_asset_url")].append((kind, cat, arc))
    return counts, selected


def verified_path(row):
    accession, cik, raw_path = row["accession"], row["cik"], row["raw_file"]
    if not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession) or not re.fullmatch(r"[0-9]{10}", cik):
        raise ValueError("invalid accession or registrant")
    if raw_path != f"history/raw/{row['filing_date'][:4]}/{cik}/{accession}.txt.gz":
        raise ValueError("unexpected raw archive member")
    url = row.get("release_asset_url")
    if not re.fullmatch(r"[0-9a-f]{64}", row.get("sha256", "")):
        raise ValueError("invalid raw checksum")
    if url and (not RELEASE_URL.fullmatch(url)
                or not re.fullmatch(r"[0-9a-f]{64}", row.get("release_asset_sha256", ""))):
        raise ValueError("unverified release archive path or checksum")


def raw_filing_dates(raw, row):
    header_end = raw.find(b"</SEC-HEADER>", 0, 1_048_576)
    if header_end == -1:
        raise ValueError("SEC header not found")
    header = raw[:header_end].decode("ascii", errors="replace")

    def exactly_one(pattern):
        values = re.findall(pattern, header, flags=re.MULTILINE)
        if len(values) != 1:
            raise ValueError("missing or ambiguous SEC header field")
        return values[0]

    accession = exactly_one(r"^[ \t]*ACCESSION NUMBER:[ \t]*([0-9-]+)[ \t\r]*$")
    form = exactly_one(r"^[ \t]*CONFORMED SUBMISSION TYPE:[ \t]*([A-Z0-9/-]+)[ \t\r]*$")
    registrants = re.findall(r"^[ \t]*CENTRAL INDEX KEY:[ \t]*([0-9]{10})[ \t\r]*$", header, flags=re.MULTILINE)
    if accession != row["accession"] or form != row["form"] or row["cik"] not in registrants:
        raise ValueError("raw SEC header and archive identifiers disagree")
    filed = exactly_one(r"^[ \t]*FILED AS OF DATE:[ \t]*([0-9]{8})[ \t\r]*$")
    accepted = re.findall(r"^<ACCEPTANCE-DATETIME>([0-9]{14})[ \t\r]*$", header, flags=re.MULTILINE)
    if len(accepted) > 1:
        raise ValueError("ambiguous SEC acceptance timestamp")
    return report_date(filed), report_date(accepted[0][:8]) if accepted else None


def raw_reporting_period(raw, form):
    periods = set()
    for kind, xml in documents(raw):
        if kind != form:
            continue
        node = ET.fromstring(xml)
        if FORMS[form] == "13f":
            period = field(node, "reportCalendarOrQuarter") or field(node, "periodOfReport")
        else:
            period = field(node, "repPdDate") or field(node, "reportDate") or field(node, "reportingPeriod")
        periods.add(report_date(period))
    if len(periods) != 1:
        raise ValueError("missing or ambiguous ownership reporting period")
    return next(iter(periods))


def classify(kind, cat, arc, raw, cutoff):
    filed, accepted = raw_filing_dates(raw, arc)
    report = raw_reporting_period(raw, arc["form"])
    if kind == "metadata_conflict" and (cat["form"], cat["cik"]) != (arc["form"], arc["cik"]):
        classification = "identifier_conflict"
    elif kind == "metadata_conflict":
        if filed == cat["filing_date"]:
            classification = "official_filing_date_matches_catalogue"
        elif filed == arc["filing_date"]:
            classification = "official_filing_date_matches_archive"
        else:
            classification = "official_filing_date_conflicts_with_both"
    elif report < cutoff:
        classification = "reporting_period_before_cutoff"
    else:
        classification = "normalization_gap_in_scope"
    return {
        "accession": arc["accession"], "form": arc["form"], "classification": classification,
        "raw_sha256": arc["sha256"], "release_sha256": arc.get("release_asset_sha256"),
        "official_filing_date": filed, "acceptance_date": accepted, "reporting_period": report,
        "archive_filing_date": arc["filing_date"], "catalogue_filing_date": cat["filing_date"] if cat else None,
    }


def normalized_date_proof(process, ref, source, evidence):
    # The raw archive determines the official filing date. The pre-correction
    # normalized bytes remain pinned independently for any later replay.
    accession, form = source["accession"], source["form"]
    path = f"normalized/{FORMS[form]}/{accession}.json.gz"
    if source.get("normalized_files") != ["history/" + path]:
        raise ValueError("unexpected normalized archive member")
    raw = read_batch(process, ref, ROOT + path)
    doc = decode_document(source, raw)
    if doc["report_date"] != evidence["reporting_period"]:
        raise ValueError("normalized report period differs from original SEC cover")
    return {"normalized_sha256": hashlib.sha256(raw).hexdigest(), "normalized_rows": len(doc["holdings"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--ref", required=True)
    parser.add_argument("--quarter", required=True)
    parser.add_argument("--raw-root", type=Path, required=True, help="existing archive data root")
    parser.add_argument("--holdings-cutoff", type=date.fromisoformat, required=True)
    parser.add_argument("--max-shards", type=int, default=8)
    parser.add_argument("--shard-offset", type=int, default=0)
    args = parser.parse_args()
    if not re.fullmatch(r"[1-9][0-9]{3}Q[1-4]", args.quarter) or args.max_shards < 1 or args.shard_offset < 0:
        parser.error("provide a valid quarter, positive shard limit and nonnegative offset")
    ref = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", args.ref + "^{commit}"], text=True,
    ).strip()
    year, quarter = int(args.quarter[:4]), int(args.quarter[-1])
    start = date(year, quarter * 3 - 2, 1).isoformat()
    end = (date(year, quarter * 3 + 1, 1) if quarter < 4 else date(year + 1, 1, 1)).isoformat()
    with subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as process:
        catalogue = json.loads(read_batch(process, ref, ROOT + f"catalogue/{args.quarter}.json.gz"))
        archive = json.loads(read_batch(process, ref, ROOT + "archive_state.json.gz"))
        process.stdin.close()
        if process.wait() != 0:
            raise OSError("git blob reader failed")
    counts, groups = gap_inventory(catalogue, archive, start, end)
    ordered = sorted(groups, key=lambda url: (
        -sum(kind == "metadata_conflict" for kind, _, _ in groups[url]), -len(groups[url]), url or "",
    ))
    keys = ordered[args.shard_offset:args.shard_offset + args.max_shards]
    findings, errors = [], []
    with subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as process:
        for key in keys:
            for kind, cat, arc in groups[key]:
                try:
                    verified_path(arc)
                    raw = read_original(args.raw_root, arc)
                    evidence = classify(kind, cat, arc, raw, args.holdings_cutoff.isoformat())
                    if evidence["classification"] in {
                        "official_filing_date_matches_catalogue", "official_filing_date_matches_archive",
                    } and arc.get("normalized_files"):
                        evidence.update(normalized_date_proof(process, ref, arc, evidence))
                    findings.append(evidence)
                except (ValueError, KeyError, OSError, EOFError,
                        ET.ParseError, tarfile.TarError) as exc:
                    errors.append({"accession": arc["accession"], "reason": str(exc)})
                    if isinstance(exc, (urllib.error.URLError, TimeoutError, ConnectionError)):
                        # The remaining records share the same unavailable shard.
                        break
        process.stdin.close()
        if process.wait() != 0:
            raise OSError("git blob reader failed")
    write_report(args.report, {
        "source_commit": ref, "quarter": args.quarter, "holdings_cutoff": args.holdings_cutoff.isoformat(),
        "shard_offset": args.shard_offset, "total_shards": len(groups), "inspected_shards": len(keys),
        "checkpoint_gaps": dict(counts), "selected_accessions": sum(len(groups[key]) for key in keys),
        "unresolved_selected": sum(len(groups[key]) for key in keys) - len(findings),
        "results": dict(Counter(row["classification"] for row in findings)),
        "findings": findings, "errors": errors,
    })
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
