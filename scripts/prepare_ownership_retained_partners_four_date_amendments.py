#!/usr/bin/env python3
"""Bounded private retained 13F source and amendment witness (not admission).
No network or database writes. Raw/cache ordinals conserved, additive overlaps held.
"""
import argparse, gzip, json, re, tarfile, tempfile
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import prepare_ownership_retained_checkpoint_2217 as b
import prepare_ownership_retained_checkpoint_0500 as p50
import prepare_ownership_retained_checkpoint_0822 as p82
import prepare_ownership_retained_four_date_checkpoint as p
CIK="0002054714"
MAIN="ec13ce417b9476c2d3e2735897d23bf992ec87c3"
LEDGER=("3a00f69cc39da19043d8b1c1095d4abea83e3f26","47200c500c583d8929fc3bb6eaa0be5ebf1641e9a2996ebec1874b9fe9c2107d")
HISTORY="368aea060919abfb0fc7c0b4efadf34e4e127ad9"
NORMALIZED="98e1b93f4d7b4284c89ebf152dbd79555b466d5c"
FIRM="e09fad5bf18950a08dcfcbe6817ed99fdcdd9325"
PREFIX="0001214659-26-"
SCOPE={PREFIX+x for x in ("000618","008734","013318","014418","015318","015319","015320")}
DEFERRED={PREFIX+x for x in ("015314","015315","015316","015317")}
DATES=tuple(sorted(b.DATES))
NS="{http://www.sec.gov/edgar/thirteenffiler}"
TNS="{http://www.sec.gov/edgar/document/thirteenf/informationtable}"
need=b.need

