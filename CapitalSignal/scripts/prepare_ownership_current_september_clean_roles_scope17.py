#!/usr/bin/env python3
"""Exact retained September original source-witness batch; no canonical writes."""
import argparse,gzip,json,tarfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import prepare_ownership_current_september_firm_scope11 as s
import prepare_ownership_current_role_admission_gate_scope16 as role
from prepare_ownership_current_october_missing_selected_scope12 import portable_jsonl as write_jsonl
b=s.b; p=s.p; need=s.need; NS=s.NS; TNS=s.TNS
MAIN="ac3a35590f662ece74cbe594a955c7df45a918bc"
PARENT="68a89aa474f3f41d6d5d772af6f7bd3ba4fd86b0"
REGISTRY="dd99bdfdf35c6c3a314e1bb5e52fe941a5e4fcf9"
LEDGER_CURRENT="e00b6a05b423555aa976e1aae90f5a3913ad8bf2"
NORM_TREE="fa3ca78241474bf5bcd8a47b224e2f1186c3f24c"
SEL_TREE="f5ae78f796d2ea3025ec4b5b0107a53e2d17b264"
SCOPE={
 "0001452765-26-000013":("0001452765",1694,"de66f08b784067e91231967bcff3567dd5c8a80b","8dcc7c9d4d69cd8555235adea042e5c353b704ce"),
 "0001398344-26-020177":("0001510387",1861,"3dc7ae6877c076f6f467ec051f5412633fed2b57","cae66dfed00b7be5fbab52b3890d9c01cc385b2e"),
 "0001214659-26-014210":("0000107136",2656,"d290eba30c0fc1d46c266042bdae320aa2cefd29","41486eace6f22ead3a7e97b364e937ed23101d64")}
HELPERS={"prepare_ownership_current_september_firm_scope11.py":"a2fe55ca0a12f39f5d06d6eef26ebca8fd8910e6",
 "prepare_ownership_current_role_admission_gate_scope16.py":"bf0555819acb45569df639b7a7d4eb2f6b85358e",
 "prepare_ownership_current_october_fund_handoff.py":"013c918351273fbc8d64aea5d1570c3c5ca52065",
 "prepare_ownership_current_october_missing_selected_scope12.py":"ddfca26338d97e7970d729c557fef37ba57767ad"}
def strict_original(raw,r):
    meta,nodes=s.strict_originals_scoped(raw,r)
    need(meta["form"]=="13F-HR" and meta["portfolio_date"]==s.PERIOD,"original_scope")
    root=role.xml_document(raw,{b"13F-HR"})
    cover=role.only(role.only(root,"formData"),"coverPage")
    report=role.literal(cover,"reportType")
    need(report==role.FULL and meta["other_manager_roles"]=={},"full_zero_declared")
    need(not any(x.tag==NS+"otherManagersInfo" for x in root.iter()),"external_manager_scope")
    need(all(role.classify_role(source_verified=True,report_type=report,declarations={},raw_literals=role.direct_refs(n))=="clear_role_only" for n in nodes),"raw_role_hold")
    meta.update(report_type=report,external_reporting_managers=[],role_disposition="clear_role_only",canonical_eligible=False)
    return meta,nodes

def verified_role(row):
    return role.role_join_disposition(
        {"accession":row["accession"],"source_row":row["ordinal"],"normalized_sha256":row["normalized_sha256"]},
        {"accession":row["accession"],"source_row":row["ordinal"],"normalized_sha256":row["normalized_sha256"],
         "source_verified":True,"report_type":role.FULL,"declarations":{},"raw_manager_literals":row["other_managers"]})

