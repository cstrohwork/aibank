#!/usr/bin/env python3
"""Reconcile a normalized USD 13F archive to pinned SEC cover and information-table XML."""

import argparse
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import gzip
import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree

from build_identity_master import cusip_valid


COVER = {"f": "http://www.sec.gov/edgar/thirteenffiler"}
TABLE = {"t": "http://www.sec.gov/edgar/document/thirteenf/informationtable"}


def parse_xml(payload, tag):
    if b"<!DOCTYPE" in payload:
        raise ValueError("expected SEC XML without a document type")
    root = ElementTree.fromstring(payload)
    if root.tag != tag:
        raise ValueError(f"unexpected SEC XML type: {root.tag}")
    return root


def integer_value(value):
    number = Decimal(str(value))
    if not number.is_finite() or number != number.to_integral_value():
        raise ValueError("expected an exact integer 13F USD or share value")
    return int(number)


def verify_positions(cover_xml, table_xml, doc, cusips, *, expected_cover_delta=0):
    if not cusips or any(not cusip_valid(cusip) or cusip == "000000000" for cusip in cusips):
        raise ValueError("expected selected CUSIPs with valid check digits")
    if doc["value_unit"] != "USD" or date.fromisoformat(doc["report_date"]) < date(2023, 3, 31):
        raise ValueError("this verifier expects a USD-denominated 13F reporting period")
    cover = parse_xml(cover_xml, f"{{{COVER['f']}}}edgarSubmission")
    table = parse_xml(table_xml, f"{{{TABLE['t']}}}informationTable")
    header = cover.find("f:headerData", COVER)
    page = cover.find("f:formData/f:coverPage", COVER)
    summary = cover.find("f:formData/f:summaryPage", COVER)
    if header is None or page is None or summary is None:
        raise ValueError("SEC 13F cover is missing header, cover page or summary")
    form = header.findtext("f:submissionType", namespaces=COVER)
    cik = header.findtext("f:filerInfo/f:filer/f:credentials/f:cik", namespaces=COVER)
    dates = [
        header.findtext("f:filerInfo/f:periodOfReport", namespaces=COVER),
        page.findtext("f:reportCalendarOrQuarter", namespaces=COVER),
    ]
    amendment = page.findtext("f:amendmentInfo/f:amendmentType", default="", namespaces=COVER)
    if (
        form not in {"13F-HR", "13F-HR/A"} or form != doc["form"] or cik != doc["manager_cik"]
        or any(datetime.strptime(value or "", "%m-%d-%Y").date().isoformat() != doc["report_date"] for value in dates)
        or amendment.strip().upper() != (doc.get("amendment_type") or "").strip().upper()
    ):
        raise ValueError("SEC form, manager, period or amendment type differs from the normalized archive")

    positions = table.findall("t:infoTable", TABLE)
    if len(positions) != len(doc["holdings"]) or len(positions) != integer_value(
        summary.findtext("f:tableEntryTotal", namespaces=COVER)
    ):
        raise ValueError("SEC cover or information-table position count differs from the normalized archive")
    raw = {}
    raw_total = 0
    for ordinal, row in enumerate(positions, 1):
        usd = integer_value(row.findtext("t:value", namespaces=TABLE))
        raw_total += usd
        cusip = row.findtext("t:cusip", namespaces=TABLE)
        unit = row.findtext("t:shrsOrPrnAmt/t:sshPrnamtType", namespaces=TABLE)
        option = row.findtext("t:putCall", default="", namespaces=TABLE)
        if cusip in cusips and unit == "SH" and not option.strip():
            raw[ordinal] = (cusip, integer_value(row.findtext("t:shrsOrPrnAmt/t:sshPrnamt", namespaces=TABLE)), usd)
    values = [integer_value(row["value_usd"]) for row in doc["holdings"]]
    if raw_total != sum(values):
        raise ValueError("SEC information-table USD total differs from the normalized archive")
    normalized = {
        ordinal: (row["cusip"], integer_value(row["shares"]), usd)
        for ordinal, (row, usd) in enumerate(zip(doc["holdings"], values, strict=True), 1)
        if row.get("cusip") in cusips and row.get("share_type") == "SH" and not row.get("put_call")
    }
    if raw != normalized:
        differences = sorted(ordinal for ordinal in raw.keys() | normalized.keys()
                             if raw.get(ordinal) != normalized.get(ordinal))
        raise ValueError(f"SEC share position differs at source rows {differences[:10]}")
    cover_total = integer_value(summary.findtext("f:tableValueTotal", namespaces=COVER))
    delta = raw_total - cover_total
    if delta != expected_cover_delta:
        raise ValueError(f"SEC information-table USD total minus SEC cover total is {delta}; expected {expected_cover_delta}")
    return {
        "accession": doc["accession"], "manager_cik": cik, "report_date": doc["report_date"],
        "filing_position_count": len(positions), "information_table_usd": str(raw_total),
        "cover_usd": str(cover_total), "cover_delta_usd": str(delta),
        "scoped_position_counts": {cusip: sum(row[0] == cusip for row in raw.values()) for cusip in sorted(cusips)},
        "verified_source_rows": sorted(raw),
        "verified_positions": [
            [ordinal, cusip, str(shares), str(usd)]
            for ordinal, (cusip, shares, usd) in sorted(raw.items())
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cover", type=Path)
    parser.add_argument("cover_sha256")
    parser.add_argument("table", type=Path)
    parser.add_argument("table_sha256")
    parser.add_argument("archive", type=Path)
    parser.add_argument("normalized_sha256")
    parser.add_argument("--cusip", required=True, action="append")
    parser.add_argument("--expected-cover-delta-usd", type=int, default=0)
    args = parser.parse_args()
    try:
        cover, table = args.cover.read_bytes(), args.table.read_bytes()
        normalized = gzip.decompress(args.archive.read_bytes())
        if tuple(hashlib.sha256(blob).hexdigest() for blob in (cover, table, normalized)) != (
            args.cover_sha256, args.table_sha256, args.normalized_sha256
        ):
            raise ValueError("SEC XML or normalized archive checksum differs")
        doc = json.loads(normalized, parse_float=Decimal)
        if args.archive.name != f"{doc['accession']}.json.gz":
            raise ValueError("normalized archive filename differs from its accession")
        receipt = verify_positions(cover, table, doc, set(args.cusip),
                                   expected_cover_delta=args.expected_cover_delta_usd)
    except (OSError, EOFError, KeyError, TypeError, ValueError, InvalidOperation, ElementTree.ParseError) as exc:
        parser.error(str(exc))
    receipt.update(cover_sha256=args.cover_sha256, table_sha256=args.table_sha256,
                   normalized_sha256=args.normalized_sha256)
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
