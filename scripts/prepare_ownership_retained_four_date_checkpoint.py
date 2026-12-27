#!/usr/bin/env python3
"""Immutable retained 20-original delta and one four-date 13F witness, no admission.
Companion NPORT cache scope is metadata only; do not infer completeness or change dates.
"""
import argparse,gzip,json,re,tarfile,tempfile
from collections import Counter,defaultdict
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import prepare_ownership_retained_checkpoint_2217 as b
import prepare_ownership_retained_checkpoint_0500 as p50
import prepare_ownership_retained_checkpoint_0822 as p82
from prepare_ownership_march_raw_witness import local,iso
SOURCE="d11e3529ea6d046baba2f2915572347c46829972"
ROOT="35355008d7359e2a302fdabc671ecce6ad61a87b"
OLD=("6e3a1830034ab60092edbc163e486b885f0f054a","0aac3544ec5f879ffbec2ad003fbc30e7a8831216922d1cce64583967c6bd98f")
NEW=("ac7488a1f0c301325ddce45cb823169c61d12a28","2b29a43d632c44bc9e445f74f3d9ec8bd0a7016f8035362eabd49b67f28f2d3c")
SHARD="b14e8c952a1fdc870fa671b392314599cf9b890d645194b88f93274565c0a0b7"
DELTA="f3225db210c2fcceff5b7b24f1bd54a540cd59aae07cef10a70e01709480aefb"
SELECT="6ff94a72742d102d5f8e52344f26798d20fb043c5616cbb156d79958f47e2f46"
SCOPE="c6f3b502aa3eb2ea13b15f704a68750dc6e76efe3685ef1e03e1bef5df0deb55"
RAW="249feab6f05699c1edc2a4618134d5e7dceded8743f0cfbe2d40551910aa2403"
FIRM="0001844345"
REG={"0000732697","0000810902"}
DATES=sorted(b.DATES)
DEP_PINS=p82.DEP_PINS|{"prepare_ownership_retained_checkpoint_0822.py":"d157331493ff2f37fd8e30c4ac81802d36246120f4a16d1a698ca176972be8d8"}
need=b.need

def select(before,after):
    old={a for a,r in before.items() if r["status"]=="archived"}
    new={a for a,r in after.items() if r["status"]=="archived"}
    need(old<=new and (len(old),len(new))==(191613,191734),"archive_monotonicity")
    d={a:after[a] for a in new-old}
    need(len(d)==121 and b.key_pin(d)==DELTA and all(r["release_asset_sha256"]==SHARD for r in d.values()),"delta_pin")
    selected={a:r for a,r in d.items() if r["cik"] in REG|{FIRM} and r["form"] in {"NPORT-P","13F-HR"}}
    need(len(selected)==20 and b.key_pin(selected)==SELECT and Counter(r["cik"] for r in selected.values())=={"0000732697":12,"0000810902":7,FIRM:1},"new_scope_pin")
    scope={a:r for a,r in after.items() if r["cik"] in REG|{FIRM} and r["form"] in {"NPORT-P","NPORT-P/A","13F-HR","13F-HR/A"} and "2025-12-31"<=r["filing_date"]<="2026-12-27"}
    need(len(scope)==80 and b.key_pin(scope)==SCOPE,"census_scope")
    for a,r in scope.items():
        lane="funds" if r["cik"] in REG else "13f"
        need(r["accession"]==a and r["status"]=="archived" and r["form"]==("NPORT-P" if lane=="funds" else "13F-HR") and r["normalized_files"]==[f"history/normalized/{lane}/{a}.json.gz"],"normalized_scope")
        if a not in selected:
            fields=("accession","cik","form","filing_date","sha256","raw_file","raw_bytes","archive_bytes","release_asset_sha256","normalized_files")
            need(a in before and all(before[a].get(k)==r.get(k) for k in fields),"existing_witness_changed")
    raw={a:r for a,r in scope.items() if a in selected or r["cik"]==FIRM}
    need(len(raw)==23 and b.key_pin(raw)==RAW,"materialization_scope")
    return d,selected,scope,raw

