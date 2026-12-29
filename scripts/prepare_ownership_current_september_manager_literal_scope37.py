#!/usr/bin/env python3
"""Source economic witness ONLY for exact retained malformed manager literals.

The existing role parser must continue rejecting these filings. The separate
evidence layer retains raw literal and economics without assigning a holder,
converting NONE/N/A/space to an absent reference, or granting eligibility.
"""
import argparse, collections, gzip, json, tarfile
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import prepare_ownership_current_september_cusip_literal_scope36 as prev
prior=prev.prior
b,s,role,p14,need=prev.b,prev.s,prev.role,prev.p14,prev.need
NS,TNS=role.NS,role.TNS
MAIN="6cd896632addbd935da1ca9adf10ea8d2a95f45b"
REGISTRY="5f82cb4ddc9e9e81c21ff36cb9223adb2062b7de"
PARENT="377aad1f5499a62d8fb58f2e329c6ccb0489d06e"
LEASE=[8175401405,8175401647]
LEDGER=("01cd24962a8a2e2d9a2c5275b5a310e8e02b1c43","09e6433a458098ec8e40213ed67d7b54b576e64eb60f8b6e65d1e11b99fc936f")
RECEIPT="6b512f4a088a862b83353e3663698f766cc774bf93c26a5e32a135752fa78260"
REJECTIONS="d88d4c7b39d7f1815d140f63969297336d21828a333357cbda1ebac4e43e33eb"
SCOPE36="bcef4e31ad1650a1bd65368f321fd02cf8673077617b537fb7b552111c69bd0f"
HELPERS={**prev.HELPERS,"prepare_ownership_current_september_cusip_literal_scope36.py":"20079eef9c1a88f8918589599279a737c6a98f0f"}
SCOPE={
 "0001420506-26-002812":("0001647363",12,"NONE"),
 "0001420506-26-002851":("0001513211",104,"N/A"),
 "0001468395-26-000008":("0001468395",15,"N/A"),
 "0001478982-26-000005":("0001478982",5," ")}
HOLD="hold_malformed_reference"
def verify_literal(node,expected):
    literals=role.direct_refs(node)
    need(literals==[expected],"exact_malformed_literal")
    need(role.classify_role(source_verified=True,report_type=role.FULL,declarations={},raw_literals=literals)==HOLD,"role_gate_must_hold")
    return literals
def number(x):
    v=Decimal(str(x));need(v.is_finite() and v>=0,"invalid_economic_value");return v
def economic(node,cache,expected):
    # Compare exact source security/class/unit literals; no identity resolution.
    need(set(cache)=={"issuer","cusip","class","share_type","put_call","shares","value_usd","value_thousands"},"normalized_economic_only_schema")
    need(all(x.tag.startswith(TNS) for x in node.iter()),"table_row_namespace")
    lit=lambda n:role.literal(node,n,TNS)
    issuer,cusip,klass=lit("nameOfIssuer"),lit("cusip"),lit("titleOfClass")
    amt=role.only(node,"shrsOrPrnAmt",TNS)
    qty=number(role.literal(amt,"sshPrnamt",TNS));unit=role.literal(amt,"sshPrnamtType",TNS);value=number(lit("value"))
    opts=[x for x in node if x.tag==TNS+"putCall"]
    need(len(opts)<=1 and (not opts or not len(opts[0])),"put_call_cardinality")
    opt=opts[0].text if opts else ""
    need((issuer.strip(),cusip,klass,unit,opt)==(cache["issuer"].strip(),cache["cusip"],cache["class"],cache["share_type"],cache["put_call"]),"economic_literal_mismatch")
    need(qty==number(cache["shares"]) and value==number(cache["value_usd"])==number(cache["value_thousands"]),"economic_amount_mismatch")
    votes=role.only(node,"votingAuthority",TNS)
    voting={k:str(number(role.literal(votes,k,TNS))) for k in ("Sole","Shared","None")}
    refs=verify_literal(node,expected)
    return dict(issuer=issuer,cusip_reported=cusip,security_id_candidate=None,class_reported=klass,quantity=str(qty),quantity_unit=unit,value_usd=str(value),currency="USD",put_call=opt,investment_discretion=lit("investmentDiscretion"),voting_authority_reported=voting,raw_manager_literals=refs,
                normalized_ordinal_sha256=b.sha(role.stable(cache)),raw_ordinal_xml_sha256=b.sha(ET.tostring(node,encoding="utf-8")),source_economic_tuple_verified=True,source_role_attribution_verified=False,role_disposition=HOLD,canonical_eligible=False)
