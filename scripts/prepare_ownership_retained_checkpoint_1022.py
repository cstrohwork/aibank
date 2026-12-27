#!/usr/bin/env python3
"""Immutable 12-accession source-only N-PORT checkpoint; no production or retrieval."""
import argparse,gzip,json,re,tarfile,tempfile,zipfile
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime
from unittest.mock import patch
import prepare_ownership_retained_checkpoint_2217 as b
import prepare_ownership_retained_checkpoint_0500 as p50
import prepare_ownership_retained_checkpoint_0822 as p82
SOURCE="7e1e2a0fbaeefe6a97354934b5d1527aa26d21c7"
ROOT="060cc27e766b797f8d7a205e81f7d67305d94377"
OLD=p82.NEW
NEW=("6e3a1830034ab60092edbc163e486b885f0f054a","0aac3544ec5f879ffbec2ad003fbc30e7a8831216922d1cce64583967c6bd98f")
SHARD="656d48999748d8b0b1f2138070083fc899d0eca1a5212ccf012f935642c465d1"
DELTA="99d60d61585f7e8321d3f25b84d86d3b9d9195c76eb6cb0e574bc2d086479a01"
SCOPE="f8ba36f31860126b0ce0abbd13ce28c6c3bdb2c6481824743837673e63b26548"
PACKET="9bf72b4aa690c55d2bbb57073c8dfa25ea256e25bdec27194f1a542b4b985795"
DATES={"2025-12-31","2026-03-31","2026-06-30","2026-09-30"}
DEP_PINS=p82.DEP_PINS|{"prepare_ownership_retained_checkpoint_0822.py":"d157331493ff2f37fd8e30c4ac81802d36246120f4a16d1a698ca176972be8d8"}
need=b.need
def select(before,after):
    old={a for a,r in before.items() if r["status"]=="archived"}
    new={a for a,r in after.items() if r["status"]=="archived"}
    need(old<=new and (len(old),len(new))==(191367,191613),"archive_monotonicity")
    delta={a:after[a] for a in new-old}
    need(len(delta)==246 and b.key_pin(delta)==DELTA and all(r["release_asset_sha256"]==SHARD for r in delta.values()),"delta_pin")
    eligible=sorted(a for a,r in delta.items() if r["form"]=="NPORT-P" and r["filing_date"]=="2026-05-26")
    need(len(eligible)==38,"may26_scope")
    selected={a:delta[a] for a in eligible[:12]}
    need(b.key_pin(selected)==SCOPE,"selected_lease")
    for a,r in selected.items():
        need(r["accession"]==a and r["normalized_files"]==[f"history/normalized/funds/{a}.json.gz"],"normalized_pointer")
    return delta,selected
def strict_originals(raw,r):
    h=raw.split(b"<DOCUMENT>",1)[0]
    def item(label,pattern):
        values=re.findall(rb"^"+re.escape(label)+rb"[ \t]*(.*?)\r?$",h,re.M)
        need(len(values)==1 and re.fullmatch(pattern,values[0]) is not None,"strict_header_literal")
        return values[0].decode("ascii")
    need(item(b"ACCESSION NUMBER:",rb"\d{10}-\d{2}-\d{6}")==r["accession"],"accession")
    need(item(b"CONFORMED SUBMISSION TYPE:",rb"NPORT-P")==r["form"],"form")
    period=datetime.strptime(item(b"CONFORMED PERIOD OF REPORT:",rb"\d{8}"),"%Y%m%d").date().isoformat()
    filed=datetime.strptime(item(b"FILED AS OF DATE:",rb"\d{8}"),"%Y%m%d").date().isoformat()
    accepted=datetime.strptime(item(b"<ACCEPTANCE-DATETIME>",rb"\d{14}"),"%Y%m%d%H%M%S")
    need(period<=filed and period<=accepted.date().isoformat() and filed==r["filing_date"],"date_chronology")
    p50.check_header_filer(raw,r["cik"])
    meta,nodes=p82.source_originals(raw,r)
    need((meta["family"],meta["portfolio_date"],meta["public_filing_date"],datetime.fromisoformat(meta["accepted_at"]).replace(tzinfo=None))==("fund",period,filed,accepted),"date_readback")
    return meta,nodes
