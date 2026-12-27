#!/usr/bin/env python3
"""Private source-witness stage for 42 new March N-PORT originals, not admission.

Offline, input pins exact, separate source-only and held ordinal ledgers. Prior
same-registrant cache is used ONLY to flag potentially competing series/vintages.
A prior normalized pointer cannot prove legal identity, chronology or amendment.
"""
import argparse
import gzip
import json
import re
import tarfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
import prepare_ownership_retained_checkpoint_2217 as prior
import prepare_ownership_retained_checkpoint_0500 as p50
from prepare_ownership_march_raw_witness import cusip_valid, isin_valid

SOURCE="c0c53e33d6a3edfa42f9c1292337f5a104412c86"
ROOT="17d74661a0c6728dcbc0ad0543b1be0d21f06fe7"
OLD=("99d54f151cfdfb0aadbc159b04dc5ec4b8e20efd","464c052db82f065e123288ea4d0addae1fc76548ccde48790543e34a0bf951cc")
NEW=("5a1f5aacfddf958d90a1a7daba4de6ed1b816dc3","776d5004a44fddddbb18e74551bd468b3f268b48e6c266c13eeb141831119b0b")
SHARD="493e6d58b966bea54d6094514bd0bc768a2540cb84f8cae377d357a336d877d9"
DELTA="c9b0450dc60e625cb4faf76823baa9c07257d9e05de87fd439e64cd0945afe65"
COHORT="f2f98a3c6d35904db131889ec6f50110f5bbbb04b90171a4c51b588f99009e71"
EXCLUDED="0001410368-26-051377"
CIK="0001027263"
PERIOD="2026-03-31"
DEP_PINS={**p50.DEP_PINS,"prepare_ownership_retained_checkpoint_0500.py":"54a2c255beb959bd02605b8e8fba15d71d4ec9c1a0c3a83b1470b615ae30cc2b"}
need=prior.need
source_originals=prior.originals
OVERLAP="same_series_period_prior_retained_vintage_review"
COMPETING="same_series_period_competing_original_in_batch"
NATIVE_CONFLICT="whole_filing_conflicting_valid_native_identifier_literals"

def strict_header(raw, r):
    h=raw.split(b"<DOCUMENT>",1)[0]
    def item(label, fmt):
        # Capture the complete literal and reject any second declaration,
        # including noncalendar text or trailing characters.
        vals=re.findall(rb"^"+re.escape(label)+rb"[ \t]*(.*?)\r?$",h,re.M)
        need(len(vals)==1 and re.fullmatch(fmt,vals[0]) is not None,"strict_header_"+label.decode())
        return vals[0].decode("ascii")
    need(item(b"ACCESSION NUMBER:",rb"\d{10}-\d{2}-\d{6}")==r["accession"],"header_accession")
    need(item(b"CONFORMED SUBMISSION TYPE:",rb"NPORT-P")==r["form"],"header_form")
    period=datetime.strptime(item(b"CONFORMED PERIOD OF REPORT:",rb"\d{8}"),"%Y%m%d").date().isoformat()
    filed=datetime.strptime(item(b"FILED AS OF DATE:",rb"\d{8}"),"%Y%m%d").date().isoformat()
    acceptance=datetime.strptime(item(b"<ACCEPTANCE-DATETIME>",rb"\d{14}"),"%Y%m%d%H%M%S")
    need(period==PERIOD and filed==r["filing_date"] and period<=filed and period<=acceptance.date().isoformat(),"date_chronology")
    p50.check_header_filer(raw,r["cik"])
    return period,filed,acceptance

def checked_originals(raw,r):
    period,filed,accepted=strict_header(raw,r)
    meta,nodes=source_originals(raw,r)
    need((meta["family"],meta["portfolio_date"],meta["public_filing_date"],datetime.fromisoformat(meta["accepted_at"]).replace(tzinfo=None))==("fund",period,filed,accepted),"date_readback")
    return meta,nodes

def native_conflict(row):
    c=row.get("cusip_reported") or ""
    return cusip_valid(c) and any(isin_valid(i) and i[:2] in {"US","CA"} and i[2:11]!=c for i in row.get("all_reported_isins",[]))

def scoped_holds(rows,family,scope,portfolio):
    whole,groups=p50.scoped_holds(rows,family,scope,portfolio)
    if any(native_conflict(r) for r in rows):
        whole=sorted(set(whole)|{NATIVE_CONFLICT})
        for row in rows:
            row["holds"]=sorted(set(row["holds"])|{NATIVE_CONFLICT})
            row["disposition"]="held"
    return whole,groups

