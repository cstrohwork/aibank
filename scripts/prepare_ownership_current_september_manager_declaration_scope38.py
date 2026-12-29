#!/usr/bin/env python3
"""Retained economic and literal manager-declaration evidence for #75 ONLY.

The unchanged strict role parser must reject every claimed source. No role,
security identity, beneficial holder, transaction date or admission is inferred.
"""
import argparse,collections,gzip,json,re,tarfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import prepare_ownership_current_september_manager_literal_scope37 as prev

prior,b,s,role,p14,need=prev.prior,prev.b,prev.s,prev.role,prev.p14,prev.need
NS,TNS=role.NS,role.TNS
MAIN="3e5486e4475b107b7ac230dcf9aa7452e3a0f5c5"
REGISTRY="ae0ecb7605c0ff0d129546db66b7a0a64bf49706"
PARENT="b4441e1621375ccf1a8872ebad7939328f650286"
LEASE=[8176666933,8176667225,8176741483,8176741766]
SCOPE37="2c71d65c2f1a1b0dee5f5ff41579f23504405aa1c81d52361194e85cb9d4e003"
HELPERS={**prev.HELPERS,"prepare_ownership_current_september_manager_literal_scope37.py":"b9455671ef2fa611f8e4d5d9bc7e5eedf0617275"}
# CIK, exact reported rows, prior strict error, report type, included count.
SCOPE={
 "0001213900-26-120736":("0001633625",44,"role_scalar_cik",role.PARTIAL,9),
 "0001326389-26-000099":("0001326389",1048,"manager_scalar_cik",role.FULL,1),
 "0001380393-26-000001":("0001380393",31,"manager_cik_conflict",role.FULL,13),
 "0001398344-26-020203":("0000807985",85,"manager_scalar_cik",role.FULL,2),
 "0001418814-26-000006":("0001418814",21,"manager_role_cik_scope",role.PARTIAL,1),
 "0001449434-26-000009":("0001449434",81,"manager_scalar_cik",role.FULL,1),
 "0001455468-26-000006":("0001455468",112,"role_scalar_cik",role.PARTIAL,2),
 "0001478394-26-000006":("0001478394",24,"manager_scalar_sequenceNumber",role.FULL,1)}
HOLD="hold_unresolved_original_manager_declaration"
CASE_SCOPE="0001455468-26-000006"
CASE_PINS={
39: ("b702bdbe4d962c020a9e04080145ace22a707f508f29baa7788206d58ca3b0d0","ae5b7031d3e0a6279e2f8db37636066cc1b677a44be8ae6e3768570a0a3a9dbf"),
51: ("fed7ae2319280ee6b9aa873a03cbe823ad74e259d8ecdce03880ab3fd53c93ac","09b4a29ed47664a59feb79cbf4bbb61877e4f13147a6708cf7a3653c36616e6f"),
59: ("60b731c721012857a57537654d342d572e8e1761cbf9d2e16204acedd5c57924","3867f1cf3df8534a6ab76e9d587d8d2a7c4d4fc3393fa4e53f0c95f6d2d0a546"),
66: ("4f2585410f1a0eb763f7c92049ffe3c8904666280e3e560c7002d6c663c17eb4","d1d356b65840b06dbfbde08fe4e6b362d5090b919553a98e8d0f15ffee876756"),
80: ("f22e2bbbd3b7dbf19dff03b521579857b15e53ba5b9c9db666b069595284d151","0253a8e44a7b2b2e39cc846ae3d8deb55362319f28201112db4aef55797f202c"),
104:("c16bf9c5cbd41600f67fed5072a2c71b1b71d3fd64f38854eedddd7a3e393b6e","1ff0a5d6e8d4d6b07963a66e28a1ef84c75ecc5bfecc3e5f658c332bce93d82a")
}

def case_literal(raw_cusip,cache_cusip,pin,actual):
    if raw_cusip==cache_cusip:
        need(pin is None,"expected_case_difference_missing")
        return False
    need(pin is not None and pin==actual,"case_difference_not_exactly_pinned")
    need(re.fullmatch(r"[A-Za-z0-9]{9}",raw_cusip) and re.fullmatch(r"[A-Z0-9]{9}",cache_cusip) and raw_cusip.upper()==cache_cusip,"not_ascii_case_only")
    return True
FIELDS={"cik","form13FFileNumber","crdNumber","secFileNumber","name"}

