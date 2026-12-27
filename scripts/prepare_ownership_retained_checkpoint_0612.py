#!/usr/bin/env python3
"""Immutable private source witness for exact 06:12 UTC archived delta.
Same-day SEC first restatement is independently compared, never admitted.
"""
import argparse, gzip, hashlib, json, re, tarfile, tempfile
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import prepare_ownership_retained_checkpoint_2217 as prior
import prepare_ownership_retained_checkpoint_0500 as p50
from prepare_ownership_march_raw_witness import local, DATES, number, norm

SOURCE="59c1d1097a1ab9b4bc9513e618e29babaae5097b"
ROOT="5c4b4f2442966ec9cca209c807d1fe3b7a836b3f"
OLD=("d85732a18a3885072e98ec6e712a673345d91cc9","2a61c7de84d51672b2796a448244799a3ff1d267840392b0734f47c9b08fc7f0")
NEW=("99d54f151cfdfb0aadbc159b04dc5ec4b8e20efd","464c052db82f065e123288ea4d0addae1fc76548ccde48790543e34a0bf951cc")
SHARD="93b68adf5b9eda371d4345b4fab924f746db0123f65dbfc646d74c171527aa33"
DELTA="25345a6ae2bea40b885b7b272d6101b9afc9d7232af52d624ebb921e2cce8dbc"
COHORT="5153bd9b089f1dc41c04a9d17f1163230ed8f8ba4b5115863ee6490b491a3e71"
FORMS={"13F-HR","13F-HR/A","NPORT-P"}
DEP_PINS={**p50.DEP_PINS,"prepare_ownership_retained_checkpoint_0500.py":"54a2c255beb959bd02605b8e8fba15d71d4ec9c1a0c3a83b1470b615ae30cc2b"}
PAIR_HOLD="same_scope_revision_requires_owning_review"
need=prior.need
sha=prior.sha

def select(before,after):
    old={a for a,r in before.items() if r["status"]=="archived"}
    new={a for a,r in after.items() if r["status"]=="archived"}
    need(old<=new and (len(old),len(new))==(191200,191324),"archive_monotonicity")
    delta={a:after[a] for a in new-old}
    need(len(delta)==124 and prior.key_pin(delta)==DELTA,"archive_delta_pin")
    need(all(a==r["accession"] and r["release_asset_sha256"]==SHARD for a,r in delta.items()),"archive_member_scope")
    selected={a:r for a,r in delta.items() if r["form"] in FORMS and r["normalized_files"]}
    need(prior.key_pin(selected)==COHORT and Counter(r["form"] for r in selected.values())=={"NPORT-P":100,"13F-HR":5,"13F-HR/A":1},"position_cohort_pin")
    for a,r in selected.items():
        lane="13f" if r["form"].startswith("13F-") else "funds"
        need(r["normalized_files"]==[f"history/normalized/{lane}/{a}.json.gz"],"normalized_pointer")
    return selected,delta

def checked_originals(raw,r):
    p50.check_header_filer(raw,r["cik"])
    meta,nodes=p50._originals(raw,r)
    if meta["family"]=="firm":
        # Only direct primary-form credential CIK and actual holdings report
        # count/value; never a nested other-manager CIK as reporter evidence.
        docs=[]
        for doc in re.findall(rb"<DOCUMENT>(.*?)</DOCUMENT>",raw,re.S|re.I):
            typ=re.search(rb"<TYPE>\s*([^\r\n<]+)",doc,re.I)
            if typ and typ.group(1).decode().strip().upper()==r["form"]:
                docs.append(ET.fromstring(re.search(rb"<XML>\s*(.*?)\s*</XML>",doc,re.S|re.I).group(1)))
        need(len(docs)==1,"primary_form")
        root=docs[0]
        creds=[x for x in root.iter() if local(x)=="credentials"]
        ck=[norm(y.text).zfill(10) for x in creds for y in x if local(y)=="cik"]
        need(ck==[r["cik"]],"primary_credentials_cik")
        def literal(tag):
            x=[norm(x.text) for x in root.iter() if local(x)==tag]
            need(len(x)==1,"summary_"+tag)
            return x[0]
        need(int(literal("tableentrytotal"))==len(nodes),"summary_count")
        vals=[number(next(x.text for x in node if local(x)=="value")) for node in nodes]
        need(sum(vals,Decimal(0))==number(literal("tablevaluetotal")),"summary_value")
        meta.update(source_summary_count=len(nodes),source_summary_value_usd=str(sum(vals,Decimal(0))),
                    source_report_type=literal("reporttype"),
                    reported_include_manager_count=int(literal("otherincludedmanagerscount")))
    return meta,nodes

