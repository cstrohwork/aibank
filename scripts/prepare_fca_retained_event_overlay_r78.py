"""Reference-only, read-only FCA event projection for #75.

Use the exact retained R77 archive and receipt; do not create a replacement
vintage, acquire source HTML, or send these events to the SEC/ordinary-share
store. Output is a private pointer ledger, not another holdings database.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import zipfile
from collections import Counter
from datetime import date

from audit_fca_retained_threshold_stage_r77 import audit, require, NULLS, DATES, RIGHTS, PCTS

R77_RECEIPT_SHA = "db20a36b9f954ad9c3eeb01c1b9cf4775d26b0ad465c012031dbffd8778013d6"
GRAIN = "threshold_event_rights_not_portfolio"
STATUS = "reported_current_document_date_not_initial_lineage"
RULE = "fca_retained_event_read_view_v1"
HOLD = "withhold_from_canonical_aggregation"
EFFECTIVE_BASIS = "reported_threshold_crossing_not_trade"
SOURCE = "fca_nsm_tr1"

def digest(data):
    return hashlib.sha256(data).hexdigest()

def encode(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")

def same_fields(source, view, allowed):
    return all(k in view and view[k]==v for k,v in source.items() if k not in allowed)

def build_view(doc_bytes, pos_bytes, quarantine_bytes):
    """Construct a transient typed view, preserving immutable original bytes."""
    d,p,q=map(json.loads,(doc_bytes,pos_bytes,quarantine_bytes))
    require(d["source"]==p["source"]==SOURCE, "not FCA threshold source")
    require(d["source_document_id"]==p["source_document_id"]==q["source_document_id"] and
            p["position_id"]==q["position_id"] and p["security_id"]==q["security_id"],
            "source relationship conflict")
    require(q["disposition"]==HOLD and p["aggregation_eligibility"].startswith("withheld"),
            "original source hold absent")
    require(all(x in p and p[x] is None for x in NULLS), "unknown field promoted")
    require(all(d[x] is None for x in NULLS[:3]), "source document dates promoted")
    require(p["effective_date_basis"]==EFFECTIVE_BASIS and
            p["effective_or_transaction_date"]==p["threshold_crossing_date"],
            "legacy event alias not explicitly evidenced")
    require(all(p[x]==d[x] for x in DATES), "reported date mismatch")
    crossing,notified,publication=(date.fromisoformat(p[x]) for x in DATES)
    require(crossing<=notified<=publication,"source chronology")
    require(p.get("source_vintage_available_from")==d.get("source_vintage_available_from"),"availability mismatch")
    require("event_date_basis" not in p and "source_grain" not in p and
            "canonical_eligible" not in p and "canonical_eligible" not in d, "not unmodified legacy input")
    cens=p.get("current_censor_status")
    if cens:
        require(p["total_voting_rights"] is None and p["total_voting_pct"] is None and
                all(p[x] is None for x in cens),"censored field promoted")
    document=dict(d)
    row=dict(p)
    for item in (document,row):
        item["source_grain"]=GRAIN
        item["canonical_eligible"]=False
        item["document_publication_date_status"]=STATUS
        item["source_vintage_available_from"]=item.get("source_vintage_available_from")
        # The three independently retained reported dates survive without
        # promoting the current document date to first public filing.
    document["reported_document_publication_date"]=d["source_document_publication_date"]
    document["supplied_document_publication_date"]=None
    document["supplied_position_amendment_date_unverified"]=None
    row["event_date_basis"]=row.pop("effective_date_basis")
    row["effective_or_transaction_date"]=None
    row["portfolio_as_of_date_basis"]="not_a_portfolio_disclosure"
    row["supplied_position_amendment_date_unverified"]=None
    require(same_fields(d,document,set()) and
            same_fields(p,row,{"effective_date_basis","effective_or_transaction_date"}),"non-date field changed")
    require(all(row[x]==p[x] for x in (*RIGHTS,*PCTS,*DATES)),"rights or date changed")
    require(all(row[x] is None for x in NULLS) and row["effective_or_transaction_date"] is None,
            "projected unknown promoted")
    return document,row,q

def reference(artifact_id, archive_pin, path, manifest, doc_bytes, pos_bytes, quarantine_bytes):
    document,row,q=build_view(doc_bytes,pos_bytes,quarantine_bytes)
    return {
        "schema":RULE,
        "artifact_id":artifact_id,"archive_sha256":archive_pin,"manifest_path":path,
        "manifest_sha256":digest(manifest),
        "source_document_id":document["source_document_id"],"position_id":row["position_id"],
        "original_source_document_row_sha256":digest(doc_bytes),
        "original_position_row_sha256":digest(pos_bytes),
        "original_quarantine_row_sha256":digest(quarantine_bytes),
        "typed_document_view_sha256":digest(encode(document)),
        "typed_position_view_sha256":digest(encode(row)),
        "preserved_hold":q["disposition"],
        "canonical_eligible":False,
    }

def reopen_reference(pointer, artifact_directory, independently_reviewed_archive_pins):
    """Use only an independently pinned archive and its exact original rows.

    Never trust mutable overlay metadata to authorize an archive or change
    fields. Re-derive the entire reference and compare; no raw-source claim.
    """
    aid=pointer["artifact_id"]
    pin=independently_reviewed_archive_pins.get(aid)
    require(pin is not None and pin==pointer["archive_sha256"],"unknown independently pinned archive")
    f=artifact_directory/f"{aid}.zip"
    require(digest(f.read_bytes())==pin,"archive fingerprint disagreement")
    with zipfile.ZipFile(f) as z:
        require(z.testzip() is None,"archive CRC")
        path=pointer["manifest_path"]
        require(path.startswith("staged/fca_nsm_tr1/") and path.endswith("/manifest.json"),"manifest path")
        prefix=path.rsplit("/",1)[0]+"/"
        mb=z.read(path)
        doc,pos,hold=(z.read(prefix+filename) for filename in
                      ("source_documents.jsonl","positions.jsonl","quarantine.jsonl"))
        require(reference(aid,pin,path,mb,doc,pos,hold)==pointer,"reference or projection disagreement")
        return build_view(doc,pos,hold)

def write_immutable(path, payload):
    """Idempotent output; never replace a differing prior handoff."""
    if path.exists():
        require(path.is_file() and not path.is_symlink() and path.read_bytes()==payload,
                "existing output differs; held")
    else:
        with path.open("xb") as handle:
            handle.write(payload)

def prepare(receipt_path, archive_root, private_output, aggregate_output):
    input_root=archive_root.resolve()
    outputs=(private_output.resolve(),aggregate_output.resolve())
    require(outputs[0]!=outputs[1] and all(x!=receipt_path.resolve() and
            not x.is_relative_to(input_root) for x in outputs),
            "unsafe output overlaps retained input")
    receipt_bytes=receipt_path.read_bytes()
    require(digest(receipt_bytes)==R77_RECEIPT_SHA,"R77 aggregate pin")
    receipt=json.loads(receipt_bytes)
    pins=receipt["archive_pins"]
    # Exact independent replay of immutable factual archive, not original HTML.
    require(encode(audit(pins,archive_root))==encode(receipt),"R77 regression mismatch")
    pin_map={i:p for i,p,_ in pins}
    pointers=[]; stats=Counter()
    for aid,pin,_ in pins:
        with zipfile.ZipFile(archive_root/f"{aid}.zip") as z:
            r=json.loads(z.read("receipt.json"))
            for bundle in r["staged"]:
                path="staged/"+bundle["manifest_path"]
                prefix=path.rsplit("/",1)[0]+"/"
                mb=z.read(path)
                doc,pos,q=(z.read(prefix+x) for x in ("source_documents.jsonl","positions.jsonl","quarantine.jsonl"))
                ptr=reference(aid,pin,path,mb,doc,pos,q)
                document,row,hold=reopen_reference(ptr,archive_root,pin_map)
                require(document["canonical_eligible"] is row["canonical_eligible"] is False,"eligibility changed")
                stats["legacy_alias_cleared"]+=row["effective_or_transaction_date"] is None
                stats["threshold_rights_nonadditive"]+=1
                stats["original_source_holds_preserved"]+=hold["disposition"]==HOLD
                stats["current_censored"]+=bool(row.get("current_censor_status"))
                stats["current_numeric"]+=row["total_voting_pct"] is not None
                stats["explicit_vintage_availability_null"]+=row["source_vintage_available_from"] is None
                stats["all_dates_separately_preserved"]+=all(row[x]==document[x] for x in DATES)
                pointers.append(ptr)
    pointers.sort(key=lambda p:p["position_id"])
    require(len(pointers)==len({p["position_id"] for p in pointers})==213,"bounded count")
    require(len({p["source_document_id"] for p in pointers})==213,"document count")
    require(stats["current_censored"]==15 and stats["current_numeric"]==198,"censor denominator")
    # Reopen an actual retained reference against tampered pointer fields.
    base=pointers[0]; negatives=[]
    for field,value in (("archive_sha256","0"*64),("position_id","invalid"),
                        ("typed_position_view_sha256","0"*64),("canonical_eligible",True),
                        ("original_position_row_sha256","0"*64),("preserved_hold","release")):
        forged=dict(base); forged[field]=value
        try: reopen_reference(forged,archive_root,pin_map)
        except (ValueError,KeyError): negatives.append(field)
        else: raise ValueError("negative reference accepted: "+field)
    # Adversarial original row changes can't pass the strict actual view gate.
    with zipfile.ZipFile(archive_root/f"{base['artifact_id']}.zip") as z:
        prefix=base["manifest_path"].rsplit("/",1)[0]+"/"
        doc,pos,q=(z.read(prefix+x) for x in ("source_documents.jsonl","positions.jsonl","quarantine.jsonl"))
        for field,value in (("shares","1"),("portfolio_as_of_date","2026-03-31"),
                            ("original_public_filing_date","2026-03-31"),("trade_date","2026-03-31"),
                            ("effective_or_transaction_date","2026-03-31"),("native_currency","GBP")):
            altered=json.loads(pos); altered[field]=value
            if altered==json.loads(pos): continue
            try: build_view(doc,encode(altered),q)
            except ValueError: negatives.append("original_"+field)
            else: raise ValueError("negative actual row accepted: "+field)
    require(len(negatives)==12,"negative gate count")
    # No raw or full position data in handoff. The original source archive and
    # ledger must never be replaced or re-published by this code.
    data=b"".join(encode(p)+b"\n" for p in pointers)
    write_immutable(private_output,data)
    result={"schema":RULE,"r77_receipt_sha256":R77_RECEIPT_SHA,"artifact_count":len(pins),
            "pointer_count":len(pointers),"pointer_ledger_sha256":digest(data),
            "stats":dict(stats),"negative_checks_rejected":negatives,
            "source_requests":0,"new_economic_rows":0,"canonical_admitted":0,"canonical_writes":0,
            "ordinary_shares_verified":0,"identity_resolution_approved":0,
            "scope":"read-only #75 reference view, not a new stage-v2 vintage or consumer admission; reported factual evidence only, raw HTML absent; all conditional rights/identity/lineage and source holds survive",
            "next_action":"#75 review pointer adapter and typed event store contract; #53 dated legal identity/class; #21 conditional scope freeze. No public row redistribution."}
    write_immutable(aggregate_output,json.dumps(result,indent=2,sort_keys=True).encode()+b"\n")
    print(json.dumps(result,sort_keys=True))

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("r77_receipt",type=Path)
    parser.add_argument("archive_directory",type=Path)
    parser.add_argument("private_reference_ledger",type=Path)
    parser.add_argument("aggregate_receipt",type=Path)
    a=parser.parse_args()
    prepare(a.r77_receipt,a.archive_directory,a.private_reference_ledger,a.aggregate_receipt)
