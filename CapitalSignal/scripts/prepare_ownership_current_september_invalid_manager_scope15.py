#!/usr/bin/env python3
"""Private current US 13F invalid-manager source diagnostic and two clean comparators.
No manager inference, economic attribution, aggregation or canonical writes."""
import argparse,gzip,json,re,tarfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import prepare_ownership_current_september_firm_scope11 as s
import prepare_ownership_current_september_manager_role_scope14 as prev
from prepare_ownership_current_october_missing_selected_scope12 import portable_jsonl
import prepare_ownership_current_october_fund_handoff as h
b=s.b;p=s.p;p50=s.p50;p82=s.p82;NS,TNS=s.NS,s.TNS;DATES=s.DATES;need=s.need
MAIN="af62fd4882f3f5ab2e314f8a0dfdaf90fbdcfc67"
PARENT="f6a6ba9d2d828d526a99037386c7e14c4f8e9f8a"
CURRENT_LEDGER="6312b389507d33e0eb34173dc5c5ad9b17f9ed8d"
NORMALIZED_TREE="b588cd04bdaf14012621a90d210c28cf79c9b597"
SELECTED_TREE="f5ae78f796d2ea3025ec4b5b0107a53e2d17b264"
SHARD="e33bbd764542ba2482fceb8b689bd3f18e19be503b47c092941a0cde90b8a390"
PERIOD="2026-09-30"
SCOPE={
 "0001080107-26-000007":("0001080107",1605,"4b528234cf18e0d31f96e18412e02f2c87e828a8","a2ea136019744d04e7ee88de214fddff624a20f9","invalid_zero_literal"),
 "0001172661-26-004737":("0001731444",1554,"f9c62f575403c16a0eb3fe12e931eacf25d65806","b6a482702dd322ffa637779bddf1b5ced0853f11","no_reference"),
 "0001214659-26-013321":("0001679031",1695,"9f689a58c1c34fdd039f9dee20e301ccb7deb563","4462350775711e593675a632d811397de4c3ac63","no_reference")}
HELPERS={**prev.HELPERS,"prepare_ownership_current_september_manager_role_scope14.py":"54c5e93dd0e02a2bb8fe427775bcd351d38314f6"}
INVALID_ACCESSION="0001080107-26-000007"
INVALID_REASON="literal_zero_manager_not_declared_or_valid_sequence"

def source_role_status(literals,roles,expected):
    # Preserve exact illegal literal only as negative evidence. No valid role
    # is returned; a missing or changed literal cannot pass this fixed scope.
    need(roles=={},"unexpected_included_manager_declaration")
    if expected=="invalid_zero_literal":
        need(literals==["0"],"invalid_zero_source_literal_changed")
        try:prev.tokens(literals,roles)
        except ValueError as exc:
            need(str(exc)=="manager_reference_literal","unexpected_role_rejection")
        else:raise ValueError("invalid_zero_accepted_as_valid_role")
        return INVALID_REASON
    need(expected=="no_reference" and literals==[],"clean_source_role_changed")
    need(prev.tokens(literals,roles)==[],"clean_source_role_validation")
    return "no_manager_reference_reported"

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
    expected=SCOPE[r["accession"]][4]
    report="13F HOLDINGS REPORT"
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
    manager_roles=s.manager_ciks(root,cred,summary,r["cik"]);external=[]
    need(manager_roles=={},"unexpected_included_manager_declaration")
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
        source_role_status([x.text for x in refs],manager_roles,expected)
    m,rr=p82.source_originals(raw,r)
    need((m["portfolio_date"],m["public_filing_date"],datetime.fromisoformat(m["accepted_at"]).replace(tzinfo=None))==(pd,fd,at),"date_readback")
    need(m["amendment_type"]==kind and m["amendment_number"]==number,"amendment_readback")
    need(len(rr)==len(nodes) and all(ET.tostring(a)==ET.tostring(z) for a,z in zip(rr,nodes)),"ordinal_readback")
    m.update(reported_full_table_entry_total=total,reported_full_table_value_total=val,
             other_manager_roles=manager_roles,external_reporting_managers=external,report_type=report,
             reported_coverage="reported_holdings_table_not_market_completeness",manager_reference_source_status=expected,
             canonical_role_admission_allowed=False)
    return m,nodes

