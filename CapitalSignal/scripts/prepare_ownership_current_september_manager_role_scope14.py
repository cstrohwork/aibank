#!/usr/bin/env python3
"""Private current US 13F source-role witness. Combination reports are partial,
never complete holdings. No position attribution, aggregation, or canonical writes."""
import argparse,gzip,json,re,tarfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import prepare_ownership_current_september_firm_scope11 as s
import prepare_ownership_current_september_amendment_overlap_scope13 as prev
from prepare_ownership_current_october_missing_selected_scope12 import portable_jsonl
import prepare_ownership_current_october_fund_handoff as h
b=s.b;p=s.p;p50=s.p50;p82=s.p82;NS,TNS=s.NS,s.TNS;DATES=s.DATES;need=s.need
MAIN="8f2f6e31aaf547fc98324738b60cbdcbc33f7642"
PARENT="457b8c023bb30c84e29981b6f08ab45bf72b8c12"
CURRENT_LEDGER="6312b389507d33e0eb34173dc5c5ad9b17f9ed8d"
NORMALIZED_TREE="b588cd04bdaf14012621a90d210c28cf79c9b597"
SELECTED_TREE="f5ae78f796d2ea3025ec4b5b0107a53e2d17b264"
SHARD="e33bbd764542ba2482fceb8b689bd3f18e19be503b47c092941a0cde90b8a390"
PERIOD="2026-09-30"
SCOPE={
 "0001021944-26-000015":("0001021944",190,"54027ebb749f6fe7b3ef2de134e7ca244ab64c2e","4245c3c19f58db1c2aeb498dd23b2a4cd3b6f450","13F COMBINATION REPORT"),
 "0001493152-26-049217":("0001969566",484,"878ee1431f9adacdcc8730ccd940029160d82337","f942885f377963df5645416898f07efa1d271d47","13F HOLDINGS REPORT"),
 "0001481045-26-000015":("0001481045",1641,"a4101c907a98efb7b132b5dd46fba90cfa1b4eb4","0c6b15e56c1fb4dfe76b1a09a312290de9acb274","13F HOLDINGS REPORT")}
HELPERS={**prev.HELPERS,"prepare_ownership_current_september_amendment_overlap_scope13.py":"dde0cdcc683a20b9366760b762ffbe5c33ba2c17"}

def scalar(parent,name,pat):
    nodes=[x for x in parent if x.tag==NS+name]
    need(len(nodes)==1 and not len(nodes[0]) and re.fullmatch(pat,nodes[0].text or ""),"role_scalar_"+name)
    return nodes[0]

def tokens(literals,roles):
    """Comma-separated sequence references remain original, ordered, and non-economic."""
    need(isinstance(literals,list) and len(literals)<=1,"manager_reference_cardinality")
    if not literals:return []
    text=literals[0]
    need(isinstance(text,str) and re.fullmatch(r"[1-9]\d*(?:,[ \t]*[1-9]\d*)*",text),"manager_reference_literal")
    found=[x.strip() for x in text.split(",")]
    need(len(found)==len(set(found)) and set(found)<=set(roles),"manager_reference_undeclared_or_repeated")
    return found

def combination_structure(root,form,pd,cik):
    # Separate positive partial-report contract; never call/relax full-report parser.
    need(root.tag==NS+"edgarSubmission" and form=="13F-HR","combination_original")
    def unique(parent,name):
        nodes=[x for x in parent if x.tag==NS+name]
        need(len(nodes)==1 and sum(x.tag==NS+name for x in root.iter())==1,"combination_structure_"+name)
        return nodes[0]
    head=unique(root,"headerData");body=unique(root,"formData")
    cover=unique(body,"coverPage");fi=unique(head,"filerInfo")
    cred=unique(unique(fi,"filer"),"credentials")
    need(scalar(head,"submissionType",r"13F-HR").text==form,"combination_form")
    datepat=r"(?:\d{2}-\d{2}-\d{4}|\d{4}-\d{2}-\d{2})"
    need(p.iso(scalar(cover,"reportCalendarOrQuarter",datepat).text)==pd and p.iso(scalar(fi,"periodOfReport",datepat).text)==pd,"combination_period")
    need(scalar(cover,"reportType",r"13F COMBINATION REPORT").text=="13F COMBINATION REPORT","combination_report_type")
    need(scalar(cred,"cik",r"\d{10}").text==cik,"combination_cik")
    return head,body