def direct_nodes(root,tag):
    return [n for n in root if local(n)==tag]
def exactly(root,tag):
    ns=direct_nodes(root,tag)
    need(len(ns)==1,"strict_xml_"+tag+"_cardinality")
    return ns[0]
def scalar(root,tag,pattern):
    n=exactly(root,tag)
    need(not len(n) and re.fullmatch(pattern,n.text or "") is not None,"strict_xml_"+tag+"_literal")
    return n.text
def primary_xml(raw,form):
    # Exact SGML document type, one XML body, no guessed document selection.
    prim=[]
    for m in re.finditer(rb"<DOCUMENT>(.*?)</DOCUMENT>",raw,re.S):
        doc=m.group(1)
        ty=re.findall(rb"^<TYPE>[ \t]*([^\r\n<]+)\r?$",doc,re.M)
        matching=[v for v in ty if v.strip().decode("ascii")==form]
        if not matching:continue
        need(len(ty)==1,"strict_document_type_cardinality")
        xs=re.findall(rb"<XML>\s*(.*?)\s*</XML>",doc,re.S)
        need(len(xs)==1,"strict_primary_xml_cardinality")
        prim.append(ET.fromstring(xs[0]))
    need(len(prim)==1,"strict_primary_document_cardinality")
    return prim[0]
def strict_structure(root,form,period,cik):
    need(local(root)=="edgarsubmission","strict_primary_root")
    head=exactly(root,"headerdata"); body=exactly(root,"formdata")
    need(len([x for x in root.iter() if local(x)=="headerdata"])==1,"strict_header_descendant")
    need(scalar(head,"submissiontype",re.escape(form))==form,"strict_submission_type")
    if form=="NPORT-P":
        gen=exactly(body,"geninfo")
        need(len([x for x in root.iter() if local(x)=="geninfo"])==1,"strict_geninfo_descendant")
        p=scalar(gen,"reppddate",r"\d{4}-\d{2}-\d{2}");need(iso(p)==period,"strict_xml_report_date")
        need(scalar(gen,"regcik",r"\d{10}")==cik,"strict_registrant_id")
        need(len([x for x in root.iter() if local(x)=="reppddate"])==1,"strict_report_date_descendant")
    else:
        cover=exactly(body,"coverpage")
        need(len([x for x in root.iter() if local(x)=="coverpage"])==1,"strict_cover_descendant")
        # SEC 13F uses mm-dd-yyyy or ISO dates; validate full calendar literal.
        p=scalar(cover,"reportcalendarorquarter",r"(?:\d{2}-\d{2}-\d{4}|\d{4}-\d{2}-\d{2})")
        need(iso(p)==period,"strict_xml_report_date")
        need(len([x for x in root.iter() if local(x)=="reportcalendarorquarter"])==1,"strict_report_date_descendant")
        fi=exactly(head,"filerinfo"); fp=scalar(fi,"periodofreport",r"(?:\d{2}-\d{2}-\d{4}|\d{4}-\d{2}-\d{2})")
        need(iso(fp)==period and len([x for x in root.iter() if local(x)=="periodofreport"])==1,"strict_header_xml_period")
        need(scalar(cover,"reporttype",r"13F HOLDINGS REPORT")=="13F HOLDINGS REPORT","strict_full_holdings_report")
        cred=exactly(exactly(fi,"filer"),"credentials");need(scalar(cred,"cik",r"\d{10}")==cik,"strict_filer_cik")
    return head,body

