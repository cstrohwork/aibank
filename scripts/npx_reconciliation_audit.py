#!/usr/bin/env python3
"""Read-only N-PX share review; never writes a voting database or changes admission.

Uses the pinned parser's SGML scanner, quantity logic and proposal validation.
A diagnostic scan continues past share discrepancies, not malformed input.
Only publish its report after the complete original matches the expected hash.
"""
import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import re
import tempfile
import xml.etree.ElementTree as ET

import npx_voting as n


def share_review(node, ordinal):
    fields = n.direct(node)
    records = [n.direct(x) for x in node.iter() if n.local(x.tag) == "voteRecord"]
    total = n.quantity(fields.get("sharesVoted"))
    amounts = [n.quantity(x.get("sharesVoted")) for x in records]
    summed = sum(map(Decimal, amounts)) if amounts and all(x is not None for x in amounts) else None
    # No split records is absent detail, not an explicitly filed zero.
    if not records:
        status = "zero_voted_no_detail" if total is not None and Decimal(total) == 0 else "missing_vote_detail"
    elif total is None or summed is None:
        status = "missing_share_quantity"
    elif Decimal(total) != summed:
        status = "numeric_mismatch"
    else:
        status = "numeric_match"
    try:
        row = n.proposal(node, ordinal)
    except ValueError as exc:
        if status != "numeric_mismatch" or not str(exc).startswith("split shares do not reconcile"):
            raise
        gate = "reject"
    else:
        if row is None:
            status = "placeholder"
        gate = "not_rejected_by_share_gate"
    metrics = n.vote_metrics(fields.get("sharesVoted"), fields.get("sharesOnLoan"), records)
    return status, {
        "source_ordinal": ordinal,
        "vote_classification": metrics,
        "issuer": fields.get("issuerName"),
        "cusip": fields.get("cusip"),
        "isin": fields.get("isin"),
        "meeting_date_as_filed": fields.get("meetingDate"),
        "description": fields.get("voteDescription"),
        "categories": n.values(node, "categoryType"),
        "series": n.values(node, "voteSeries"),
        "manager_refs": n.values(node, "otherManager"),
        "shares_voted_as_filed": fields.get("sharesVoted"),
        "shares_on_loan_as_filed": fields.get("sharesOnLoan"),
        "vote_records_as_filed": records,
        "split_sum": str(summed) if summed is not None else None,
        "difference": str(Decimal(total)-summed) if total is not None and summed is not None else None,
        "other_info": fields.get("voteOtherInfo"),
        "status": status,
        "existing_parser_gate": gate,
        "disposition": ("as_filed_zero_no_direction" if status == "zero_voted_no_detail" else
                        "hold_for_source_review" if status not in ("numeric_match", "placeholder") else "not_an_exception"),
    }


def audit(source, accession, expected_sha256):
    if not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession):
        raise ValueError("invalid accession")
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("invalid expected SHA256")
    scanner = n.SubmissionScanner(source)
    counts = Counter()
    classified = Counter()
    normalized = Counter()
    exceptions = []
    period = cover = None
    ordinal = 0
    opening = re.compile(rb"<SEC-HEADER>|<XML>", re.I)
    while (tag := scanner.until(opening, required=False)) is not None:
        if tag == b"<SEC-HEADER>":
            if period is not None:
                raise ValueError("multiple SEC headers")
            header = bytearray()
            def header_sink(chunk):
                if len(header) + len(chunk) > n.MAX_HEADER:
                    raise ValueError("SEC header exceeds safety ceiling")
                header.extend(chunk)
            scanner.until(re.compile(rb"</SEC-HEADER>", re.I), header_sink)
            accessions = set(re.findall(rb"(?im)^\s*ACCESSION NUMBER:\s*([0-9-]+)\s*$", header))
            if accessions != {accession.encode()}:
                raise ValueError("SEC header accession mismatch")
            periods = set(re.findall(rb"(?im)^\s*CONFORMED PERIOD OF REPORT:\s*([0-9]{8})\s*$", header))
            if len(periods) != 1 or not (period := n.parse_date(next(iter(periods)).decode())):
                raise ValueError("invalid or ambiguous SEC header period")
            continue
        with tempfile.TemporaryFile() as doc:
            tail = b""
            started = False
            def sink(chunk):
                nonlocal tail, started
                if re.search(rb"<!DOCTYPE|<!ENTITY", tail + chunk, re.I):
                    raise ValueError("unsafe XML declaration")
                tail = (tail + chunk)[-16:]
                if not started:
                    chunk = chunk.lstrip()
                    started = bool(chunk)
                doc.write(chunk)
            scanner.until(re.compile(rb"</XML>", re.I), sink)
            size = doc.tell()
            doc.seek(0)
            stack = []
            kind = None
            for event, node in ET.iterparse(doc, events=("start", "end")):
                if event == "start":
                    stack.append(node)
                    if len(stack) == 1:
                        kind = n.local(node.tag)
                        if kind == "edgarSubmission" and size > n.MAX_HEADER:
                            raise ValueError("primary cover exceeds safety ceiling")
                    continue
                if len(stack) == 2 and kind != "edgarSubmission":
                    if kind == "proxyVoteTable" and n.local(node.tag) == "proxyTable":
                        ordinal += 1
                        status, row = share_review(node, ordinal)
                        counts[status] += 1
                        metric = row["vote_classification"]
                        classified[metric["status"]] += 1
                        normalized.update(c for c,a in metric["split_classifications"])
                        if status not in ("numeric_match", "placeholder") or metric["status"] == "unresolved_direction":
                            exceptions.append(row)
                    stack[0].remove(node)
                    node.clear()
                if len(stack) == 1 and kind == "edgarSubmission":
                    if cover is not None:
                        raise ValueError("multiple primary documents")
                    cover = (n.one(node, "periodOfReport"), n.one(node, "reportType"), n.one(node, "amendmentType"))
                stack.pop()
    if not period or not cover or n.parse_date(cover[0]) != period or not cover[1]:
        raise ValueError("absent or inconsistent cover/header")
    if "NOTICE" in cover[1].upper() and ordinal != counts["placeholder"]:
        raise ValueError("notice has voting records")
    digest = scanner.digest.hexdigest()
    if digest != expected_sha256:
        raise ValueError("original checksum mismatch; report withheld")
    return {
        "accession": accession, "original_sha256": digest, "original_bytes": scanner.size,
        "report_period": period, "report_type": cover[1], "amendment_type": cover[2],
        "source_proposals": ordinal, "counts": dict(sorted(counts.items())),
        "classification_counts": dict(sorted(classified.items())),
        "split_direction_counts": dict(sorted(normalized.items())),
        "exceptions": exceptions,
        "scope": "read-only diagnostic; numeric match is not full validation; no corrections or admissions",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--accession", required=True)
    p.add_argument("--expected-sha256", required=True)
    p.add_argument("--output", type=Path, required=True, help="new JSON file (will not overwrite)")
    args = p.parse_args()
    with args.source.open("rb") as source:
        report = audit(source, args.accession, args.expected_sha256)
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2, ensure_ascii=False)
        output.write("\n")


if __name__ == "__main__":
    main()