def literal_manager(node):
    need(node.tag==NS+"otherManager","manager_tag")
    fields={}
    for child in node:
        k=child.tag.removeprefix(NS)
        need(child.tag==NS+k and k in FIELDS and k not in fields and not len(child) and child.text is not None,"manager_literal_shape")
        fields[k]=child.text
    need("name" in fields and fields["name"].strip(),"manager_name_missing")
    if "cik" in fields:need(re.fullmatch("[0-9]{10}",fields["cik"]),"manager_cik_literal_shape")
    return fields

def declarations(root,cover,summary,cik,report,count):
    groups=[x for x in summary if x.tag==NS+"otherManagers2Info"]
    ext=[x for x in cover if x.tag==NS+"otherManagersInfo"]
    need(len(groups)==int(count>0) and len(ext)==int(report==role.PARTIAL),"manager_group_count")
    for k,expected in (("otherManagers2Info",groups),("otherManagersInfo",ext)):
        need([x for x in root.iter() if x.tag.rsplit("}",1)[-1].lower()==k.lower()]==expected,"manager_group_scope")
    records=list(groups[0]) if groups else []
    need(len(records)==count,"manager_count")
    dec={}
    for rec in records:
        need(rec.tag==NS+"otherManager2" and len(rec)==2,"manager_record_shape")
        seq=role.literal(rec,"sequenceNumber");need(re.fullmatch("[0-9]+",seq) and int(seq)>0 and seq not in dec,"manager_sequence_literal")
        dec[seq]=literal_manager(role.only(rec,"otherManager"))
    external=[literal_manager(x) for x in list(ext[0])] if ext else []
    # Duplicate decimal aliases are a material ambiguity, never select one.
    need(len({int(k) for k in dec})==len(dec),"ambiguous_declaration_decimal_alias")
    inc_ids=[v["cik"] for v in dec.values() if "cik" in v];ext_ids=[v["cik"] for v in external if "cik" in v]
    flags={"included_missing_cik":sum("cik" not in v for v in dec.values()),
           "external_missing_cik":sum("cik" not in v for v in external),
           "included_self_cik":sum(v==cik for v in inc_ids),
           "duplicate_included_cik":len(inc_ids)-len(set(inc_ids)),
           "included_external_cik_overlap":sorted(set(inc_ids)&set(ext_ids)),
           "leading_zero_sequences":sorted(k for k in dec if k!=str(int(k)))}
    return dec,external,flags

def reference(node,dec):
    refs=role.direct_refs(node)
    need(len(refs)<=1,"reference_cardinality")
    if not refs:return refs,[],"no_row_reference_observed_filing_role_held"
    literal=refs[0]
    need(isinstance(literal,str) and re.fullmatch(r"[0-9]+(?:,[ \t]*[0-9]+)*",literal),"reference_literal_shape")
    tokens=[v.strip() for v in literal.split(",")]
    need(all(int(v)>0 for v in tokens) and len({int(v) for v in tokens})==len(tokens),"reference_duplicate_or_zero")
    if all(v in dec for v in tokens):return refs,tokens,"exact_lexical_declaration_reference_role_held"
    if all(any(int(k)==int(v) for k in dec) for v in tokens):return refs,tokens,"decimal_alias_only_no_lexical_match_role_held"
    return refs,tokens,"undeclared_reference_role_held"

def economic(node,cache,dec,case_pin=None):
    need(set(cache)=={"issuer","cusip","class","share_type","put_call","shares","value_usd","value_thousands"},"normalized_economic_only_schema")
    need(all(x.tag.startswith(TNS) for x in node.iter()),"table_row_namespace")
    lit=lambda n:role.literal(node,n,TNS)
    issuer,cusip,klass=lit("nameOfIssuer"),lit("cusip"),lit("titleOfClass")
    amt=role.only(node,"shrsOrPrnAmt",TNS)
    qty=prev.number(role.literal(amt,"sshPrnamt",TNS));unit=role.literal(amt,"sshPrnamtType",TNS);value=prev.number(lit("value"))
    opts=[x for x in node if x.tag==TNS+"putCall"];need(len(opts)<=1 and (not opts or not len(opts[0])),"put_call_cardinality")
    opt=opts[0].text if opts else ""
    need((issuer.strip(),klass,unit,opt)==(cache["issuer"].strip(),cache["class"],cache["share_type"],cache["put_call"]),"economic_literal_mismatch")
    rawhash=b.sha(ET.tostring(node,encoding="utf-8"));cachehash=b.sha(role.stable(cache))
    case_drift=case_literal(cusip,cache["cusip"],case_pin,(rawhash,cachehash))
    need(qty==prev.number(cache["shares"]) and value==prev.number(cache["value_usd"])==prev.number(cache["value_thousands"]),"economic_amount_mismatch")
    votes=role.only(node,"votingAuthority",TNS)
    voting={k:str(prev.number(role.literal(votes,k,TNS))) for k in ("Sole","Shared","None")}
    refs,tokens,ref_status=reference(node,dec)
    return dict(issuer=issuer,cusip_reported=cusip,cusip_normalized_original=cache["cusip"],cusip_literal_case_only_drift=case_drift,security_id_candidate=None,class_reported=klass,quantity=str(qty),quantity_unit=unit,value_usd=str(value),currency="USD",put_call=opt,investment_discretion=lit("investmentDiscretion"),voting_authority_reported=voting,raw_manager_literals=refs,reference_tokens_literal=tokens,reference_disposition=ref_status,normalized_ordinal_sha256=b.sha(role.stable(cache)),raw_ordinal_xml_sha256=b.sha(ET.tostring(node,encoding="utf-8")),source_economic_tuple_verified=True,source_role_attribution_verified=False,role_disposition=HOLD,canonical_eligible=False)