def selection(before,after):
    old={a for a,r in before.items() if r["status"]=="archived"}
    new={a for a,r in after.items() if r["status"]=="archived"}
    need(old<=new and (len(old),len(new))==(191324,191367),"archive_monotonicity")
    delta={a:after[a] for a in new-old}
    need(prior.key_pin(delta)==DELTA and len(delta)==43 and EXCLUDED in delta,"delta_pin")
    for a,r in delta.items():
        need(r["accession"]==a and r["form"]=="NPORT-P" and r["filing_date"]=="2026-05-26" and r["release_asset_sha256"]==SHARD and r["normalized_files"]==[f"history/normalized/funds/{a}.json.gz"],"delta_source")
    selected={a:r for a,r in delta.items() if a!=EXCLUDED}
    need(prior.key_pin(selected)==COHORT and set(selected)=={f"0002071691-26-{n:06d}" for n in range(11473,11515)} and all(r["cik"]==CIK for r in selected.values()),"cohort_pin")
    previous={a:r for a,r in before.items() if r.get("cik")==CIK and r.get("form") in {"NPORT-P","NPORT-P/A"} and "2026-04-01"<=r.get("filing_date","")<="2026-06-30"}
    need(Counter(r["status"] for r in previous.values())=={"archived":56,"deferred":2},"prior_registrant_window")
    for a,r in previous.items():
        if r["status"]=="archived":
            need(all(r.get(k)==after[a].get(k) for k in ("accession","cik","form","filing_date","sha256","raw_file","raw_bytes","archive_bytes","release_asset_sha256","normalized_files")),"prior_source_pin_changed")
    return delta,selected,previous

def fund_tree(inp):
    pin=ROOT
    for name in ("CapitalSignal","data","history","normalized","funds"):
        pin=prior.verified_tree(inp/f"tree-{pin}.json",pin)[name]["sha"]
    return prior.verified_tree(inp/f"tree-{pin}.json",pin)

def checked_cache(inp, r, tree):
    a=r["accession"];name=a+".json.gz";e=tree[name]
    b=(inp/"funds"/name).read_bytes()
    need(len(b)==e["size"] and prior.git(b)==e["sha"],"normalized_tree_blob")
    return b,e["sha"]

def previous_scope(inp, previous, tree):
    by_series=defaultdict(list); unavailable=[]
    for a,r in sorted(previous.items()):
        if r["status"]!="archived" or not r["normalized_files"]:
            unavailable.append({"accession":a,"form":r["form"],"status":r["status"],"series_id":None,"portfolio_date":None,"reason":"prior_window_unresolved_no_normalized_identity"})
            continue
        b,pin=checked_cache(inp,r,tree);d=prior.parse(gzip.decompress(b))
        need((d["accession"],d["form"],d["registrant_cik"],d["filing_date"],d["source"])==(a,r["form"],CIK,r["filing_date"],r["source"]),"prior_cache_identity")
        series=d.get("series_id"); date=d.get("report_date")
        rec={"accession":a,"form":r["form"],"cache_report_date":date,"cache_series_id":series,"filing_date":r["filing_date"],"source_sha256":r["sha256"],"raw_shard_sha256":r["release_asset_sha256"],"normalized_git_blob":pin,"normalized_sha256":prior.sha(b),"normalized_position_count":len(d["holdings"]),"evidence_basis":"pinned_normalized_cache_only_not_original_or_amendment_lineage"}
        if not re.fullmatch(r"S\d{9}",series or "") or series=="S000000000" or not date:
            unavailable.append(rec|{"reason":"prior_cache_scope_unknown"})
        else:by_series[(series,date)].append(rec)
    return by_series,unavailable

def scope_reason(meta, by_series, competing):
    key=(meta["series_id"],meta["portfolio_date"])
    reasons=[]
    if key in by_series:reasons.append(OVERLAP)
    if key in competing:reasons.append(COMPETING)
    return reasons

