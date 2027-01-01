"""Firm-only attribution and chronology evidence for #75. INPUT_DIR NEW_JSON.
Read retained sources. No network, database, inferred allocation or public clock.
"""
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
import gzip
import json
from pathlib import Path
import re
import sys
import time
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

from firm_cutoff_scope110 import CIK, OWNER, CURRENT, PINS, DUE, check, encode, sha

MAIN = "5c79f8a18e838011302e76faeb3e7f811e2411a2"
INPUTS = {
    "output110.json": "d009b0f7c33aa467cdb2562e726e572622c625d139aea01a6282bee951a73319",
    "skyview-archive-restore.json": "2df81152c9a41af12e056a1bc83e33cec55bdb0d819b550e53e6781dc73d340f",
    "skyview-pinned-ledger-rows.json": "4fa686adad98df8667ef1b005bc91167fd020fc8fe29de1d42d15bdc290ff823",
    "skyview-raw-verification.json": "ac2328e689aafe1c80c9a83d5f309a527abdd5ed61b29c963af85b36a3823092",
}
EASTERN = ZoneInfo("America/New_York")


def one(node, field, optional=False):
    items = node.findall("./" + "/".join("{*}"+k for k in field.split("/")))
    check(len(items) == 1 or optional and not items, "ambiguous or missing "+field)
    value = (items[0].text or "").strip() if items else ""
    check(value or optional, "blank "+field)
    return value or None


def manager_map(summary):
    entries = summary.findall("./{*}otherManagers2Info/{*}otherManager2")
    check(int(one(summary, "otherIncludedManagersCount")) == len(entries), "manager count")
    by_number = {}
    for entry in entries:
        number = one(entry, "sequenceNumber")
        cik = one(entry, "otherManager/cik")
        check(re.fullmatch("[1-9][0-9]*", number) and number not in by_number, "manager sequence")
        check(re.fullmatch("[0-9]{10}", cik) and int(cik) and cik != CIK, "manager identity")
        by_number[number] = dict(manager_id="cik:"+cik, name=one(entry, "otherManager/name"),
                                 file_number=one(entry, "otherManager/form13FFileNumber"),
                                 crd=one(entry, "otherManager/crdNumber"))
    return by_number


def header(raw, field):
    matches = re.findall(field + r"[ \t]*(\S+)", raw.split("</SEC-HEADER>")[0])
    check(len(matches) == 1, "header "+field)
    return matches[0]


def chronology(raw, f):
    check(header(raw, "ACCESSION NUMBER:") == f["accession"] and
          header(raw, "CENTRAL INDEX KEY:") == CIK and
          header(raw, "CONFORMED SUBMISSION TYPE:") == "13F-HR", "identity")
    stamp = datetime.strptime(header(raw, "<ACCEPTANCE-DATETIME>"), "%Y%m%d%H%M%S")
    check(stamp.replace(tzinfo=EASTERN, fold=0).utcoffset() ==
          stamp.replace(tzinfo=EASTERN, fold=1).utcoffset(), "ambiguous ET")
    accepted = stamp.replace(tzinfo=EASTERN)
    filed = datetime.strptime(header(raw, "FILED AS OF DATE:"), "%Y%m%d").date()
    period = datetime.strptime(header(raw, "CONFORMED PERIOD OF REPORT:"), "%Y%m%d").date()
    check(period <= accepted.date() <= filed and accepted.isoformat() == f["sec_acceptance"]
          and period.isoformat() == f["report_date"] and filed.isoformat() == f["official_filing_day"],
          "chronology")
    return dict(portfolio_date=period.isoformat(), sec_accepted_at=accepted.isoformat(),
                official_filing_date=filed.isoformat(), cross_day=accepted.date() != filed,
                first_public_filed_on=None, latest_public_update_on=None,
                position_effective_date=None, trade_date=None)


def attribution(row, managers):
    token, discretion = row["other_manager"], row["discretion"]
    if token is None:
        check(discretion == "SOLE", "unresolved discretion")
    else:
        check(token in managers and discretion == "OTR", "unresolved manager reference")
    votes = row["votes"]
    check(len(votes) == 3 and all(re.fullmatch("[0-9]+", v) for v in votes), "vote literal")
    delta = sum(map(int, votes)) - Decimal(row["shares"])
    return dict(discretion=discretion, sequence=token,
                included_manager_id=managers[token]["manager_id"] if token else None,
                authority=dict(zip(("sole", "shared", "none"), votes)),
                votes_minus_shares=str(delta), reconciles=delta == 0)


def literal(node, j):
    return dict(source_row=j, issuer_as_filed=one(node, "nameOfIssuer"),
                class_as_filed=one(node, "titleOfClass"), cusip=one(node, "cusip"),
                value_xml=one(node, "value"), shares=one(node, "shrsOrPrnAmt/sshPrnamt"),
                share_type=one(node, "shrsOrPrnAmt/sshPrnamtType"), option=one(node, "putCall", True),
                discretion=one(node, "investmentDiscretion"), other_manager=one(node, "otherManager", True),
                votes=[one(node, "votingAuthority/"+k) for k in ("Sole", "Shared", "None")])