def original(raw,r,scope):
    a=r["accession"];c,n,reason,report,count=SCOPE[a]
    need(r["form"]=="13F-HR" and r["cik"]==c,"original_filing_identity")
    with patch.object(p14,"SCOPE",scope):
        try:p14.strict_current_witness(raw,r)
        except ValueError as e:need(str(e)==reason,"different_strict_role_failure")
        else:raise ValueError("strict_role_gate_unexpectedly_cleared")
    meta,nodes=s.p82.source_originals(raw,r)
    pd=datetime.strptime(role.header(raw,b"CONFORMED PERIOD OF REPORT:",rb"\d{8}"),"%Y%m%d").date().isoformat()
    fd=datetime.strptime(role.header(raw,b"FILED AS OF DATE:",rb"\d{8}"),"%Y%m%d").date().isoformat()
    at=datetime.strptime(role.header(raw,b"<ACCEPTANCE-DATETIME>",rb"\d{14}"),"%Y%m%d%H%M%S")
    need(role.header(raw,b"ACCESSION NUMBER:",rb"\d{10}-\d{2}-\d{6}")==a and role.header(raw,b"CONFORMED SUBMISSION TYPE:",rb"13F-HR")=="13F-HR","header_identity")
    need(pd==s.PERIOD and pd<=fd==r["filing_date"] and pd<=at.date().isoformat(),"header_dates")
    s.p50.check_header_filer(raw,c)
    root=role.xml_document(raw,{b"13F-HR"});head,body=p14.combination_structure(root,r["form"],pd,c) if report==role.PARTIAL else s.p.strict_structure(root,r["form"],pd,c)
    cover=role.only(body,"coverPage");summary=role.only(body,"summaryPage");cred=role.only(role.only(role.only(head,"filerInfo"),"filer"),"credentials")
    need(role.literal(cred,"cik")==c and role.literal(cover,"reportType")==report and int(role.literal(summary,"otherIncludedManagersCount"))==count,"report_declaration_scope")
    dec,external,flags=declarations(root,cover,summary,c,report,count)
    need(not any(s.p.local(x) in {"amendmentno","amendmentinfo","amendmenttype"} for x in root.iter()),"amendment_marker")
    flag=[x for x in cover if x.tag==NS+"isAmendment"];need(len(flag)<=1 and (not flag or flag[0].text=="false"),"original_flag")
    need((meta["reporter_id"],meta["portfolio_date"],meta["public_filing_date"],datetime.fromisoformat(meta["accepted_at"]).replace(tzinfo=None))==("cik:"+c,pd,fd,at),"original_metadata")
    tab=role.xml_document(raw,{b"INFORMATION TABLE",b"INFORMATION TABLE/A"});checked=list(tab)
    need(tab.tag==TNS+"informationTable" and len(checked)==len(nodes)==n==int(role.literal(summary,"tableEntryTotal")) and all(x.tag==TNS+"infoTable" for x in checked) and sum(s.p.local(x)=="infotable" for x in tab.iter())==n and all(ET.tostring(x)==ET.tostring(y) for x,y in zip(nodes,checked)),"source_table_scope")
    total=int(role.literal(summary,"tableValueTotal"));need(sum(int(role.literal(x,"value",TNS)) for x in checked)==total,"source_table_value")
    meta.update(report_type=report,reported_full_table_entry_total=n,reported_full_table_value_total=total,prior_strict_role_rejection=reason,included_manager_declarations_literal=dec,external_other_reporting_managers_literal=external,declaration_flags=flags,manager_scope_status=HOLD,reported_coverage="partial_combination_report" if report==role.PARTIAL else "reported_holdings_table_not_market_completeness")
    return meta,checked

