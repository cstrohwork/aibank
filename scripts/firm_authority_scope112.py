"""Restricted firm authority sidecar. INPUT_DIR NEW_JSON_GZ. No DB, network or approval."""
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import time
from xml.etree import ElementTree as ET

import firm_omissions_scope105 as source
from firm_attribution_scope111 import EASTERN, check, encode, header, literal, one, sha

MAIN = "3a959962ebe870df0385a269e71b0af9f32876bb"
PINS = {
    "output107.json": "7404e9ba1996cee497c3de9da559b24098cc765051b4f285f115d9111329c8c8",
    "sample-ledger.json": "ab846b542c4db47aa9f824ae1edd6f2634f37f8797e90edabc460aee71ea25b4",
    "unit-sample-archive-restore.json": "faee78e7650836895f853944b18f70112df4c39c849a58a10b43e20a6fb53258",
    "unit-sample-verification.json": "a17ec5b608bf02cdf4d6b319ceafa57d2fbbd091ce6fcee73614bdf269c47c71",
    "replacement.json": "79e3af4a4768a6091e375c75dc276481946d3ba2ea6f101ae87d9e27ec211043",
}
BEFORE = {"0001046192-26-000018": ("0001046192-26-000015", "3330940ade1bb5cd3b01e622563e7721e76169b5"),
          "0001728681-26-000009": ("0001728681-26-000008", "283b3f5830152ce94677b4319f57eadbec6b8511")}


def normalized(root, a, blob):
    packed = (root/"norm"/(a+".json.gz")).read_bytes()
    check(source.git_object(b"blob", packed).hex() == blob, "normalized Git blob")
    raw = gzip.decompress(packed)
    doc = json.loads(raw)
    check(doc["accession"] == a and doc["report_date"] == source.PERIOD, "normalized scope")
    return doc, sha(raw)


def roster(summary):
    result = {}
    for node in summary.findall("./{*}otherManagers2Info/{*}otherManager2"):
        k = one(node, "sequenceNumber")
        check(k not in result and re.fullmatch("[1-9][0-9]*", k), "manager sequence")
        cik = one(node, "otherManager/cik", True)
        result[k] = dict(name=one(node, "otherManager/name"), declared_cik=cik,
                         manager_id="cik:"+cik.zfill(10) if cik and re.fullmatch("[0-9]{1,10}", cik)
                         and int(cik) else None, file_number=one(node, "otherManager/form13FFileNumber", True))
    check(len(result) == int(one(summary, "otherIncludedManagersCount")), "roster count")
    return result


def authority(r, managers):
    token = r["other_manager"]
    keys = [k.strip() for k in token.split(",")] if token else []
    if not keys:
        state = "no_reference"
    elif len(set(keys)) != len(keys) or not all(re.fullmatch("[1-9][0-9]*", k) for k in keys):
        state = "noncanonical_literal"
    elif any(k not in managers for k in keys):
        state = "undeclared_sequence"
    elif any(not managers[k]["manager_id"] for k in keys):
        state = "missing_manager_cik"
    else:
        state = "resolved"
    # Never salvage a partial list or allocate a position to a second reporter.
    ids = [managers[k]["manager_id"] for k in keys] if state == "resolved" else []
    votes = r["votes"]
    check(len(votes) == 3 and all(re.fullmatch("[0-9]+", v) for v in votes), "vote fields")
    diff = sum(map(int, votes))-Decimal(r["shares"])
    status = ("instrument_review" if r["option"] or r["share_type"] != "SH" else
              "under" if diff < 0 else "over" if diff > 0 else "equal")
    return dict(reference=state, included_manager_ids=ids, vote_check=status,
                difference=None if status == "instrument_review" else str(diff))


