#!/usr/bin/env python3
"""Private current September 13F witness. Read-only, never canonical admission.

The earlier strict original gate treated all primary XML CIKs as the filer.
Scope CIKs to verified filer credentials and separately declared included-manager
records; retain all other cover, SGML, row and source checks. Never attribute
their holdings to a second entity or sum ambiguous source rows.
"""
import argparse, gzip, json, re, tarfile, tempfile
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import prepare_ownership_retained_partners_four_date_amendments as prior
from prepare_ownership_current_october_fund_handoff import PILOTS, write_jsonl

b=prior.b
p=prior.p
p50=prior.p50
p82=prior.p82
NS,TNS=prior.NS,prior.TNS
DATES=prior.DATES
need=b.need
SHARD="ae670dc77ba006629d3f43dde42ab04122820033faa2a66d9e4b154482a7ba81"
MAIN="e496d5d54e9f4af8616a7ce336b16e7cdd07c71b"
LEDGER=("31bfcc1c19913fcd6839619cc688c030d2be7327","f92b574746e48b3f51d22360a5410d9d01fdcb03944431e1558a1ad6853c6b56")
LATEST_LEDGER="b11dc1ca3ae7603b89f0e43bc84c86d96c160eec"
CATALOG="ceef1bd87855ce728a07a0441bb709509bd88f53"
MARKET_MANIFEST="3a87c2d64ad1d26024c9d64d329c4608da230ff1"
PERIOD="2026-09-30"
SCOPE={
 "0001455495-26-000009":("0001455495",1220,"3c1c2114fceb11e7c06f5263fd455b1d4c950d0f","8b63db83fdbacf5bfccae24ac847c2d2d4c68a85"),
 "0001398344-26-020129":("0000314949",1480,"b5cba30c47db4ee79f82d6a8567f76e92b9a8494","ac4ef3f5ae845c6f2de7cfd7bb33e1574a051f31"),
 "0001214659-26-014430":("0001631073",1611,"3efcbee7d178729b68c63259f3753729bd94020e","0570de08a985dd40c2fda1585e8c0c17af5d1fa6"),
}
def manager_ciks(root,credentials,summary,filer):
    """Reject any CIK outside the two exact authorized structural roles."""
    def scalar(n,name,pattern):
        e=[x for x in n if x.tag==NS+name]
        need(len(e)==1 and not len(e[0]) and re.fullmatch(pattern,e[0].text or ""),"manager_scalar_"+name)
        return e[0]
    credential=scalar(credentials,"cik",r"\d{10}")
    need(credential.text==filer,"exact_filer_cik")
    count=int(scalar(summary,"otherIncludedManagersCount",r"\d+").text)
    groups=[x for x in summary if x.tag==NS+"otherManagers2Info"]
    need(len(groups)==(1 if count else 0),"manager_group_count")
    need([x for x in root.iter() if p.local(x)=="othermanagers2info"]==groups,"manager_group_scope")
    roles={};allowed=[credential];records=list(groups[0]) if groups else []
    need(len(records)==count and all(x.tag==NS+"otherManager2" for x in records),"manager_record_count")
    for record in records:
        seq=scalar(record,"sequenceNumber",r"[1-9]\d*").text
        managers=[x for x in record if x.tag==NS+"otherManager"]
        need(len(managers)==1 and seq not in roles,"manager_sequence")
        cik=scalar(managers[0],"cik",r"\d{10}")
        name=scalar(managers[0],"name",r"\S(?:.*\S)?").text
        need(cik.text!=filer and cik.text not in [v["cik"] for v in roles.values()],"manager_cik_conflict")
        allowed.append(cik);roles[seq]={"cik":cik.text,"name":name}
    need([x for x in root.iter() if p.local(x)=="cik"]==allowed,"unscoped_primary_cik")
    return roles

def strict_originals_scoped(raw,r):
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
    manager_roles=manager_ciks(root,cred,summary,r["cik"])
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
    # A row-level otherManager is a source reference, never a reporter attribution.
    for n in nodes:
        refs=[x for x in n.iter() if p.local(x)=="othermanager"]
        need(all(x in list(n) and x.tag==TNS+"otherManager" and not len(x)
                 and (x.text or "") in manager_roles for x in refs),"unresolved_other_manager_reference")
        need(len(refs)==len({x.text for x in refs}),"duplicate_other_manager_reference")
    m.update(reported_full_table_entry_total=total,reported_full_table_value_total=val,
             other_manager_roles=manager_roles)
    return m,nodes

def exact(path,pin):
    data=path.read_bytes()
    need(b.git(data)==pin,"source_blob_pin:"+path.name)
    return data