def strict_originals(raw,r):
    h=raw.split(b"<DOCUMENT>",1)[0]
    def item(label,pattern):
        v=re.findall(rb"^"+re.escape(label)+rb"[ \t]*(.*?)\r?$",h,re.M)
        need(len(v)==1 and re.fullmatch(pattern,v[0]),"strict_header_"+label.decode())
        return v[0].decode()
    need(item(b"ACCESSION NUMBER:",rb"\d{10}-\d{2}-\d{6}")==r["accession"],"header_accession")
    need(item(b"CONFORMED SUBMISSION TYPE:",rb"13F-HR(?:/A)?")==r["form"],"header_form")
    pd=datetime.strptime(item(b"CONFORMED PERIOD OF REPORT:",rb"\d{8}"),"%Y%m%d").date().isoformat()
    fd=datetime.strptime(item(b"FILED AS OF DATE:",rb"\d{8}"),"%Y%m%d").date().isoformat()
    at=datetime.strptime(item(b"<ACCEPTANCE-DATETIME>",rb"\d{14}"),"%Y%m%d%H%M%S")
    need(pd in DATES and pd<=fd and pd<=at.date().isoformat() and fd==r["filing_date"],"priority_date")
    p50.check_header_filer(raw,r["cik"])
    root=p.primary_xml(raw,r["form"]);need(root.tag==NS+"edgarSubmission","primary_namespace")
    head,body=p.strict_structure(root,r["form"],pd,r["cik"])
    cover=p.exactly(body,"coverpage");summary=p.exactly(body,"summarypage")
    for n,name in [(head,"headerData"),(body,"formData"),(cover,"coverPage"),(summary,"summaryPage")]:
        need(n.tag==NS+name and sum(p.local(x)==name.lower() for x in root.iter())==1,"primary_direct_scope_"+name)
    def scalar(parent,name,pat,required=True):
        all_nodes=[x for x in root.iter() if p.local(x)==name.lower()]
        direct=[x for x in parent if p.local(x)==name.lower()]
        if not required and not all_nodes:return None
        need(len(direct)==len(all_nodes)==1 and direct[0].tag==NS+name and not len(direct[0]) and re.fullmatch(pat,direct[0].text or ""),"amendment_or_cover_scalar_"+name)
        return direct[0].text
    fi=p.exactly(head,"filerinfo");filer=p.exactly(fi,"filer");cred=p.exactly(filer,"credentials")
    for n,name in ((fi,"filerInfo"),(filer,"filer"),(cred,"credentials")):
        need(n.tag==NS+name and sum(p.local(x)==name.lower() for x in root.iter())==1,"primary_direct_scope_"+name)
    need(scalar(head,"submissionType",r"13F-HR(?:/A)?")==r["form"],"exact_submission_form")
    need(p.iso(scalar(fi,"periodOfReport",r"(?:\d{2}-\d{2}-\d{4}|\d{4}-\d{2}-\d{2})"))==pd,"exact_header_period")
    need(p.iso(scalar(cover,"reportCalendarOrQuarter",r"(?:\d{2}-\d{2}-\d{4}|\d{4}-\d{2}-\d{2})"))==pd,"exact_cover_period")
    need(scalar(cred,"cik",r"\d{10}")==r["cik"],"exact_cik")
    original=r["form"]=="13F-HR"
    flag=scalar(cover,"isAmendment",r"true|false",required=not original)
    if original:
        need(flag in (None,"false") and not any(p.local(x) in {"amendmentno","amendmentinfo","amendmenttype"} for x in root.iter()),"original_marked_amended")
        number=None;kind=""
    else:
        need(flag=="true","amendment_flag")
        number=scalar(cover,"amendmentNo",r"[1-9]\d*")
        info=p.exactly(cover,"amendmentinfo");need(info.tag==NS+"amendmentInfo" and sum(p.local(x)=="amendmentinfo" for x in root.iter())==1,"amendment_info_scope")
        kind=scalar(info,"amendmentType",r"RESTATEMENT|NEW HOLDINGS")
    # Both information table type aliases are independently counted; a second
    # table must never silently enter the economic denominator.
    tabs=[]
    for m in re.finditer(rb"<DOCUMENT>(.*?)</DOCUMENT>",raw,re.S):
        doc=m.group(1);ty=re.findall(rb"^<TYPE>[ \t]*([^\r\n<]+)\r?$",doc,re.M)
        if any(v.strip() in (b"INFORMATION TABLE",b"INFORMATION TABLE/A") for v in ty):
            need(len(ty)==1,"information_table_type")
            xs=re.findall(rb"<XML>\s*(.*?)\s*</XML>",doc,re.S);need(len(xs)==1,"information_table_xml")
            tabs.append(ET.fromstring(xs[0]))
    need(len(tabs)==1 and tabs[0].tag==TNS+"informationTable","one_information_table")
    tab=tabs[0];nodes=list(tab)
    need(all(x.tag==TNS+"infoTable" for x in nodes) and sum(p.local(x)=="infotable" for x in tab.iter())==len(nodes),"table_direct_ordinals")
    total=int(scalar(summary,"tableEntryTotal",r"\d+"));val=int(scalar(summary,"tableValueTotal",r"\d+"))
    need(total==len(nodes) and sum(int(p.scalar(n,"value",r"\d+")) for n in nodes)==val,"cover_count_value")
    for n in nodes:
        need(all(x.tag.startswith(TNS) for x in n.iter()),"table_row_namespace")
        for name in ("nameofissuer","titleofclass","cusip","value","shrsorprnamt","investmentdiscretion","votingauthority"):
            p.exactly(n,name)
    m,rr=p82.source_originals(raw,r)
    need((m["portfolio_date"],m["public_filing_date"],datetime.fromisoformat(m["accepted_at"]).replace(tzinfo=None))==(pd,fd,at),"date_readback")
    need(m["amendment_type"]==kind and m["amendment_number"]==number,"amendment_readback")
    need(len(rr)==len(nodes) and all(ET.tostring(a)==ET.tostring(z) for a,z in zip(rr,nodes)),"ordinal_readback")
    m.update(reported_full_table_entry_total=total,reported_full_table_value_total=val)
    return m,nodes

