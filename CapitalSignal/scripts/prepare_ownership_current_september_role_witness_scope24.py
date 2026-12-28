#!/usr/bin/env python3
"""Private source-backed current September 13F candidates from a pinned screen.
Strict source/selected tuple acceptance only; no production, role attribution,
current-ledger completion, identity admission or inferred position clocks.
"""
import argparse, collections, gzip, hashlib, json, tarfile
from pathlib import Path
from unittest.mock import patch
import prepare_ownership_current_september_role_witness_scope23 as prev

s,b,role,need,p14=prev.s,prev.b,prev.role,prev.need,prev.p14
MAIN="af394ddaa425aac8334378d5757929af4f36a1c5"
PARENT="6527535e6bd9d0a3652844b6e2db531064b971a6"
REGISTRY="6e75c0d918252431bb0716d9a5dada8a86528ef7"
CURRENT_LEDGER="4fb94cf17abb607bb8fb70518c1a864efe150093"
NORM_TREE="fc0870ec82af64c41a56bddd3a33c16de87b8088"
SEL_TREE="f5ae78f796d2ea3025ec4b5b0107a53e2d17b264"
SHARD=prev.SHARD
LEASE=[8156795424,8156795754]
SCOPE={"0001766156-26-000006":["0001766156",1712,"4099c954a58d5fda8a861cecfa26fde2408e6f75","847f4471df40221f7c8ccba87f0cc75121a6427c","13F HOLDINGS REPORT"],"0001821626-26-000009":["0001821626",1691,"02da887189cc9989fe1534c2ad13792de79acebf","d04017380b6a399df494302da871e523c7c1f5b7","13F HOLDINGS REPORT"],"0001894712-26-000004":["0001894712",1609,"5cefa0cf9b8bd2d2dd35d614d6499039e122957b","9fa6d1a5a5208cfd0a2144aad63dc41cfe3abccd","13F HOLDINGS REPORT"],"0001965796-26-000006":["0001965796",1602,"6a4f1fa9c937e0f620522a83c67f32e08f68cde6","1cbbeb4937f58d088bd0a0fe3893a8412289dd0a","13F HOLDINGS REPORT"],"0001957363-26-000005":["0001957363",1444,"42b09ceea3e7acff928552deb1a3a0829c94fea0","08ef04aa02ce2f0b0b5ea6d1d780e8d0cf18f075","13F HOLDINGS REPORT"],"0001535950-26-000048":["0001535950",1326,"32d69b37df06454060d51a9a9de40ea0b9f901ef","1372afd70c893376b38c658657b470629756c718","13F HOLDINGS REPORT"],"0001633366-26-000009":["0001633366",1284,"5e40040c76de3ff98c691c66ad90f79ee1588b88","5bd70d89dac38cb00ededf6995bb198a0dcb5c21","13F HOLDINGS REPORT"],"0002018007-26-000004":["0002018007",1173,"e7ce76dc064739eace91baa527dea4f4c76e95e0","b07b33d35a71f4d78ebe9ff2be4ceee449e6c05a","13F HOLDINGS REPORT"],"0002096203-26-000004":["0002096203",946,"3aeede3b2665304339246cec6736bd26144c0716","bb3f475ceab013d1c5742bad3b428cc4124aef22","13F HOLDINGS REPORT"],"0001193125-26-436384":["0001691827",814,"622766b1a589d8bee41adca241e1f1695892ac98","b62d40e9d7f1fff48da2d8053242261f141d5c57","13F HOLDINGS REPORT"],"0001802530-26-000006":["0001802530",814,"d273d88d73729df8261bd4299441b92540c2263f","c368983fd9bd344d07619491c8041e674da15dd4","13F HOLDINGS REPORT"],"0001398344-26-018981":["0001542143",674,"0579f5068e70e75fa6d1b99e1610fe17764b6954","f1ff3f9d296cb2155e733fd6ede0284f872d245f","13F HOLDINGS REPORT"]}
SCREEN_SHA="5eb4975e93daa271d0efaf138abe7a6362ab790d0255a04ca16f57d0b8ccc647"
HELPERS={**prev.HELPERS,"prepare_ownership_current_september_role_witness_scope23.py":"8dbf3bbc058bc429a0e0d7de43b018f63b354f17"}
REPORTED=sum(v[1] for v in SCOPE.values())
HOLD="current_ledger_and_canonical_overlap_not_verified"