def revision(root, doc, f, historical):
    a = f["accession"]
    if a not in BEFORE:
        check(f["revision"] == "original", "unexpected revision")
        return None
    old, blob = BEFORE[a]
    first, pin = normalized(root, old, blob)
    check(first["manager_cik"] == doc["manager_cik"] and first["form"] == "13F-HR"
          and first["filing_date"] < doc["filing_date"], "predecessor")
    def index(d):
        groups = defaultdict(list)
        for i, x in enumerate(d["holdings"], 1):
            groups["cusip:"+x["cusip"].upper()].append(i)
        return groups
    p, c = index(first), index(doc)
    info = dict(original=old, blob=blob, normalized_sha256=pin, admitted=False)
    if f["revision"] == "add":
        check(not p.keys() & c.keys() and len(c) == len(doc["holdings"]), "overlapping addition")
        return dict(info, original_rows=len(first["holdings"]), nonoverlap=len(c),
                    acceptance=None, reason="combination_report_and_baseline_raw_not_bound")
    check(f["revision"] == "replace" and historical["reports"][old]["normalized"] == blob and
          historical["reports"][a]["raw_sha256"] == f["raw_sha256"], "replacement identity")
    observed = historical["reports"][a]
    check(observed["normalized"] == f["normalized_git_blob"] and
          observed["filed_as_of"] == doc["filing_date"] and
          historical["reports"][old]["filed_as_of"] == first["filing_date"] and
          observed["sec_acceptance_header"] == datetime.fromisoformat(f["sec_acceptance"]).strftime("%Y%m%d%H%M%S"),
          "replacement chronology")
    events = {}
    for event in historical["events"]:
        sid = event["security_id"]
        check(sid not in events and event["chain"] == [old, a] and event["reporter_id"] == f["reporter"]
              and event["prior"] == p.get(sid, []) and event["current"] == c.get(sid, [])
              and event["selected_acceptance"] == observed["sec_acceptance_header"]
              and event["portfolio_date"] == source.PERIOD and event["observed"] == a and event["original"] == old
              and event["trade_date"] is None and event["position_effective_date"] is None, "event binding")
        if sid in p and sid in c:
            check(event["status"] == "unresolved" and event["first_public_filed_on"] is None and
                  event["latest_public_update_on"] is None, "unapproved pairing")
        else:
            expected = (("new", doc["filing_date"], None) if sid in c else
                        ("removed", first["filing_date"], doc["filing_date"]))
            check((event["status"], event["first_public_filed_on"], event["latest_public_update_on"])
                  == expected, "event status")
        events[sid] = event
    check(events.keys() == p.keys() | c.keys(), "event coverage")
    return dict(info, original_source=historical["reports"][old], historical_review_only=events)


