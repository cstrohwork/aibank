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


def filing_reporter(fund, doc, registrant):
    series = (fund.findtext("n:seriesId", namespaces=NPORT) or "").strip()
    if series:
        if (not re.fullmatch(r"S[0-9]{9}", series) or series == "S000000000"
                or series != doc.get("series_id")):
            raise ValueError("SEC series, registrant or reporting period differs from the normalized archive")
        return {"series_id": series}

    def value(tag):
        return (fund.findtext("n:" + tag, namespaces=NPORT) or "").strip()

    reg_name = " ".join(value("regName").casefold().split())
    series_name = value("seriesName") or value("seriesNm") or value("seriesNameOfFund")
    reg_lei, series_lei = value("regLei").upper(), value("seriesLei").upper()
    same_name = bool(reg_name) and reg_name == " ".join(series_name.casefold().split())
    reg_lei_valid = bool(re.fullmatch(r"[A-Z0-9]{20}", reg_lei)) and reg_lei != "0" * 20
    series_lei_valid = bool(re.fullmatch(r"[A-Z0-9]{20}", series_lei)) and series_lei != "0" * 20
    same_lei = reg_lei_valid and reg_lei == series_lei
    basis = doc.get("identity_basis")
    if (not re.fullmatch(r"[0-9]{10}", registrant or "") or registrant == "0" * 10
            or not reg_name or doc.get("series_id")
            or (registrant, reg_lei, series_lei, series_name) != (
                doc.get("identity_registrant_cik"), doc.get("registrant_lei"),
                doc.get("series_lei_reported"), doc.get("series_name_reported")
            )):
        raise ValueError("SEC alternate fund identity differs from the normalized archive")

    if basis == "sec_series_lei_without_series_id":
        if series_name and series_lei_valid and reg_lei != series_lei and doc.get("fund_id") == "LEI" + series_lei:
            return {"reporter_id": "fund:lei:" + series_lei}
    else:
        placeholder = series_lei == "0" * 20
        supported = {
            "matching_registrant_series_lei_and_name": same_lei and same_name,
            "matching_registrant_series_lei": same_lei,
            "matching_registrant_series_name_series_lei_not_applicable": same_name and series_lei == "N/A",
            "matching_registrant_series_name_zero_placeholder_series_lei": same_name and placeholder and reg_lei_valid,
            "explicit_none_series_zero_lei": series_name.upper() == "NONE" and placeholder and reg_lei_valid,
            "explicit_not_applicable_series": series_name.upper() == "N/A" and series_lei == "N/A",
        }
        if supported.get(basis) and doc.get("fund_id") == "CIK" + registrant:
            return {"reporter_id": "fund:registrant:" + registrant}
    raise ValueError("SEC alternate fund identity is unverified")


def position_isin(position, cusip, ordinal):
    """Read the position's own ISIN, ignoring identifiers on derivative legs."""
    elements = position.findall("n:identifiers/n:isin", NPORT)
    if not elements:
        return None
    if len(elements) != 1:
        raise ValueError(f"Multiple direct SEC ISIN elements at source row {ordinal}")
    element = elements[0]
    attribute = (element.get("value") or "").strip()
    literal = (element.text or "").strip()
    if attribute and literal and attribute != literal:
        raise ValueError(f"Conflicting direct SEC ISIN values at source row {ordinal}")
    isin = attribute or literal
    if len(element) or not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]", isin):
        raise ValueError(f"Invalid direct SEC ISIN at source row {ordinal}")
    digits = "".join(str(int(char, 36)) for char in isin)
    total = 0
    for offset, char in enumerate(reversed(digits)):
        digit = int(char) * (2 if offset % 2 else 1)
        total += digit // 10 + digit % 10
    if total % 10 or (isin.startswith("US") and isin[2:-1] != cusip):
        raise ValueError(f"Invalid direct SEC ISIN at source row {ordinal}")
    return isin