def lineage(filings,rows):
    """Conserve every ordinal in an event ledger. No canonical identity proof.
    A NEW HOLDINGS amendment never removes or replaces an original. Cross-
    scope CUSIP overlap and ambiguous duplicate rows are held on both sides.
    Missing original blocks dates and events throughout that period.
    """
    groups=defaultdict(list)
    for a,m in filings.items():groups[m["portfolio_date"]].append(a)
    events=[]
    def out(date,old,new,p,q,event,reason=None):
        # p/q lists include every source ordinal, even when identity held.
        first=update=None
        if reason is None:
            first=filings[old]["public_filing_date"] if p else filings[new]["public_filing_date"]
            update=filings[new]["public_filing_date"] if event in {"new","amended","removed"} else first
        events.append({"portfolio_date":date,"original_accession":old,"amendment_accession":new,
            "original_ordinals":[x["ordinal"] for x in p],"amendment_ordinals":[x["ordinal"] for x in q],
            "security_id_candidate":(p or q)[0].get("security_id_candidate") if p or q else None,
            "event":event,"hold_reason":reason,"first_public_disclosure_candidate":first,
            "latest_position_specific_update_candidate":update,
            "latest_scope_filing_date":filings[new]["public_filing_date"] if new else (filings[old]["public_filing_date"] if old else None),
            "latest_position_source_filing_date":None if reason else (filings[old]["public_filing_date"] if event in {"original_retained","removed"} else filings[new]["public_filing_date"]),
            "effective_date":None,"trade_date":None,"canonical_eligible":False,
            "lineage_scope":"retained_verified_source_literal_only_not_master_identity"})
    for date in DATES:
        aas=groups[date];orig=[a for a in aas if filings[a]["form"]=="13F-HR"];am=[a for a in aas if filings[a]["form"]=="13F-HR/A"]
        if len(orig)!=1 or len(am)!=1:
            for a in aas:
                for x in rows[a]:
                    out(date,a if a in orig else None,a if a in am else None,[x] if a in orig else [],[x] if a in am else [],"held","missing_or_competing_baseline_or_amendment")
            continue
        old,new=orig[0],am[0];o,n=filings[old],filings[new];kind=n["amendment_type"]
        order=(n["amendment_number"]=="1" and kind in ("RESTATEMENT","NEW HOLDINGS") and o["reporter_id"]==n["reporter_id"] and datetime.fromisoformat(o["accepted_at"])<datetime.fromisoformat(n["accepted_at"]) and o["public_filing_date"]<n["public_filing_date"])
        x,y=defaultdict(list),defaultdict(list)
        for a,idx in [(old,x),(new,y)]:
            for r in rows[a]:idx[r.get("security_id_candidate")].append(r)
        unresolved=None in x or None in y
        def scope(r):return tuple(r.get(k) for k in ("quantity_unit","put_call","class","investment_discretion"))+ (tuple(r.get("other_managers",[])),)
        for key in sorted(set(x)|set(y),key=lambda z:str(z)):
            before,after=x.get(key,[]),y.get(key,[])
            if not order or key is None or len(before)>1 or len(after)>1 or any(r["holds"] or r.get("other_managers") for r in before+after):
                out(date,old,new,before,after,"held","ambiguous_order_identity_or_reported_scope");continue
            if kind=="NEW HOLDINGS" and before and after:
                out(date,old,new,before,after,"held","additive_overlapping_literal_identity_never_replace");continue
            if before and after:
                if scope(before[0])!=scope(after[0]):
                    out(date,old,new,before,after,"held","changed_reported_scope");continue
                event="unchanged" if all(Decimal(before[0][k])==Decimal(after[0][k]) for k in ("quantity","value_usd")) else "amended"
            elif unresolved:
                out(date,old,new,before,after,"held","unmatched_with_unresolved_source_identity");continue
            elif before:event="original_retained" if kind=="NEW HOLDINGS" else "removed"
            else:event="new"
            out(date,old,new,before,after,event)
    seen=[]
    for e in events:
        seen.extend((e["original_accession"],i) for i in e["original_ordinals"])
        seen.extend((e["amendment_accession"],i) for i in e["amendment_ordinals"])
    need(len(seen)==len(set(seen)) and set(seen)=={(a,z["ordinal"]) for a,rr in rows.items() for z in rr},"event_ordinal_conservation")
    return events