def build(inp,out):
    before=prior.ledger(inp/"before.gz",OLD);after=prior.ledger(inp/"after.gz",NEW)
    delta,selected,previous=selection(before,after);del before,after
    tree=fund_tree(inp); by_series,unavailable=previous_scope(inp,previous,tree)
    p=inp/(SHARD+".tar");need(prior.file_sha(p)==SHARD,"raw_shard_hash")
    filings={}; scope=defaultdict(list); groups=[]
    with tarfile.open(p,"r:") as t:
        members=Counter(m.name for m in t.getmembers())
        for a,r in sorted(selected.items()):
            m=t.getmember(r["raw_file"])
            need(m.isfile() and members[m.name]==1 and m.size==r["archive_bytes"] and r["raw_bytes"]<=100_000_000,"raw_member_bounds")
            comp=t.extractfile(m).read(); raw=gzip.decompress(comp)
            b,pin=checked_cache(inp,r,tree)
            meta,rows,gs=prior.make_filing(r,raw,comp,b,pin)
            filings[a]=meta; groups.extend(dict(g,accession=a) for g in gs)
            if meta["series_id"]:scope[(meta["series_id"],meta["portfolio_date"])].append(a)
            prior.write_jsonl(out/(a+".jsonl.gz"),rows)
    competing={key for key,aa in scope.items() if len(aa)>1}
    partitions=Counter(); reasons=Counter(); counts=Counter(); rejects=[]; overlaps=[]
    for index,a in enumerate(sorted(filings)):
        meta=filings[a]; key=(meta["series_id"],meta["portfolio_date"])
        hold=scope_reason(meta,by_series,competing)
        meta["whole_filing_holds"]=sorted(set(meta["whole_filing_holds"])|set(hold))
        if hold:overlaps.append({"accession":a,"portfolio_date":meta["portfolio_date"],"series_id":meta["series_id"],"same_batch_accessions":scope.get(key,[]),"prior_cache_vintages":by_series.get(key,[]),"holds":hold,"canonical_eligible":False})
        f=out/(a+".jsonl.gz")
        with gzip.open(f,"rt") as stream: rows=[prior.parse(line) for line in stream]
        for r in rows:
            r["holds"]=sorted(set(r["holds"])|set(hold))
            r["disposition"]="held" if r["holds"] else "source_witness_candidate"
            if r["holds"]:
                rejects.append({k:r[k] for k in ("accession","ordinal","source_sha256","normalized_git_blob","normalized_ordinal_sha256","raw_source_ordinal_xml_sha256","holds")})
                reasons.update(r["holds"])
            counts[r["disposition"]]+=1
            counts["source_rows"]+=1
            counts["conditional_currency_recovered"]+=r.get("source_denomination_basis")=="direct_currencyConditional_attributes" and not r.get("currency")
            counts["native_isin_recovered"]+=bool(r.get("isin_attribute_recovery"))
            counts["native_conflict_rows"]+=native_conflict(r)
            counts["zero_cusip_sentinel"]+=r.get("cusip_reported")=="000000000"
            partitions[(meta["portfolio_date"],r["disposition"])]+=1
        f.unlink()
        prior.write_jsonl(out/f"rows-{index+1:02d}.jsonl.gz",rows)
    need(sum(f["source_position_count"] for f in filings.values())==counts["source_rows"]==counts["held"]+counts["source_witness_candidate"] and len(rejects)==counts["held"],"row_denominator")
    for name,rs in [("filings",[filings[a] for a in sorted(filings)]),("held-ordinals",rejects),("repeated-source-groups",groups),("prior-scope-overlap",overlaps),("prior-scope-census",[r for k in sorted(by_series) for r in by_series[k]]+unavailable),("excluded-archive",[{"accession":EXCLUDED,"source_sha256":delta[EXCLUDED]["sha256"],"reason":"separate_failure_recovery_lane_not_claimed"}])]:
        prior.write_jsonl(out/(name+".jsonl.gz"),rs)
    receipt={"source_revision":SOURCE,"source_tree":ROOT,"source_ledger_pins":[OLD,NEW],"raw_shard_sha256":SHARD,"delta_keys_sha256":DELTA,"selected_keys_sha256":COHORT,"new_archive_accessions":len(delta),"selected_position_originals":len(filings),"excluded_accessions":1,
        "source_rows":counts["source_rows"],"candidate_rows":counts["source_witness_candidate"],"held_rows":counts["held"],"canonical_admitted_rows":0,"scoped_remaining":0,
        "portfolio_dates":[{"portfolio_date":d,"fund_filings":sum(f["portfolio_date"]==d for f in filings.values()),"source_only_rows":partitions[(d,"source_witness_candidate")],"held_rows":partitions[(d,"held")]} for d in sorted({"2025-12-31",PERIOD,"2026-06-30","2026-09-30"})],
        "prior_same_registrant_window":len(previous),"prior_pinned_cache_vintages":sum(map(len,by_series.values())),"prior_unresolved_scopes":len(unavailable),"prior_cache_overlap_filings":sum(OVERLAP in x["holds"] for x in overlaps),"competing_batch_scopes":len(competing),"candidate_scope_overlap_filings":len(overlaps),
        "whole_filing_holds":dict(Counter(h for f in filings.values() for h in f["whole_filing_holds"])),"reason_occurrences":dict(reasons),"source_counts":dict(counts),"payload_sha256":{x.name:prior.file_sha(x) for x in sorted(out.iterdir())},
        "limitations":["Source-only witness, no canonical eligibility; prior normalized evidence only flags risk, not an amendment or legal identity proof.","Two unresolved possible prior-window filers plus outside window revisions prevent full lineage; first public disclosure, position-specific update, effective and trade dates are not inferred.","No source acquisition, no production, no market denominator."] }
    (out/"receipt.json").write_bytes(prior.enc(receipt));return receipt

def prepare(inp,out):
    for name,pin in DEP_PINS.items():need(prior.file_sha(Path(__file__).with_name(name))==pin,"dependency_pin")
    with patch.multiple(prior,SHARD=SHARD,originals=checked_originals,apply_holds=scoped_holds,build=build):
        return prior.prepare(inp,out)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("input",type=Path);p.add_argument("output",type=Path)
    arg=p.parse_args();print(json.dumps(prepare(arg.input,arg.output),sort_keys=True,indent=2))
