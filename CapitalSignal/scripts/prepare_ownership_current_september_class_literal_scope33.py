#!/usr/bin/env python3
"""#75 private exact source-literal overlay, scope33; does not modify normalized archive.

Restore the reported XML titleOfClass in the *witness row* only, preserve the
original normalized class and hashes. Run the existing strict tuple and role
checks on the corrected witness, including all other rows of both originals.
No role, security-master, market eligibility or position-date inference.
"""
import argparse
import collections
import gzip
import json
import tarfile
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

import prepare_ownership_current_september_role_witness_scope32 as prior

b,s,role,p14,need=prior.b,prior.s,prior.role,prior.p14,prior.need
MAIN="a6bd792bd0a8b25ec2b064da67353682cac26072"
REGISTRY="1a772ad55531883d48c7deb26d0833a26c030998"
PARENT="616002e2c7064cba162d43609b3088ace1c6dd15"
LEASE=[8170378788,8170379029]
LEDGER=("e83927d4791617448e0159c58136236422d5a5e2","15251802ebe6e95a220afa396a2030b3d94a275a06b27ad315d73ae7849c7fa3")
PRIOR_RECEIPT="6b512f4a088a862b83353e3663698f766cc774bf93c26a5e32a135752fa78260"
PRIOR_REJECTS="d88d4c7b39d7f1815d140f63969297336d21828a333357cbda1ebac4e43e33eb"
HELPERS={**prior.HELPERS,"prepare_ownership_current_september_role_witness_scope32.py":"4a092084369bdc39cd7739dea72d2f8d1d46bf09"}
SCOPE={"0001273087-26-000011":("0001273087",6103,(251,275,2178,5814,6094)),
       "0001454502-26-000009":("0001454502",12,(6,8))}

def load_rows(p):
    return [b.parse(x) for x in gzip.decompress(p.read_bytes()).splitlines()]

def exact_rejections(inp):
    r=inp/"prior-receipt.json";q=inp/"whole_filing_rejections.jsonl.gz"
    need(b.file_sha(r)==PRIOR_RECEIPT,"prior_receipt_pin")
    rec=b.parse(r.read_bytes())
    need(b.file_sha(q)==PRIOR_REJECTS==rec["output_pins"]["whole_filing_rejections"]["sha256"],"prior_reject_pin")
    allr=load_rows(q);need(len(allr)==14 and sum(x["reported_rows"] for x in allr)==7697,"prior_reject_denominator")
    out={x["accession"]:x for x in allr if x["accession"] in SCOPE}
    need(set(out)==set(SCOPE),"repair_scope")
    for a,x in out.items():
        c,n,ordinals=SCOPE[a]
        need(x["whole_reject"]=="source_tuple_mismatch" and x["cik"]==c and x["reported_rows"]==n and x["rejected_rows"]==n,"previous_reject")
        errs=x["ordinal_errors"]
        need(tuple(e["ordinal"] for e in errs)==ordinals and all(e["reason"]=="source_security_class" for e in errs),"exact_literal_errors")
    return out

def repair_literal(node, row, cache, expected):
    # Preserve original class and original cache hash; exact source value from
    # XML is the only permitted change. This is not strip-based acceptance.
    raw_class=role.literal(node,"titleOfClass",role.TNS)
    base_class=row["class"]
    need(base_class==cache["class"],"normalized_class_drift")
    raw_cusip=role.literal(node,"cusip",role.TNS)
    need(raw_cusip==row["cusip_reported"],"source_cusip_drift")
    if expected is None:
        need(raw_class==base_class,"unexpected_class_difference")
        correction=None
    else:
        need(raw_class!=base_class and raw_class.strip()==base_class and bool(base_class),"not_exact_outer_space_trim")
        need(expected["raw_class"]==raw_class and expected["normalized_class"]==base_class and
          expected["raw_cusip"]==raw_cusip==expected["normalized_cusip"] and
          expected["raw_ordinal_xml_sha256"]==row["raw_source_ordinal_xml_sha256"] and
          expected["normalized_ordinal_sha256"]==row["normalized_ordinal_sha256"],"prior_error_fingerprint")
        # The original strict check must actually reject this source witness.
        try:
            role.verify_tuple(node,row,cache)
        except ValueError as e:
            need(str(e)=="source_security_class","other_original_tuple_defect")
        else:
            raise ValueError("original_witness_unexpectedly_passes")
        correction=dict(accession=row["accession"],ordinal=row["ordinal"],raw_class=raw_class,
                        normalized_class=base_class,raw_ordinal_xml_sha256=row["raw_source_ordinal_xml_sha256"],
                        normalized_ordinal_sha256=row["normalized_ordinal_sha256"],
                        reason="retain_exact_xml_titleOfClass_outer_space")
    row["class"]=raw_class
    row["class_normalized_original"]=base_class
    row["class_source_literal_repaired"]=correction is not None
    # Exact original hashes and every other existing strict check are retained.
    refs=role.verify_tuple(node,row,cache)
    return refs,correction