def build(inp,shards,out):
    need(not out.exists(),"immutable_output_exists")
    for f,sha in HELPERS.items():need(b.git((Path(__file__).parent/f).read_bytes())==sha,"helper_pin:"+f)
    with patch.object(s,"SCOPE",SCOPE):
        context=s.scope_lineage(b.ledger(inp/"last-readable-ledger.gz",s.LEDGER))
    cats=b.parse(gzip.decompress(s.exact(inp/"catalog.json.gz",s.CATALOG)))
    catalog={x[1]:x for x in cats if x[0]=="security"}
    need(len(catalog)==sum(x[0]=="security" for x in cats) and all(catalog[k][-1]==v for k,v in s.PILOTS.items()),"catalog_pin")
    s.exact(inp/"market-manifest.json",s.MARKET_MANIFEST)
    shard=shards/(s.SHARD+".tar");need(b.file_sha(shard)==s.SHARD,"shard_pin")
    all_rows=[];hold=[];filings=[];pilots=[];repeated=[];counts=Counter();reasons=Counter()
    with tarfile.open(shard,"r:") as tar,patch.multiple(b,SHARD=s.SHARD,originals=strict_original,apply_holds=s.p82.scoped_holds):
        names=Counter(m.name for m in tar.getmembers())
        for a,(cik,n,np,sp) in sorted(SCOPE.items()):
            r=context[a];norm=s.exact(inp/"13f"/(a+".json.gz"),np);selected=s.exact(inp/"selected"/(cik+"-"+s.PERIOD+".json"),sp)
            no=b.parse(gzip.decompress(norm));sel=b.parse(selected)
            s.verify_snapshot(no,sel);need(len(no["holdings"])==n,"normalized_rows")
            m=tar.getmember(r["raw_file"]);need(m.isfile() and names[m.name]==1 and m.size==r["archive_bytes"] and r["raw_bytes"]<=100_000_000,"member_bounds")
            comp=tar.extractfile(m).read();need(len(comp)==m.size,"member_size")
            raw=gzip.decompress(comp);meta,rows,groups=b.make_filing(r,raw,comp,norm,np)
            need(meta["reporter_id"]=="cik:"+cik and len(rows)==n,"reporter_and_rows")
            meta.update(selected_git_blob=sp,selected_sha256=b.sha(selected),current_lineage_verified=False)
            for x in rows:
                raw_ok=not any(k.startswith(("cache_","unresolved_row:")) for k in x["holds"])
                need(raw_ok,"source_tuple_reject")
                need(verified_role(x)=="clear_role_only","manager_role_not_clear")
                # Explicitly retain all source rows and prevent clocks from being
                # interpreted as position-specific until complete lineage review.
                rr=set(s.disposition(x,catalog));rr.add("current_ledger_and_canonical_overlap_not_verified")
                x.update(role_disposition="clear_role_only",source_raw_tuple_validated=True,canonical_eligible=False,
                    admission_holds=sorted(rr),first_public_disclosure=None,latest_position_specific_update=None,
                    position_event=None,effective_date=None,trade_date=None)
                counts["raw_rows"]+=1;counts["validated_tuples"]+=1;counts["role_only_clear"]+=1
                counts["source_witness_before_class_identity_lineage"]+=not bool(x["holds"])
                counts["repeated_scope_rows"]+=any("multiple_same_source" in k for k in x["holds"])
                reasons.update(rr);hold.append(dict(accession=a,source_row=x["ordinal"],normalized_sha256=x["normalized_sha256"],holds=sorted(rr),canonical_eligible=False))
                if x.get("security_id_candidate") in s.PILOTS:
                    y=s.projection(x,meta,catalog);y.update(first_public_disclosure_candidate=None,first_public_disclosure_basis="unverified_current_lineage",
                        position_event_candidate=None,role_disposition="clear_role_only",admission_holds=sorted(rr),source_witness_class_clear=len(rr)==1)
                    pilots.append(y);counts["pilot_rows"]+=1;counts["pilot_class_source_clear"]+=len(rr)==1
                all_rows.append(x)
            filings.append(meta);repeated.extend(dict(g,accession=a) for g in groups)
    need(len(all_rows)==len(hold)==6211==counts["raw_rows"]==counts["validated_tuples"]==counts["role_only_clear"],"source_denominator")
    need(len({(x["accession"],x["ordinal"]) for x in all_rows})==6211,"ordinal_unique")
    need(len(pilots)==12 and len({(x["accession"],x["source_row"]) for x in pilots})==12,"pilot_denominator")
    need(all(not x["canonical_eligible"] and x["effective_date"] is None and x["trade_date"] is None for x in all_rows),"held_and_dates")
    out.mkdir()
    pins={}
    for name,data in [("filing_witnesses",filings),("source_rows",all_rows),("held_ordinals",hold),("repeated_source_scopes",repeated),
      ("issuer_pilot_diagnostic",sorted(pilots,key=lambda x:(x["security_id"],x["reporter_id"],x["source_row"]))),
      ("reporter_pilot_diagnostic",sorted(pilots,key=lambda x:(x["reporter_id"],x["security_id"],x["source_row"]))),
      ("older_scope_ledger",[context[a] for a in sorted(context)])]:
        pins[name]=write_jsonl(out/(name+".jsonl.gz"),data)
    receipt={"status":"private_source_only_current_role_witness_not_canonical","main":MAIN,"parent":PARENT,"registry":REGISTRY,
       "lease_comments":[8145762052,8145762522],"source_shard_sha256":s.SHARD,"source_shard_bytes":shard.stat().st_size,
       "older_ledger_pin":s.LEDGER,"current_ledger_expected":LEDGER_CURRENT,"current_ledger_verified":False,
       "normalized_tree":NORM_TREE,"selected_tree":SEL_TREE,"filing_witnesses":filings,"counts":dict(counts),
       "hold_reasons":dict(reasons),"source_tuple_rejects":0,"canonical_admitted":0,"approved_market_denominator":None,
       "all_held_pending_current_ledger_class_identity_overlap":6211,"output_pins":pins,"helper_pins":HELPERS,
       "limitations":["Three disjoint original filings, older ledger lineage only; no canonical or first/latest position-specific clocks.",
                      "Role-only clear is not beneficial attribution. Four-pilot reciprocal diagnostic keys not production query results or coverage."]}
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    return receipt
if __name__=="__main__":
    c=argparse.ArgumentParser(description=__doc__)
    for k in ("input","shards","output"):c.add_argument("--"+k,type=Path,required=True)
    a=c.parse_args();r=build(a.input,a.shards,a.output);print(json.dumps(r["counts"],sort_keys=True))
