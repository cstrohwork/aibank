#!/usr/bin/env python3
"""Private #75 source-only mixed class/unit literal repair for one pinned 13F original.

The apparent economic tuple discrepancies are exact trailing ASCII space in
reported SH units, not changes to quantity or value. Preserve both literal
and normalized fields, never use this overlay to infer legal security identity.
"""
import argparse,collections,gzip,json,tarfile
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
import prepare_ownership_current_september_cusip_literal_scope34 as old
prior=old.prior
b,s,role,p14,need=old.b,old.s,old.role,old.p14,old.need
MAIN="d06081d7a45392232353f2ebff2140fcd5ad5b25"
REGISTRY="91950351c190b5df1e3639d0cffc878c2c0468d1"
PARENT="9058cee89ce86f3c7b4fb8e401ea88f4aa4ec7ce"
LEASE=[8172914736,8172915065]
LEDGER=("52efb77eac8a0b29ef667b27a44aa8173ce9d4fd","629689e7d581f73feaa47993113cfc873eed5a37d27fa5cd49441531290d2362")
HELPERS={**old.HELPERS,"prepare_ownership_current_september_cusip_literal_scope34.py":"ab180369b609c3b95277cefbcc038ecfea29fa75"}
A="0001376772-26-000006"; C="0001376772"; N=127
NP="281806f6e766f9d2a61edd4d8cbcbf6a4d1e4844"; SP="1d2d7318375a66c1354905999a4b956bfec83501"
ECON=(9,43,54)
HOLD=old.HOLD
LITERAL_HOLD="source_class_or_unit_literal_overlay_review"
def rejections(inp):
    rp=inp/"prior-receipt.json";qp=inp/"prior-rejections.jsonl.gz"
    need(b.file_sha(rp)==old.PREV_RECEIPT,"prior_receipt_pin")
    r=b.parse(rp.read_bytes())
    need(b.file_sha(qp)==old.PREV_REJECTIONS==r["output_pins"]["whole_filing_rejections"]["sha256"],"prior_rejection_pin")
    rows=old.old.load_rows(qp)
    need(len(rows)==3 and sum(x["reported_table_rows_excluded"] for x in rows)==322,"prior_reject_denominator")
    x=[x for x in rows if x["accession"]==A]
    need(len(x)==1,"prior_scope")
    x=x[0]
    need(x["reason"]=="source_tuple_mismatch" and x["rejection_stage"]=="strict_ordinal" and x["reported_table_rows_excluded"]==N and x["normalized_git_blob"]==NP==x["generation_normalized_blob"] and x["selected_git_blob"]==SP,"prior_scope")
    es=x["rejected_ordinals"]
    need([e["ordinal"] for e in es]==list(range(1,N+1)),"ordinal_denominator")
    need(tuple(e["ordinal"] for e in es if e["reason"]=="source_economic_tuple")==ECON,"prior_economic_ordinals")
    need(all(e["reason"]=="source_security_class" and e["diagnostic_literal_difference"]=="trailing_ascii_class_padding_only" for e in es if e["ordinal"] not in ECON),"class_rejects")
    return x

def reject_reason(node,row,cache,expected):
    try:role.verify_tuple(node,row,cache)
    except ValueError as ex:need(str(ex)==expected,"unexpected_original_tuple_error:"+str(ex))
    else:raise ValueError("original_unexpectedly_passes")