def materialize(r,x,reject,raw,comp,norm,selected,generation):
    a=x["accession"];c,n,ordinals=SCOPE[a]
    need(prior.pin(norm)==reject["normalized_pin"]==reject["generation_normalized_pin"] and norm==generation,"normalized_and_incumbent")
    need(prior.pin(selected)==reject["selected_pin"],"selected_pin")
    no=b.parse(gzip.decompress(norm));s.verify_snapshot(no,b.parse(selected))
    need(len(no["holdings"])==n,"normalized_count")
    scope={a:(c,n,b.git(norm),b.git(selected),reject["report_type"])}
    with patch.object(p14,"SCOPE",scope),patch.multiple(b,SHARD=prior.SHARD,originals=p14.strict_current_witness,apply_holds=s.p82.scoped_holds):
        meta,rows,groups=b.make_filing(r,raw,comp,norm,b.git(norm))
    report,decl,nodes=role.parse_original(raw,meta)
    need(len(rows)==len(nodes)==n and report==reject["report_type"],"original_scope")
    errors={e["ordinal"]:e for e in reject["ordinal_errors"]}
    repairs=[];evidence=[]
    for i,(row,node,cache) in enumerate(zip(rows,nodes,no["holdings"]),1):
        need(row["ordinal"]==i and not any(k.startswith(("cache_","unresolved_row:")) for k in row["holds"]),"non_class_source_defect")
        row["source_raw_tuple_validated"]=True
        refs,fix=repair_literal(node,row,cache,errors.get(i))
        if fix:repairs.append(fix)
        status=role.classify_role(source_verified=True,report_type=report,declarations=decl,raw_literals=refs)
        need(status!="clear_role_only","unexpected_role_clear")
        row.update(role_disposition=status,canonical_eligible=False,
                   admission_holds=sorted(set(row["holds"]+[prior.HOLD,status])),
                   current_ledger_status="exact_unique_retained_current_ledger",
                   prepared_scope="source_literal_overlay_not_canonical")
        evidence.append(dict(accession=a,ordinal=i,reporter_id=meta["reporter_id"],raw_class=row["class"],
                normalized_class=row["class_normalized_original"],class_literal_repaired=bool(fix),
                source_sha256=row["source_sha256"],normalized_git_blob=row["normalized_git_blob"],
                normalized_ordinal_sha256=row["normalized_ordinal_sha256"],
                raw_ordinal_xml_sha256=row["raw_source_ordinal_xml_sha256"],
                role_disposition=status,declarations=decl,raw_manager_literals=refs,
                external_reporting_managers=meta["external_reporting_managers"],
                official_filing_date=meta["public_filing_date"],accepted_at=meta["accepted_at"],
                portfolio_date=meta["portfolio_date"],canonical_eligible=False,source_verified=True))
    need(tuple(z["ordinal"] for z in repairs)==ordinals and len(evidence)==n,"repair_conservation")
    need(all(all(r[k] is None for k in ("first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")) for r in rows),"clock_hold")
    return meta,rows,evidence,repairs