def strict_originals(raw,r):
    h=raw.split(b"<DOCUMENT>",1)[0]
    def item(label,pattern):
        vals=re.findall(rb"^"+re.escape(label)+rb"[ \t]*(.*?)\r?$",h,re.M)
        need(len(vals)==1 and re.fullmatch(pattern,vals[0]) is not None,"strict_header_literal")
        return vals[0].decode("ascii")
    need(item(b"ACCESSION NUMBER:",rb"\d{10}-\d{2}-\d{6}")==r["accession"],"header_accession")
    need(item(b"CONFORMED SUBMISSION TYPE:",rb"(?:NPORT-P|13F-HR)")==r["form"],"header_form")
    pd=datetime.strptime(item(b"CONFORMED PERIOD OF REPORT:",rb"\d{8}"),"%Y%m%d").date().isoformat()
    fd=datetime.strptime(item(b"FILED AS OF DATE:",rb"\d{8}"),"%Y%m%d").date().isoformat()
    at=datetime.strptime(item(b"<ACCEPTANCE-DATETIME>",rb"\d{14}"),"%Y%m%d%H%M%S")
    need(pd in DATES and pd<=fd and pd<=at.date().isoformat() and fd==r["filing_date"],"strict_date_chronology")
    p50.check_header_filer(raw,r["cik"])
    root=primary_xml(raw,r["form"]); _,body=strict_structure(root,r["form"],pd,r["cik"])
    meta,nodes=p82.source_originals(raw,r)
    need((meta["portfolio_date"],meta["public_filing_date"],datetime.fromisoformat(meta["accepted_at"]).replace(tzinfo=None))==(pd,fd,at),"date_readback")
    if r["form"]=="13F-HR":
        summary=exactly(body,"summarypage");total=int(scalar(summary,"tableentrytotal",r"\d+"));value=int(scalar(summary,"tablevaluetotal",r"\d+"))
        tab=primary_xml(raw,"INFORMATION TABLE");need(local(tab)=="informationtable" and len(tab)==len(nodes)==total and all(local(x)=="infotable" for x in tab),"firm_table_conservation")
        need(sum(int(scalar(n,"value",r"\d+")) for n in tab)==value,"firm_summary_value_conservation")
        meta["reported_full_table_entry_total"]=total;meta["reported_full_table_value_total"]=value
    return meta,nodes

def checked_cache(inp,trees,r):
    a=r["accession"];lane="13f" if r["form"]=="13F-HR" else "funds";path=a+".json.gz";e=trees[lane][path]
    raw=(inp/lane/path).read_bytes();need(len(raw)==e["size"] and b.git(raw)==e["sha"],"normalized_tree_blob")
    j=b.parse(gzip.decompress(raw));cik=j.get("manager_cik") if lane=="13f" else j.get("registrant_cik")
    need((j["accession"],j["form"],cik,j["filing_date"],j["source"])==(a,r["form"],r["cik"],r["filing_date"],r["source"]),"cache_identity")
    date=j.get("report_date");need(date in DATES,"cache_portfolio_date")
    reporter="cik:"+cik if lane=="13f" else "series:"+str(j.get("series_id") or "")
    return raw,e["sha"],{"accession":a,"form":r["form"],"registrant_cik":cik,"reporter_id_candidate":reporter,"portfolio_date":date,"official_filing_date":r["filing_date"],"source_sha256":r["sha256"],"raw_shard_sha256":r["release_asset_sha256"],"normalized_git_blob":e["sha"],"normalized_sha256":b.sha(raw),"cache_position_count":len(j["holdings"]),"evidence_basis":"pinned_normalized_cache_only_not_original_filing_or_lineage"}

def position_scope(m,census):
    k=(m["registrant_cik"],m["reporter_id_candidate"],m["portfolio_date"])
    return census[k]