def parse(root, f, ledger, native, env, historical):
    a, day = f["accession"], f["official_filing_day"]
    packed = (root/"raw"/(a+".txt.gz")).read_bytes()
    check(sha(packed) == f["raw_gzip_sha256"], "compressed member")
    raw = gzip.decompress(packed)
    check(sha(raw) == f["raw_sha256"] == ledger["sha256"], "raw member")
    text = raw.decode()
    doc, digest = normalized(root, a, f["normalized_git_blob"])
    stamp = datetime.strptime(header(text, "<ACCEPTANCE-DATETIME>"), "%Y%m%d%H%M%S")
    check(stamp.replace(tzinfo=EASTERN, fold=0).utcoffset() == stamp.replace(tzinfo=EASTERN, fold=1).utcoffset()
          and stamp.replace(tzinfo=EASTERN).isoformat() == f["sec_acceptance"], "acceptance")
    check(doc["report_date"] <= stamp.date().isoformat() <= day and
          header(text, "ACCESSION NUMBER:") == a and header(text, "CONFORMED PERIOD OF REPORT:") == "20260930"
          and header(text, "FILED AS OF DATE:") == day.replace("-", "") and day == doc["filing_date"] == ledger["filing_date"]
          and header(text, "CONFORMED SUBMISSION TYPE:") == f["form"] == doc["form"]
          and env["revision_kind"](doc) == f["revision"] and native["revision"] == f["revision"], "source clocks")
    cover, table = [ET.fromstring(d.strip()) for d in re.findall(r"<XML>(.*?)</XML>", text, re.S)]
    check({env["cik_id"](k) for k in (header(text, "CENTRAL INDEX KEY:"), doc["manager_cik"], ledger["cik"],
           one(cover, "headerData/filerInfo/filer/credentials/cik"))} == {f["reporter"]}, "reporter")
    effective = re.findall(r"EFFECTIVENESS DATE:\s*(\d{8})", text.split("</SEC-HEADER>")[0])
    check(len(effective) <= 1 and one(cover, "formData/coverPage/reportCalendarOrQuarter") == "09-30-2026"
          and one(cover, "formData/coverPage/reportType") == f["report_type"]
          and one(cover, "formData/coverPage/amendmentInfo/amendmentType", True) == f["amendment_type"], "cover")
    summary, = cover.findall("./{*}formData/{*}summaryPage")
    managers = roster(summary)
    declared = [m["manager_id"] for m in managers.values() if m["manager_id"]]
    check(len(declared) == len(set(declared)) and f["reporter"] not in declared, "ambiguous roster")
    confidential = one(summary, "isConfidentialOmitted", True)
    reasons = ["unit_review_open"]
    for veto, name in ((managers, "included_manager"), (f["report_type"] != "13F HOLDINGS REPORT", "combination"),
                       (confidential not in ("false", "0"), "confidential_or_unspecified"),
                       (Decimal(f["cover_minus_table"]), "cover_value_difference")):
        if veto:
            reasons.append(name)
    rows, counts = [], Counter()
    body = hashlib.sha256()
    for node, row in zip(table, env["position_rows"](doc, "firm"), strict=True):
        _, j, sid, issuer, cls, qty, unit, option, usd = row
        r = literal(node, j)
        check(r["cusip"].upper() == doc["holdings"][j-1]["cusip"].upper() and
              (Decimal(r["shares"]), Decimal(r["value_xml"]), r["share_type"]) == (qty, usd, unit),
              "literal drift")
        role = authority(r, managers)
        screen = source.classify(row, doc)
        key = None
        if screen == "eligible_before_revision_and_overlap":
            fields = [sid, issuer, f["reporter"], doc["manager_name"], format(qty, ".12f"), format(usd, ".12f"),
                      a, j, day, doc["source"], doc["report_date"]]
            body.update((json.dumps(fields, ensure_ascii=False, separators=(",", ":"))+"\n").encode())
            key = sha(encode(fields))
            counts["bound"] += 1
        else:
            counts[screen] += 1
        counts[role["reference"]] += 1
        counts[role["vote_check"]] += 1
        if r["other_manager"]:
            counts["has_reference"] += 1
        flags = []
        if r["class_as_filed"].upper() == r["issuer_as_filed"].upper():
            flags.append("class_equals_name")
        if (r["class_as_filed"], r["issuer_as_filed"], r["option"]) != (cls, issuer, option):
            flags.append("label_or_option_difference")
        counts.update(flags)
        rows.append(dict(raw=r, security_id=sid, role=role, flags=flags, tuple_sha256=key, screen=screen))
    check(len(rows) == f["raw_table_rows"] and counts["bound"] == native["review_rows"] == f["native_rows"]
          and body.hexdigest() == native["position_sha256"], "ordered native receipt")
    if counts["under"] or counts["over"]:
        reasons.append("vote_reconciliation")
    if counts["has_reference"]:
        reasons.append("manager_reference_review")
    if counts["class_equals_name"] or counts["label_or_option_difference"]:
        reasons.append("class_identity_review")
    if f["revision"] != "original":
        reasons.append("amendment_review")
    return dict(accession=a, reporter_id=f["reporter"], source=doc["source"], raw_sha256=f["raw_sha256"],
                normalized_sha256=digest, native_sha256=body.hexdigest(), ordinal_sha256=sha(encode(rows)),
                portfolio_date=doc["report_date"], sec_accepted_at=f["sec_acceptance"], official_filed_on=day,
                submission_effective=datetime.strptime(effective[0], "%Y%m%d").date().isoformat() if effective else None,
                first_public_filed_on=None, latest_public_update_on=None, trade_date=None, position_effective_date=None,
                revision=f["revision"], comparison=revision(root, doc, f, historical), holds=reasons,
                report_type=f["report_type"], confidential=confidential, managers=managers, counts=counts, rows=rows)


def build(root):
    def read(k):
        b = (root/k).read_bytes()
        check(sha(b) == PINS[k], k)
        return json.loads(b)
    native, ledger, restore, sample, historical = map(read, PINS)
    env = source.methods(root)
    members = {m["accession"]: (s["sha256"], m["tar_path"], m["gzip_sha256"])
               for s in restore["shards"] for m in s["members"]}
    packets = {}
    for f in sample["filings"]:
        a = f["accession"]
        l = ledger[a]
        check(a not in packets and members[a] == (l["release_asset_sha256"], l["raw_file"], f["raw_gzip_sha256"]),
              "archive mapping")
        packets[a] = parse(root, f, l, native["ledger"][a], env, historical)
    check(len(packets) == 33 and packets.keys() == ledger.keys() == members.keys(), "batch scope")
    return dict(main=MAIN, inputs=PINS, native=sample["native_sqlite_sha256"], reports=packets,
                admitted=0, production=False, exportable=False)


if __name__ == "__main__":
    t = time.perf_counter()
    raw = encode(build(Path(sys.argv[1])))
    packed = gzip.compress(raw, compresslevel=6, mtime=0)
    with Path(sys.argv[2]).open("xb") as stream:
        stream.write(packed)
    print(sha(raw), sha(packed), len(packed), round(time.perf_counter()-t, 5))