def build(inp,shard,out):
    need(not out.exists(),"immutable_output_exists")
    for f,h in HELPERS.items():need(b.git((Path(__file__).parent/f).read_bytes())==h,"helper_pin:"+f)
    prior_rejects=exact_rejections(inp)
    need(b.file_sha(inp/"screen.jsonl.gz")==prior.SCREEN,"source_screen")
    screen=[x for x in load_rows(inp/"screen.jsonl.gz") if x["accession"] in SCOPE]
    need(len(screen)==2 and all(x["screen"]=="role_risk" for x in screen),"scope_screen")
    ledger=b.ledger(inp/"current-ledger.gz",LEDGER);reconciled=prior.rebase(screen,ledger)
    need(all(x["current_ledger_status"]=="exact_unique_retained_current_ledger" for x in reconciled),"current_ledger_lineage")
    need(b.file_sha(shard)==prior.SHARD,"source_shard")
    manifest=b.parse(s.exact(inp/"market-manifest.json",prior.prev.MARKET_MANIFEST))
    need(manifest["source_revision"]==prior.prev.GENERATION_SOURCE and manifest["build_fingerprint"].startswith(prior.prev.GENERATION),"incumbent_manifest")
    rows=[];evidence=[];fixes=[];filings=[]
    with tarfile.open(shard,"r:") as t:
        names=collections.Counter(x.name for x in t.getmembers())
        for x in sorted(screen,key=lambda x:x["accession"]):
            a,c=x["accession"],x["cik"];r=ledger[a]
            raw,comp=prior.raw_member(t,names,r,x)
            norm=(inp/"13f"/(a+".json.gz")).read_bytes()
            sel=(inp/"selected"/(c+"-"+s.PERIOD+".json")).read_bytes()
            gen=(inp/"generation"/(a+".json.gz")).read_bytes()
            meta,newrows,ev,repair=materialize(r,x,prior_rejects[a],raw,comp,norm,sel,gen)
            filings.append(dict(meta,prior_reject=prior_rejects[a],normalized_pin=prior.pin(norm),selected_pin=prior.pin(sel),incumbent_pin=prior.pin(gen),source_class_repairs=len(repair)))
            rows+=newrows;evidence+=ev;fixes+=repair
    need(len(rows)==len(evidence)==6115 and len(fixes)==7 and len({(x["accession"],x["ordinal"]) for x in rows})==6115,"batch_conservation")
    out.mkdir()
    writer=prior.prev.q.prev.prev.portable_jsonl
    pins={k:writer(out/(k+".jsonl.gz"),v) for k,v in (("source_rows",rows),("role_evidence",evidence),("exact_class_repairs",fixes),("filing_witnesses",filings),("current_ledger_reconciliation",reconciled))}
    receipt=dict(schema="ownership-source-literal-overlay-scope33-v1",main=MAIN,registry=REGISTRY,parent=PARENT,lease=LEASE,
           ledger_git_blob=LEDGER[0],ledger_sha256=LEDGER[1],ledger_entries=len(ledger),ledger_bytes=(inp/"current-ledger.gz").stat().st_size,
           prior_receipt_sha256=PRIOR_RECEIPT,prior_rejection_sha256=PRIOR_REJECTS,source_shard_sha256=prior.SHARD,
           incumbent_generation=prior.prev.GENERATION,incumbent_source=prior.prev.GENERATION_SOURCE,incumbent_manifest=prior.prev.MARKET_MANIFEST,
           reported_rows=6115,source_verified_rows=len(rows),exact_literal_corrections=len(fixes),other_rows_unchanged=6108,
           whole_rejected_rows=0,role_holds=dict(collections.Counter(x["role_disposition"] for x in evidence)),
           prior_remaining_unrepaired_role_risk_rejected_rows=7697-6115,canonical_admitted=0,canonical_eligible_denominator=None,
           first_latest_effective_trade_inferred=0,output_pins=pins,helper_pins=HELPERS,
           limitations=["source witness class restored, original normalized bytes unchanged","all role and canonical/identity holds remain; no approval or market coverage inference","retained ledger only, not external filing completeness"])
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    return receipt

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("input","shard","output"):p.add_argument("--"+k,required=True,type=Path)
    a=p.parse_args();print(json.dumps(build(a.input,a.shard,a.output),sort_keys=True))
