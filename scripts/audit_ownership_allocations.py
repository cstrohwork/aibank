#!/usr/bin/env python3
"""Verify scoped 13F manager allocations against archived SEC information tables."""
import argparse
from collections import defaultdict
from datetime import date
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET

from audit_ownership_shadow import ROOT, read_batch, write_report
from audit_ownership_source_gaps import raw_filing_dates, raw_reporting_period, verified_path
from ownership_store import open_store
from sec_history import documents, field, read_original


def effective_lines(db, manager, cusip, period):
    return db.execute("""
        SELECT h.accession, h.source_row, h.quantity, h.value_usd, f.normalized_sha256,
               f.source_url, f.filing_date, e.reported_name
        FROM effective_firm_holdings h JOIN filings f USING (accession)
        LEFT JOIN entity_observations e ON e.accession = h.accession
            AND e.entity_id = h.manager_id AND e.role = '13f_manager'
        WHERE h.manager_id = ? AND h.security_id = ? AND h.report_date = ?
            AND h.quantity_unit = 'SH' AND h.option_side IS NULL
        ORDER BY h.accession, h.source_row
    """, ["cik:" + manager, "cusip:" + cusip, period]).fetchall()


def raw_allocations(raw, cusip):
    allocations = {}
    partitions = set()
    for kind, xml in documents(raw):
        if kind != "INFORMATION TABLE":
            continue
        for line in ET.fromstring(xml):
            if field(line, "cusip") != cusip or field(line, "sshPrnamtType") != "SH" or field(line, "putCall"):
                continue
            discretion = field(line, "investmentDiscretion")
            managers_field = field(line, "otherManager")
            managers = [item.strip() for item in managers_field.split(",")] if managers_field else []
            if discretion not in {"SOLE", "DFND", "OTR"} or any(
                not re.fullmatch(r"[0-9]{1,4}", item) or int(item) == 0 for item in managers
            ):
                raise ValueError("unrecognized SEC allocation fields")
            ids = tuple(sorted(int(item) for item in managers))
            partition = discretion, ids
            if len(ids) != len(set(ids)) or partition in partitions:
                raise ValueError("SEC share lines do not have distinct allocation fields")
            partitions.add(partition)
            position = Decimal(field(line, "sshPrnamt")), Decimal(field(line, "value"))
            if position in allocations:
                raise ValueError("ambiguous matching for identically valued SEC share lines")
            allocations[position] = partition
    return allocations


def attest_group(db, source, raw, cusip, period):
    filed, _ = raw_filing_dates(raw, source)
    if raw_reporting_period(raw, source["form"]) != period or date.fromisoformat(filed) < date(2023, 1, 3):
        raise ValueError("unverified reporting period or pre-dollar 13F value era")
    lines = effective_lines(db, source["cik"], cusip, period)
    allocations = raw_allocations(raw, cusip)
    if len(lines) < 2 or set((r[0], r[5], r[6].isoformat()) for r in lines) != {
        (source["accession"], source["source"], filed),
    } or len(lines) != len(allocations) or {(r[2], r[3]) for r in lines} != allocations.keys():
        raise ValueError("effective share lines differ from original SEC allocation lines")
    return {
        "manager_cik": source["cik"], "cusip": cusip, "accession": source["accession"],
        "normalized_sha256": lines[0][4], "raw_sha256": source["sha256"],
        "lines": [
            {"source_row": r[1], "shares": format(r[2], "f"), "value_usd": format(r[3], "f"),
             "discretion": allocations[(r[2], r[3])][0], "other_manager_ids": allocations[(r[2], r[3])][1]}
            for r in lines
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("comparison", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--raw-root", required=True, type=Path)
    parser.add_argument("--period", required=True, type=date.fromisoformat)
    args = parser.parse_args()
    from ownership_store import candidate_digest
    from stage_ownership_product import ISSUERS

    comparison_raw = args.comparison.read_bytes()
    comparison = json.loads(comparison_raw)
    ref = comparison["source_commit"]
    if not re.fullmatch(r"[0-9a-f]{40}", ref):
        parser.error("comparison must pin an archive commit")
    requests = defaultdict(set)
    for ticker, issuer in comparison["issuers"].items():
        for row in issuer["positions"]:
            if (row["source_check"] == "matches_source"
                    and row["candidate_treatment"] == "multiple_effective_lines_excluded"
                    and row["effective_accessions"] == 1):
                requests[row["pilot_accession"]].add(ISSUERS[ticker][1])
    with subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as process:
        archive = json.loads(read_batch(process, ref, ROOT + "archive_state.json.gz"))
        process.stdin.close()
        if process.wait() != 0:
            raise OSError("git blob reader failed")
    groups = []
    with open_store(args.database, read_only=True) as db:
        if candidate_digest(db) != comparison["candidate_sha256"]:
            raise ValueError("allocation attestation must use the compared database")
        for accession, securities in sorted(requests.items()):
            source = archive[accession]
            verified_path(source)
            raw = read_original(args.raw_root, source)
            for cusip in sorted(securities):
                groups.append(attest_group(db, source, raw, cusip, args.period.isoformat()))
    write_report(args.output, {
        "schema_version": 1, "source_commit": ref, "report_date": args.period.isoformat(),
        "candidate_sha256": comparison["candidate_sha256"],
        "comparison_sha256": hashlib.sha256(comparison_raw).hexdigest(), "groups": groups,
    })


if __name__ == "__main__":
    main()