def screen_scope(path):
    need(b.file_sha(path)==SCREEN_SHA,"prior_screen_pin")
    rr=[b.parse(x) for x in gzip.decompress(path.read_bytes()).splitlines()]
    need(len(rr)==len({x["accession"] for x in rr})==220,"prior_screen_roster")
    clear=[x for x in rr if x["screen"]=="clear_screen_only"]
    need(len(clear)==195 and sum(x["reported_rows"] for x in clear)==42576,"screen_denominator")
    need(set(SCOPE)=={x["accession"] for x in sorted(clear,key=lambda x:(-x["reported_rows"],x["accession"]))[:12]},"scope_not_exact_top12")
    prior=set().union(*(set(k.SCOPE)|set(getattr(k,"REJECTED_RAW",{})) for k in prev.MODS),set(prev.SCOPE),set(prev.REJECTS))
    need(not set(SCOPE)&prior,"prior_scope_overlap")
    chosen={x["accession"]:x for x in clear if x["accession"] in SCOPE}
    for a,x in chosen.items():
        cik,n,_,_,rep=SCOPE[a]
        need((x["cik"],x["reported_rows"],x["table_direct_rows"],x["report_type"])==(cik,n,n,rep)
             and x["namespaced_manager_elements"]==x["local_name_manager_elements"]==x["declared_included_managers"]==0,"screen_candidate_shape")
    return chosen

def strict(raw,r):
    with patch.object(p14,"SCOPE",SCOPE):
        meta,nodes=p14.strict_current_witness(raw,r)
    report,declared,replayed=role.parse_original(raw,meta)
    need(report=="13F HOLDINGS REPORT" and declared=={} and meta["other_manager_roles"]=={},"full_role_report")
    need(len(replayed)==len(nodes)==SCOPE[r["accession"]][1],"role_ordinal_scope")
    need(all(role.classify_role(source_verified=True,report_type=report,declarations=declared,raw_literals=role.direct_refs(n))=="clear_role_only" for n in replayed),"source_role_not_clear")
    return meta,nodes

def rejection(a,r,comp,np,sp,n,reason,stage):
    return dict(accession=a,source_sha256=r["sha256"],compressed_member_sha256=b.sha(comp),
        normalized_git_blob=np,selected_git_blob=sp,reported_table_rows_excluded=n,reason=str(reason),
        rejection_stage=stage,canonical_eligible=False)