def repair(node,row,cache,e):
    raw_class=role.literal(node,"titleOfClass",role.TNS)
    raw_cusip=role.literal(node,"cusip",role.TNS)
    amount=role.only(node,"shrsOrPrnAmt",role.TNS)
    raw_unit=role.literal(amount,"sshPrnamtType",role.TNS)
    q=role.literal(amount,"sshPrnamt",role.TNS)
    val=role.literal(node,"value",role.TNS)
    cls,unit=row["class"],row["quantity_unit"]
    need(e["ordinal"]==row["ordinal"] and e["raw_class"]==raw_class and e["normalized_class"]==cls==cache["class"] and e["raw_cusip"]==raw_cusip==e["normalized_cusip"]==row["cusip_reported"]==cache["cusip"],"prior_literal_pin")
    need(e["raw_ordinal_xml_sha256"]==row["raw_source_ordinal_xml_sha256"] and e["normalized_ordinal_sha256"]==row["normalized_ordinal_sha256"],"prior_error_fingerprint")
    need(raw_unit=="SH " and unit==cache["share_type"]=="SH","not_exact_share_unit_padding")
    need(Decimal(q)==Decimal(row["quantity"])==Decimal(str(cache["shares"])) and Decimal(val)==Decimal(row["value_usd"])==Decimal(str(cache["value_usd"])),"economic_amount_mismatch")
    cls_fix=e["ordinal"] not in ECON
    if cls_fix:
        need(raw_class==cls+" " and cls and cls.isascii(),"not_exact_class_padding")
        need(e["reason"]=="source_security_class","class_error")
    else:
        need(raw_class==cls and e["reason"]=="source_economic_tuple","economic_unit_error")
    reject_reason(node,row,cache,e["reason"])
    row["class_normalized_original"]=cls;row["quantity_unit_normalized_original"]=unit
    row["class"]=raw_class
    # For the 124 class rows the next strict check must expose the same unit
    # literal mismatch, rather than assume there was only one defect.
    reject_reason(node,row,cache,"source_economic_tuple")
    row["quantity_unit"]=raw_unit
    row["class_source_literal_repaired"]=cls_fix
    row["quantity_unit_source_literal_repaired"]=True
    refs=role.verify_tuple(node,row,cache)
    return refs,dict(accession=row["accession"],ordinal=row["ordinal"],raw_class=raw_class,normalized_class=cls,
        raw_quantity_unit=raw_unit,normalized_quantity_unit=unit,raw_quantity=q,normalized_quantity=str(cache["shares"]),
        raw_value_usd=val,normalized_value_usd=str(cache["value_usd"]),class_literal_repaired=cls_fix,
        quantity_unit_literal_repaired=True,economic_amounts_equal=True,
        raw_ordinal_xml_sha256=row["raw_source_ordinal_xml_sha256"],normalized_ordinal_sha256=row["normalized_ordinal_sha256"],
        prior_error=e["reason"],reason="exact_source_literal_trailing_ascii_space_only",canonical_eligible=False)

