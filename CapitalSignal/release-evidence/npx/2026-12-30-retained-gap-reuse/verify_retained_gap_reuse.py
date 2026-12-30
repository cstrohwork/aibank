#!/usr/bin/env python3
"""Read-only exact retained-gap reuse preflight. No SEC or provider I/O, no archive writes.

Inputs: exact separately pinned current shared archive and Q2 catalogue, immutable
isolated release receipt + tar, prior independently readback source receipt.
Only propose physically verified originals absent from shared archive. Never mark
archived, parse/admit rows, dispatch ingestion, or change any shared route.
"""
import argparse
import collections
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import tarfile

ACC=re.compile(r"\d{10}-\d{2}-\d{6}\Z")
FORMS={"N-PX","N-PX/A"}
MAIN=re.compile(r"[a-f0-9]{40}\Z")
MAX_RAW=2_000_000
MAX_TAR=1_000_000
MAX_META=30_000_000

def require(x,why):
    if not x:raise ValueError(why)

def sha(b):return hashlib.sha256(b).hexdigest()
def git_blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def packed(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()

def unique_pairs(pairs):
    x={}
    for k,v in pairs:
        require(k not in x,"duplicate JSON key")
        x[k]=v
    return x

def decode(raw):return json.loads(raw,object_pairs_hook=unique_pairs)

def pinned(path,expected,limit):
    require(type(expected["bytes"]) is int and 0<expected["bytes"]<=limit,"input size bound")
    with Path(path).open("rb") as stream: raw=stream.read(expected["bytes"]+1)
    require(len(raw)==expected["bytes"] and sha(raw)==expected["sha256"],"input length or SHA "+str(path))
    if "git_blob" in expected:require(git_blob(raw)==expected["git_blob"],"Git blob "+str(path))
    return raw

def ungzip(b,limit):
    with gzip.GzipFile(fileobj=io.BytesIO(b)) as f:
        raw=f.read(limit+1)
    require(len(raw)<=limit,"decompressed bound")
    return raw

def identity(row):
    return tuple(row.get(k) for k in ("accession","cik","form","filing_date","source"))

def literal_header(raw, row):
    require(raw.count(b"</SEC-HEADER>")==1,"SEC header delimiter")
    h=raw.split(b"</SEC-HEADER>",1)[0]
    labels=(("ACCESSION NUMBER",row["accession"]),
            ("CONFORMED SUBMISSION TYPE",row["form"]),
            ("FILED AS OF DATE",row["filing_date"].replace("-","")),
            ("CENTRAL INDEX KEY",row["cik"]))
    for k,v in labels:
        found=re.findall(rb"(?mi)^[ \t]*"+k.encode()+rb":[ \t]*([^\r\n]+?)[ \t]*\r?$",h)
        require(found==[v.encode()],"SEC header mismatch "+k+" "+row["accession"])
    p=re.findall(rb"(?mi)^[ \t]*CONFORMED PERIOD OF REPORT:[ \t]*(\d{8})[ \t]*\r?$",h)
    require(len(p)==1,"SEC header period ambiguous")
    return p[0].decode()

def verify(paths,p):
    require(p.get("schema")=="retained-gap-adoption-preflight-v1" and MAIN.fullmatch(p["main"]),"pins schema")
    raw=pinned(paths["archive"],p["archive"],MAX_META)
    whole=decode(ungzip(raw,180_000_000))
    require(isinstance(whole,dict),"archive structure")
    current={k:v for k,v in whole.items() if v.get("form") in FORMS and v.get("filing_date","").startswith("2026-")}
    del whole,raw
    require(all(ACC.fullmatch(k) and v.get("accession")==k and v.get("status")=="archived" and
        re.fullmatch(r"[0-9a-f]{64}",v.get("sha256","")) and type(v.get("raw_bytes")) is int and
        v["raw_bytes"]>0 for k,v in current.items()), "current archive source pins unresolved")
    require(len(current)==p["expected_shared_npx"],"shared count mismatch")
    raw=pinned(paths["catalogue"],p["catalogue"],MAX_META)
    whole=decode(ungzip(raw,70_000_000))
    require(isinstance(whole,list),"catalogue structure")
    cat={}
    for v in whole:
        if v.get("form") not in FORMS:continue
        k=v.get("accession","")
        require(ACC.fullmatch(k) and k not in cat and v["filing_date"][:7] in ("2026-04","2026-05","2026-06"),
                "Q2 catalogue uniqueness and filing period")
        cat[k]=v
    del whole,raw
    missing=sorted(cat.keys()-current.keys())
    require(len(cat)==p["expected_q2_catalogue"] and len(missing)==p["expected_missing"] and
            sha(packed(missing))==p["expected_missing_roster_sha256"],"actual Q2 missing roster drift")
    require(all(identity(cat[k])==identity(current[k]) for k in cat.keys()&current.keys()),"catalogue/shared identity drift")
    release_receipt=pinned(paths["release_receipt"],p["release_receipt"],100_000)
    original=decode(release_receipt)
    prior=decode(pinned(paths["independent_receipt"],p["independent_receipt"],100_000))
    require(original["retained_captures"]==39 and original["remaining_missing"]==0 and not original["errors"] and
            len(original["captured"])==39 and prior["isolated_archive_verified"]==39 and len(prior["records"])==39,
            "retained independent receipt completeness")
    require(prior["assets"]=={"gap-receipt.json":p["release_receipt"]["sha256"],
            "npx-isolated-gap-originals.tar":p["tar"]["sha256"]},"prior isolated pack pins")
    by_acc={v["accession"]:v for v in prior["records"]}
    require(len(by_acc)==39 and set(by_acc)==set(original["captured"]) and set(by_acc)<=cat.keys() and
            set(missing)<=by_acc.keys(),"retained gap coverage mismatch")
    tarbytes=pinned(paths["tar"],p["tar"],MAX_TAR)
    adopted=[]; reuse=[]
    with tarfile.open(fileobj=io.BytesIO(tarbytes),mode="r:") as tar:
        members=tar.getmembers()
        names=[m.name for m in members]
        require(len(names)==40 and len(set(names))==40 and
              set(names)==({"gap-receipt.json"}|{k+".txt.gz" for k in by_acc}) and
              all(m.isfile() for m in members),"tar member roster")
        require(tar.extractfile("gap-receipt.json").read()==release_receipt,"embedded receipt bytes")
        for k in sorted(by_acc):
            old=by_acc[k];captured=original["captured"][k]
            require(identity(old)==identity(captured)==identity(cat[k]),"exact catalogue and retained source identity "+k)
            require(all(old.get(n)==captured.get(n) for n in ("sha256","raw_bytes","archive_bytes","gzip_sha256")),
                    "prior independent original pins "+k)
            member=k+".txt.gz"; b=tar.extractfile(member).read()
            require(len(b)==old["archive_bytes"] and sha(b)==old["gzip_sha256"],"retained gzip bytes "+k)
            raw=ungzip(b,MAX_RAW)
            require(len(raw)==old["raw_bytes"] and sha(raw)==old["sha256"],"retained original bytes "+k)
            h=literal_header(raw,old)
            row={"accession":k,"cik":old["cik"],"form":old["form"],"filing_date":old["filing_date"],
                 "source_url":old["source"],"raw_sha256":old["sha256"],"raw_bytes":len(raw),
                 "gzip_sha256":sha(b),"gzip_bytes":len(b),"tar_member":member,
                 "literal_sec_header_reporting_period_yyyymmdd":h,
                 "prior_independent_parse_state":old["parse_state"],
                 "prior_independent_report_period":old.get("report_period"),
                 "prior_independent_proposals":old.get("proposals"),
                 "prior_independent_error":old.get("error"),"canonical_admission":False}
            if k in current:
                a=current[k]
                require(identity(a)==identity(old) and a["sha256"]==old["sha256"] and
                        a["raw_bytes"]==old["raw_bytes"],"existing shared original conflict "+k)
                row.update(disposition="already_shared_exact_do_not_repeat",current_shared_asset_url=a.get("release_asset_url"),
                           current_shared_asset_sha256=a.get("release_asset_sha256"))
                adopted.append(row)
            else:
                require(k in missing,"unknown gap after roster proof")
                row.update(disposition="verified_retained_original_available_for_shared_writer_only")
                reuse.append(row)
    require([x["accession"] for x in reuse]==missing and len(adopted)==39-len(missing),"final set equality")
    return {"schema":"retained-gap-physical-reuse-receipt-v1","main":p["main"],"pins":p,
            "shared_npx_source_pinned":len(current),"q2_catalogue_npx":len(cat),
            "q2_catalogue_already_shared":len(cat)-len(missing),
            "current_gap_roster_sha256":sha(packed(missing)),
            "retained_verified_originals":39,"already_shared_exact":len(adopted),
            "remaining_gap_originals_available":len(reuse),"unarchived_without_retained_original":0,
            "remaining_form_counts":dict(collections.Counter(x["form"] for x in reuse)),
            "remaining_prior_parse_counts":dict(collections.Counter(x["prior_independent_parse_state"] for x in reuse)),
            "remaining_retained_raw_bytes":sum(x["raw_bytes"] for x in reuse),
            "remaining_retained_gzip_bytes":sum(x["gzip_bytes"] for x in reuse),
            "remaining_prior_parsed_proposals":sum(x["prior_independent_proposals"] or 0 for x in reuse),
            "existing_holds_preserved":True,"actual_SEC_requests":0,"shared_archive_writes":0,
            "canonical_admitted_rows":0,"source_coverage_final_calendar_close":False,
            "production_acceptance":False,"archive_reuse_requires_current_writer_lease_and_fresh_readback":True,
            "already_shared":adopted,"available_for_writer_reuse":reuse}

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--pins",required=True,type=Path)
    for k in ("archive","catalogue","release_receipt","independent_receipt","tar"):
        a.add_argument("--"+k.replace("_","-"),required=True,type=Path)
    args=a.parse_args();p=decode(args.pins.read_bytes())
    print(json.dumps(verify(vars(args),p),sort_keys=True,indent=2))
if __name__=="__main__":main()