def raw_negative_controls(raw,r):
    # Test the actual original as negative evidence; never change retained bytes.
    mutations=[
        ("zero_to_one",b"<otherManager>0</otherManager>",b"<otherManager>1</otherManager>"),
        ("zero_to_double_zero",b"<otherManager>0</otherManager>",b"<otherManager>00</otherManager>"),
        ("zero_removed",b"<otherManager>0</otherManager>",b""),
        ("cover_count_changed",b"<tableEntryTotal>1605</tableEntryTotal>",b"<tableEntryTotal>1604</tableEntryTotal>"),
        ("reported_manager_count_changed",b"<otherIncludedManagersCount>0</otherIncludedManagersCount>",b"<otherIncludedManagersCount>1</otherIncludedManagersCount>"),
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
            invalid=report=="invalid_zero_literal";row_counts=Counter()
            if invalid:negative=raw_negative_controls(raw,r)
            for row in rows:
                raw_refs=row.get("other_managers",[]);role_status=source_role_status(raw_refs,meta["other_manager_roles"],report);ids=[]
                base=set(row["holds"]);bad=any(x.startswith(("cache_","unresolved_row:")) for x in base)
                source_role_hold=set()
                if invalid:source_role_hold.add(INVALID_REASON)
                rr=set(s.disposition(row,catalog))|source_role_hold
                rr.add("current_ledger_and_canonical_overlap_not_verified")
                row.update(manager_reference_tokens=ids,declared_manager_role_witnesses=[dict(sequence=x,**meta["other_manager_roles"][x]) for x in ids],
                    role_disposition=role_status,manager_reference_literal=raw_refs,role_admission_rejected=invalid,admission_holds=sorted(rr),canonical_eligible=False,
                    source_raw_tuple_validated=not bad,first_public_disclosure=None,latest_position_specific_update=None,position_event=None,effective_date=None,trade_date=None)
                row_counts["rows"]+=1;row_counts["normalized_rows_without_manager_role_fields"]+=1;row_counts["source_tuple_rejects"]+=bad;row_counts["source_tuple_validated"]+=not bad
                row_counts["rows_with_invalid_zero_literal"]+=invalid;row_counts["rows_without_manager_reference"]+=not invalid
                row_counts["role_admission_rejects"]+=invalid;row_counts["repeated_source_scope_rows"]+=any("multiple_same_source" in x for x in base)
                row_counts["source_witness_candidate_before_role_and_lineage"]+=not bool(base)
                row_counts["source_witness_after_role_before_class_and_lineage"]+=not bool(base) and not invalid
                if row.get("security_id_candidate") in h.PILOTS:
                    row_counts["pilot_rows"]+=1
                    # Clean pilots with exact literal identity may be reviewed; never eligibility or query proof.
                    clean=not (rr-{"current_ledger_and_canonical_overlap_not_verified"})
                    row_counts["pilot_clean_source_witnesses"]+=clean
                    pilots.append(dict(accession=a,ordinal=row["ordinal"],security_id=row["security_id_candidate"],reporter_id=meta["reporter_id"],
                        portfolio_date=row["portfolio_date"],filing_date=row["public_filing_date"],accepted_at=row["accepted_at"],source_sha256=row["source_sha256"],
                        normalized_ordinal_sha256=row["normalized_ordinal_sha256"],class_reported=row.get("class"),put_call=row.get("put_call"),
                        quantity=row.get("quantity"),value_usd=row.get("value_usd"),investment_discretion=row.get("investment_discretion"),manager_reference_tokens=ids,manager_reference_literal=raw_refs,role_admission_rejected=invalid,
                        first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,canonical_eligible=False,holds=sorted(rr),
                        clean_source_witness=clean))
                reason_counts.update(rr);holds.append(dict(accession=a,ordinal=row["ordinal"],holds=sorted(rr),canonical_eligible=False))
                all_rows.append(row)
            need(row_counts["rows"]==count,"row_denominator")
            meta["counts"]=dict(row_counts);counts.update(row_counts);filings.append(meta)
            groups.extend(dict(x,accession=a) for x in g)
    need(counts["rows"]==4854==len(all_rows)==len(holds) and counts["source_tuple_validated"]+counts["source_tuple_rejects"]==4854,"scope_conservation")
    need(len({(x["accession"],x["ordinal"]) for x in all_rows})==4854,"ordinal_unique")
    need(counts["rows_with_invalid_zero_literal"]==counts["role_admission_rejects"]==1605 and counts["rows_without_manager_reference"]==3249,"role_reject_conservation")
    need(all(not x["canonical_eligible"] and not x["manager_reference_tokens"] for x in all_rows),"role_admission_not_allowed")
    need(len({(x["accession"],x["ordinal"]) for x in pilots})==len(pilots),"pilot_ordinal_unique")
    need(all(x["role_admission_rejected"]==(x["accession"]==INVALID_ACCESSION) for x in pilots),"pilot_role_conservation")
    pins={}
    for name,rows in [("filing_witnesses",filings),("source_rows",all_rows),("held_ordinals",holds),("repeated_source_scopes",groups),
         ("issuer_pilot_review",sorted(pilots,key=lambda x:(x["security_id"],x["reporter_id"],x["ordinal"]))),
         ("reporter_pilot_review",sorted(pilots,key=lambda x:(x["reporter_id"],x["security_id"],x["ordinal"]))),("older_scope_ledger",[context[a] for a in sorted(context)])]:
        pins[name]=portable_jsonl(out/(name+".jsonl.gz"),rows)
    receipt=dict(status="source_only_current_report_invalid_role_diagnostic_not_canonical",main=MAIN,parent=PARENT,lease_comments=[8142846061,8142846374],
        old_ledger=s.LEDGER[0],current_ledger_expected=CURRENT_LEDGER,current_ledger_verified=False,normalized_tree=NORMALIZED_TREE,selected_tree=SELECTED_TREE,
        source_shard_sha256=SHARD,source_shard_bytes=shard.stat().st_size,source_scope_filings=len(filings),filing_witnesses=filings,counts=dict(counts),
        acceptance_official_date_disagreements=[dict(accession=x["accession"],accepted_at=x["accepted_at"],official_filing_date=x["public_filing_date"]) for x in filings if x["accepted_at"][:10]!=x["public_filing_date"]],
        total_held=4854,canonical_admitted=0,approved_market_denominator=None,hold_reasons=dict(reason_counts),output_pins=pins,helper_pins=HELPERS,negative_controls=negative,
        limitations=["A literal zero manager reference in a zero-declaration filing is an explicit invalid role witness; never interpreted as a valid manager, no reference, or economic holder. All such ordinals rejected for role admission but preserved source-only.",
        "Current selected snapshots conserve normalized rows but omit manager-role source literals, including invalid zero; clean originals are separate comparators. Do not aggregate repeated lines or infer ownership.",
        "Current ledger not independently read for this scope; position-specific first/latest clocks, effective and trade dates stay null.",
        "Clean pilot pointers are source witnesses only; no current production query, canonical admission, or full market coverage."])
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    return receipt

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for k in ("input","shards","output"):cli.add_argument("--"+k,type=Path,required=True)
    a=cli.parse_args();print(json.dumps(build(a.input,a.shards,a.output),sort_keys=True))