def build(inp,shards,out):
    ledger=b.ledger(inp/"current-ledger.gz",LEDGER)
    need(sum(r["status"]=="archived" for r in ledger.values())==191975,"archive_denominator")
    scope={a:r for a,r in ledger.items() if r["cik"]==CIK and r["form"] in ("13F-HR","13F-HR/A","13F-NT","13F-NT/A") and "2026-01-01"<=r["filing_date"]<="2026-12-27"}
    need(set(scope)==SCOPE|DEFERRED,"complete_filing_window_scope")
    history=b.verified_tree(inp/"history-tree.json",HISTORY)
    need(history["archive_state.json.gz"]["sha"]==LEDGER[0] and history["normalized"]["sha"]==NORMALIZED,"history_tree_link")
    norm=b.verified_tree(inp/"normalized-tree.json",NORMALIZED);need(norm["13f"]["sha"]==FIRM,"firm_tree_link")
    tree=b.verified_tree(inp/"13f-tree.json",FIRM)
    filings={};rows={};reject=[];groups=[];pins={};cache_counts={}
    for a in sorted(SCOPE):
        r=scope[a];need(r["status"]=="archived" and r["accession"]==a and r["normalized_files"]==[f"history/normalized/13f/{a}.json.gz"],"archive_pointer")
        f=inp/"13f"/(a+".json.gz");data=f.read_bytes();pin=tree[f.name]
        need(len(data)==pin["size"] and b.git(data)==pin["sha"],"normalized_pin")
        j=b.parse(gzip.decompress(data));cache_counts[a]=len(j["holdings"])
        if j["report_date"] not in DATES:raise ValueError("normalized_priority_date")
        sh=r["release_asset_sha256"];p1=shards/(sh+".tar")
        if sh not in pins:need(b.file_sha(p1)==sh,"shard_digest");pins[sh]=p1.stat().st_size
        with tarfile.open(p1,"r:") as t:
            name=r["raw_file"];matches=[m for m in t.getmembers() if m.name==name]
            need(len(matches)==1 and matches[0].isfile() and matches[0].size==r["archive_bytes"] and r["raw_bytes"]<=100_000_000,"raw_member")
            comp=t.extractfile(matches[0]).read();need(len(comp)==r["archive_bytes"],"compressed_length")
        raw=gzip.decompress(comp);need(len(raw)==r["raw_bytes"] and b.sha(raw)==r["sha256"],"raw_digest")
        try:
            with patch.multiple(b,SHARD=sh,originals=strict_originals,apply_holds=p82.scoped_holds):
                m,rr,gs=b.make_filing(r,raw,comp,data,pin["sha"])
            need(m["amendment_type"]==(j.get("amendment_type") or ""),"normalized_amendment_type")
            need(sum(Decimal(z["value_usd"]) for z in rr)==m["reported_full_table_value_total"],"raw_cache_cover_sum")
            filings[a]=m;rows[a]=rr;groups.extend(dict(g,accession=a) for g in gs)
        except (ValueError,ArithmeticError,KeyError) as ex:
            reject.append({"accession":a,"reason":str(ex),"cache_position_count":cache_counts[a],"source_sha256":r["sha256"],"normalized_git_blob":pin["sha"]})
    need(set(filings)|{r["accession"] for r in reject}==SCOPE,"filing_conservation")
    ev=lineage(filings,rows)
    # Keep source witness status separate from lineage/event status.
    for a,rr in rows.items():b.write_jsonl(out/(a+".jsonl.gz"),rr)
    for name,ls in (("filings",[filings[k] for k in sorted(filings)]),("events",ev),("rejected-filings",reject),("repeated-groups",groups),("held-ordinals",[{k:r[k] for k in ("accession","ordinal","holds","source_sha256","normalized_ordinal_sha256","raw_source_ordinal_xml_sha256")} for rr in rows.values() for r in rr if r["holds"]])):
        b.write_jsonl(out/(name+".jsonl.gz"),ls)
    count=Counter(r["disposition"] for rr in rows.values() for r in rr)
    event_count=Counter(e["event"] for e in ev);event_ordinals=Counter()
    for e in ev:event_ordinals[e["event"]]+=len(e["original_ordinals"])+len(e["amendment_ordinals"])
    need(sum(event_ordinals.values())==sum(count.values()) and sum(count.values())+sum(r["cache_position_count"] for r in reject)==sum(cache_counts.values()),"ordinal_denominator")
    receipt={"schema":"retained-13f-four-date-amendment-source-witness-v1","main":MAIN,"ledger_pin":LEDGER,"history_tree":HISTORY,"normalized_tree":NORMALIZED,"firm_tree":FIRM,"filing_window_cik":CIK,"filing_window_census":len(scope),"deferred_accessions":sorted(DEFERRED),"selected":sorted(SCOPE),"source_shards":pins,"cache_ordinals":sum(cache_counts.values()),"cache_counts":cache_counts,"materialized_filings":len(filings),"rejected_filings":reject,"source_dispositions":dict(count),"event_counts":dict(event_count),"event_ordinal_counts":dict(event_ordinals),"hold_reason_occurrences":dict(Counter(e["hold_reason"] for e in ev if e["hold_reason"])),"dates":[{"date":d,"accessions":[a for a,m in filings.items() if m["portfolio_date"]==d],"events":dict(Counter(e["event"] for e in ev if e["portfolio_date"]==d))} for d in DATES],"canonical_admitted":0,"canonical_eligible":0,"payload_sha256":{f.name:b.file_sha(f) for f in sorted(out.iterdir())},"limitations":["Existing archived filing-window only; March original missing from exact retained scope; no acquisition.","All candidate events/dates are bounded source-literal evidence, not resolved canonical identities or transaction dates. Overlapping additive holdings remain held; no deletion from NEW HOLDINGS.","No approved market denominator, no canonical read or deployment."]}
    (out/"receipt.json").write_bytes(b.enc(receipt));return receipt

def prepare(inp,shards,out):
    need(not out.exists(),"immutable_output_exists");out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as t:
        stage=Path(t)/"stage";stage.mkdir();receipt=build(inp,shards,stage);stage.rename(out);return receipt

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("input",type=Path);cli.add_argument("shards",type=Path);cli.add_argument("output",type=Path)
    arg=cli.parse_args();print(json.dumps(prepare(arg.input,arg.shards,arg.output),sort_keys=True,indent=2))
