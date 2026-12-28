#!/usr/bin/env python3
"""Source-only, immutable role decision handoff for #75. Not a canonical writer.

This predicate decides only whether verified original 13F manager-role evidence
clears a narrow direct-reporter role screen. It never establishes beneficial
ownership, class identity, complete market coverage or canonical admission.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET
import zipfile

MAIN = "68cda0cae89a35e6e856da783ffc9fcf055d2116"
PARENT = "232d341bb3fa760ecf751aca7c9c5cfb43582add"
REGISTRY = "3a909a7b3ff454a8aae83f620d98281ac567f8db"
MARKET_BUILDER = "38860c65ffc1823ce515831e90b68e51d97fa788"
STORE = "7f475e712ccd339d616fe2d5922c6ed3dad65da4"
SOURCE_PINS = {
    "scope14": ("7343aa87887135bb9c43017c52c4168174b72e60a626a917269d20f63c70902e",
                "86b966ae8a46f9ca8c55717f765369be6750a0ab1fe9f88f6003315762a982e8", 2315),
    "scope15": ("aa1999500efc94e4f03a3f6579c1122a9fc30662d8d8a12515e894544f34bdd1",
                "23638efd8624d895bee27d704b27965ff6ac5aa5d7486bdf5abe3603660693a6", 4854),
}
NS = "{http://www.sec.gov/edgar/thirteenffiler}"
TNS = "{http://www.sec.gov/edgar/document/thirteenf/informationtable}"
POSITIVE = re.compile(r"[1-9][0-9]*")
TOKEN_LIST = re.compile(r"[1-9][0-9]*(?:,[ \t]*[1-9][0-9]*)*")
FULL = "13F HOLDINGS REPORT"
PARTIAL = "13F COMBINATION REPORT"
HEX = re.compile(r"[0-9a-f]{64}")
ACC = re.compile(r"[0-9]{10}-[0-9]{2}-[0-9]{6}")

def require(condition, reason):
    if not condition:
        raise ValueError(reason)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def git(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()

def stable(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()

def unique_keys(pairs):
    out = {}
    for k, v in pairs:
        require(k not in out, "duplicate_json_key")
        out[k] = v
    return out

def parse(data):
    return json.loads(data, object_pairs_hook=unique_keys)

def classify_role(*, source_verified, report_type, declarations, raw_literals):
    """Fail closed; raw_literals=[] means a witnessed absence, never a cache omission."""
    if source_verified is not True or raw_literals is None or declarations is None:
        return "hold_unverified_raw_role_evidence"
    if report_type not in (FULL, PARTIAL):
        return "hold_unknown_report_scope"
    if (not isinstance(declarations, dict) or
        any(not isinstance(k, str) or not POSITIVE.fullmatch(k) for k in declarations) or
        not all(isinstance(x, dict) and isinstance(x.get("cik"),str) and re.fullmatch(r"[0-9]{10}", x["cik"]) and
                isinstance(x.get("name"), str) and x["name"].strip() for x in declarations.values()) or
        len({x["cik"] for x in declarations.values()}) != len(declarations)):
        return "hold_invalid_manager_declarations"
    if not isinstance(raw_literals, list) or len(raw_literals) > 1:
        return "hold_invalid_reference_cardinality"
    if raw_literals:
        literal = raw_literals[0]
        if literal == "0":
            return "hold_zero_reference_not_valid_sequence"
        if not isinstance(literal, str) or not TOKEN_LIST.fullmatch(literal):
            return "hold_malformed_reference"
        tokens = [s.strip() for s in literal.split(",")]
        if len(set(tokens)) != len(tokens):
            return "hold_duplicate_reference"
        if not set(tokens) <= declarations.keys():
            return "hold_undeclared_reference"
        if report_type == PARTIAL:
            return "hold_partial_report_scope"
        return "hold_declared_reference_not_direct_attribution"
    if report_type == PARTIAL:
        return "hold_partial_report_scope"
    if declarations:
        return "hold_unresolved_filing_manager_scope"
    return "clear_role_only"

def role_join_disposition(candidate, evidence):
    """For a *claimed reviewed filing* only; no global cutover or unreviewed-row drop.

    A consumer must load the verified immutable evidence by unique accession/
    source_row, not from an unauthenticated client. normalized_sha256 refers
    to the exact compressed normalized archive which ownership_store pins.
    """
    if evidence is None:
        return "hold_missing_source_role_witness"
    for k in ("accession", "source_row", "normalized_sha256"):
        if candidate.get(k) != evidence.get(k):
            return "hold_source_role_key_or_pin_mismatch"
    if (not isinstance(candidate.get("accession"), str) or not ACC.fullmatch(candidate["accession"]) or
        type(candidate.get("source_row")) is not int or candidate["source_row"] <= 0 or
        not isinstance(candidate.get("normalized_sha256"), str) or not HEX.fullmatch(candidate["normalized_sha256"])):
        return "hold_source_role_key_or_pin_mismatch"
    return classify_role(source_verified=evidence.get("source_verified"), report_type=evidence.get("report_type"),
                         declarations=evidence.get("declarations"), raw_literals=evidence.get("raw_manager_literals"))

def unique_evidence(rows):
    out = {}
    for r in rows:
        key = (r["accession"], r["source_row"])
        require(key not in out, "duplicate_source_role_key")
        out[key] = r
    return out

def only(parent, name, namespace=NS):
    matches = [x for x in parent if x.tag == namespace + name]
    require(len(matches) == 1, "source_structure_" + name)
    return matches[0]

def literal(parent, name, namespace=NS):
    x = only(parent, name, namespace)
    require(not len(x) and x.text is not None, "source_literal_" + name)
    return x.text

def direct_refs(node):
    refs = [x for x in node.iter() if x.tag.rsplit("}", 1)[-1].lower() == "othermanager"]
    require(all(x in list(node) and x.tag == TNS + "otherManager" and not len(x) for x in refs),
            "source_reference_scope")
    return [x.text for x in refs]

def xml_document(raw, accepted_types):
    matches = []
    for doc in re.findall(rb"<DOCUMENT>(.*?)</DOCUMENT>", raw, re.S):
        types = re.findall(rb"^<TYPE>[ \t]*([^\r\n<]+)\r?$", doc, re.M)
        if any(t.strip() in accepted_types for t in types):
            require(len(types) == 1, "source_document_type")
            xs = re.findall(rb"<XML>\s*(.*?)\s*</XML>", doc, re.S)
            require(len(xs) == 1, "source_xml_scope")
            matches.append(ET.fromstring(xs[0]))
    require(len(matches) == 1, "source_document_cardinality")
    return matches[0]

def header(raw, label, pattern):
    text = raw.split(b"<DOCUMENT>", 1)[0]
    values = re.findall(rb"^" + re.escape(label) + rb"[ \t]*(.*?)\r?$", text, re.M)
    require(len(values) == 1 and re.fullmatch(pattern, values[0]), "source_header_" + label.decode())
    return values[0].decode()

def parse_original(raw, expected):
    a = header(raw, b"ACCESSION NUMBER:", rb"[0-9]{10}-[0-9]{2}-[0-9]{6}")
    require(a == expected["accession"], "source_accession")
    require(header(raw, b"CONFORMED SUBMISSION TYPE:", rb"13F-HR") == expected["form"], "source_form")
    pd = datetime.strptime(header(raw, b"CONFORMED PERIOD OF REPORT:", rb"[0-9]{8}"), "%Y%m%d").date().isoformat()
    fd = datetime.strptime(header(raw, b"FILED AS OF DATE:", rb"[0-9]{8}"), "%Y%m%d").date().isoformat()
    at = datetime.strptime(header(raw, b"<ACCEPTANCE-DATETIME>", rb"[0-9]{14}"), "%Y%m%d%H%M%S")
    require(pd == expected["portfolio_date"] and fd == expected["public_filing_date"] and
            at == datetime.fromisoformat(expected["accepted_at"]).replace(tzinfo=None), "source_dates")
    root = xml_document(raw, {b"13F-HR"})
    require(root.tag == NS + "edgarSubmission", "source_primary_namespace")
    head, body = only(root, "headerData"), only(root, "formData")
    fi = only(head, "filerInfo")
    cred = only(only(fi, "filer"), "credentials")
    cik = literal(cred, "cik")
    require("cik:" + cik == expected["reporter_id"], "source_reporter")
    cover, summary = only(body, "coverPage"), only(body, "summaryPage")
    for n, tag in [(head,"headerData"),(body,"formData"),(cover,"coverPage"),(summary,"summaryPage"),(fi,"filerInfo"),(cred,"credentials")]:
        require(sum(x.tag.rsplit("}", 1)[-1].lower() == tag.lower() for x in root.iter()) == 1 and n.tag == NS+tag, "source_primary_scope")
    report = literal(cover, "reportType")
    require(report == expected["report_type"] and report in (FULL, PARTIAL), "source_report_type")
    count = int(literal(summary, "otherIncludedManagersCount"))
    groups = [x for x in summary if x.tag == NS + "otherManagers2Info"]
    require(len(groups) == int(count > 0) and [x for x in root.iter() if x.tag.rsplit("}",1)[-1].lower()=="othermanagers2info"] == groups, "source_manager_groups")
    records = list(groups[0]) if groups else []
    require(len(records) == count and all(x.tag == NS + "otherManager2" for x in records), "source_manager_count")
    roles = {}
    for r in records:
        seq = literal(r, "sequenceNumber")
        mgr = only(r, "otherManager")
        mid = literal(mgr, "cik")
        name = literal(mgr, "name")
        require(POSITIVE.fullmatch(seq) and seq not in roles and mid != cik and re.fullmatch(r"[0-9]{10}", mid), "source_manager_declaration")
        roles[seq] = {"cik":mid, "name":name}
    require(roles == expected["other_manager_roles"] and len({v["cik"] for v in roles.values()}) == len(roles), "source_manager_declaration_pin")
    external_groups = [x for x in cover if x.tag == NS + "otherManagersInfo"]
    require(len(external_groups) == int(report == PARTIAL), "source_external_reporters_scope")
    external = []
    for mgr in list(external_groups[0]) if external_groups else []:
        require(mgr.tag == NS+"otherManager", "source_external_manager_scope")
        external.append({"cik":literal(mgr,"cik"),"name":literal(mgr,"name"),"role":"reports_other_holdings_not_this_table"})
    require(external == expected["external_reporting_managers"], "source_external_reporters_pin")
    tab = xml_document(raw, {b"INFORMATION TABLE",b"INFORMATION TABLE/A"})
    nodes = list(tab)
    require(tab.tag == TNS + "informationTable" and all(x.tag == TNS + "infoTable" for x in nodes), "source_table_structure")
    require(len(nodes) == expected["reported_full_table_entry_total"] == int(literal(summary,"tableEntryTotal")), "source_table_count")
    require(sum(int(literal(n,"value",TNS)) for n in nodes) == expected["reported_full_table_value_total"] == int(literal(summary,"tableValueTotal")), "source_table_value")
    return report, roles, nodes

def verify_tuple(n, row, cache):
    require(sha(ET.tostring(n,encoding="utf-8")) == row["raw_source_ordinal_xml_sha256"], "source_ordinal_hash")
    require(sha(stable(cache)) == row["normalized_ordinal_sha256"], "normalized_ordinal_hash")
    require(literal(n,"cusip",TNS) == row["cusip_reported"] and literal(n,"titleOfClass",TNS) == row["class"], "source_security_class")
    require(literal(n,"nameOfIssuer",TNS).strip() == row["issuer"].strip(), "source_issuer")
    amount = only(n,"shrsOrPrnAmt",TNS)
    require(Decimal(literal(amount,"sshPrnamt",TNS)) == Decimal(row["quantity"]) and
            literal(amount,"sshPrnamtType",TNS) == row["quantity_unit"] and
            Decimal(literal(n,"value",TNS)) == Decimal(row["value_usd"]), "source_economic_tuple")
    require(literal(n,"investmentDiscretion",TNS) == row["investment_discretion"], "source_discretion")
    require(direct_refs(n) == row["other_managers"], "source_role_literal_drift")
    require(row["source_raw_tuple_validated"] is True and row["canonical_eligible"] is False, "previous_source_gate")
    return direct_refs(n)

def verify_capsule(path, scope):
    zpin, receiptpin, expected_rows = SOURCE_PINS[scope]
    require(sha(path.read_bytes()) == zpin, "capsule_pin")
    output = []
    per_filing = []
    with zipfile.ZipFile(path) as z:
        require(len(set(z.namelist())) == len(z.namelist()) and z.testzip() is None, "capsule_crc_or_duplicate")
        rb = z.read("out/receipt.json")
        require(sha(rb) == receiptpin,"receipt_pin")
        receipt = parse(rb)
        rawrows = z.read("out/source_rows.jsonl.gz")
        pin = receipt["output_pins"]["source_rows"]
        require(sha(rawrows) == pin["sha256"] and git(rawrows) == pin["git_blob"],"previous_source_rows_pin")
        text = gzip.decompress(rawrows)
        require(sha(text) == pin["uncompressed_sha256"], "previous_source_rows_raw_pin")
        by = defaultdict(list)
        for r in map(parse,text.splitlines()):
            by[r["accession"]].append(r)
        require(sum(map(len,by.values())) == expected_rows == pin["rows"], "previous_scope_denominator")
        for f in receipt["filing_witnesses"]:
            a = f["accession"]
            paths = [n for n in z.namelist() if n.startswith("raw-members/") and n.endswith("/"+a+".txt.gz")]
            require(len(paths) == 1, "raw_member_path")
            compressed = z.read(paths[0])
            require(sha(compressed) == f["compressed_member_sha256"], "compressed_source_pin")
            raw = gzip.decompress(compressed)
            require(sha(raw) == f["source_sha256"], "raw_source_pin")
            norm = z.read("in/13f/"+a+".json.gz")
            require(sha(norm) == f["normalized_sha256"] and git(norm) == f["normalized_git_blob"], "normalized_source_pin")
            doc = parse(gzip.decompress(norm))
            cik = f["reporter_id"].split(":")[1]
            selected = z.read("in/selected/"+cik+"-"+f["portfolio_date"]+".json")
            require(sha(selected) == f["selected_sha256"] and git(selected) == f["selected_git_blob"],"selected_source_pin")
            snap = parse(selected)
            require(set(snap) == set(doc)|{"source_filings","amendment_review_required"} and all(snap[k]==v for k,v in doc.items()) and
                    snap["source_filings"]==[doc["source"]] and snap["amendment_review_required"] is False,"selected_source_match")
            report, roles, nodes = parse_original(raw,f)
            ordered=sorted(by.pop(a),key=lambda x:x["ordinal"])
            require(len(nodes)==len(ordered)==len(doc["holdings"]) and doc["accession"]==a,"source_row_count")
            counts=Counter()
            for ordinal,(n,row,cache) in enumerate(zip(nodes,ordered,doc["holdings"]),1):
                require(row["ordinal"]==ordinal and row["normalized_sha256"]==f["normalized_sha256"] and row["source_sha256"]==f["source_sha256"],"source_ordinal_binding")
                refs=verify_tuple(n,row,cache)
                ev={
                    "scope":scope,"accession":a,"source_row":ordinal,"normalized_sha256":f["normalized_sha256"],
                    "normalized_git_blob":f["normalized_git_blob"],"normalized_ordinal_sha256":row["normalized_ordinal_sha256"],
                    "raw_ordinal_xml_sha256":row["raw_source_ordinal_xml_sha256"],"source_sha256":f["source_sha256"],
                    "compressed_member_sha256":f["compressed_member_sha256"],"report_type":report,"declarations":roles,
                    "raw_manager_literals":refs,"source_verified":True,"reporter_id":f["reporter_id"],
                    "security_id_candidate":row["security_id_candidate"],"class_reported":row["class"],
                    "quantity":row["quantity"],"quantity_unit":row["quantity_unit"],"value_usd":row["value_usd"],
                    "portfolio_date":f["portfolio_date"],"official_filing_date":f["public_filing_date"],"accepted_at":f["accepted_at"],
                    "first_public_disclosure":None,"latest_position_specific_update":None,"effective_date":None,"trade_date":None,
                    "position_event":None,"canonical_eligible":False,
                }
                ev["role_gate_status"] = role_join_disposition(ev,ev)
                counts[ev["role_gate_status"]] += 1
                output.append(ev)
            per_filing.append({"accession":a,"scope":scope,"source_sha256":f["source_sha256"],"normalized_sha256":f["normalized_sha256"],"normalized_git_blob":f["normalized_git_blob"],
                               "selected_git_blob":f["selected_git_blob"],"source_rows":len(nodes),"role_counts":dict(counts),
                               "report_type":report,"declared_manager_count":len(roles),"cover_value_usd":f["reported_full_table_value_total"],
                               "portfolio_date":f["portfolio_date"],"official_filing_date":f["public_filing_date"],"accepted_at":f["accepted_at"]})
        require(not by,"unmatched_previous_rows")
    return output,per_filing

def write_rows(path, rows):
    buf=io.BytesIO()
    raw=b"".join(stable(r)+b"\n" for r in rows)
    with gzip.GzipFile(filename="",fileobj=buf,mode="wb",mtime=0,compresslevel=9) as f:
        f.write(raw)
    data=buf.getvalue()
    path.write_bytes(data)
    return {"rows":len(rows),"bytes":len(data),"sha256":sha(data),"raw_sha256":sha(raw)}

def load_pinned_evidence(receipt_path, evidence_path, receipt_sha256):
    """Trusted local handoff loader, before a prospective scoped market join.

    The expected receipt digest must be pinned by #75 review, not supplied by an
    API caller. Fail closed on changed bytes, missing proof, duplicate keys or
    any mismatch between the proof status and re-evaluated role decision.
    """
    rb=receipt_path.read_bytes()
    require(sha(rb)==receipt_sha256,"role_receipt_pin")
    receipt=parse(rb)
    require(receipt["status"]=="nonproduction_role_gate_handoff_not_canonical" and receipt["policy_version"]=="source-role-v1","role_receipt_schema")
    pin=receipt["output_pins"]["role_evidence"]
    data=evidence_path.read_bytes()
    require(len(data)==pin["bytes"] and sha(data)==pin["sha256"],"role_evidence_pin")
    raw=gzip.decompress(data)
    require(sha(raw)==pin["raw_sha256"],"role_evidence_raw_pin")
    records=[parse(line) for line in raw.splitlines()]
    index=unique_evidence(records)
    require(len(index)==pin["rows"]==receipt["bounded_source_denominator"],"role_evidence_denominator")
    require(all(r["source_verified"] is True and r["canonical_eligible"] is False and
                role_join_disposition(r,r)==r["role_gate_status"] for r in records),"role_evidence_status")
    require(dict(Counter(r["role_gate_status"] for r in records))==receipt["role_decisions"],"role_evidence_counts")
    return index

def source_actual_controls(rows):
    zero=next(r for r in rows if r["role_gate_status"]=="hold_zero_reference_not_valid_sequence")
    declared=next(r for r in rows if r["role_gate_status"]=="hold_declared_reference_not_direct_attribution")
    clear=next(r for r in rows if r["role_gate_status"]=="clear_role_only")
    partial=next(r for r in rows if r["role_gate_status"]=="hold_partial_report_scope")
    checks=[
      ("actual_zero",zero,zero,"hold_zero_reference_not_valid_sequence"),
      ("actual_declared",declared,declared,"hold_declared_reference_not_direct_attribution"),
      ("actual_partial",partial,partial,"hold_partial_report_scope"),
      ("actual_absent",clear,clear,"clear_role_only"),
      ("missing_evidence",clear,None,"hold_missing_source_role_witness"),
      ("changed_pin",dict(zero,normalized_sha256="0"*64),zero,"hold_source_role_key_or_pin_mismatch"),
      ("wrong_ordinal",dict(declared,source_row=declared["source_row"]+1),declared,"hold_source_role_key_or_pin_mismatch"),
      ("raw_evidence_removed",clear,dict(clear,raw_manager_literals=None),"hold_unverified_raw_role_evidence"),
      ("unverified_source",clear,dict(clear,source_verified=False),"hold_unverified_raw_role_evidence"),
    ]
    out=[]
    for name,candidate,ev,want in checks:
        got=role_join_disposition(candidate,ev)
        require(got==want,"actual_control_"+name)
        out.append({"case":name,"accession":candidate["accession"],"source_row":candidate["source_row"],"result":got})
    return out

def build(scope14,scope15,out):
    require(not out.exists(),"immutable_output_exists")
    a,af=verify_capsule(scope14,"scope14")
    b,bf=verify_capsule(scope15,"scope15")
    rows=sorted(a+b,key=lambda x:(x["accession"],x["source_row"]))
    index=unique_evidence(rows)
    counts=Counter(r["role_gate_status"] for r in rows)
    expected={"hold_zero_reference_not_valid_sequence":1605,"hold_declared_reference_not_direct_attribution":1641,
              "hold_partial_report_scope":190,"clear_role_only":3733}
    require(len(index)==7169 and dict(counts)==expected,"role_denominator")
    require(all(not r["canonical_eligible"] for r in rows),"canonical_prohibited")
    held=[{k:r[k] for k in ("accession","source_row","normalized_sha256","raw_ordinal_xml_sha256","source_sha256","role_gate_status")} for r in rows if r["role_gate_status"]!="clear_role_only"]
    require(len(held)==3436,"held_key_denominator")
    pilots=[r for r in rows if r["security_id_candidate"] in {"cusip:037833100","cusip:49271V100","cusip:67066G104","cusip:78409V104"}]
    # Diagnostic orientations are the same keys, not separately countable or live queries.
    issuer=sorted(pilots,key=lambda r:(r["security_id_candidate"],r["reporter_id"],r["accession"],r["source_row"]))
    reporter=sorted(pilots,key=lambda r:(r["reporter_id"],r["security_id_candidate"],r["accession"],r["source_row"]))
    require(set(unique_evidence(issuer))==set(unique_evidence(reporter)) and len(pilots)==35,"pilot_reciprocal_scope")
    out.mkdir()
    pins={name:write_rows(out/(name+".jsonl.gz"),val) for name,val in [
        ("role_evidence",rows),("role_held_keys",held),("issuer_pilot_diagnostic",issuer),("reporter_pilot_diagnostic",reporter)]}
    receipt={
        "status":"nonproduction_role_gate_handoff_not_canonical","policy_version":"source-role-v1",
        "main":MAIN,"parent":PARENT,"registry":REGISTRY,"market_builder":MARKET_BUILDER,"ownership_store":STORE,
        "lease_comments":[8144182249,8144182655],"source_capsule_pins":SOURCE_PINS,"filings":af+bf,
        "bounded_source_denominator":7169,"role_decisions":dict(counts),"role_hold_keys":len(held),"role_clear_only":3733,
        "canonical_admitted":0,"actual_new_source_rows":0,"full_market_denominator":None,"pilot_diagnostic_rows":len(pilots),
        "pilot_gate_status":dict(Counter(r["role_gate_status"] for r in pilots)),"output_pins":pins,"actual_controls":source_actual_controls(rows),
        "lead_prior_independent_live_evidence":{"issue_comment":8143513588,"market_release":"ownership-market-20260930-d1e0eb8a82886843",
            "zero_literal_source_rows":1605,"zero_literal_rows_already_hosted":1593,"not_requeried_here":True},
        "limits":["No live or canonical change. Source-role clearance is necessary but not sufficient; source identity, class, values, amendment, overlap and reciprocal serving QA remain mandatory.",
                  "Private exact accession/source_row/normalized_sha256 key evidence for claimed six filings; missing key or changed normalized pin fails closed within scope. Do not treat unverified global population as cleared or change current production outside lead-approved bounded cutover.",
                  "Scope15 current lineage was independently verified by #75 against ledger e00b6a05b423555aa976e1aae90f5a3913ad8bf2, not reread here. Scope14 old context only; no position-specific clocks inferred.",
                  "Reported role tokens are sequences not holder IDs. Partial report is not full holdings. No attribution of invalid zero or reference absence to beneficial holder."]
    }
    (out/"receipt.json").write_bytes(stable(receipt)+b"\n")
    replay_index=load_pinned_evidence(out/"receipt.json",out/"role_evidence.jsonl.gz",sha((out/"receipt.json").read_bytes()))
    require(replay_index==index,"role_join_readback")
    return receipt

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("scope14","scope15","output"):
        p.add_argument("--"+k,type=Path,required=True)
    args=p.parse_args()
    print(json.dumps(build(args.scope14,args.scope15,args.output),sort_keys=True))
