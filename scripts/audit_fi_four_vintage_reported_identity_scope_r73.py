#!/usr/bin/env python3
"""Independent four-vintage FI raw regulatory-identity and instrument-scope audit."""
import argparse,collections,hashlib,io,json,re
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
PINS={"2025-12-31":"ec2da38ed6fedb76c3fdcb75690c2e852fffb248d3df82d6599ab364ab2b02c2","2026-03-31":"e66502e7b2782dfe38c6fa80e405cd26ff554c2e5c44c6c4b9a9ca5a95895cf2","2026-06-30":"3210d0f15efbbf99ea114dc5410515469d265a2075218f42e12e81924bd9d1e5","2026-09-30":"6d5dbbf91c18fbbf17290783d08d10ea8515f4ffd3c81f9fb7317809ae23f98d"}
COUNTS=(706,711,727,724)
POINTER_PIN="d379acbeec06f9450b8813b05897d981e3acbfd51e8ee9640ea19545db431835"
PTR_HASH="51481e297974d088f3c910a8e3163544f9b716e1d63e2439704f1bb56eb8770e"
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(p,h):
    with p.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==h
def tag(e):return e.tag.rsplit("}",1)[-1]
def norm(v):return (v or "").strip() or None
def fields(e):return {tag(x):norm(x.text) for x in e}
def main():
    ap=argparse.ArgumentParser()
    for n in ("dec","mar","jun","sep","pointers","receipt"):ap.add_argument(n,type=Path)
    ap.add_argument("--private-pointers",type=Path)
    a=ap.parse_args();pin(a.pointers,POINTER_PIN)
    with ZipFile(a.pointers) as z:
        assert z.testzip() is None
        for n,p in json.loads(z.read("PACKAGE-SHA256.json")).items():
            b=z.read(n);assert sha(b)==p["sha256"] and len(b)==p["bytes"]
        b=z.read("private-scope-pointers.jsonl");assert sha(b)==PTR_HASH
        ptr=[json.loads(l) for l in b.splitlines()]
    assert len(ptr)==len({r["fi_position_id"] for r in ptr})==14096
    mids=collections.defaultdict(set);leis=collections.defaultdict(set);fids=collections.defaultdict(set);fisin=collections.defaultdict(set);fmgr=collections.defaultdict(set)
    dates={};positions={};vintages=[]
    for i,(date,p) in enumerate(zip(PINS,(a.dec,a.mar,a.jun,a.sep))):
        pin(p,PINS[date]);c=collections.Counter();bydate=collections.defaultdict(set);instruments=collections.Counter()
        with ZipFile(p) as z:
            assert z.testzip() is None
            base=next(n.rsplit("/",1)[0] for n in z.namelist() if n.endswith("/entities.jsonl"))
            m=json.loads(z.read(base+"/manifest.json"));assert not m["canonical_merge_performed"]
            for n in ("entities.jsonl","source.zip"):
                b=z.read(base+"/"+n);assert sha(b)==m["files"][n]["sha256"] and len(b)==m["files"][n]["bytes"]
            ents={r["entity_observation_id"]:r for r in (json.loads(x) for x in z.open(base+"/entities.jsonl"))}
            funds={e["source_member"]:e for e in ents.values() if e["entity_type"]=="reported_ucits_fund"}
            raw=ZipFile(io.BytesIO(z.read(base+"/source.zip")));assert raw.testzip() is None and len(raw.namelist())==len(funds)==COUNTS[i]
            for n in raw.namelist():
                f=funds[n];b=raw.read(n);assert sha(b)==f["source_member_sha256"]
                root=ET.fromstring(b);report=fields(next(x for x in root if tag(x)=="Rapportinformation"))
                assert report["Kvartalsslut"]==f["portfolio_as_of_date"]==date
                md=fields(next(x for x in root if tag(x)=="Bolagsinformation"));fd=fields(next(x for x in root if tag(x)=="Fondinformation" and len(x)))
                manager=ents[f["reported_manager_observation_id"]]
                mi,lei,fi,fs=md.get("Fondbolag_institutnummer"),md.get("Fondbolag_LEI-kod"),fd.get("Fond_institutnummer"),fd.get("Fond_ISIN-kod")
                pairs=[(mi,manager["reported_fi_institute_number"]),(lei,manager["reported_lei"]),(md.get("Fondbolag_namn"),manager["reported_name"]),(fi,f["reported_fi_institute_number"]),(fs,f["reported_fund_isin"]),(fd.get("Fond_namn"),f["reported_name"])]
                assert all(norm(x)==norm(y) for x,y in pairs)
                c["raw_member_hash_checks"]+=1;c["actual_portfolio_date_checks"]+=1;c["raw_entity_literal_checks"]+=6
                bydate[fi].add((mi,lei,fi,fs))
                if mi and lei:mids[mi].add(lei);leis[lei].add(mi)
                if fi and fs:fids[fi].add(fs);fisin[fs].add(fi)
                if fi and mi:fmgr[fi].add(mi)
                for x in root.iter():
                    if tag(x)!="FinansielltInstrument":continue
                    c["raw_instrument_rows"]+=1
                    s=fields(x).get("ISIN-kod_instrument")
                    if s:instruments[(mi,lei,fi,fs,s)]+=1
            dates[date]=bydate;positions[date]=instruments
        c["distinct_fund_institute_literals"]=len(bydate)
        c["distinct_fund_literal_tuples"]=sum(len(v) for v in bydate.values())
        vintages.append({"date":date,"artifact_sha256":PINS[date],"outer_crc":True,"manifest_member_hashes_verified":2,"counts":dict(c)})
    conflicting={"manager_institute_multi_lei":{k for k,v in mids.items() if len(v)>1},"manager_lei_multi_institute":{k for k,v in leis.items() if len(v)>1},"fund_institute_multi_isin":{k for k,v in fids.items() if len(v)>1},"fund_isin_multi_institute":{k for k,v in fisin.items() if len(v)>1},"fund_institute_multi_manager":{k for k,v in fmgr.items() if len(v)>1}}
    metrics=collections.defaultdict(collections.Counter);private=[]
    for r in ptr:
        assert r["canonical_eligible"] is False and r["parent_aggregation_eligible"] is False and r["portfolio_as_of_date"]=="2026-03-31"
        mi,lei,fi,fs,s=(r[k] for k in ("reported_manager_fi_institute","reported_manager_lei","reported_fund_fi_institute","reported_fund_isin","reported_security_isin"))
        key=(mi,lei,fi,fs);ikey=key+(s,)
        agree=[d for d,v in dates.items() if key in v.get(fi,set())]
        conflicting_date=[d for d,v in dates.items() if fi in v and v[fi]!={key}]
        present=[d for d,v in positions.items() if v[ikey]>0]
        repeat=[d for d,v in positions.items() if v[ikey]>1]
        assert "2026-03-31" in agree and "2026-03-31" in present
        global_hold=mi in conflicting["manager_institute_multi_lei"] or lei in conflicting["manager_lei_multi_institute"] or fi in conflicting["fund_institute_multi_isin"] or fs in conflicting["fund_isin_multi_institute"] or fi in conflicting["fund_institute_multi_manager"]
        strict=len(agree)==4 and not global_hold and not conflicting_date
        group="same_manager_other_fund" if r["same_manager_other_fund_security"] else "no_other_fund"
        for label in ("all",group):
            c=metrics[label];c["prior_positive_rows"]+=1;c["same_reported_id_tuple_"+str(len(agree))+"_dates"]+=1
            c["different_reported_fund_tuple_on_any_date"]+=bool(conflicting_date)
            c["cross_date_regulatory_id_conflict_hold"]+=global_hold
            c["four_date_exact_tuple_no_conflict"]+=strict
            c["same_source_instrument_"+str(len(present))+"_dates"]+=1
            c["repeat_instrument_any_date"]+=bool(repeat)
            c["strict_four_date_unique_instrument_each_date"]+=strict and len(present)==4 and not repeat
        if strict and not r["same_manager_other_fund_security"]:
            private.append({"fi_position_id":r["fi_position_id"],"source_scope_pointer_package_sha256":POINTER_PIN,"same_reported_entity_tuple_dates":agree,"same_reported_instrument_dates":present,"repeat_instrument_dates":repeat,"portfolio_as_of_date":"2026-03-31","canonical_eligible":False,"parent_aggregation_eligible":False})
    result={"schema":"fi_four_vintage_reported_identity_scope_r73","vintages":vintages,"raw_members":sum(COUNTS),"cross_date_literal_conflict_groups":{k:len(v) for k,v in conflicting.items()},"source_only_subset_counts":{k:dict(v) for k,v in metrics.items()},"canonical_admission":0,"canonical_writes":0,"source_requests":0,"scope":"Exact reported fund institute, fund ISIN, manager institute, LEI and source portfolio dates only. Four-date match is not verified legal master identity or uninterrupted holding, and source instrument occurrence is not trade or ordinary-share proof. No fund-to-firm or parent rollup. All existing holds remain."}
    if a.private_pointers:
        b="".join(json.dumps(r,sort_keys=True,separators=(",",":"))+"\n" for r in sorted(private,key=lambda r:r["fi_position_id"]))
        a.private_pointers.write_text(b);result["private_pointer_sha256"]=sha(b.encode());result["private_pointer_rows"]=len(private)
    a.receipt.write_text(json.dumps(result,sort_keys=True,indent=2)+"\n");print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main()