def original(raw,r,scope):
    a=r["accession"];c,n,expected=SCOPE[a]
    need(r["form"]=="13F-HR" and r["cik"]==c,"original_filing_identity")
    # Existing strict role parser, unchanged, MUST refuse this source.
    with patch.object(p14,"SCOPE",scope):
        try:p14.strict_current_witness(raw,r)
        except ValueError as e:need(str(e)=="manager_reference_literal","different_strict_role_failure")
        else:raise ValueError("strict_role_gate_unexpectedly_cleared")
    meta,nodes=s.p82.source_originals(raw,r)
    pd=datetime.strptime(role.header(raw,b"CONFORMED PERIOD OF REPORT:",rb"\d{8}"),"%Y%m%d").date().isoformat()
    fd=datetime.strptime(role.header(raw,b"FILED AS OF DATE:",rb"\d{8}"),"%Y%m%d").date().isoformat()
    at=datetime.strptime(role.header(raw,b"<ACCEPTANCE-DATETIME>",rb"\d{14}"),"%Y%m%d%H%M%S")
    need(pd==s.PERIOD and pd<=fd==r["filing_date"] and pd<=at.date().isoformat(),"header_dates")
    s.p50.check_header_filer(raw,c)
    root=role.xml_document(raw,{b"13F-HR"})
    head,body=s.p.strict_structure(root,r["form"],pd,c)
    cover=role.only(body,"coverPage");summary=role.only(body,"summaryPage");cred=role.only(role.only(role.only(head,"filerInfo"),"filer"),"credentials")
    need(s.manager_ciks(root,cred,summary,c)=={},"zero_declared_manager_scope")
    need(not any(s.p.local(x) in {"amendmentno","amendmentinfo","amendmenttype"} for x in root.iter()),"amendment_marker")
    flag=[x for x in cover if x.tag==NS+"isAmendment"]
    need(len(flag)<=1 and (not flag or flag[0].text=="false"),"original_flag")
    need((meta["reporter_id"],meta["portfolio_date"],meta["public_filing_date"],datetime.fromisoformat(meta["accepted_at"]).replace(tzinfo=None))==("cik:"+c,pd,fd,at),"original_metadata")
    total=int(role.literal(summary,"tableValueTotal"))
    meta.update(report_type=role.FULL,other_manager_roles={},external_reporting_managers=[],reported_full_table_entry_total=n,reported_full_table_value_total=total)
    report,decl,checked=role.parse_original(raw,meta)
    need(report==role.FULL and decl=={} and len(nodes)==len(checked)==n and all(ET.tostring(x)==ET.tostring(y) for x,y in zip(nodes,checked)),"source_table_scope")
    for node in checked:verify_literal(node,expected)
    return meta,checked
