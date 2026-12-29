#!/usr/bin/env python3
"""#75 private literal CUSIP witness overlay. No normalized archive or identity writes."""
import argparse, collections, gzip, json, tarfile
from pathlib import Path
from unittest.mock import patch

import prepare_ownership_current_september_class_literal_scope33 as old
prior=old.prior
b,s,role,p14,need=old.b,old.s,old.role,old.p14,old.need
MAIN="fddffd87e215d0e4280af94010886fba9854527b"
REGISTRY="3c45bd2bd30996e259999ee59d68442fbaa8dba8"
PARENT="66601151979a04a30bdeaabb78473e9e05e7d0fe"
LEASE=[8171672236,8171672452]
LEDGER=old.LEDGER
PREV_RECEIPT="c1952f282edcc2ec7c597d5e7eced0a8fc224abc7fcf2c5459714c6bc1179a4c"
PREV_REJECTIONS="fa81fd41d9faa95afafd93b92de077e38ded8b8f0d3fcef4964b1128e8a0b518"
HELPERS={**old.HELPERS,"prepare_ownership_current_september_class_literal_scope33.py":"0ecc1796be3eaad58e26799222ece63fc69a38a0"}
SCOPE={
 "0001353098-26-000006":("0001353098",130,22,"c57f015630f8887d9fd182024d53d92766354abc","38704fb2ff1b48dcd69efd7658e484575e1d9c8e"),
 "0001490429-26-000004":("0001490429",65,2,"29d0b3e71334da7b89ba72f3b679a38d872d3833","bec8e12075dba9516aded8612b37c144de3a30ac")}
HOLD="canonical_identity_and_overlap_not_verified"
CASE_HOLD="literal_cusip_case_identity_unadjudicated"

def rejections(inp):
    rp=inp/"prior-receipt.json";qp=inp/"prior-rejections.jsonl.gz"
    need(b.file_sha(rp)==PREV_RECEIPT,"prior_receipt_pin")
    r=b.parse(rp.read_bytes())
    need(b.file_sha(qp)==PREV_REJECTIONS==r["output_pins"]["whole_filing_rejections"]["sha256"],"prior_rejection_pin")
    q=old.load_rows(qp)
    need(len(q)==3 and sum(x["reported_table_rows_excluded"] for x in q)==322,"prior_reject_denominator")
    out={x["accession"]:x for x in q if x["accession"] in SCOPE}
    need(set(out)==set(SCOPE),"repair_scope")
    for a,x in out.items():
        c,n,k,np,sp=SCOPE[a]
        need(x["reason"]=="source_tuple_mismatch" and x["rejection_stage"]=="strict_ordinal" and
             x["reported_table_rows_excluded"]==n and x["normalized_git_blob"]==np==x["generation_normalized_blob"]
             and x["selected_git_blob"]==sp,"prior_scope")
        es=x["rejected_ordinals"]
        need(len(es)==len({e["ordinal"] for e in es})==k and all(e["reason"]=="source_security_class" and
             e["diagnostic_literal_difference"]=="ascii_cusip_case_only" for e in es),"case_only_prior")
    return out

def repair(node,row,cache,expected):
    raw_cusip=role.literal(node,"cusip",role.TNS)
    raw_class=role.literal(node,"titleOfClass",role.TNS)
    norm=row["cusip_reported"]; cls=row["class"]
    need(norm==cache["cusip"] and cls==cache["class"]==raw_class,"noncase_identity_drift")
    fix=None
    if expected is None:
        need(raw_cusip==norm,"unexpected_case")
    else:
        need(isinstance(raw_cusip,str) and raw_cusip.isascii() and raw_cusip!=norm
          and raw_cusip.upper()==norm,"not_case_only")
        need(expected["raw_cusip"]==raw_cusip and expected["normalized_cusip"]==norm and
          expected["raw_class"]==raw_class==expected["normalized_class"] and
          expected["raw_ordinal_xml_sha256"]==row["raw_source_ordinal_xml_sha256"] and
          expected["normalized_ordinal_sha256"]==row["normalized_ordinal_sha256"],"prior_error_fingerprint")
        try:
            role.verify_tuple(node,row,cache)
        except ValueError as exc:
            need(str(exc)=="source_security_class","different_original_error")
        else:
            raise ValueError("original_unexpectedly_passes")
        fix=dict(accession=row["accession"],ordinal=row["ordinal"],raw_cusip=raw_cusip,normalized_cusip=norm,
                 normalized_security_id_candidate=row.get("security_id_candidate"),raw_class=raw_class,
                 raw_ordinal_xml_sha256=row["raw_source_ordinal_xml_sha256"],normalized_ordinal_sha256=row["normalized_ordinal_sha256"],
                 reason="preserve_literal_cusip_not_security_identity",canonical_eligible=False)
    row["cusip_normalized_original"]=norm
    row["cusip_reported"]=raw_cusip
    row["cusip_source_literal_repaired"]=fix is not None
    refs=role.verify_tuple(node,row,cache)
    if fix:
        row["security_id_candidate_normalized_original"]=row.get("security_id_candidate")
        row["security_id_candidate"]=None
    return refs,fix