def verify_snapshot(normalized,selected):
    need(set(selected)==set(normalized)|{"source_filings","amendment_review_required"},"selected_fields")
    need(all(selected[k]==v for k,v in normalized.items()),"selected_normalized_drift")
    need(selected["source_filings"]==[normalized["source"]] and selected["amendment_review_required"] is False,"selected_lineage_hold")

def scope_lineage(ledger):
    ciks={v[0] for v in SCOPE.values()}
    entries={a:r for a,r in ledger.items() if r.get("cik") in ciks and r.get("form","").startswith("13F") and r.get("filing_date","")>=PERIOD}
    need(set(entries)==set(SCOPE),"prior_ledger_competing_or_missing_scope")
    for a,r in entries.items():
        cik,_,_,_=SCOPE[a]
        need(r["accession"]==a and r["cik"]==cik and r["status"]=="archived" and r["form"]=="13F-HR"
             and r["release_asset_sha256"]==SHARD and r["normalized_files"]==[f"history/normalized/13f/{a}.json.gz"],"prior_ledger_scope")
    return entries

def disposition(row,catalog):
    reason=set(row["holds"])
    sid=row.get("security_id_candidate")
    if sid not in PILOTS:reason.add("outside_four_pilot_admission_scope")
    if sid not in catalog:reason.add("not_in_prior_security_catalog")
    if row.get("class","").strip().upper() not in {"COM","COMMON","COMMON STOCK"}:reason.add("not_explicit_common_share_class")
    if row.get("quantity_unit")!="SH":reason.add("non_share_unit")
    if row.get("put_call"):reason.add("option_not_common_equity")
    if row.get("other_managers"):reason.add("included_manager_scope_requires_review")
    try:
        if not all(Decimal(row[k]).is_finite() and Decimal(row[k])>0 for k in ("quantity","value_usd")):reason.add("nonpositive_quantity_or_value")
    except (InvalidOperation,TypeError,KeyError):reason.add("invalid_quantity_or_value")
    if sid in PILOTS and sid in catalog and catalog[sid][-1]!=PILOTS[sid]:reason.add("pilot_catalog_ticker_conflict")
    return sorted(reason)

def projection(row,meta,catalog):
    s=row["security_id_candidate"]; r=row["reporter_id_candidate"]
    return dict(accession=row["accession"],source_row=row["ordinal"],security_id=s,reporter_id=r,
       ticker_candidate=PILOTS[s],issuer_reported=row["issuer"],previous_catalog_label=catalog[s][2],
       shares=row["quantity"],value_usd=row["value_usd"],reported_class=row["class"],quantity_unit=row["quantity_unit"],
       investment_discretion=row["investment_discretion"],other_managers=row["other_managers"],
       portfolio_date=row["portfolio_date"],filing_date=row["public_filing_date"],accepted_at=row["accepted_at"],
       first_public_disclosure_candidate=row["public_filing_date"],latest_position_specific_update=None,
       first_public_disclosure_basis="original_source_only_current_ledger_refresh_required",
       effective_date=None,trade_date=None,source_url=meta["source_uri"],source_sha256=row["source_sha256"],
       normalized_git_blob=row["normalized_git_blob"],normalized_ordinal_sha256=row["normalized_ordinal_sha256"],
       raw_source_ordinal_xml_sha256=row["raw_source_ordinal_xml_sha256"],position_event_candidate="original",
       admission_status="held_pending_latest_lineage_canonical_identity_and_overlap",canonical_eligible=False)