def verify_filing(a,r,raw,comp,norm,selected,catalog):
    cik,n,np,sp,_=SCOPE[a]
    try:
        no=b.parse(gzip.decompress(norm))
        s.verify_snapshot(no,b.parse(selected))
        need(len(no["holdings"])==n,"source_row_count")
        meta,rr,gg=b.make_filing(r,raw,comp,norm,np)
        need(meta["reporter_id"]=="cik:"+cik and len(rr)==n,"exact_reporter_rows")
        meta.update(selected_git_blob=sp,selected_sha256=b.sha(selected),current_lineage_verified=False)
        rep,decl,nodes=role.parse_original(raw,meta)
        need(rep=="13F HOLDINGS REPORT" and not decl and len(nodes)==n,"strict_role_scope")
    except ValueError as exc:
        rej=rejection(a,r,comp,np,sp,n,exc,"strict_filing_or_selected")
        if str(exc)=="cover_count_value":
            body=role.only(role.xml_document(raw,{b"13F-HR"}),"formData")
            summary=role.only(body,"summaryPage")
            table=role.xml_document(raw,{b"INFORMATION TABLE",b"INFORMATION TABLE/A"})
            cover_n=int(role.literal(summary,"tableEntryTotal"));cover_value=int(role.literal(summary,"tableValueTotal"))
            actual_n=len(table);actual_value=sum(int(role.literal(x,"value",role.TNS)) for x in table)
            rej.update(cover_count=cover_n,source_table_count=actual_n,cover_value_usd=cover_value,
                source_table_value_usd=actual_value,cover_minus_table_value_usd=cover_value-actual_value)
        return {"rejection":rej}
    rows=[];evidence=[];holds=[];pilots=[];mismatches=[]
    for i,(x,node,cache) in enumerate(zip(rr,nodes,no["holdings"]),1):
        need(x["ordinal"]==i,"ordinal_scope")
        try:
            need(not any(k.startswith(("cache_","unresolved_row:")) for k in x["holds"]),"source_tuple_reject")
            x["source_raw_tuple_validated"]=True  # prior b.make_filing gate; role verifier then independently rechecks
            literal=role.verify_tuple(node,x,cache)
        except ValueError as exc:
            mismatches.append({"ordinal":i,"reason":str(exc),"raw_cusip":role.literal(node,"cusip",role.TNS),"normalized_cusip":x.get("cusip_reported"),
              "raw_class":role.literal(node,"titleOfClass",role.TNS),"normalized_class":x.get("class"),"raw_ordinal_xml_sha256":x["raw_source_ordinal_xml_sha256"],
              "normalized_ordinal_sha256":x["normalized_ordinal_sha256"]})
            continue
        ev={"accession":a,"source_row":i,"normalized_sha256":x["normalized_sha256"],"normalized_git_blob":np,
          "normalized_ordinal_sha256":x["normalized_ordinal_sha256"],"raw_ordinal_xml_sha256":x["raw_source_ordinal_xml_sha256"],
          "source_sha256":x["source_sha256"],"compressed_member_sha256":x["compressed_member_sha256"],"report_type":rep,
          "declarations":decl,"raw_manager_literals":literal,"source_verified":True,"reporter_id":meta["reporter_id"],
          "portfolio_date":meta["portfolio_date"],"official_filing_date":meta["public_filing_date"],"accepted_at":meta["accepted_at"],"canonical_eligible":False}
        status=role.role_join_disposition(ev,ev);need(status=="clear_role_only","role_gate_not_clear")
        ev["role_gate_status"]=status;evidence.append(ev)
        reasons=set(s.disposition(x,catalog));reasons.add(HOLD)
        x.update(role_disposition=status,admission_holds=sorted(reasons),canonical_eligible=False,first_public_disclosure=None,
          latest_position_specific_update=None,position_event=None,effective_date=None,trade_date=None)
        rows.append(x);holds.append({"accession":a,"source_row":i,"normalized_sha256":x["normalized_sha256"],"holds":sorted(reasons),"canonical_eligible":False})
        if x.get("security_id_candidate") in s.PILOTS:
            y=s.projection(x,meta,catalog);y.update(first_public_disclosure_candidate=None,first_public_disclosure_basis="unverified_current_lineage",
              position_event_candidate=None,admission_holds=sorted(reasons),role_disposition=status,source_witness_class_clear=reasons=={HOLD})
            pilots.append(y)
    if mismatches:
        return {"rejection":dict(rejection(a,r,comp,np,sp,n,"source_tuple_mismatch","strict_ordinal"),rejected_ordinals=mismatches)}
    need(len(rows)==len(evidence)==len(holds)==n,"verified_filing_denominator")
    return dict(meta=meta,rows=rows,evidence=evidence,holds=holds,pilots=pilots,groups=[dict(g,accession=a) for g in gg])