def pair_comparison(a,ar,b,br):
    """Private two-vintage comparison, not canonical dates or trade events."""
    if not (a["form"]=="13F-HR" and b["form"]=="13F-HR/A" and
            b["amendment_type"]=="RESTATEMENT" and b["amendment_number"]=="1" and
            a["reporter_id"]==b["reporter_id"] and a["portfolio_date"]==b["portfolio_date"] and
            datetime.fromisoformat(a["accepted_at"])<datetime.fromisoformat(b["accepted_at"]) and
            a["public_filing_date"]<=b["public_filing_date"] and
            a["source_report_type"]==b["source_report_type"]=="13F HOLDINGS REPORT" and
            a["reported_include_manager_count"]==b["reported_include_manager_count"]==0 and
            not any(r.get("other_managers") for r in ar+br)):
        return [],"unverified_restatement_pair"
    def index(rows):
        result=defaultdict(list);unresolved=[]
        for r in rows:
            if not r.get("security_id_candidate") or not r.get("quantity_unit"):
                unresolved.append(r);continue
            result[(r["security_id_candidate"],r["quantity_unit"],r.get("put_call") or "")].append(r)
        return result,unresolved
    x,xu=index(ar); y,yu=index(br)
    rows=[]
    def emit(p,q,event,reason=None):
        def ptr(r):
            return {k:r[k] for k in ("accession","ordinal","source_sha256","normalized_git_blob","normalized_ordinal_sha256","raw_source_ordinal_xml_sha256")}
        first=a if p else b
        latest=a if event=="unchanged" else b
        rows.append({"event":event,"hold_reason":reason,"before":[ptr(r) for r in p],"after":[ptr(r) for r in q],
                     "original_accession":a["accession"],"restatement_accession":b["accession"],
                     "portfolio_date":a["portfolio_date"],"original_accepted_at":a["accepted_at"],"restatement_accepted_at":b["accepted_at"],
                     "original_public_filing_date":a["public_filing_date"],"restatement_public_filing_date":b["public_filing_date"],
                     "first_observed_public_disclosure_candidate":first["public_filing_date"] if event!="held" else None,
                     "latest_position_specific_update_candidate":latest["public_filing_date"] if event!="held" else None,
                     "first_observed_acceptance_candidate":first["accepted_at"] if event!="held" else None,
                     "latest_position_specific_acceptance_candidate":latest["accepted_at"] if event!="held" else None,
                     "effective_date":None,"trade_date":None,"canonical_eligible":False,
                     "lineage_scope":"two_retained_source_vintages_only"})
    if xu or yu:emit(xu,yu,"held","unresolved_source_identity")
    for key in sorted(x.keys()|y.keys()):
        p,q=x.get(key,[]),y.get(key,[])
        if len(p)>1 or len(q)>1 or any(r["holds"] for r in p+q):
            emit(p,q,"held","ambiguous_or_held_source_line");continue
        if (not p or not q) and (xu or yu):
            emit(p,q,"held","unmatched_with_unresolved_source_keys");continue
        if p and q:
            if any(p[0].get(k)!=q[0].get(k) for k in ("class","investment_discretion","other_managers")):
                emit(p,q,"held","changed_scope");continue
            ev="unchanged" if all(Decimal(p[0][k])==Decimal(q[0][k]) for k in ("quantity","value_usd")) else "amended"
        else:ev="removed" if p else "new"
        emit(p,q,ev)
    need(sum(len(r["before"]) for r in rows)==len(ar) and sum(len(r["after"]) for r in rows)==len(br),"pair_ordinal_conservation")
    return rows,None

