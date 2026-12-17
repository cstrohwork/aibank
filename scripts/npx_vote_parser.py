"""Parse SEC N-PX proxy vote XML documents from an archived submission.
Preserve vote splits and raw identifiers; no holdings inference or amendment merging.
"""
import re
import xml.etree.ElementTree as ET

def local(tag):
    return tag.rsplit("}", 1)[-1]

def fields(node):
    return {local(c.tag): (c.text or "").strip() for c in node if not len(c)}

def parse_votes(raw, accession):
    if not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession):
        raise ValueError("Invalid accession")
    rows = []
    documents = re.findall(rb"<XML>\s*(.*?)\s*</XML>", raw, re.S | re.I)
    if not documents:
        raise ValueError("No XML documents in submission")
    for doc in documents:
        if re.search(rb"<!DOCTYPE|<!ENTITY", doc, re.I):
            raise ValueError("Unsupported XML declaration")
        root = ET.fromstring(doc)
        for vote in root.iter():
            if local(vote.tag) != "proxyVote":
                continue
            data = fields(vote)
            splits = [fields(n) for n in vote.iter() if local(n.tag) == "voteRecord"]
            categories = [(n.text or "").strip() for n in vote.iter()
                          if local(n.tag) == "categoryType"]
            rows.append({"accession": accession, "proposal_ordinal": len(rows)+1,
                         "issuer": data.get("issuerName"), "cusip": data.get("cusip"),
                         "isin": data.get("isin"), "meeting_date": data.get("meetingDate"),
                         "proposal": data.get("voteDescription"),
                         "sponsor": data.get("voteSource"), "categories": categories,
                         "shares_voted": data.get("sharesVoted"),
                         "shares_loaned": data.get("sharesOnLoan"),
                         "vote_records": splits, "raw_fields": data})
    if not rows:
        raise ValueError("No proxyVote records; inspect filing before marking parsed")
    return rows