def build(inp,shard,out):
    need(not out.exists(),"immutable_output_exists")
    for f,h in HELPERS.items():need(b.git((Path(__file__).parent/f).read_bytes())==h,"helper_pin:"+f)
    reject=rejections(inp)
    need(b.file_sha(inp/"screen.jsonl.gz")==prior.SCREEN,"screen_pin")
    screen=[x for x in old.old.load_rows(inp/"screen.jsonl.gz") if x["accession"]==A]
    need(len(screen)==1 and screen[0]["screen"]=="clear_screen_only","scope_screen")
    ledger=b.ledger(inp/"current-ledger.gz",LEDGER);lr=prior.rebase(screen,ledger)
    need(len(lr)==1 and lr[0]["current_ledger_status"]=="exact_unique_retained_current_ledger","current_ledger_lineage")
    need(b.file_sha(shard)==prior.SHARD,"source_shard")
    manifest=b.parse(s.exact(inp/"market-manifest.json",prior.prev.MARKET_MANIFEST))
    need(manifest["source_revision"]==prior.prev.GENERATION_SOURCE and manifest["build_fingerprint"].startswith(prior.prev.GENERATION),"incumbent_manifest")
    r=ledger[A]
    with tarfile.open(shard,"r:") as t:
        raw,comp=prior.raw_member(t,collections.Counter(x.name for x in t.getmembers()),r,screen[0])
    norm=(inp/"13f"/(A+".json.gz")).read_bytes();gen=(inp/"generation"/(A+".json.gz")).read_bytes()
    sel=(inp/"selected"/(C+"-"+s.PERIOD+".json")).read_bytes()
    need(norm==gen and b.git(norm)==NP and b.git(sel)==SP,"normalized_selected_incumbent_pin")
    need(b.sha(raw)==reject["source_sha256"] and b.sha(comp)==reject["compressed_member_sha256"],"prior_raw_pin")
    no=b.parse(gzip.decompress(norm));s.verify_snapshot(no,b.parse(sel))
    scope={A:(C,N,NP,SP,"13F HOLDINGS REPORT")}
    with patch.object(p14,"SCOPE",scope),patch.multiple(b,SHARD=prior.SHARD,originals=p14.strict_current_witness,apply_holds=s.p82.scoped_holds):
        meta,rows,groups=b.make_filing(r,raw,comp,norm,NP)
    rep,decl,nodes=role.parse_original(raw,meta)
    need(rep=="13F HOLDINGS REPORT" and not decl and len(nodes)==len(rows)==len(no["holdings"])==N,"strict_role_scope")
    ev=[];fixes=[]
    for i,(row,node,cache,e) in enumerate(zip(rows,nodes,no["holdings"],reject["rejected_ordinals"]),1):
        need(row["ordinal"]==i and not any(h.startswith(("cache_","unresolved_row:")) for h in row["holds"]),"nonliteral_source_defect")
        row["source_raw_tuple_validated"]=True
        refs,fix=repair(node,row,cache,e);fixes.append(fix)
        status=role.classify_role(source_verified=True,report_type=rep,declarations=decl,raw_literals=refs)
        need(status=="clear_role_only","role_not_clear")
        row.update(role_disposition=status,canonical_eligible=False,current_ledger_status="exact_unique_retained_current_ledger",
            admission_holds=sorted(set(row["holds"]+[HOLD,LITERAL_HOLD])),prepared_scope="source_literal_overlay_not_canonical")
        ev.append(dict(accession=A,ordinal=i,reporter_id=meta["reporter_id"],report_type=rep,declarations=decl,raw_manager_literals=refs,
          role_gate_status=status,source_verified=True,canonical_eligible=False,raw_class=row["class"],raw_quantity_unit=row["quantity_unit"],
          normalized_class=row["class_normalized_original"],normalized_quantity_unit=row["quantity_unit_normalized_original"],
          normalized_sha256=row["normalized_sha256"],normalized_git_blob=NP,normalized_ordinal_sha256=row["normalized_ordinal_sha256"],
          raw_ordinal_xml_sha256=row["raw_source_ordinal_xml_sha256"],source_sha256=row["source_sha256"],
          portfolio_date=meta["portfolio_date"],official_filing_date=meta["public_filing_date"],accepted_at=meta["accepted_at"]))
    need(len(fixes)==len(rows)==len(ev)==N and sum(x["class_literal_repaired"] for x in fixes)==124,"scope_conservation")
    total=sum(Decimal(x["value_usd"]) for x in rows)
    need(total==Decimal(meta["reported_full_table_value_total"]),"source_value_total")
    need(all(all(row[t] is None for t in ("first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")) for row in rows),"clock_hold")
    out.mkdir()
    writer=prior.prev.q.prev.prev.portable_jsonl
    filing=dict(meta,normalized_pin=prior.pin(norm),selected_pin=prior.pin(sel),incumbent_pin=prior.pin(gen),exact_class_repairs=124,exact_unit_repairs=N)
    pins={k:writer(out/(k+".jsonl.gz"),v) for k,v in (("source_rows",rows),("role_evidence",ev),("exact_literal_repairs",fixes),("filing_witnesses",[filing]),("current_ledger_reconciliation",lr))}
    result=dict(schema="ownership-mixed-literal-scope35-v1",main=MAIN,registry=REGISTRY,parent=PARENT,lease=LEASE,
      prior_receipt_sha256=old.PREV_RECEIPT,prior_rejection_sha256=old.PREV_REJECTIONS,source_shard_sha256=prior.SHARD,
      ledger_git_blob=LEDGER[0],ledger_sha256=LEDGER[1],ledger_entries=len(ledger),
      incumbent_generation=prior.prev.GENERATION,incumbent_source=prior.prev.GENERATION_SOURCE,incumbent_manifest=prior.prev.MARKET_MANIFEST,
      scoped_originals=1,reported_rows=N,source_verified_rows=N,exact_class_repairs=124,exact_unit_repairs=N,quantity_value_changes=0,
      source_value_usd=str(total),source_role_clear_only=N,remaining_clear_screen_whole_rejected_rows=405-N,
      remaining_role_risk_whole_rejected_rows=1582,whole_rejected_rows=0,canonical_admitted=0,canonical_eligible_denominator=None,
      first_latest_effective_trade_inferred=0,output_pins=pins,helper_pins=HELPERS,
      limitations=["exact trailing ASCII literal only, both units and classes retained","normalized archive untouched; no identity or market admission","retained ledger not external filing completeness","not independent QA or production"])
    (out/"receipt.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    return result
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("input","shard","output"):p.add_argument("--"+k,required=True,type=Path)
    a=p.parse_args();print(json.dumps(build(a.input,a.shard,a.output),sort_keys=True))