def firm_presence(fil,rows):
    # List matching literal source identity across four original portfolios.
    # Do not equate absent with traded, deleted, or an amendment.
    fs={m["portfolio_date"]:a for a,m in fil.items() if m["family"]=="firm"}
    need(len(fs)==4 and set(fs)==set(DATES),"firm_four_date_scope")
    keys=defaultdict(lambda:defaultdict(list))
    for d,a in sorted(fs.items()):
        for row in rows[a]:
            k=row.get("security_id_candidate")
            if not k:continue
            k=(k,row.get("quantity_unit"),row.get("put_call"),row.get("class"),row.get("investment_discretion"),tuple(row.get("other_managers",[])))
            keys[k][d].append({"accession":a,"ordinal":row["ordinal"],"quantity":row.get("quantity"),"value_usd":row.get("value_usd"),"holds":row["holds"],"source_sha256":row["source_sha256"],"raw_ordinal_sha256":row["raw_source_ordinal_xml_sha256"]})
    return [{"reported_literal_scope":list(k),"dates":[{"portfolio_date":d,"filing_accession":fs[d],"disposition":"reported_literal_present" if d in v else "not_observed_in_this_retained_original","observations":v.get(d,[])} for d in DATES],"canonical_eligible":False,"economic_or_trade_inference":None} for k,v in sorted(keys.items(),key=lambda kv:str(kv[0]))]