def build(inp,shards,out):
    rows=[];filings=[];rejects=[];pilot=[];reciprocal=[];groups=[];counts=Counter();hold_counts=Counter()
    ledger=scope_lineage(b.ledger(inp/"last-readable-ledger.gz",LEDGER))
    catalog_rows=b.parse(gzip.decompress(exact(inp/"catalog.json.gz",CATALOG)))
    catalog={x[1]:x for x in catalog_rows if x[0]=="security"}
    reporters={x[1]:x for x in catalog_rows if x[0]=="reporter"}
    need(len(catalog)==sum(x[0]=="security" for x in catalog_rows),"duplicate_catalog_security")
    need(all(catalog[s][-1]==t for s,t in PILOTS.items()),"pilot_map_pin")
    exact(inp/"market-manifest.json",MARKET_MANIFEST)
    shard=shards/(SHARD+".tar");need(b.file_sha(shard)==SHARD,"shard_pin")
    with tarfile.open(shard,"r:") as tar,patch.multiple(b,SHARD=SHARD,originals=strict_originals_scoped,apply_holds=p82.scoped_holds):
        names=Counter(m.name for m in tar.getmembers())
        for a,(cik,count,norm_pin,sel_pin) in sorted(SCOPE.items()):
            r=ledger[a]; data=exact(inp/"13f"/(a+".json.gz"),norm_pin); selected=exact(inp/"selected"/(cik+"-"+PERIOD+".json"),sel_pin)
            normal=b.parse(gzip.decompress(data));snap=b.parse(selected)
            verify_snapshot(normal,snap);need(len(normal["holdings"])==count and normal["report_date"]==PERIOD,"scope_rows")
            m=tar.getmember(r["raw_file"]);need(m.isfile() and names[m.name]==1 and m.size==r["archive_bytes"] and r["raw_bytes"]<=100_000_000,"member_bounds")
            comp=tar.extractfile(m).read();need(len(comp)==m.size,"member_length")
            raw=gzip.decompress(comp);meta,rr,gg=b.make_filing(r,raw,comp,data,norm_pin)
            need(meta["reporter_id"]=="cik:"+cik and meta["reporter_id"] in reporters,"prior_reporter_catalog")
            meta.update(selected_blob=sel_pin,selected_sha256=b.sha(selected),scope_lineage_as_of_ledger=LEDGER[0],
                        current_lineage_verified=False,canonical_admission=False)
            filings.append(meta);groups.extend(dict(g,accession=a) for g in gg)
            found=Counter()
            for row in rr:
                counts["rows"]+=1
                counts["source_witness_candidates"]+=not bool(row["holds"])
                counts["base_held"]+=bool(row["holds"])
                reason=disposition(row,catalog)
                sid=row.get("security_id_candidate")
                row.update(pilot_candidate_holds=reason,canonical_eligible=False,
                           current_lineage_status="latest_ledger_unreadable_requires_lead_refresh")
                if sid in PILOTS:
                    found[sid]+=1;counts["pilot_rows"]+=1
                    pilot.append(dict(accession=a,ordinal=row["ordinal"],security_id=sid,ticker_candidate=PILOTS[sid],
                                      candidate_holds=reason,source_holds=row["holds"],source_sha256=row["source_sha256"],
                                      normalized_ordinal_sha256=row["normalized_ordinal_sha256"]))
                if reason:
                    holds=dict(accession=a,ordinal=row["ordinal"],holds=reason,normalized_ordinal_sha256=row["normalized_ordinal_sha256"],
                               source_sha256=row["source_sha256"]);rejects.append(holds);hold_counts.update(reason)
                else:
                    reciprocal.append(projection(row,meta,catalog))
                rows.append(row)
            need(found==Counter({s:1 for s in PILOTS}),"pilot_literal_denominator")
    need(counts["rows"]==sum(v[1] for v in SCOPE.values()) and len(rows)==len(rejects)+len(reciprocal),"row_conservation")
    need(len({(x["accession"],x["source_row"]) for x in reciprocal})==len(reciprocal),"reciprocal_unique")
    files={}
    for name,data in [("filings",filings),("source_rows",rows),("held_rows",rejects),("pilot_review",pilot),("repeated_scopes",groups),
         ("issuer_reciprocal",sorted(reciprocal,key=lambda x:(x["security_id"],x["reporter_id"]))),
         ("reporter_reciprocal",sorted(reciprocal,key=lambda x:(x["reporter_id"],x["security_id"]))),
         ("prior_ledger_scope",[ledger[a] for a in sorted(ledger)])]:
        files[name]=write_jsonl(out/(name+".jsonl.gz"),data)
    manifest=dict(version="ownership-current-september-firm-scope11.v1",main=MAIN,ledger_git_blob=LEDGER[0],
        ledger_sha256=LEDGER[1],latest_ledger_git_blob=LATEST_LEDGER,latest_ledger_verified=False,
        catalog_git_blob=CATALOG,market_manifest_git_blob=MARKET_MANIFEST,shard_sha256=SHARD,
        filings=len(filings),**counts,held_rows=len(rejects),pilot_source_candidates=len(reciprocal),
        pilot_held=len(pilot)-len(reciprocal),canonical_admissions=0,hold_reasons=dict(hold_counts),artifacts=files)
    (out/"receipt.json").write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")

def prepare(inp,shards,out):
    need(not out.exists(),"immutable_output_exists")
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage=Path(tmp)/"stage";stage.mkdir();build(inp,shards,stage);stage.rename(out)

if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__);a.add_argument("--input",type=Path,required=True)
    a.add_argument("--shards",type=Path,required=True);a.add_argument("--output",type=Path,required=True)
    ns=a.parse_args();prepare(ns.input,ns.shards,ns.output)
