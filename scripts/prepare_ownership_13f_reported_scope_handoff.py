#!/usr/bin/env python3
"""Build a private, nonadditive 13F reported-scope overlay from a pinned retained package.

No acquisition, canonization, aggregation, or modification of source/output snapshots.
Identity is accession-local; included manager CIK is a source role, not a parent.
"""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import tarfile
import tempfile
from xml.etree import ElementTree as ET
import zipfile

PIN = "2cc63e73e4df57446d7cb5397c67dbc75d2e48de34ee920d2a62346439ff13d5"
SHARD = "8a5e14524cde312a777793cbbebfc244865d0bf353a01b8e728701f37512fd90"
REPEAT = "multiple_same_source_instrument_lines"
VOTE = "reported_voting_quantity_discrepancy_review"
REF = "unresolved_included_manager_reference"
TUPLE = "identical_reported_position_tuple_review"


def need(ok, label):
    if not ok:
        raise ValueError(label)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def canon(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def blob(b):
    return hashlib.sha1(f"blob {len(b)}\0".encode() + b).hexdigest()


def tag(e):
    return e.tag.rsplit("}", 1)[-1]


def children(e, key):
    return [c for c in e if tag(c) == key]


def element(e, key, optional=False):
    xs = children(e, key)
    if optional and not xs:
        return None
    need(len(xs) == 1, "ambiguous_or_missing_" + key)
    return xs[0]


def literal(e, key, optional=False):
    x = element(e, key, optional)
    if x is None:
        return None
    need(not len(x), "nonleaf_" + key)
    value = (x.text or "").strip()
    need(bool(value), "empty_" + key)
    return value


def integer(x):
    need(isinstance(x, str) and re.fullmatch(r"[0-9]+", x) is not None, "invalid_nonnegative_integer")
    return int(x)


def cik(x):
    need(x is not None and re.fullmatch(r"[0-9]{1,10}", x) and int(x) > 0, "invalid_reported_cik")
    return x.zfill(10)


def included(summary):
    count = integer(literal(summary, "otherIncludedManagersCount"))
    wrapper = element(summary, "otherManagers2Info", True)
    managers = [] if wrapper is None else children(wrapper, "otherManager2")
    need(len(managers) == count, "included_manager_count_conflict")
    roles = {}
    for m in managers:
        seq = str(integer(literal(m, "sequenceNumber")))
        need(int(seq) > 0 and seq not in roles, "duplicate_or_zero_sequence")
        role = element(m, "otherManager")
        ident = literal(role, "cik", True)
        roles[seq] = {
            "included_manager_sequence": seq,
            "reported_cik": cik(ident) if ident is not None else None,
            "reported_name": literal(role, "name"),
            "reported_form13f_file_number": literal(role, "form13FFileNumber", True),
            "reported_crd": literal(role, "crdNumber", True),
            "reported_sec_file_number": literal(role, "secFileNumber", True),
            "reported_role": "included_manager",
            "source_role_xml_sha256": sha(ET.tostring(m, encoding="utf-8")),
        }
    return roles


def refs(raw_values, roles):
    # Preserve every literal. Sequence identifiers are local to one filing.
    tokens = []
    for literal_value in raw_values:
        if not re.fullmatch(r"[0-9]+(?:\s*,\s*[0-9]+)*", literal_value):
            return [], False
        tokens.extend(str(int(x.strip())) for x in literal_value.split(","))
    if len(tokens) != len(set(tokens)) or any(x not in roles or roles[x]["reported_cik"] is None for x in tokens):
        return [], False
    return [roles[x] for x in tokens], True


def vote_review(unit, option, quantity, voting):
    # Not a legal judgment: option/principal amounts aren't ordinary shares.
    total = sum(integer(voting[x]) for x in ("Sole", "Shared", "None"))
    if unit != "SH" or option:
        return total, None, "not_compared_option_or_nonshare_unit"
    difference = total - integer(quantity)
    return total, difference, "equal" if difference == 0 else "review"


def semantic_node(node):
    # Full ordered namespaced element hierarchy, attributes, and trimmed literal text,
    # unlike a normalized projection that drops manager/vote or other source fields.
    return [node.tag, sorted(node.attrib.items()), (node.text or "").strip(),
            [semantic_node(c) for c in node]]


def parse_original(raw, accession, expected_cik):
    header = raw.split(b"<DOCUMENT>", 1)[0]
    def hdr(label, pattern):
        a = re.findall(pattern, header, re.M)
        need(len(a) == 1, "ambiguous_header_" + label)
        return a[0].decode("ascii")
    need(hdr("accession", rb"^ACCESSION NUMBER:[ \t]*([^\r\n]+)\r?$") == accession, "accession_conflict")
    need(hdr("type", rb"^CONFORMED SUBMISSION TYPE:[ \t]*([^\r\n]+)\r?$") == "13F-HR", "form_conflict")
    filer = re.findall(rb"^FILER:[ \t]*\r?\n(.*?)(?=^\S|\Z)", header, re.M | re.S)
    # SEC header has a nested COMPANY DATA block in the single filer role.
    # Blank lines are allowed; headings such as FILING VALUES are indented.
    need(len(filer) == 1, "ambiguous_header_filer")
    ids = re.findall(rb"^\s*CENTRAL INDEX KEY:[ \t]*([0-9]+)[ \t]*\r?$", filer[0], re.M)
    need(len(ids) == 1 and cik(ids[0].decode()) == expected_cik, "header_filer_cik_conflict")
    period = hdr("period", rb"^CONFORMED PERIOD OF REPORT:[ \t]*([0-9]{8})[ \t]*\r?$")
    filed = hdr("filed", rb"^FILED AS OF DATE:[ \t]*([0-9]{8})[ \t]*\r?$")
    accepted = hdr("accepted", rb"^<ACCEPTANCE-DATETIME>([0-9]{14})[ \t]*\r?$")
    primary, rows = [], []
    for m in re.finditer(rb"<DOCUMENT>(.*?)</DOCUMENT>", raw, re.S):
        d = m.group(1)
        typ = re.search(rb"<TYPE>\s*([^\r\n<]+)", d)
        if not typ or typ.group(1).strip() not in (b"13F-HR", b"INFORMATION TABLE"):
            continue
        x = re.findall(rb"<XML>\s*(.*?)\s*</XML>", d, re.S)
        need(len(x) == 1, "ambiguous_document_xml")
        obj = ET.fromstring(x[0])
        if typ.group(1).strip() == b"13F-HR":
            need(tag(obj) == "edgarSubmission", "primary_root")
            primary.append(obj)
        else:
            need(tag(obj) == "informationTable" and all(tag(n) == "infoTable" for n in obj), "table_root")
            rows.extend(obj)
    need(len(primary) == 1 and bool(rows), "missing_primary_or_tables")
    p = primary[0]
    h = element(p, "headerData")
    need(literal(h, "submissionType") == "13F-HR", "primary_type")
    fi = element(h, "filerInfo")
    credentials = element(element(fi, "filer"), "credentials")
    need(cik(literal(credentials, "cik")) == expected_cik, "primary_filer_cik_conflict")
    form = element(p, "formData")
    cover, summary = element(form, "coverPage"), element(form, "summaryPage")
    want = period[4:6] + "-" + period[6:] + "-" + period[:4]
    need(literal(fi, "periodOfReport") == want == literal(cover, "reportCalendarOrQuarter"), "primary_period_conflict")
    need(literal(cover, "isAmendment").lower() == "false", "not_original")
    roles = included(summary)
    values = [integer(literal(row, "value")) for row in rows]
    count, value = integer(literal(summary,"tableEntryTotal")), integer(literal(summary,"tableValueTotal"))
    need(count == len(rows), "summary_count_conflict")
    need(value == sum(values), "summary_value_conflict")
    return {
        "filer_cik": expected_cik, "portfolio_source_literal": period,
        "public_filing_source_literal": filed, "acceptance_source_literal": accepted,
        "filer_name": literal(element(cover,"filingManager"),"name"),
        "report_type": literal(cover,"reportType"),
        "reported_13f_file_number": literal(cover,"form13FFileNumber",True),
        "confidential_omission_literal": literal(summary,"isConfidentialOmitted",True),
        "reported_table_count": count, "reported_table_usd_value": str(value),
        "cover_xml_sha256": sha(ET.tostring(cover, encoding="utf-8")),
        "summary_xml_sha256": sha(ET.tostring(summary, encoding="utf-8")),
        "included_manager_count": len(roles),
    }, roles, rows


def load_lines(z, path):
    return [json.loads(line) for line in gzip.decompress(z.read(path)).splitlines()]


def verify_package(z):
    names = z.namelist()
    need(len(names) == len(set(names)), "duplicate_package_path")
    need(z.testzip() is None, "zip_crc")
    manifest = json.loads(z.read("PACKAGE-MANIFEST.json"))
    need(set(manifest) | {"PACKAGE-MANIFEST.json"} == set(names), "manifest_coverage")
    for n, meta in manifest.items():
        b = z.read(n)
        need(len(b) == meta["bytes"] and sha(b) == meta["sha256"], "manifest_payload_pin")
    return len(manifest)


def write_jsonl(path, rows):
    with path.open("wb") as f:
        with gzip.GzipFile(fileobj=f, filename="", mode="wb", mtime=0) as g:
            for row in rows:
                g.write(canon(row) + b"\n")


def build(package, out, expected=PIN):
    need(sha(package.read_bytes()) == expected, "external_package_pin")
    with zipfile.ZipFile(package) as z:
        pins = verify_package(z)
        filings = {x["accession"]: x for x in load_lines(z,"stage/filings.jsonl.gz") if x["family"] == "firm"}
        need(len(filings) == 3 and sum(f["source_position_count"] for f in filings.values()) == 6950, "firm_cohort_denominator")
        allrows = [r for n in sorted(z.namelist()) if n.startswith("stage/rows-") for r in load_lines(z,n) if r.get("family") == "firm"]
        rows = {(r["accession"],r["ordinal"]):r for r in allrows}
        need(len(rows) == len(allrows) == 6950 and set(a for a,_ in rows)==set(filings), "row_cohort_pin")
        holdrows = [r for r in load_lines(z,"stage/held-ordinals.jsonl.gz") if r["accession"] in filings]
        holds = {(r["accession"],r["ordinal"]):r for r in holdrows}
        need(len(holds) == len(holdrows) == 6074 and set(holds)=={k for k,r in rows.items() if r["holds"]}, "prior_hold_coverage")
        for k, h in holds.items():
            need(all(rows[k][f] == h[f] for f in ("source_sha256","normalized_git_blob","normalized_ordinal_sha256","holds")), "prior_hold_pin")
        groups = [r for r in load_lines(z,"stage/repeated-source-groups.jsonl.gz") if r["accession"] in filings]
        groupkeys = [(g["accession"],o) for g in groups for o in g["ordinals"]]
        need(len(groups)==1180 and len(groupkeys)==len(set(groupkeys))==6074 and set(groupkeys)==set(holds),"prior_group_denominator")
        tarbytes = z.read("input/"+SHARD+".tar")
        need(sha(tarbytes)==SHARD, "retained_tar_pin")
        summaries, relations, positions = [], [], {}
        with tarfile.open(fileobj=io.BytesIO(tarbytes)) as tar:
            need(len(tar.getnames())==len(set(tar.getnames())), "duplicate_tar_member")
            for accession, f in sorted(filings.items()):
                compressed = tar.extractfile(f["raw_member"]).read()
                raw = gzip.decompress(compressed)
                need(sha(compressed)==f["compressed_member_sha256"] and sha(raw)==f["source_sha256"], "raw_source_pin")
                normalized = z.read("input/13f/"+accession+".json.gz")
                need(blob(normalized)==f["normalized_git_blob"] and sha(normalized)==f["normalized_sha256"],"normalized_blob_pin")
                doc = json.loads(gzip.decompress(normalized))
                reported, roles, original = parse_original(raw, accession, f["reporter_id"].removeprefix("cik:"))
                need(len(original)==len(doc["holdings"])==f["source_position_count"],"source_row_count")
                need(doc["accession"]==accession and doc["report_date"]==f["portfolio_date"] and doc["filing_date"]==f["public_filing_date"],"normalized_dates")
                need(reported["portfolio_source_literal"]==f["portfolio_date"].replace("-","") and reported["public_filing_source_literal"]==f["public_filing_date"].replace("-","") and reported["acceptance_source_literal"]==re.sub(r"[^0-9]","",f["accepted_at"][:19]),"source_dates")
                common = {k:f[k] for k in ("accession","source_sha256","source_uri","normalized_git_blob","normalized_sha256","portfolio_date","public_filing_date","accepted_at","knowledge_date")}
                summaries.append({**common,**reported,"canonical_eligible":False})
                for role in roles.values():
                    relations.append({**common,**role,"canonical_eligible":False})
                for i,(node, cache) in enumerate(zip(original,doc["holdings"]),1):
                    r=rows[accession,i]
                    need(sha(ET.tostring(node,encoding="utf-8"))==r["raw_source_ordinal_xml_sha256"] and sha(canon(cache))==r["normalized_ordinal_sha256"],"exact_ordinal_pin")
                    need(all(r[k]==f[k] for k in ("accession","source_sha256","normalized_git_blob","normalized_sha256","portfolio_date","public_filing_date","accepted_at","knowledge_date")), "row_filing_join")
                    unit = literal(element(node,"shrsOrPrnAmt"),"sshPrnamtType")
                    qty = literal(element(node,"shrsOrPrnAmt"),"sshPrnamt")
                    opt = literal(node,"putCall",True) or ""
                    vote = {k:literal(element(node,"votingAuthority"),k) for k in ("Sole","Shared","None")}
                    rawrefs = [(e.text or "").strip() for e in children(node,"otherManager")]
                    matched, resolved = refs(rawrefs, roles)
                    needed = [("issuer",literal(node,"nameOfIssuer")),("class",literal(node,"titleOfClass")),("cusip_reported",literal(node,"cusip")),("quantity_unit",unit),("quantity",qty),("value_usd",literal(node,"value")),("investment_discretion",literal(node,"investmentDiscretion")),("put_call_reported",opt),("other_managers",rawrefs)]
                    need(all(r[k]==v for k,v in needed), "source_literal_projection")
                    need(r["voting_authority_reported"]==[{k:[v] for k,v in vote.items()}],"source_vote_projection")
                    total, difference, comparison=vote_review(unit,opt,qty,vote)
                    new=set(r["holds"])
                    if comparison=="review":
                        new.add(VOTE)
                    if not resolved:
                        new.add(REF)
                    positions[accession,i]={**r,"prior_holds":r["holds"],"holds":sorted(new),
                        "reported_semantic_tuple_sha256":sha(canon(semantic_node(node))),
                        "reported_included_manager_refs": rawrefs,
                        "included_manager_reference_status":"resolved_local_source_role" if rawrefs and resolved else "no_reference_reported" if resolved else "held_unresolved_reference",
                        "included_manager_roles":matched,
                        "reported_vote_total":str(total),
                        "vote_minus_reported_quantity":str(difference) if difference is not None else None,
                        "vote_comparison":comparison,"canonical_eligible":False}
        need(set(positions)==set(rows),"complete_ordinal_join")
        tuple_index=defaultdict(list)
        for k,r in positions.items():
            tuple_index[(k[0],r["reported_semantic_tuple_sha256"])].append(k)
        duplicates=[ks for ks in tuple_index.values() if len(ks)>1]
        for ks in duplicates:
            for k in ks:
                r=positions[k]
                r["holds"]=sorted(set(r["holds"])|{TUPLE})
                r["identical_tuple_source_ordinals"]=[x[1] for x in sorted(ks)]
        for r in positions.values():
            r["disposition"]="held" if r["holds"] else "source_witness_candidate"
        group_evidence=[]
        for g in groups:
            rr=[positions[g["accession"],i] for i in g["ordinals"]]
            n=Counter(r["reported_semantic_tuple_sha256"] for r in rr)
            group_evidence.append({"accession":g["accession"],"security_id_candidate":g["security_id_candidate"],
                "source_sha256":rr[0]["source_sha256"],"ordinals":g["ordinals"],"prior_scope_class":g["scope_class"],
                "identical_tuple_groups":sum(c>1 for c in n.values()),"identical_tuple_rows":sum(c for c in n.values() if c>1),
                "local_reference_rows":sum(r["included_manager_reference_status"]=="resolved_local_source_role" for r in rr),
                "voting_review_rows":sum(r["vote_comparison"]=="review" for r in rr),
                "resolution":"held_nonadditive_no_economic_uniqueness_claim"})
        rr=[positions[k] for k in sorted(positions)]
        rejected=[{k:r[k] for k in ("accession","ordinal","source_sha256","normalized_git_blob","normalized_ordinal_sha256","raw_source_ordinal_xml_sha256","prior_holds","holds")} for r in rr if r["holds"]]
        receipt={"input_package_sha256":expected,"package_payload_pins":pins,"raw_shard_sha256":SHARD,
            "source_filings":len(summaries),"source_rows":len(rr),"prior_held":len(holds),
            "held_rows":len(rejected),"newly_held":sum(not r["prior_holds"] and bool(r["holds"]) for r in rr),
            "source_witness_candidates":len(rr)-len(rejected),"canonical_admitted":0,
            "local_manager_roles":len(relations),"reference_status_counts":dict(Counter(r["included_manager_reference_status"] for r in rr)),
            "vote_status_counts":dict(Counter(r["vote_comparison"] for r in rr)),
            "identical_reported_tuple_groups":len(duplicates),"identical_reported_tuple_rows":sum(len(ks) for ks in duplicates),
            "prior_repeat_groups":len(groups),"new_hold_reason_counts":dict(Counter(h for r in rr for h in set(r["holds"])-set(r["prior_holds"]))),
            "prior_holds_preserved":all(set(r["prior_holds"])<=set(r["holds"]) for r in rr),
            "limitations":["Source-only review; no shares aggregation, economic duplicate proof, beneficial ownership or hierarchy inference.",
                "Reported vote arithmetic flags are not declarations of filing error.",
                "No first disclosure, change, effective, trade or amended state inferred from original-only inputs. Values are USD as reported."]}
        need(receipt["prior_holds_preserved"],"prior_hold_demoted")
        with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
            stage=Path(tmp)
            for name, data in [("filings",summaries),("included-manager-roles",relations),("positions",rr),("held-ordinals",rejected),("repeat-groups",group_evidence)]:
                write_jsonl(stage/(name+".jsonl.gz"),data)
            receipt["payload_sha256"]={p.name:sha(p.read_bytes()) for p in sorted(stage.iterdir())}
            (stage/"receipt.json").write_bytes(canon(receipt)+b"\n")
            if out.exists():
                need({p.name for p in out.iterdir()}=={p.name for p in stage.iterdir()} and all((out/p.name).read_bytes()==p.read_bytes() for p in stage.iterdir()),"immutable_output_conflict")
            else:
                stage.rename(out)
        return receipt


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("package",type=Path)
    ap.add_argument("output",type=Path)
    args=ap.parse_args()
    print(json.dumps(build(args.package,args.output),sort_keys=True))