def build(inp,shards,out):
    need(not out.exists(),"immutable_output_exists")
    for f,sha in HELPERS.items():need(b.git((Path(__file__).parent/f).read_bytes())==sha,"helper_pin:"+f)
    chosen=screen_scope(inp/"namespace_screen.jsonl.gz")
    ledger=b.ledger(inp/"last-readable-ledger.gz",s.LEDGER)
    with patch.multiple(s,SCOPE={k:v[:4] for k,v in SCOPE.items()},SHARD=SHARD):context=s.scope_lineage(ledger)
    c=b.parse(gzip.decompress(s.exact(inp/"catalog.json.gz",s.CATALOG)));catalog={x[1]:x for x in c if x[0]=="security"}
    need(len(catalog)==sum(x[0]=="security" for x in c) and all(catalog[k][-1]==v for k,v in s.PILOTS.items()),"catalog")
    s.exact(inp/"market-manifest.json",s.MARKET_MANIFEST)
    shard=shards/(SHARD+".tar");need(b.file_sha(shard)==SHARD,"shard_pin")
    rows=[];fils=[];holds=[];evidence=[];pilots=[];groups=[];rejects=[]
    with tarfile.open(shard,"r:") as t,patch.multiple(b,SHARD=SHARD,originals=strict,apply_holds=s.p82.scoped_holds):
        names=collections.Counter(x.name for x in t.getmembers())
        for a,(cik,n,np,sp,report) in sorted(SCOPE.items()):
            r=context[a];raw,comp=prev.read_raw(t,names,r)
            d=chosen[a];need(b.sha(raw)==d["source_sha256"] and b.sha(comp)==d["compressed_member_sha256"],"screen_to_raw_pin")
            check=prev.screen_raw(raw);need(all(d[k]==v for k,v in check.items()),"screen_readback")
            norm=s.exact(inp/"13f"/(a+".json.gz"),np);sel=s.exact(inp/"selected"/(cik+"-"+s.PERIOD+".json"),sp)
            v=verify_filing(a,r,raw,comp,norm,sel,catalog)
            if "rejection" in v:rejects.append(v["rejection"]);continue
            fils.append(v["meta"]);rows.extend(v["rows"]);holds.extend(v["holds"]);evidence.extend(v["evidence"]);pilots.extend(v["pilots"]);groups.extend(v["groups"])
    excluded=sum(x["reported_table_rows_excluded"] for x in rejects)
    need(len(rows)==len(holds)==len(evidence)==REPORTED-excluded and len(fils)+len(rejects)==len(SCOPE),"source_denominator")
    need(len({(x["accession"],x["ordinal"]) for x in rows})==len(rows),"ordinal_unique")
    need(all(not x["canonical_eligible"] and HOLD in x["admission_holds"] and all(x[k] is None for k in ("first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")) for x in rows),"no_inferred_dates")
    need(all(x["role_gate_status"]=="clear_role_only" and not x["canonical_eligible"] for x in evidence),"clear_role_not_admission")
    issuer=sorted(pilots,key=lambda x:(x["security_id"],x["reporter_id"],x["source_row"]))
    reporter=sorted(pilots,key=lambda x:(x["reporter_id"],x["security_id"],x["source_row"]))
    need(sorted(issuer,key=lambda x:(x["accession"],x["source_row"]))==sorted(reporter,key=lambda x:(x["accession"],x["source_row"])),"reciprocal_pilot")
    out.mkdir();pins={}
    for name,data in [("scoped_prior_screen",[chosen[a] for a in sorted(chosen)]),("whole_filing_rejections",rejects),("filing_witnesses",fils),("source_rows",rows),("source_role_evidence",evidence),("held_ordinals",holds),("repeated_source_scopes",groups),("issuer_pilot_diagnostic",issuer),("reporter_pilot_diagnostic",reporter),("older_scope_ledger",[context[a] for a in sorted(context)])]:
        pins[name]=prev.prev.portable_jsonl(out/(name+".jsonl.gz"),data)
    receipt={"status":"private_source_only_nonproduction_role_clear_witness","main":MAIN,"registry":REGISTRY,"parent":PARENT,"lease_comments":LEASE,
      "source_shard_sha256":SHARD,"prior_screen_sha256":SCREEN_SHA,"older_ledger_pin":s.LEDGER,"current_ledger_expected":CURRENT_LEDGER,"current_ledger_expected_bytes":17525460,
      "current_ledger_verified":False,"normalized_tree":NORM_TREE,"selected_tree":SEL_TREE,"prior_screen_clear_filings":195,"prior_screen_clear_reported_rows":42576,
      "scoped_filings":len(SCOPE),"reported_rows":REPORTED,"remaining_screen_only_filings":195-len(SCOPE),"remaining_screen_only_reported_rows":42576-REPORTED,
      "filing_witnesses":fils,"validated_tuples":len(rows),"role_clear_only":len(evidence),"canonical_admitted":0,"rejected_filings":len(rejects),"excluded_rows":excluded,
      "rejection_reasons":dict(collections.Counter(x["reason"] for x in rejects)),"rejected_ordinals":sum(len(x.get("rejected_ordinals",[])) for x in rejects),
      "reciprocal_pilot_rows":len(pilots),"pilot_by_ticker":dict(collections.Counter(x["ticker_candidate"] for x in pilots)),
      "pilot_class_source_clear":sum(x["source_witness_class_clear"] for x in pilots),
      "hold_reasons":dict(collections.Counter(h for x in holds for h in x["holds"])),"output_pins":pins,"helper_pins":HELPERS,
      "approved_market_denominator":None,"all_held_pending_current_lineage_identity_overlap":len(rows)}
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    return receipt

if __name__=="__main__":
    c=argparse.ArgumentParser(description=__doc__)
    for k in ("input","shards","output"):c.add_argument("--"+k,type=Path,required=True)
    a=c.parse_args();r=build(a.input,a.shards,a.output)
    print(json.dumps({k:r[k] for k in ("scoped_filings","reported_rows","validated_tuples","rejected_filings","excluded_rows","rejection_reasons","rejected_ordinals","reciprocal_pilot_rows","pilot_class_source_clear","canonical_admitted")},sort_keys=True))