def combination_managers(root,cred,cover,summary,filer):
    # Distinct cover-referenced other reporting managers vs included table managers.
    auth=[scalar(cred,"cik",r"\d{10}")];need(auth[0].text==filer,"combination_filer_cik")
    groups=[x for x in cover if x.tag==NS+"otherManagersInfo"]
    need(len(groups)==1 and [x for x in root.iter() if x.tag==NS+"otherManagersInfo"]==groups,"combination_other_reports_scope")
    external=[]
    for mgr in groups[0]:
        need(mgr.tag==NS+"otherManager","external_manager_element")
        ci=scalar(mgr,"cik",r"\d{10}");nm=scalar(mgr,"name",r"\S(?:.*\S)?");auth.append(ci)
        external.append({"cik":ci.text,"name":nm.text,"role":"reports_other_holdings_not_this_table"})
    need(external and len({x["cik"] for x in external})==len(external),"external_manager_distinct")
    n=int(scalar(summary,"otherIncludedManagersCount",r"\d+").text)
    incl=[x for x in summary if x.tag==NS+"otherManagers2Info"]
    need(len(incl)==(1 if n else 0) and [x for x in root.iter() if x.tag==NS+"otherManagers2Info"]==incl,"included_manager_scope")
    rec=list(incl[0]) if incl else [];need(len(rec)==n and all(x.tag==NS+"otherManager2" for x in rec),"included_manager_count")
    roles={}
    for x in rec:
        seq=scalar(x,"sequenceNumber",r"[1-9]\d*").text
        m=[z for z in x if z.tag==NS+"otherManager"];need(len(m)==1 and seq not in roles,"included_manager_reference")
        ci=scalar(m[0],"cik",r"\d{10}");nm=scalar(m[0],"name",r"\S(?:.*\S)?")
        auth.append(ci);roles[seq]={"cik":ci.text,"name":nm.text}
    need(len({x.text for x in auth})==len(auth) and set(auth)=={x for x in root.iter() if p.local(x)=="cik"},"manager_role_cik_scope")
    return roles,external

def strict_current_witness(raw,r):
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
    report=SCOPE[r["accession"]][4]
    combo=report=="13F COMBINATION REPORT"
    head,body=combination_structure(root,r["form"],pd,r["cik"]) if combo else p.strict_structure(root,r["form"],pd,r["cik"])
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
    manager_roles,external=combination_managers(root,cred,cover,summary,r["cik"]) if combo else (s.manager_ciks(root,cred,summary,r["cik"]),[])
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
    # A row-level otherManager is a source reference, never a reporter attribution.
    for n in nodes:
        refs=[x for x in n.iter() if p.local(x)=="othermanager"]
        need(all(x in list(n) and x.tag==TNS+"otherManager" and not len(x) for x in refs),"unscoped_manager_reference")
        tokens([x.text for x in refs],manager_roles)
    m,rr=p82.source_originals(raw,r)
    need((m["portfolio_date"],m["public_filing_date"],datetime.fromisoformat(m["accepted_at"]).replace(tzinfo=None))==(pd,fd,at),"date_readback")
    need(m["amendment_type"]==kind and m["amendment_number"]==number,"amendment_readback")
    need(len(rr)==len(nodes) and all(ET.tostring(a)==ET.tostring(z) for a,z in zip(rr,nodes)),"ordinal_readback")
    m.update(reported_full_table_entry_total=total,reported_full_table_value_total=val,
             other_manager_roles=manager_roles,external_reporting_managers=external,report_type=report,
             reported_coverage="partial_combination_report" if combo else "reported_holdings_table_not_market_completeness")
    return m,nodes

def raw_negative_controls(raw,r):
    """Exercise exact archived combination bytes without ever altering stored source."""
    mutations=[
        ("duplicate_token",b"<otherManager>1,4,6</otherManager>",b"<otherManager>1,1,6</otherManager>"),
        ("undeclared_token",b"<otherManager>1,4,6</otherManager>",b"<otherManager>1,9999,6</otherManager>"),
        ("mislabel_partial_as_full",b"<reportType>13F COMBINATION REPORT</reportType>",b"<reportType>13F HOLDINGS REPORT</reportType>"),
        ("invalid_cover_total",b"<tableEntryTotal>190</tableEntryTotal>",b"<tableEntryTotal>189</tableEntryTotal>"),
    ]
    result=[]
    for name,old,new in mutations:
        need(old in raw,"negative_mutation_input_missing")
        try:strict_current_witness(raw.replace(old,new,1),r)
        except ValueError as e:result.append({"test":name,"rejected":True,"reason":str(e)})
        else:raise ValueError("negative_mutation_accepted:"+name)
    return result