def build(inp,out):
    before=b.ledger(inp/"before.gz",OLD);after=b.ledger(inp/"after.gz",NEW)
    delta,selected,scope,material=select(before,after);del before,after
    with patch.object(b,"ROOT",ROOT):trees=b.lane_trees(inp)
    census=defaultdict(list);cache_rows=[];cache={}
    for a,r in sorted(scope.items()):
        data,pin,m=checked_cache(inp,trees,r);cache[a]=(data,pin);cache_rows.append(m)
        census[(m["registrant_cik"],m["reporter_id_candidate"],m["portfolio_date"])].append(a)
    # Complete retained 80-key cache census: distinguish source-ID/date conflicts and unmaterialized positions.
    fil={};rows={};groups=[];rejected=[];shards=defaultdict(list);source_shard_pins={}
    for a,r in material.items():shards[r["release_asset_sha256"]].append((a,r))
    for sha,records in sorted(shards.items()):
        p=inp/(sha+".tar");need(b.file_sha(p)==sha,"shard_pin");source_shard_pins[sha]=p.stat().st_size
        with tarfile.open(p) as t,patch.multiple(b,SHARD=sha,originals=strict_originals,apply_holds=p82.scoped_holds):
            counts=Counter(m.name for m in t.getmembers())
            for a,r in sorted(records):
                member=t.getmember(r["raw_file"]);need(counts[member.name]==1 and member.isfile() and member.size==r["archive_bytes"] and r["raw_bytes"]<=100_000_000,"raw_member_bounds")
                comp=t.extractfile(member).read();need(len(comp)==member.size,"raw_compressed_length")
                raw=gzip.decompress(comp);data,pin=cache[a]
                try:meta,rr,gs=b.make_filing(r,raw,comp,data,pin)
                except ValueError as ex:
                    # Explicit withheld source filing; no source-only rows on malformed original.
                    rejected.append({"accession":a,"reason":str(ex),"cache_position_count":next(x["cache_position_count"] for x in cache_rows if x["accession"]==a),"source_sha256":r["sha256"],"normalized_git_blob":pin});continue
                cm=next(x for x in cache_rows if x["accession"]==a)
                need(meta["reporter_id"]==cm["reporter_id_candidate"] and meta["portfolio_date"]==cm["portfolio_date"],"source_cache_scope")
                h=[]
                if len(position_scope(cm,census))!=1:h.append("competing_same_reporter_period_cached_vintage")
                for row in rr:
                    row["holds"]=sorted(set(row["holds"])|set(h));row["disposition"]="held" if row["holds"] else "source_witness_candidate"
                meta["whole_filing_holds"]=sorted(set(meta["whole_filing_holds"])|set(h));meta["new_archive_delta"]=a in selected
                fil[a]=meta;rows[a]=rr;groups.extend(dict(g,accession=a) for g in gs)
    counts=Counter();reasons=Counter();held=[];by_period=Counter()
    for n,a in enumerate(sorted(fil),1):
        m=fil[a];rr=rows[a];b.write_jsonl(out/f"rows-{n:02d}.jsonl.gz",rr)
        for row in rr:
            counts[row["disposition"]]+=1;counts["source_ordinals"]+=1;counts["delta_ordinals"]+=int(a in selected);counts["prior_firm_ordinals"]+=int(a not in selected)
            by_period[(m["portfolio_date"],m["family"],row["disposition"])]+=1
            reasons.update(row["holds"])
            if row["holds"]:held.append({k:row[k] for k in ("accession","ordinal","source_sha256","normalized_git_blob","normalized_ordinal_sha256","raw_source_ordinal_xml_sha256","holds")})
    need(counts["source_ordinals"]==counts["source_witness_candidate"]+counts["held"]==sum(m["source_position_count"] for m in fil.values()) and len(held)==counts["held"],"ordinal_conservation")
    pres=firm_presence(fil,rows) if sum(m["family"]=="firm" for m in fil.values())==4 else []
    pair_census=[{"registrant_cik":k[0],"reporter_id_candidate":k[1],"portfolio_date":k[2],"accessions":sorted(v),"actual_materialized_accessions":sorted(set(v)&set(fil)),"canonical_eligible":False} for k,v in sorted(census.items())]
    for name,data in (("filings",[fil[a] for a in sorted(fil)]),("held-ordinals",held),("repeated-groups",groups),("cache-scope",cache_rows),("cache-period-scope",pair_census),("rejected-filings",rejected),("firm-four-date-presence",pres)):
        b.write_jsonl(out/(name+".jsonl.gz"),data)
    receipt={"schema":"retained-four-date-source-witness-v1","source_revision":SOURCE,"source_tree":ROOT,"ledger_pins":[OLD,NEW],"archive_delta":len(delta),"claimed_delta_filings":len(selected),"delta_key_sha256":DELTA,"selected_sha256":SELECT,"scope_sha256":SCOPE,"material_sha256":RAW,"source_shard_pins":source_shard_pins,"archive_delta_remaining_unclaimed":len(delta)-len(selected),"scope_cache_filings":len(scope),"actual_materialized":len(fil),"rejected_source_filings":len(rejected),"raw_scope_filings":len(material),"companion_metadata_only":len(scope)-len(material),"counts":dict(counts),"hold_reason_occurrences":dict(reasons),"cache_scopes":len(census),"cache_competing_scopes":sum(len(v)>1 for v in census.values()),"four_date_firm_literal_scope_count":len(pres),"periods":[{"date":d,"family":f,"candidate":by_period[d,f,"source_witness_candidate"],"held":by_period[d,f,"held"],"filings":sum(m["portfolio_date"]==d and m["family"]==f for m in fil.values())} for d in DATES for f in ("firm","fund")],"canonical_admitted":0,"canonical_eligible":0,"payload_sha256":{p.name:b.file_sha(p) for p in sorted(out.iterdir())},"limitations":["New 20 archive scope plus three nonadditive previously archived firm originals; other 57 cache-only scope entries do not establish original evidence or whole universe completeness.","Original positions are source witness only; no inferred legal/security master, trade, effective, first public disclosure, position update or position events. Absence in retained original is not sale or amendment.","No same reporter-period inference from names or accession prefix, no amendment lineage without explicit source and review."]}
    (out/"receipt.json").write_bytes(b.enc(receipt));return receipt

def prepare(inp,out):
    for name,h in DEP_PINS.items():need(b.file_sha(Path(__file__).with_name(name))==h,"dependency_pin")
    need(not out.exists(),"immutable_output_exists");out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as t:
        stage=Path(t)/"stage";stage.mkdir();receipt=build(inp,stage);stage.rename(out);return receipt

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("input",type=Path);p.add_argument("output",type=Path);a=p.parse_args();print(json.dumps(prepare(a.input,a.output),sort_keys=True,indent=2))