def materialize(r,x,q,raw,comp,norm,sel,gen):
    a=x["accession"];c,n,reason,report,count=SCOPE[a]
    need(prior.pin(norm)==q["normalized_pin"]==q["generation_normalized_pin"] and gen==norm and prior.pin(sel)==q["selected_pin"],"source_pin")
    no=b.parse(gzip.decompress(norm));selected=b.parse(sel);s.verify_snapshot(no,selected)
    need((no["accession"],no["manager_cik"],no["form"],no["source"],no["report_date"],no["filing_date"],no["value_unit"],no["legacy_value_thousands_field_contains"])==(a,c,r["form"],r["source"],s.PERIOD,r["filing_date"],"USD","USD"),"normalized_identity_unit")
    need(len(no["holdings"])==n,"normalized_count")
    scope={a:(c,n,b.git(norm),b.git(sel),report)}
    meta,nodes=original(raw,r,scope)
    dec=meta["included_manager_declarations_literal"]
    need(dict(collections.Counter(v for node in nodes for v in role.direct_refs(node)))==x["manager_literal_counts"],"exact_screen_reference_counts")
    rows=[]
    for i,(node,cache) in enumerate(zip(nodes,no["holdings"]),1):
        row=economic(node,cache,dec,CASE_PINS.get(i) if a==CASE_SCOPE else None)
        row.update(accession=a,ordinal=i,source_reporter_id="cik:"+c,reporter_id_candidate=None,portfolio_date=meta["portfolio_date"],public_filing_date=meta["public_filing_date"],accepted_at=meta["accepted_at"],knowledge_date=meta["knowledge_date"],source_url=r["source"],source_sha256=r["sha256"],compressed_member_sha256=b.sha(comp),normalized_git_blob=b.git(norm),normalized_sha256=b.sha(norm),selected_git_blob=b.git(sel),raw_shard_sha256=prior.SHARD,first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,position_event=None,admission_holds=[HOLD,reason,"canonical_identity_and_overlap_not_verified"],normalized_manager_reference_available=False)
        rows.append(row)
    need(sum(z["cusip_literal_case_only_drift"] for z in rows)==(len(CASE_PINS) if a==CASE_SCOPE else 0),"case_difference_conservation")
    need(len(rows)==n and sum(prev.number(z["value_usd"]) for z in rows)==prev.number(meta["reported_full_table_value_total"]),"source_cover_value")
    return dict(meta,normalized_pin=prior.pin(norm),selected_pin=prior.pin(sel),incumbent_pin=prior.pin(gen),source_role_attribution_verified=False,canonical_eligible=False),rows