def parse(root, f, archive, ledger):
    a = f["accession"]
    packed = (root/"raw"/(a+".txt.gz")).read_bytes()
    check(sha(packed) == archive["member_gzip_sha256"] and len(packed) == ledger["archive_bytes"]
          and archive["shard_sha256"] == ledger["release_asset_sha256"]
          and archive["member"] == ledger["raw_file"], "archive pin")
    data = gzip.decompress(packed)
    check(sha(data) == ledger["sha256"] == archive["raw_sha256"] == f["raw_sha256"]
          and ledger["form"] == "13F-HR" and ledger["accession"] == a and ledger["cik"] == CIK, "raw pin")
    raw = data.decode()
    dates = chronology(raw, f)
    check(ledger["filing_date"] == dates["official_filing_date"], "knowledge date")
    documents = re.findall(r"<XML>(.*?)</XML>", raw, re.S)
    check(len(documents) == 2, "document scope")
    cover, table = [ET.fromstring(d.strip()) for d in documents]
    check(one(cover, "formData/coverPage/reportType") == "13F HOLDINGS REPORT" and
          one(cover, "formData/coverPage/filingManager/name") == ledger["name"] and
          one(cover, "formData/coverPage/reportCalendarOrQuarter") ==
          date.fromisoformat(dates["portfolio_date"]).strftime("%m-%d-%Y"), "cover")
    summary, = cover.findall("./{*}formData/{*}summaryPage")
    check(one(summary, "isConfidentialOmitted") == "false", "confidential")
    managers = manager_map(summary)
    rows = [literal(node, j) for j, node in enumerate(table.findall("./{*}infoTable"), 1)]
    check(len(rows) == len(table) == int(one(summary, "tableEntryTotal")) and
          sum(Decimal(r["value_xml"]) for r in rows) == Decimal(one(summary, "tableValueTotal"))
          and rows == f["raw_ordinal_evidence"], "ordinal or literal mismatch")
    return dates, managers, rows


def build(root):
    def read(path):
        raw = (root/path).read_bytes()
        check(sha(raw) == INPUTS[path], path)
        return json.loads(raw)

    prior, archives, ledger, verification = map(read, INPUTS)
    positions = {(r["row"][6], r["row"][7]): r for r in prior["positions"]}
    rejected = {(r["accession"], r["source_row"]): r for r in prior["rejected"]}
    reports, lines, exceptions = {}, [], []
    for f in verification["filings"]:
        a = f["accession"]
        check(a not in reports and a in PINS, "duplicate or unknown accession")
        meta = prior["filings"][a]
        dates, managers, rows = parse(root, f, archives[a], ledger[a])
        check(meta["revision"] == "original" and meta["portfolio_date"] == dates["portfolio_date"]
              and meta["reporter_id"] == OWNER and meta["git_blob"] == f["normalized_git_sha"]
              and meta["source_url"] == ledger[a]["source"], "source binding")
        scope = ["included_manager_nonstandalone"] if managers else []
        if a == CURRENT:
            scope.append("unit_scale_review")
        check(scope, "unexpected release candidate")
        counts = Counter()
        members = []
        for r in rows:
            j = r["source_row"]
            role = attribution(r, managers)
            reasons = []
            counts[role["discretion"]] += 1
            if role["sequence"]:
                reasons.append("included_manager_reference")
            if not role["reconciles"]:
                reasons.append("voting_authority_mismatch")
            if Decimal(r["value_xml"]) == 0:
                reasons.append("reported_zero_value")
            if (a, j) in rejected:
                bad = rejected.pop((a, j))
                check(bad["raw_line"]["cusip"] == r["cusip"], "rejected identity")
                reasons.append(bad["reason"])
                tuple_pin = sid = None
                counts["rejected"] += 1
            else:
                original = positions.pop((a, j))
                row = original["row"]
                sid, tuple_pin = row[0], original["tuple_sha256"]
                check(sha(encode(row)) == tuple_pin and sid == "cusip:"+r["cusip"] and
                      row[1] == r["issuer_as_filed"] and row[2] == OWNER and
                      Decimal(row[4]) == Decimal(r["shares"]) and Decimal(row[5]) == Decimal(r["value_xml"])
                      and original["share_class"] == r["class_as_filed"] and
                      row[8] == dates["official_filing_date"] and row[10] == dates["portfolio_date"],
                      "position binding")
                counts["matched"] += 1
            entry = dict(accession=a, source_row=j, reporter_id=OWNER, security_id=sid,
                         tuple_sha256=tuple_pin, status="original", as_filed=r, attribution=role,
                         report_holds=scope, line_holds=reasons, admitted=False)
            if reasons:
                exceptions.append([a, j, reasons])
            members.append(entry)
        reports[a] = dict(**dates, managers=managers, source_url=meta["source_url"],
                          raw_sha256=f["raw_sha256"], normalized_sha256=meta["normalized_sha256"],
                          rows=len(rows), counts=counts, ordinal_sha256=sha(encode(members)), holds=scope)
        lines.extend(members)
    check(not positions and not rejected and reports.keys() == PINS.keys(), "coverage")
    return dict(main=MAIN, input_sha256=INPUTS, filings=reports, attribution=lines,
                exceptions=exceptions, missing_periods=sorted(set(DUE)-{r["portfolio_date"] for r in reports.values()}),
                production=False, admitted=0, exportable=False)


if __name__ == "__main__":
    start = time.perf_counter()
    data = encode(build(Path(sys.argv[1])))
    with Path(sys.argv[2]).open("xb") as f:
        f.write(data)
    print(sha(data), len(data), round(time.perf_counter()-start, 5))