def exact_scope(ledger):
    ciks={x[0] for x in SCOPE.values()}
    context={a:r for a,r in ledger.items() if r.get("cik") in ciks and r.get("form","").startswith("13F") and r.get("filing_date","")>=PERIOD}
    need(set(context)==set(SCOPE),"older_context_competing_or_missing")
    for a,r in context.items():
        need(r["accession"]==a and r["cik"]==SCOPE[a][0] and r["status"]=="archived" and r["form"]=="13F-HR" and r["release_asset_sha256"]==SHARD and
             r["normalized_files"]==[f"history/normalized/13f/{a}.json.gz"],"older_source_scope")
    return context

def build(inp,shards,out):
    need(not out.exists(),"immutable_output_exists")
    for k,v in HELPERS.items():need(b.git((Path(__file__).parent/k).read_bytes())==v,"helper_pin:"+k)
    context=exact_scope(b.ledger(inp/"last-readable-ledger.gz",s.LEDGER))
    catalog_rows=b.parse(gzip.decompress(s.exact(inp/"catalog.json.gz",s.CATALOG)))
    catalog={x[1]:x for x in catalog_rows if x[0]=="security"}
    reporters={x[1]:x for x in catalog_rows if x[0]=="reporter"}
    need(len(catalog)==sum(x[0]=="security" for x in catalog_rows) and all(catalog[k][-1]==v for k,v in h.PILOTS.items()),"catalog_scope")
    s.exact(inp/"market-manifest.json",s.MARKET_MANIFEST)
    shard=shards/(SHARD+".tar");need(b.file_sha(shard)==SHARD,"shard_pin")
    out.mkdir(parents=True)
    all_rows=[];filings=[];groups=[];pilots=[];holds=[];counts=Counter();reason_counts=Counter();negative=[]
    with tarfile.open(shard,"r:") as tar,patch.multiple(b,SHARD=SHARD,originals=strict_current_witness,apply_holds=p82.scoped_holds):
        names=Counter(x.name for x in tar.getmembers())
        for a,(cik,count,np,sp,report) in sorted(SCOPE.items()):
            r=context[a];norm=s.exact(inp/"13f"/(a+".json.gz"),np);sel=s.exact(inp/"selected"/(cik+"-"+PERIOD+".json"),sp)
            normed=b.parse(gzip.decompress(norm));snapshot=b.parse(sel)
            s.verify_snapshot(normed,snapshot)
            need(len(normed["holdings"])==count and normed["report_date"]==PERIOD,"source_row_count")
            bare_fields={"issuer","cusip","class","value_thousands","shares","share_type","put_call","value_usd"}
            need(all(set(x)==bare_fields for x in normed["holdings"]),"unexpected_normalized_role_schema_change")
            m=tar.getmember(r["raw_file"]);need(m.isfile() and names[m.name]==1 and m.size==r["archive_bytes"] and r["raw_bytes"]<=100_000_000,"member_bound")
            compressed=tar.extractfile(m).read();need(len(compressed)==m.size,"member_size")
            raw=gzip.decompress(compressed);meta,rows,g=b.make_filing(r,raw,compressed,norm,np)
            need(meta["reporter_id"]=="cik:"+cik,"reporter_literal")
            meta.update(selected_git_blob=sp,selected_sha256=b.sha(sel),older_ledger_git_blob=s.LEDGER[0],current_ledger_verified=False,
                        prior_catalog_reporter_known=meta["reporter_id"] in reporters,canonical_eligible=False)
            combo=report=="13F COMBINATION REPORT";row_counts=Counter()
            if combo:negative=raw_negative_controls(raw,r)
            for row in rows:
                raw_refs=row.get("other_managers",[]);ids=tokens(raw_refs,meta["other_manager_roles"])
                base=set(row["holds"]);bad=any(x.startswith(("cache_","unresolved_row:")) for x in base)
                source_role_hold=set()
                if ids:source_role_hold.add("included_manager_reference_not_beneficial_holder")
                if combo:source_role_hold.add("combination_report_partial_coverage")
                rr=set(s.disposition(row,catalog))|source_role_hold
                rr.add("current_ledger_and_canonical_overlap_not_verified")
                row.update(manager_reference_tokens=ids,declared_manager_role_witnesses=[dict(sequence=x,**meta["other_manager_roles"][x]) for x in ids],
                    role_disposition="held_source_table_role_only",admission_holds=sorted(rr),canonical_eligible=False,
                    source_raw_tuple_validated=not bad,first_public_disclosure=None,latest_position_specific_update=None,position_event=None,effective_date=None,trade_date=None)
                row_counts["rows"]+=1;row_counts["normalized_rows_without_manager_role_fields"]+=1;row_counts["source_tuple_rejects"]+=bad;row_counts["source_tuple_validated"]+=not bad
                row_counts["rows_with_included_manager_reference"]+=bool(ids);row_counts["multi_token_rows"]+=len(ids)>1
                row_counts["raw_role_references"]+=len(ids);row_counts["repeated_source_scope_rows"]+=any("multiple_same_source" in x for x in base)
                row_counts["source_witness_candidate_before_role_and_lineage"]+=not bool(base)
                if row.get("security_id_candidate") in h.PILOTS:
                    row_counts["pilot_rows"]+=1
                    # Clean pilots with exact literal identity may be reviewed; never eligibility or query proof.
                    clean=not (rr-{"current_ledger_and_canonical_overlap_not_verified"})
                    row_counts["pilot_clean_source_witnesses"]+=clean
                    pilots.append(dict(accession=a,ordinal=row["ordinal"],security_id=row["security_id_candidate"],reporter_id=meta["reporter_id"],
                        portfolio_date=row["portfolio_date"],filing_date=row["public_filing_date"],accepted_at=row["accepted_at"],source_sha256=row["source_sha256"],
                        normalized_ordinal_sha256=row["normalized_ordinal_sha256"],class_reported=row.get("class"),put_call=row.get("put_call"),
                        quantity=row.get("quantity"),value_usd=row.get("value_usd"),investment_discretion=row.get("investment_discretion"),manager_reference_tokens=ids,
                        first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,canonical_eligible=False,holds=sorted(rr),
                        clean_source_witness=clean))
                reason_counts.update(rr);holds.append(dict(accession=a,ordinal=row["ordinal"],holds=sorted(rr),canonical_eligible=False))
                all_rows.append(row)
            need(row_counts["rows"]==count,"row_denominator")
            meta["counts"]=dict(row_counts);counts.update(row_counts);filings.append(meta)
            groups.extend(dict(x,accession=a) for x in g)
    need(counts["rows"]==2315==len(all_rows)==len(holds) and counts["source_tuple_validated"]+counts["source_tuple_rejects"]==2315,"scope_conservation")
    need(len({(x["accession"],x["ordinal"]) for x in all_rows})==2315,"ordinal_unique")
    pins={}
    for name,rows in [("filing_witnesses",filings),("source_rows",all_rows),("held_ordinals",holds),("repeated_source_scopes",groups),
         ("issuer_pilot_review",sorted(pilots,key=lambda x:(x["security_id"],x["reporter_id"],x["ordinal"]))),
         ("reporter_pilot_review",sorted(pilots,key=lambda x:(x["reporter_id"],x["security_id"],x["ordinal"]))),("older_scope_ledger",[context[a] for a in sorted(context)])]:
        pins[name]=portable_jsonl(out/(name+".jsonl.gz"),rows)
    receipt=dict(status="source_only_current_report_role_review_not_canonical",main=MAIN,parent=PARENT,lease_comments=[8141482406,8141482653],
        old_ledger=s.LEDGER[0],current_ledger_expected=CURRENT_LEDGER,current_ledger_verified=False,normalized_tree=NORMALIZED_TREE,selected_tree=SELECTED_TREE,
        source_shard_sha256=SHARD,source_shard_bytes=shard.stat().st_size,source_scope_filings=len(filings),filing_witnesses=filings,counts=dict(counts),
        total_held=2315,canonical_admitted=0,approved_market_denominator=None,hold_reasons=dict(reason_counts),output_pins=pins,helper_pins=HELPERS,negative_controls=negative,
        limitations=["Combination report is partial; separate cover reporting managers from included table-role sequence references, neither confers beneficial ownership.",
        "Current selected snapshots conserve normalized rows but normalized rows omit manager-role source literals. Do not aggregate repeated lines or infer ownership.",
        "Current ledger not independently read for this scope; position-specific first/latest clocks, effective and trade dates stay null.",
        "Clean pilot pointers are source witnesses only; no current production query, canonical admission, or full market coverage."])
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    return receipt

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for k in ("input","shards","output"):cli.add_argument("--"+k,type=Path,required=True)
    a=cli.parse_args();print(json.dumps(build(a.input,a.shards,a.output),sort_keys=True))