def prior_scope(packet,before):
    need(b.file_sha(packet)==PACKET,"prior_packet_pin")
    index=defaultdict(list);unknown=[]
    with zipfile.ZipFile(packet) as z:
        names=[i.filename for i in z.infolist()]
        need(len(names)==len(set(names)) and z.testzip() is None,"prior_zip")
        manifest=b.parse(z.read("manifest.json"));need(set(manifest)==set(names)-{"manifest.json"},"manifest_set")
        for path,pin in manifest.items():
            data=z.read(path);need(len(data)==pin["size"] and b.sha(data)==pin["sha256"],"prior_payload_pin")
        raw=[]
        for n in ("prior-scope-census","filings"):
            raw.extend(b.parse(x) for x in gzip.decompress(z.read("stage0822/"+n+".jsonl.gz")).splitlines())
        seen=set()
        for x in raw:
            a=x["accession"];need(a not in seen,"prior_duplicate_accession");seen.add(a)
            rr=before[a]
            if not x.get("cache_report_date") and not x.get("portfolio_date"):
                unknown.append(a);continue
            period=x.get("cache_report_date") or x.get("portfolio_date")
            series=x.get("cache_series_id") or x.get("series_id")
            if not series:
                unknown.append(a);continue
            need(rr["cik"]==p82.CIK and rr["source" if "source_uri" in x else "sha256"]==x.get("source_uri",x.get("source_sha256")),"prior_ledger_identity")
            need(rr["sha256"]==x["source_sha256"] and rr["status"]=="archived" and rr["form"]==x["form"],"prior_ledger_pin")
            index[(series,period)].append({"accession":a,"form":x["form"],"source_sha256":x["source_sha256"],"normalized_git_blob":x["normalized_git_blob"],"normalized_sha256":x["normalized_sha256"],"series_id":series,"portfolio_date":period})
    need(len(seen)==100,"prior_scope_denominator")
    return index,unknown
def scope_holds(m,prior,dupes):
    reasons=[]
    k=(m["series_id"],m["portfolio_date"])
    if m["portfolio_date"] not in DATES:reasons.append("outside_four_priority_portfolio_dates")
    if m["registrant_id"]!="cik:"+p82.CIK:reasons.append("prior_registrant_series_window_not_reconciled")
    elif k in prior:reasons.append("same_series_period_prior_retained_vintage_review")
    if k in dupes:reasons.append("same_series_period_competing_original_in_batch")
    return reasons