def submission_documents(body):
    """Consume all document blocks and the SEC closing tag, without decoding payloads."""
    parts = re.split(rb"(?m)^(<DOCUMENT>|</DOCUMENT>|</SEC-DOCUMENT>)[ \t]*\r?(?:\n|\Z)", body)
    if (len(parts) < 7 or (len(parts) - 3) % 4 or parts[0].strip()
            or parts[-2] != b"</SEC-DOCUMENT>" or parts[-1].strip()):
        raise ValueError("SEC submission envelope is incomplete or has trailing content")
    for i in range(1, len(parts) - 2, 4):
        opening, block, closing, gap = parts[i:i + 4]
        if opening != b"<DOCUMENT>" or closing != b"</DOCUMENT>" or gap.strip():
            raise ValueError("SEC submission has an incomplete or misplaced document")
        fields = re.split(rb"(?m)^<TEXT>", block, maxsplit=1)
        kinds = re.findall(rb"^<TYPE>[ \t]*([^\r\n<]+)", fields[0], re.M | re.I)
        if len(fields) != 2 or len(kinds) != 1:
            raise ValueError("SEC submission document is missing a unique type or text block")
        payload, marker, tail = fields[1].rpartition(b"</TEXT>")
        if not marker or tail.strip():
            raise ValueError("SEC submission document text is incomplete")
        yield kinds[0].strip().upper(), payload


def verify_amendment_submission(submission, xml, header, doc, predecessor):
    """Bind the SEC's predecessor marker to the actual child submission."""
    accession = doc["accession"]
    accession_pattern = r"[0-9]{10}-[0-9]{2}-[0-9]{6}"
    if (doc["form"] != "NPORT-P/A" or predecessor == accession
            or not all(re.fullmatch(accession_pattern, value) for value in (accession, predecessor))):
        raise ValueError("expected an amendment and a distinct predecessor accession")

    match = re.match(rb"<SEC-DOCUMENT>[^\r\n]*\r?\n<SEC-HEADER>[^\r\n]*\r?\n"
                     rb"(.*?)^</SEC-HEADER>[ \t]*\r?\n", submission, re.M | re.S)
    if match is None or re.search(
        rb"^[ \t]*</?(?:SEC-DOCUMENT|SEC-HEADER|DOCUMENT)(?:[ \t>])", match[1], re.M | re.I
    ):
        raise ValueError("expected a complete SEC submission header without nested envelope tags")
    for label, value in (
        (b"ACCESSION NUMBER", accession),
        (b"CONFORMED SUBMISSION TYPE", doc["form"]),
        (b"FILED AS OF DATE", doc["filing_date"].replace("-", "")),
    ):
        matches = re.findall(rb"(?m)^" + label + rb":[ \t]*([^\r\n]*)", match[1])
        if [field.strip() for field in matches] != [value.encode("ascii")]:
            raise ValueError("SEC submission header differs from the normalized accession, form or filing date")

    documents = list(submission_documents(submission[match.end():]))
    primary = [(kind, payload) for kind, payload in documents if kind in (b"NPORT-P", b"NPORT-P/A")]
    if len(primary) != 1 or primary[0][0] != b"NPORT-P/A":
        raise ValueError("expected a unique N-PORT amendment document in the SEC submission")

    declared_counts = re.findall(
        rb"^[ \t]*PUBLIC DOCUMENT COUNT:[ \t]*([^\r\n]*)", match[1], re.M | re.I
    )
    if [field.strip() for field in declared_counts] != [str(len(documents)).encode("ascii")]:
        raise ValueError("SEC submission must declare one public document count matching all documents")
    embedded = re.fullmatch(rb"[ \t\r\n]*<XML>(.*?)</XML>[ \t\r\n]*", primary[0][1], re.S)
    if embedded is None or embedded[1].strip() != xml.strip():
        raise ValueError("pinned primary XML does not match the N-PORT document in the SEC submission")

    pointers = header.findall("n:accessionNumber", NPORT)
    if len(pointers) != 1 or len(pointers[0]) or (pointers[0].text or "").strip() != predecessor:
        raise ValueError("SEC amendment predecessor differs from the expected direct accession")