def materialize(r,x,q,raw,comp,norm,sel,gen):
    a=x["accession"];c,n,expected=SCOPE[a]
    need(prior.pin(norm)==q["normalized_pin"]==q["generation_normalized_pin"] and gen==norm and prior.pin(sel)==q["selected_pin"],"source_pin")
    no=b.parse(gzip.decompress(norm)); selected=b.parse(sel);s.verify_snapshot(no,selected)
    need((no["accession"],no["manager_cik"],no["form"],no["source"],no["report_date"],no["filing_date"],no["value_unit"],no["legacy_value_thousands_field_contains"])==(a,c,r["form"],r["source"],s.PERIOD,r["filing_date"],"USD","USD"),"normalized_identity_unit")
    need(len(no["holdings"])==n,"normalized_count")
    scope={a:(c,n,b.git(norm),b.git(sel),role.FULL)}
    meta,nodes=original(raw,r,scope)
    rows=[]
    for i,(node,cache) in enumerate(zip(nodes,no["holdings"]),1):
        row=economic(node,cache,expected)
        row.update(accession=a,ordinal=i,source_reporter_id="cik:"+c,reporter_id_candidate=None,portfolio_date=meta["portfolio_date"],public_filing_date=meta["public_filing_date"],accepted_at=meta["accepted_at"],knowledge_date=meta["knowledge_date"],source_url=r["source"],source_sha256=r["sha256"],compressed_member_sha256=b.sha(comp),normalized_git_blob=b.git(norm),normalized_sha256=b.sha(norm),selected_git_blob=b.git(sel),raw_shard_sha256=prior.SHARD,first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,position_event=None,admission_holds=[HOLD,"canonical_identity_and_overlap_not_verified"],normalized_manager_reference_available=False)
        rows.append(row)
    need(len(rows)==n and sum(number(r["value_usd"]) for r in rows)==number(meta["reported_full_table_value_total"]),"source_cover_value")
    return dict(meta,normalized_pin=prior.pin(norm),selected_pin=prior.pin(sel),incumbent_pin=prior.pin(gen),source_role_attribution_verified=False,canonical_eligible=False),rows