def build(inp,packet,out):
    before=b.ledger(inp/"before.gz",OLD); after=b.ledger(inp/"after.gz",NEW)
    delta,selected=select(before,after); prior,unknown=prior_scope(packet,before)
    previous_counts=Counter((r["cik"],r["status"],r["form"]) for r in before.values() if r.get("cik") in {v["cik"] for v in selected.values()} and r.get("form") in {"NPORT-P","NPORT-P/A"} and "2026-04-01"<=r.get("filing_date","")<="2026-06-30")
    del before,after
    with patch.object(p82,"ROOT",ROOT):tree=p82.fund_tree(inp)
    tar=inp/(SHARD+".tar");need(b.file_sha(tar)==SHARD,"shard_pin")
    fil={};rows={};groups=[];scopes=defaultdict(list)
    with tarfile.open(tar) as t,patch.multiple(b,SHARD=SHARD,originals=strict_originals,apply_holds=p82.scoped_holds):
        member_counts=Counter(m.name for m in t.getmembers())
        for a,r in selected.items():
            m=t.getmember(r["raw_file"])
            need(member_counts[m.name]==1 and m.isfile() and m.size==r["archive_bytes"] and r["raw_bytes"]<=100_000_000,"raw_member_bounds")
            comp=t.extractfile(m).read();raw=gzip.decompress(comp);cache,pin=p82.checked_cache(inp,r,tree)
            meta,rr,g=b.make_filing(r,raw,comp,cache,pin)
            fil[a]=meta;rows[a]=rr;groups.extend(dict(x,accession=a) for x in g)
            if meta["series_id"]:scopes[(meta["series_id"],meta["portfolio_date"])].append(a)
    dupe={k for k,v in scopes.items() if len(v)>1}
    counts=Counter();date_count=Counter();hold_records=[];overlap=[]
    for n,a in enumerate(sorted(fil),1):
        m=fil[a];rr=rows[a];h=scope_holds(m,prior,dupe)
        m["whole_filing_holds"]=sorted(set(m["whole_filing_holds"])|set(h))
        if h:overlap.append({"accession":a,"series_id":m["series_id"],"portfolio_date":m["portfolio_date"],"prior_vintages":prior.get((m["series_id"],m["portfolio_date"]),[]),"same_batch":scopes.get((m["series_id"],m["portfolio_date"]),[]),"holds":h,"canonical_eligible":False})
        for r in rr:
            r["holds"]=sorted(set(r["holds"])|set(h));r["disposition"]="held" if r["holds"] else "source_witness_candidate"
            counts[r["disposition"]]+=1;counts["source_ordinals"]+=1;date_count[(m["portfolio_date"],r["disposition"])]+=1
            counts["conditional_currency_recovered"]+=r.get("source_denomination_basis")=="direct_currencyConditional_attributes" and not r.get("currency")
            counts["native_isin_recovered"]+=bool(r.get("isin_attribute_recovery"))
            if r["holds"]:hold_records.append({k:r[k] for k in ("accession","ordinal","source_sha256","normalized_git_blob","normalized_ordinal_sha256","raw_source_ordinal_xml_sha256","holds")})
        b.write_jsonl(out/f"rows-{n:02d}.jsonl.gz",rr)
    need(counts["source_ordinals"]==counts["held"]+counts["source_witness_candidate"]==sum(m["source_position_count"] for m in fil.values()) and len(hold_records)==counts["held"],"ordinal_conservation")
    for name,rs in (("filings",[fil[a] for a in sorted(fil)]),("held-ordinals",hold_records),("prior-overlap",overlap),("repeated-groups",groups)):
        b.write_jsonl(out/(name+".jsonl.gz"),rs)
    receipt={"schema":"retained-1022-disjoint-nport-v1","source_revision":SOURCE,"source_tree":ROOT,"source_ledger_pins":[OLD,NEW],"shard_sha256":SHARD,"delta_sha256":DELTA,"scope_sha256":SCOPE,
             "archive_delta":len(delta),"claimed_filings":len(fil),"remaining_unclaimed_archive_delta":len(delta)-len(fil),"prior_packet_sha256":PACKET,"prior_known_series_periods":len(prior),"prior_unresolved_cache_scopes":len(unknown),
             "prior_registrant_filing_window_census":[{"cik":c,"status":s,"form":f,"filings":n} for (c,s,f),n in sorted(previous_counts.items())],
             "counts":dict(counts),"portfolio_dates":[{"portfolio_date":d,"filings":sum(m["portfolio_date"]==d for m in fil.values()),"source_only":date_count[d,"source_witness_candidate"],"held":date_count[d,"held"]} for d in sorted(DATES|{m["portfolio_date"] for m in fil.values()})],
             "whole_filing_hold_counts":dict(Counter(h for m in fil.values() for h in m["whole_filing_holds"])),"prior_overlap_filings":sum("same_series_period_prior_retained_vintage_review" in x["holds"] for x in overlap),
             "canonical_admitted":0,"canonical_eligible":0,"limitations":["Scope is 12 of current 246 delta, not portfolio denominator. Prior EQ cached series evidence can only flag overlap, not prove source disposition or chronology.","Non-EQ prior windows held before canonical identity review. No inferred first disclosure, last position-specific update, effective or trade date.","Outside window and unresolved prior scopes remain; no source or economic duplicate admission."],
             "payload_sha256":{p.name:b.file_sha(p) for p in sorted(out.iterdir())}}
    (out/"receipt.json").write_bytes(b.enc(receipt));return receipt
def prepare(inp,packet,out):
    for n,h in DEP_PINS.items():need(b.file_sha(Path(__file__).with_name(n))==h,"dependency_pin")
    need(not out.exists(),"immutable_output_exists")
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as d:
        stage=Path(d)/"stage";stage.mkdir();receipt=build(inp,packet,stage);stage.rename(out);return receipt
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("input",type=Path);p.add_argument("packet",type=Path);p.add_argument("output",type=Path);a=p.parse_args()
    print(json.dumps(prepare(a.input,a.packet,a.output),indent=2,sort_keys=True))