def materialize(r,x,reject,raw,comp,norm,sel,gen):
    a=x["accession"];c,n,k,np,sp=SCOPE[a]
    need(norm==gen and b.git(norm)==np and b.git(sel)==sp,"normalized_selected_incumbent_pin")
    need(b.sha(raw)==reject["source_sha256"] and b.sha(comp)==reject["compressed_member_sha256"],"prior_raw_pin")
    no=b.parse(gzip.decompress(norm));s.verify_snapshot(no,b.parse(sel))
    need(len(no["holdings"])==n,"source_count")
    scope={a:(c,n,np,sp,"13F HOLDINGS REPORT")}
    with patch.object(p14,"SCOPE",scope),patch.multiple(b,SHARD=prior.SHARD,originals=p14.strict_current_witness,apply_holds=s.p82.scoped_holds):
        meta,rows,groups=b.make_filing(r,raw,comp,norm,np)
    rep,decl,nodes=role.parse_original(raw,meta)
    need(rep=="13F HOLDINGS REPORT" and not decl and len(nodes)==len(rows)==n,"strict_role_scope")
    errors={e["ordinal"]:e for e in reject["rejected_ordinals"]}
    evidence=[];fixes=[]
    for i,(row,node,cache) in enumerate(zip(rows,nodes,no["holdings"]),1):
        need(row["ordinal"]==i and not any(h.startswith(("cache_","unresolved_row:")) for h in row["holds"]),"noncase_source_defect")
        row["source_raw_tuple_validated"]=True
        refs,fix=repair(node,row,cache,errors.get(i))
        if fix:fixes.append(fix)
        status=role.classify_role(source_verified=True,report_type=rep,declarations=decl,raw_literals=refs)
        need(status=="clear_role_only","role_not_clear")
        row.update(role_disposition=status,canonical_eligible=False,current_ledger_status="exact_unique_retained_current_ledger",
                   admission_holds=sorted(set(row["holds"]+[HOLD]+([CASE_HOLD] if fix else []))),
                   prepared_scope="source_literal_overlay_not_canonical")
        evidence.append(dict(accession=a,source_row=i,reporter_id=meta["reporter_id"],report_type=rep,declarations=decl,
             raw_manager_literals=refs,role_gate_status=status,source_verified=True,canonical_eligible=False,
             raw_cusip=row["cusip_reported"],normalized_cusip=row["cusip_normalized_original"],literal_repaired=fix is not None,
             normalized_sha256=row["normalized_sha256"],normalized_git_blob=np,
             normalized_ordinal_sha256=row["normalized_ordinal_sha256"],raw_ordinal_xml_sha256=row["raw_source_ordinal_xml_sha256"],
             source_sha256=row["source_sha256"],portfolio_date=meta["portfolio_date"],
             official_filing_date=meta["public_filing_date"],accepted_at=meta["accepted_at"]))
    need(len(fixes)==k and set(e["ordinal"] for e in fixes)==set(errors),"repair_conservation")
    need(all(all(row[t] is None for t in ("first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")) for row in rows),"clock_hold")
    return meta,rows,evidence,fixes

def build(inp,shard,out):
    need(not out.exists(),"immutable_output_exists")
    for f,h in HELPERS.items():need(b.git((Path(__file__).parent/f).read_bytes())==h,"helper_pin:"+f)
    rejected=rejections(inp)
    need(b.file_sha(inp/"screen.jsonl.gz")==prior.SCREEN,"screen_pin")
    screen=[x for x in old.load_rows(inp/"screen.jsonl.gz") if x["accession"] in SCOPE]
    need(len(screen)==2 and all(x["screen"]=="clear_screen_only" for x in screen),"scope_screen")
    ledger=b.ledger(inp/"current-ledger.gz",LEDGER);lr=prior.rebase(screen,ledger)
    need(all(x["current_ledger_status"]=="exact_unique_retained_current_ledger" for x in lr),"current_ledger_lineage")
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
            gen=(inp/"generation"/(a+".json.gz")).read_bytes()
            sel=(inp/"selected"/(c+"-"+s.PERIOD+".json")).read_bytes()
            meta,rr,ev,ff=materialize(r,x,rejected[a],raw,comp,norm,sel,gen)
            rows+=rr;evidence+=ev;fixes+=ff
            filings.append(dict(meta,source_literal_repairs=len(ff),normalized_pin=prior.pin(norm),selected_pin=prior.pin(sel),incumbent_pin=prior.pin(gen)))
    need(len(rows)==len(evidence)==195 and len(fixes)==24 and len({(r["accession"],r["ordinal"]) for r in rows})==195,"scope_conservation")
    out.mkdir()
    writer=prior.prev.q.prev.prev.portable_jsonl
    pins={k:writer(out/(k+".jsonl.gz"),v) for k,v in (("source_rows",rows),("role_evidence",evidence),("exact_cusip_repairs",fixes),("filing_witnesses",filings),("current_ledger_reconciliation",lr))}
    result=dict(schema="ownership-cusip-literal-scope34-v1",main=MAIN,registry=REGISTRY,parent=PARENT,lease=LEASE,
      prior_receipt_sha256=PREV_RECEIPT,prior_rejection_sha256=PREV_REJECTIONS,source_shard_sha256=prior.SHARD,
      ledger_git_blob=LEDGER[0],ledger_sha256=LEDGER[1],ledger_entries=len(ledger),
      incumbent_generation=prior.prev.GENERATION,incumbent_source=prior.prev.GENERATION_SOURCE,incumbent_manifest=prior.prev.MARKET_MANIFEST,
      scoped_originals=2,reported_rows=195,source_verified_rows=195,exact_literal_corrections=24,other_rows_unchanged=171,
      source_role_clear_only=195,remaining_clear_screen_whole_rejected_rows=600-195,remaining_role_risk_whole_rejected_rows=1582,
      whole_rejected_rows=0,canonical_admitted=0,canonical_eligible_denominator=None,first_latest_effective_trade_inferred=0,
      output_pins=pins,helper_pins=HELPERS,limitations=["literal source CUSIP restored, normalized archive untouched","no security identity inferred from case","retained current ledger not external filing completeness","not independent QA or release"])
    (out/"receipt.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("input","shard","output"):p.add_argument("--"+k,required=True,type=Path)
    a=p.parse_args();print(json.dumps(build(a.input,a.shard,a.output),sort_keys=True))