def build(inp,shard,out):
    need(not out.exists(),"immutable_output_exists")
    for f,h in HELPERS.items():need(b.git((Path(__file__).parent/f).read_bytes())==h,"helper_pin:"+f)
    need(b.file_sha(inp/"scope32-receipt.json")==prev.RECEIPT and b.file_sha(inp/"prior-rejections.jsonl.gz")==prev.REJECTIONS,"prior_rejection_pins")
    old=b.parse((inp/"scope32-receipt.json").read_bytes());need(old["output_pins"]["whole_filing_rejections"]["sha256"]==prev.REJECTIONS,"prior_reject_link")
    rejects=prev.prev.old.old.load_rows(inp/"prior-rejections.jsonl.gz")
    need(len(rejects)==14 and sum(x["reported_rows"] for x in rejects)==7697,"prior_reject_denominator")
    by={x["accession"]:x for x in rejects if x["whole_reject"] in {u[2] for u in SCOPE.values()}}
    need(set(by)==set(SCOPE) and all((by[a]["cik"],by[a]["reported_rows"],by[a]["whole_reject"],by[a]["report_type"])==v[:4] for a,v in SCOPE.items()),"scope_pin")
    need(b.file_sha(inp/"scope37-receipt.json")==SCOPE37 and b.file_sha(inp/"scope36-receipt.json")==prev.SCOPE36,"previous_receipt_pins")
    p37=b.parse((inp/"scope37-receipt.json").read_bytes());need(p37["remaining_role_risk_whole_source_rejected_rows"]==1446 and p37["remaining_strict_role_rejected_rows"]==1582 and p37["canonical_admitted"]==0 and p37["cumulative_economic_source_witness_rows"]==49882,"scope37_conservation")
    need(b.file_sha(inp/"screen.jsonl.gz")==prior.SCREEN,"screen_pin")
    screen=[x for x in prev.prev.old.old.load_rows(inp/"screen.jsonl.gz") if x["accession"] in SCOPE]
    need(len(screen)==8 and all(x["screen"]=="role_risk" and x["declared_included_managers"]==SCOPE[x["accession"]][4] and x["report_type"]==SCOPE[x["accession"]][3] for x in screen),"scope_screen")
    ledger=b.ledger(inp/"current-ledger.gz",prev.LEDGER);lr=prior.rebase(screen,ledger)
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
            rawpins.append(dict(accession=a,raw_file=r["raw_file"],compressed_member_sha256=b.sha(comp),source_sha256=b.sha(raw)))
            try:m,rr=materialize(r,x,q,raw,comp,(inp/"13f"/(a+".json.gz")).read_bytes(),(inp/"selected"/(c+"-"+s.PERIOD+".json")).read_bytes(),(inp/"generation"/(a+".json.gz")).read_bytes())
            except (ValueError,KeyError,TypeError,ArithmeticError) as exc:
                held.append(dict(accession=a,reported_rows=x["reported_rows"],reason=str(exc),canonical_eligible=False));continue
            filings.append(m);rows+=rr
    need(len(rows)+sum(x["reported_rows"] for x in held)==1446 and len(filings)+len(held)==8,"batch_conservation")
    need(len({(r["accession"],r["ordinal"]) for r in rows})==len(rows),"unique_ordinals")
    need(all(r["canonical_eligible"] is False and r["source_role_attribution_verified"] is False and r["role_disposition"]==HOLD for r in rows),"all_role_held")
    diag=[]
    for r in rows:
        if r["cusip_reported"] in prev.prev.ANCHORS:
            diag.append({k:r[k] for k in ("accession","ordinal","source_reporter_id","cusip_reported","quantity","value_usd","raw_manager_literals","reference_disposition","canonical_eligible")}|{"ticker_diagnostic":prev.prev.ANCHORS[r["cusip_reported"]]})
    issuer=sorted(diag,key=lambda x:(x["cusip_reported"],x["source_reporter_id"],x["ordinal"]))
    reporter=sorted(diag,key=lambda x:(x["source_reporter_id"],x["cusip_reported"],x["ordinal"]))
    need(sorted(issuer,key=lambda x:(x["accession"],x["ordinal"]))==sorted(reporter,key=lambda x:(x["accession"],x["ordinal"])),"reciprocal_conservation")
    out.mkdir()
    writer=prior.prev.q.prev.prev.portable_jsonl
    pins={k:writer(out/(k+".jsonl.gz"),v) for k,v in (("source_economic_witnesses",rows),("filing_declaration_witnesses",filings),("remaining_source_rejections",held),("current_ledger_reconciliation",lr),("issuer_pilot_diagnostic",issuer),("reporter_pilot_diagnostic",reporter))}
    receipt=dict(schema="ownership-manager-declaration-source-witness-scope38-v1",main=MAIN,registry=REGISTRY,parent=PARENT,lease=LEASE,ledger_git_blob=prev.LEDGER[0],ledger_sha256=prev.LEDGER[1],ledger_entries=len(ledger),prior_receipt_sha256=prev.RECEIPT,prior_rejections_sha256=prev.REJECTIONS,scope37_receipt_sha256=SCOPE37,source_shard_sha256=prior.SHARD,incumbent_generation=prior.prev.GENERATION,incumbent_source=prior.prev.GENERATION_SOURCE,incumbent_manifest=prior.prev.MARKET_MANIFEST,reported_rows=1446,source_economic_witness_rows=len(rows),whole_source_rejected_rows=1446-len(rows),strict_role_rejected_rows=1446,canonical_admitted=0,canonical_eligible_denominator=None,role_attributed_rows=0,remaining_role_risk_whole_source_rejected_rows=1446-len(rows),remaining_strict_role_rejected_rows=1582,prior_strict_role_witness_rows=49746,cumulative_economic_source_witness_rows=49882+len(rows),bounded_reported_rows=51328,reference_status_counts=dict(collections.Counter(r["reference_disposition"] for r in rows)),cusip_case_literal_witness_rows=sum(r["cusip_literal_case_only_drift"] for r in rows),source_value_usd=str(sum(prev.number(r["value_usd"]) for r in rows)),pilot_by_ticker=dict(collections.Counter(x["ticker_diagnostic"] for x in diag)),output_pins=pins,raw_member_pins=rawpins,helper_pins=HELPERS,limitations=["literal manager identifiers and exact/alias references are observations only; no canonical manager attribution or unholding", "economics distinct from prior strict role witness and canonical admission","no first/latest/effective/trade or amendment event inferred","retained ledger not external completeness"])
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n");return receipt
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("input","shard","output"):p.add_argument("--"+k,required=True,type=Path)
    a=p.parse_args();print(json.dumps(build(a.input,a.shard,a.output),sort_keys=True))