def build(inp,out):
    before=prior.ledger(inp/"before.gz",OLD);after=prior.ledger(inp/"after.gz",NEW)
    selected,delta=select(before,after);del before,after
    trees=prior.lane_trees(inp)
    p=inp/(SHARD+".tar");need(prior.file_sha(p)==SHARD,"raw_shard_hash")
    filings={};groups=[];scopes=defaultdict(list);excluded=[]
    with tarfile.open(p,"r:") as t:
        members=Counter(m.name for m in t.getmembers())
        for a,r in sorted(delta.items()):
            m=t.getmember(r["raw_file"]);need(m.isfile() and members[m.name]==1 and m.size==r["archive_bytes"],"raw_member_bounds")
            comp=t.extractfile(m).read(); raw=gzip.decompress(comp)
            need(len(raw)==r["raw_bytes"] and sha(raw)==r["sha256"],"raw_member_hash")
            if a not in selected:
                h=raw.split(b"<DOCUMENT>",1)[0]
                def one(pat):
                    v=re.findall(pat,h,re.M);need(len(v)==1,"excluded_header");return v[0].decode()
                need(one(rb"^ACCESSION NUMBER:[ \t]*(\S+)")==a and one(rb"^CONFORMED SUBMISSION TYPE:[ \t]*(.+?)\r?$")==r["form"],"excluded_identity")
                filed=one(rb"^FILED AS OF DATE:[ \t]*(\d{8})")
                need(datetime.strptime(filed,"%Y%m%d").date().isoformat()==r["filing_date"],"excluded_filing_date")
                prd=re.findall(rb"^CONFORMED PERIOD OF REPORT:[ \t]*(\d{8})",h,re.M)
                period=datetime.strptime(prd[0].decode(),"%Y%m%d").date().isoformat() if len(prd)==1 else None
                reason="non_position_form" if r["form"] not in FORMS else "outside_priority_no_normalized_pointer"
                if r["form"] in FORMS:need(period is not None and period not in DATES,"missing_priority_normalized_pointer")
                excluded.append({"accession":a,"form":r["form"],"source_sha256":r["sha256"],"compressed_member_sha256":sha(comp),"header_portfolio_date":period,"public_filing_date":r["filing_date"],"reason":reason})
                continue
            lane="13f" if r["form"].startswith("13F-") else "funds"
            f=a+".json.gz";e=trees[lane][f];b=(inp/lane/f).read_bytes()
            need(len(b)==e["size"] and prior.git(b)==e["sha"],"normalized_tree_blob")
            meta,rows,gs=prior.make_filing(r,raw,comp,b,e["sha"])
            filings[a]=meta
            if meta["reporter_id"]:scopes[(meta["family"],meta["reporter_id"],meta["portfolio_date"])].append(a)
            groups.extend(dict(g,accession=a) for g in gs)
            prior.write_jsonl(out/(a+".jsonl.gz"),rows)
    def read(a):
        with gzip.open(out/(a+".jsonl.gz"),"rt") as stream:return [prior.parse(x) for x in stream]
    competing={a for aa in scopes.values() if len(aa)>1 for a in aa}
    pair_rows=[];pair_receipts=[]
    for key,aa in scopes.items():
        if len(aa)!=2 or set(filings[a]["form"] for a in aa)!={"13F-HR","13F-HR/A"}:continue
        old=next(a for a in aa if filings[a]["form"]=="13F-HR");new=next(a for a in aa if filings[a]["form"]=="13F-HR/A")
        events,hold=pair_comparison(filings[old],read(old),filings[new],read(new))
        pair_rows.extend(events)
        pair_receipts.append({"original_accession":old,"restatement_accession":new,"hold":hold,"event_counts":dict(Counter(r["event"] for r in events))})
    candidates=Counter();held=Counter();periods=Counter();counts=Counter();reasons=Counter();rejects=[]
    for n in range(0,len(filings),40):
        chunk=[]
        for a in sorted(filings)[n:n+40]:
            meta=filings[a];group=(meta["portfolio_date"],meta["family"]);periods[group]+=1
            revision=PAIR_HOLD if a in competing else "unpaired_amendment" if meta["form"].endswith("/A") else None
            if revision:meta["whole_filing_holds"]=sorted(set(meta["whole_filing_holds"])|{revision})
            for r in read(a):
                if revision:r["holds"]=sorted(set(r["holds"])|{revision});r["disposition"]="held"
                if r["holds"]:
                    held[group]+=1;reasons.update(r["holds"])
                    rejects.append({k:r[k] for k in ("accession","ordinal","source_sha256","normalized_git_blob","normalized_ordinal_sha256","holds")})
                else:candidates[group]+=1
                counts["source_rows"]+=1
                counts["native_isin_recovered"]+=bool(r.get("isin_attribute_recovery"))
                counts["conditional_currency_recovered"]+=r.get("source_denomination_basis")=="direct_currencyConditional_attributes" and not r.get("currency")
                counts["zero_cusip_sentinel"]+=r.get("cusip_reported")=="000000000"
                chunk.append(r)
            (out/(a+".jsonl.gz")).unlink()
        prior.write_jsonl(out/f"rows-{n//40+1:02d}.jsonl.gz",chunk)
    need(sum(f["source_position_count"] for f in filings.values())==counts["source_rows"]==sum(candidates.values())+sum(held.values()),"row_denominator")
    need(len(rejects)==sum(held.values()) and len(filings)+len(excluded)==len(delta),"rejection_denominator")
    for name,rs in [("filings",[filings[a] for a in sorted(filings)]),("held-ordinals",rejects),("repeated-source-groups",groups),("excluded-archive",excluded),("pair-comparison",pair_rows)]:
        prior.write_jsonl(out/(name+".jsonl.gz"),rs)
    receipt={"source_revision":SOURCE,"source_tree":ROOT,"source_ledger_pins":[OLD,NEW],"raw_shard_sha256":SHARD,
             "delta_keys_sha256":DELTA,"selected_keys_sha256":COHORT,"new_archive_accessions":len(delta),"position_filings":len(filings),
             "excluded_archive":dict(Counter(r["reason"] for r in excluded)),"partitions":[{"portfolio_date":k[0],"family":k[1],"filings":periods[k],"candidate_rows":candidates[k],"held_rows":held[k]} for k in sorted(periods)],
             "source_rows":counts["source_rows"],"candidate_rows":sum(candidates.values()),"held_rows":sum(held.values()),"canonical_admitted_rows":0,"scoped_remaining":0,
             "reason_occurrences":dict(reasons),"source_counts":dict(counts),"pair_receipts":pair_receipts,"pair_event_counts":dict(Counter(r["event"] for r in pair_rows)),
             "payload_sha256":{x.name:prior.file_sha(x) for x in sorted(out.iterdir())},
             "limitations":["Source-only witness; no canonical eligibility or identity admission.","Pair dates/events only bounded two-vintage evidence, whole scope remains held.","No effective or trade date inferred. Outside-priority originals lacking a normalized pointer are excluded, not counted as normalized source rows."]}
    (out/"receipt.json").write_bytes(prior.enc(receipt));return receipt

def prepare(inp,out):
    for name,pin in DEP_PINS.items():need(prior.file_sha(Path(__file__).with_name(name))==pin,"dependency_pin")
    with patch.multiple(prior,ROOT=ROOT,SHARD=SHARD,originals=checked_originals,apply_holds=p50.scoped_holds,build=build):
        return prior.prepare(inp,out)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("input",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();print(json.dumps(prepare(a.input,a.output),indent=2,sort_keys=True))
