#!/usr/bin/env python3
"""Reconcile selected N-PORT share positions to pinned SEC primary XML."""

import argparse
from decimal import Decimal, InvalidOperation
import gzip
import hashlib
import json
from pathlib import Path
import re
from xml.etree import ElementTree

from build_identity_master import cusip_valid


NPORT = {"n": "http://www.sec.gov/edgar/nport"}


def decimal_value(value):
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("nonfinite reported shares or value")
    return result


def verify_positions(xml, doc, cusips):
    if not cusips or any(not cusip_valid(cusip) or cusip == "000000000" for cusip in cusips):
        raise ValueError("expected selected CUSIPs with valid check digits")
    if b"<!DOCTYPE" in xml:
        raise ValueError("expected an SEC primary XML document without a document type")
    root = ElementTree.fromstring(xml)
    if root.tag != f"{{{NPORT['n']}}}edgarSubmission":
        raise ValueError("expected SEC N-PORT primary XML")
    header = root.find("n:headerData", NPORT)
    fund = root.find("n:formData/n:genInfo", NPORT)
    portfolio = root.find("n:formData/n:invstOrSecs", NPORT)
    if header is None or fund is None or portfolio is None:
        raise ValueError("SEC N-PORT document is missing filing metadata or its position table")
    form = header.findtext("n:submissionType", namespaces=NPORT)
    series = fund.findtext("n:seriesId", namespaces=NPORT)
    if (form not in {"NPORT-P", "NPORT-P/A"} or not re.fullmatch(r"S[0-9]{9}", series or "")
            or series == "S000000000"
            or (form, series, fund.findtext("n:regCik", namespaces=NPORT),
                fund.findtext("n:repPdDate", namespaces=NPORT))
            != (doc["form"], doc["series_id"], doc["registrant_cik"], doc["report_date"])):
        raise ValueError("SEC form, series, registrant or reporting period differs from the normalized archive")
    positions = portfolio.findall("n:invstOrSec", NPORT)
    if len(positions) != len(doc["holdings"]):
        raise ValueError("SEC position count differs from the normalized archive")
    raw = {}
    for ordinal, position in enumerate(positions, 1):
        cusip = position.findtext("n:cusip", namespaces=NPORT)
        asset = position.findtext("n:assetCat", namespaces=NPORT)
        units = position.findtext("n:units", namespaces=NPORT)
        if cusip in cusips and (asset, units) == ("EC", "NS"):
            raw[ordinal] = (cusip, decimal_value(position.findtext("n:balance", namespaces=NPORT)),
                            decimal_value(position.findtext("n:valUSD", namespaces=NPORT)))
    normalized = {
        ordinal: (row["cusip"], decimal_value(row["balance"]), decimal_value(row["reported_value_usd"]))
        for ordinal, row in enumerate(doc["holdings"], 1)
        if row.get("cusip") in cusips and (row.get("asset_category"), row.get("balance_units")) == ("EC", "NS")
    }
    if raw != normalized:
        differences = sorted(ordinal for ordinal in raw.keys() | normalized.keys()
                             if raw.get(ordinal) != normalized.get(ordinal))
        raise ValueError(f"SEC equity position differs at source rows {differences[:10]}")
    return {
        "accession": doc["accession"], "series_id": series, "report_date": doc["report_date"],
        "filing_position_count": len(positions),
        "scoped_position_counts": {cusip: sum(item[0] == cusip for item in raw.values()) for cusip in sorted(cusips)},
        "verified_source_rows": sorted(raw),
        "verified_positions": [
            [ordinal, cusip, str(shares), str(usd)]
            for ordinal, (cusip, shares, usd) in sorted(raw.items())
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xml", type=Path)
    parser.add_argument("xml_sha256")
    parser.add_argument("archive", type=Path)
    parser.add_argument("normalized_sha256")
    parser.add_argument("--cusip", required=True, action="append")
    args = parser.parse_args()
    try:
        xml = args.xml.read_bytes()
        normalized = gzip.decompress(args.archive.read_bytes())
        if (hashlib.sha256(xml).hexdigest(), hashlib.sha256(normalized).hexdigest()) != (
            args.xml_sha256, args.normalized_sha256
        ):
            raise ValueError("SEC XML or normalized archive checksum differs")
        doc = json.loads(normalized, parse_float=Decimal)
        if args.archive.name != f"{doc['accession']}.json.gz":
            raise ValueError("normalized archive filename differs from its accession")
        receipt = verify_positions(xml, doc, set(args.cusip))
    except (OSError, EOFError, KeyError, TypeError, ValueError, InvalidOperation, ElementTree.ParseError) as exc:
        parser.error(str(exc))
    receipt.update(xml_sha256=args.xml_sha256, normalized_sha256=args.normalized_sha256)
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