def build(inp,shard,out):
    need(not out.exists(),"immutable_output_exists")
    for f,h in HELPERS.items():need(b.git((Path(__file__).parent/f).read_bytes())==h,"helper_pin:"+f)
    need(b.file_sha(inp/"scope32-receipt.json")==RECEIPT and b.file_sha(inp/"prior-rejections.jsonl.gz")==REJECTIONS,"prior_rejection_pins")
    old=b.parse((inp/"scope32-receipt.json").read_bytes())
    need(old["output_pins"]["whole_filing_rejections"]["sha256"]==REJECTIONS,"prior_reject_link")
    rejects=prev.old.old.load_rows(inp/"prior-rejections.jsonl.gz")
    need(len(rejects)==14 and sum(x["reported_rows"] for x in rejects)==7697,"prior_reject_denominator")
    by={x["accession"]:x for x in rejects if x["whole_reject"]=="manager_reference_literal"}
    need(set(by)==set(SCOPE) and all((by[a]["cik"],by[a]["reported_rows"])==v[:2] for a,v in SCOPE.items()),"scope_pin")
    need(b.file_sha(inp/"scope36-receipt.json")==SCOPE36,"scope36_receipt_pin")
    p36=b.parse((inp/"scope36-receipt.json").read_bytes())
    need(p36["remaining_role_risk_whole_rejected_rows"]==1582 and p36["canonical_admitted"]==0,"scope36_conservation")
    need(b.file_sha(inp/"screen.jsonl.gz")==prior.SCREEN,"screen_pin")
    screen=[x for x in prev.old.old.load_rows(inp/"screen.jsonl.gz") if x["accession"] in SCOPE]
    need(len(screen)==4 and all(x["screen"]=="role_risk" and x["declared_included_managers"]==0 and x["manager_literal_counts"]=={SCOPE[x["accession"]][2]:x["reported_rows"]} for x in screen),"scope_screen")
    ledger=b.ledger(inp/"current-ledger.gz",LEDGER);lr=prior.rebase(screen,ledger)
    need(all(x["current_ledger_status"]=="exact_unique_retained_current_ledger" for x in lr),"rebase_lineage")
    need(b.file_sha(shard)==prior.SHARD,"source_shard")
    manifest=b.parse(s.exact(inp/"market-manifest.json",prior.prev.MARKET_MANIFEST))
    need(manifest["source_revision"]==prior.prev.GENERATION_SOURCE and manifest["build_fingerprint"].startswith(prior.prev.GENERATION),"incumbent_manifest")
    rows=[];filings=[];held=[];rawpins=[]
    with tarfile.open(shard,"r:") as t:
        names=collections.Counter(x.name for x in t.getmembers())
        for x in sorted(screen,key=lambda x:x["accession"]):
            a,c=x["accession"],x["cik"];r=ledger[a];q=by[a]
            raw,comp=prior.raw_member(t,names,r,x)
            need(q["source_sha256"]==b.sha(raw) and q["compressed_member_sha256"]==b.sha(comp),"prior_raw_pin")
            try:
                m,rr=materialize(r,x,q,raw,comp,(inp/"13f"/(a+".json.gz")).read_bytes(),(inp/"selected"/(c+"-"+s.PERIOD+".json")).read_bytes(),(inp/"generation"/(a+".json.gz")).read_bytes())
            except (ValueError,KeyError,TypeError,ArithmeticError) as exc:
                held.append(dict(accession=a,reported_rows=x["reported_rows"],reason=str(exc),canonical_eligible=False));continue
            filings.append(m);rows+=rr
            rawpins.append(dict(accession=a,raw_file=r["raw_file"],compressed_member_sha256=b.sha(comp),source_sha256=b.sha(raw)))
    need(len(rows)+sum(x["reported_rows"] for x in held)==136 and len(filings)+len(held)==4,"batch_conservation")
    need(len({(r["accession"],r["ordinal"]) for r in rows})==len(rows),"unique_ordinals")
    need(all(r["canonical_eligible"] is False and r["source_role_attribution_verified"] is False and r["role_disposition"]==HOLD for r in rows),"all_role_held")
    diag=[]
    for r in rows:
        if r["cusip_reported"] in prev.ANCHORS:
            diag.append({k:r[k] for k in ("accession","ordinal","source_reporter_id","cusip_reported","quantity","value_usd","raw_manager_literals","canonical_eligible")}|{"ticker_diagnostic":prev.ANCHORS[r["cusip_reported"]]})
    issuer=sorted(diag,key=lambda x:(x["cusip_reported"],x["source_reporter_id"],x["ordinal"]))
    reporter=sorted(diag,key=lambda x:(x["source_reporter_id"],x["cusip_reported"],x["ordinal"]))
    need(sorted(issuer,key=lambda x:(x["accession"],x["ordinal"]))==sorted(reporter,key=lambda x:(x["accession"],x["ordinal"])),"reciprocal_conservation")
    out.mkdir();writer=prior.prev.q.prev.prev.portable_jsonl
    pins={k:writer(out/(k+".jsonl.gz"),v) for k,v in (("source_economic_witnesses",rows),("filing_witnesses",filings),("remaining_source_rejections",held),("current_ledger_reconciliation",lr),("issuer_pilot_diagnostic",issuer),("reporter_pilot_diagnostic",reporter))}
    receipt=dict(schema="ownership-manager-literal-source-witness-scope37-v1",main=MAIN,registry=REGISTRY,parent=PARENT,lease=LEASE,ledger_git_blob=LEDGER[0],ledger_sha256=LEDGER[1],ledger_entries=len(ledger),prior_receipt_sha256=RECEIPT,prior_rejections_sha256=REJECTIONS,scope36_receipt_sha256=SCOPE36,source_shard_sha256=prior.SHARD,incumbent_generation=prior.prev.GENERATION,incumbent_source=prior.prev.GENERATION_SOURCE,incumbent_manifest=prior.prev.MARKET_MANIFEST,reported_rows=136,source_economic_witness_rows=len(rows),whole_source_rejected_rows=136-len(rows),strict_role_rejected_rows=136,canonical_admitted=0,canonical_eligible_denominator=None,role_attributed_rows=0,remaining_role_risk_whole_source_rejected_rows=1582-len(rows),remaining_strict_role_rejected_rows=1582,prior_strict_role_witness_rows=49746,cumulative_economic_source_witness_rows=49746+len(rows),bounded_reported_rows=51328,literal_counts=dict(collections.Counter(r["raw_manager_literals"][0] for r in rows)),source_value_usd=str(sum(number(r["value_usd"]) for r in rows)),pilot_by_ticker=dict(collections.Counter(x["ticker_diagnostic"] for x in diag)),output_pins=pins,raw_member_pins=rawpins,helper_pins=HELPERS,limitations=["malformed references remain unresolved; no direct reporter or included-manager attribution","source economic witness distinct from prior strict role witness and canonical admission","no first/latest/effective/trade or amendment event inferred","retained ledger not external completeness"])
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n");return receipt
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("input","shard","output"):p.add_argument("--"+k,required=True,type=Path)
    a=p.parse_args();print(json.dumps(build(a.input,a.shard,a.output),sort_keys=True))