def verify_positions(xml, doc, cusips, *, verify_isins=False, submission=None, expected_predecessor=None):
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
    registrant = fund.findtext("n:regCik", namespaces=NPORT)
    if (form not in {"NPORT-P", "NPORT-P/A"}
            or (form, registrant, fund.findtext("n:repPdDate", namespaces=NPORT))
            != (doc["form"], doc["registrant_cik"], doc["report_date"])):
        raise ValueError("SEC form, registrant or reporting period differs from the normalized archive")
    reporter = filing_reporter(fund, doc, registrant)
    if submission is not None or expected_predecessor is not None:
        if submission is None or expected_predecessor is None:
            raise ValueError("complete submission and expected predecessor must be supplied together")
        if len(root.findall("n:headerData", NPORT)) != 1:
            raise ValueError("expected a unique SEC N-PORT XML header")
        verify_amendment_submission(submission, xml, header, doc, expected_predecessor)
    positions = portfolio.findall("n:invstOrSec", NPORT)
    if len(positions) != len(doc["holdings"]):
        raise ValueError("SEC position count differs from the normalized archive")
    raw = {}
    raw_isins = {}
    for ordinal, position in enumerate(positions, 1):
        cusip = position.findtext("n:cusip", namespaces=NPORT)
        asset = position.findtext("n:assetCat", namespaces=NPORT)
        units = position.findtext("n:units", namespaces=NPORT)
        if cusip in cusips and (asset, units) == ("EC", "NS"):
            raw[ordinal] = (cusip, decimal_value(position.findtext("n:balance", namespaces=NPORT)),
                            decimal_value(position.findtext("n:valUSD", namespaces=NPORT)))
            if verify_isins:
                raw_isins[ordinal] = position_isin(position, cusip, ordinal)
    normalized = {
        ordinal: (row["cusip"], decimal_value(row["balance"]), decimal_value(row["reported_value_usd"]))
        for ordinal, row in enumerate(doc["holdings"], 1)
        if row.get("cusip") in cusips and (row.get("asset_category"), row.get("balance_units")) == ("EC", "NS")
    }
    if raw != normalized:
        differences = sorted(ordinal for ordinal in raw.keys() | normalized.keys()
                             if raw.get(ordinal) != normalized.get(ordinal))
        raise ValueError(f"SEC equity position differs at source rows {differences[:10]}")
    receipt = {
        "accession": doc["accession"], **reporter, "report_date": doc["report_date"],
        "filing_position_count": len(positions),
        "scoped_position_counts": {cusip: sum(item[0] == cusip for item in raw.values()) for cusip in sorted(cusips)},
        "verified_source_rows": sorted(raw),
        "verified_positions": [
            [ordinal, cusip, str(shares), str(usd)]
            for ordinal, (cusip, shares, usd) in sorted(raw.items())
        ],
    }
    if verify_isins:
        differences = []
        for ordinal, isin in raw_isins.items():
            normalized_isin = doc["holdings"][ordinal - 1].get("isin")
            if normalized_isin == "":
                normalized_isin = None
            if normalized_isin != isin:
                differences.append(ordinal)
        if differences:
            raise ValueError(f"SEC position ISIN differs at source rows {differences[:10]}")
        receipt["verified_position_isins"] = sorted(raw_isins.items())
    if expected_predecessor is not None:
        receipt["verified_predecessor_accession"] = expected_predecessor
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xml", type=Path)
    parser.add_argument("xml_sha256")
    parser.add_argument("archive", type=Path)
    parser.add_argument("normalized_sha256")
    parser.add_argument("--cusip", required=True, action="append")
    parser.add_argument("--verify-isins", action="store_true",
                        help="require direct SEC ISIN parity for matched positions and report absent values as null")
    parser.add_argument("--complete-submission", nargs=2, metavar=("PATH", "SHA256"),
                        help="verify the complete SEC submission holding the pinned primary XML")
    parser.add_argument("--expected-predecessor", metavar="ACCESSION",
                        help="require an explicit amendment predecessor in the pinned complete submission")
    args = parser.parse_args()
    if bool(args.complete_submission) != (args.expected_predecessor is not None):
        parser.error("--complete-submission and --expected-predecessor must be supplied together")
    submission = submission_sha256 = None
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
        if args.complete_submission:
            path, pin = args.complete_submission
            submission = Path(path).read_bytes()
            submission_sha256 = hashlib.sha256(submission).hexdigest()
            if submission_sha256 != pin:
                raise ValueError("complete SEC submission checksum differs")
        receipt = verify_positions(xml, doc, set(args.cusip), verify_isins=args.verify_isins,
                                   submission=submission, expected_predecessor=args.expected_predecessor)
    except (OSError, EOFError, KeyError, TypeError, ValueError, InvalidOperation, ElementTree.ParseError) as exc:
        parser.error(str(exc))
    receipt.update(xml_sha256=args.xml_sha256, normalized_sha256=args.normalized_sha256)
    if submission_sha256 is not None:
        receipt["complete_submission_sha256"] = submission_sha256
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
