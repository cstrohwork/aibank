#!/usr/bin/env python3
"""Immutable source-role witness for 12 retained Sep original reports, never admission."""
import argparse,gzip,json,tarfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch
import prepare_ownership_current_september_clean_roles_scope17 as prev
import prepare_ownership_current_september_role_witness_scope18 as scope18
import prepare_ownership_current_september_manager_role_scope14 as p14
import prepare_ownership_current_september_invalid_manager_scope15 as p15
from prepare_ownership_current_october_missing_selected_scope12 import portable_jsonl
s,b,role,need=prev.s,prev.b,prev.role,prev.need
MAIN="d39bc7e48ab104cfedfbbfd138af2b24a8f99b63"
PARENT="927205d1ae82382ec6e8819885e2d9ad872df55c"
REGISTRY="e287b0439142cd35981879f3f961dabe7a781125"
CURRENT_LEDGER="d6cbde0f80b81b253fd65e083ad98fb67b9ffab2"
NORM_TREE="3aa10e08eec262531c238e30134fac6e14aba732"
SEL_TREE="f5ae78f796d2ea3025ec4b5b0107a53e2d17b264"
SCOPE={'0001104659-26-125893': ['0001484043', 40, 'f9794bb852553a1f2ea64703de5d6b344be0fd1f', 'd7c5c51cf3821ce205a6edb1ae82a8cb2801048c', '13F HOLDINGS REPORT'], '0001381843-26-000013': ['0001381843', 39, '21c47e087fd4e06d210c6ee415a8c3d2c4a0f0f8', 'c301a6c49ed17932c87dc9c96211299ff697dc43', '13F HOLDINGS REPORT'], '0001561082-26-000007': ['0001561082', 233, 'c32d003a6c27daf239a420d654d19524ec70e764', '0c5aaba2fe5fbd8df6c715b83de7c3c01bcfacae', '13F HOLDINGS REPORT'], '0002011548-26-000004': ['0002011548', 165, 'cdf0ebd169966439654e7386cfa5eba23b8314e3', '92fefc2ba777b8cfddfd60934116a0243b7a816d', '13F HOLDINGS REPORT'], '0001420506-26-002405': ['0001074273', 73, 'fc0efdbe47cc344016bd2a18b5ba5552a2b82ddf', 'beee7d6091aced166212e06eaab7e8138d760430', '13F HOLDINGS REPORT'], '0001443095-26-000007': ['0001443095', 322, '6aa41c76e268405df1159a3403f93330d45a46f3', 'e75489291950ea9841ef9b77ff851d39ed846f98', '13F HOLDINGS REPORT'], '0001481714-26-000008': ['0001481714', 132, '1b3f1b296c65f8e7058552297ef116328dc8e7e3', '36b1b2f2481c5c9ef18924bcc5ac1db70faf957c', '13F HOLDINGS REPORT'], '0001492162-26-000004': ['0001492162', 68, '63cbf215077dea3fad5fcc12cb9efcfa23573f34', '432eda7c8cbd8e7b6f786e715f9a216008338181', '13F HOLDINGS REPORT'], '0001540867-26-000005': ['0001540867', 49, '317ca0ad1468cb296da15240c5831c1d48ace372', '14f6a194ae7194b4817638479664767513823c20', '13F HOLDINGS REPORT'], '0001542383-26-000007': ['0001542383', 387, '8dfc8b5f333300a7241fb072ea5d26f093ae698f', '2ccc8c019330c50a850464cbb84fbe5fdf6783aa', '13F HOLDINGS REPORT'], '0001696731-26-000004': ['0001696731', 58, '3389c8ca4b5fe517d48632b300a052ad97b5c6f1', '8530ff9694a01c13aa247eb3fc03957d61783de4', '13F HOLDINGS REPORT'], '0001705819-26-000084': ['0001767617', 71, 'a895203b5f60188911254a02bfd323beda527087', '84b42300ba46709f1bcf0d4f0dd4136bb4ce2c70', '13F COMBINATION REPORT']}
SHARD="e33bbd764542ba2482fceb8b689bd3f18e19be503b47c092941a0cde90b8a390"
ZERO="0001696731-26-000004"
EXPECTED_HELD={ZERO:"hold_zero_reference_not_valid_sequence",
 "0001705819-26-000084":"hold_partial_report_scope"}
HELPERS={**p14.HELPERS,**p15.HELPERS,**prev.HELPERS, "prepare_ownership_current_september_role_witness_scope18.py":"d661367fd6e0fad4a3b7a66c691d6a31d70b0856", "prepare_ownership_current_september_clean_roles_scope17.py":"02fde5ce0204ff4a2ca919838602b782d8a96899",
 "prepare_ownership_current_september_manager_role_scope14.py":"54c5e93dd0e02a2bb8fe427775bcd351d38314f6",
 "prepare_ownership_current_september_invalid_manager_scope15.py":"42ccbd06600f609ee7e102309cd9a9cc088b07ab"}
def strict(raw,r):
    a=r["accession"]
    if a==ZERO:
        x=SCOPE[a][:4]+["invalid_zero_literal"]
        with patch.object(p15,"SCOPE",{a:x}),patch.object(p15,"INVALID_ACCESSION",a):
            meta,nodes=p15.strict_current_witness(raw,r)
    else:
        with patch.object(p14,"SCOPE",SCOPE):
            meta,nodes=p14.strict_current_witness(raw,r)
    # Independently compare reported scope and the role predicate's exact raw
    # literal, not normalized field omission. Holds are never auto-approved.
    report,declared,replayed=role.parse_original(raw,meta)
    need(report==SCOPE[a][4] and declared==meta["other_manager_roles"],"report_role_scope")
    need(len(replayed)==len(nodes),"role_ordinal_scope")
    for n in replayed:
        need(role.classify_role(source_verified=True,report_type=report,declarations=declared,raw_literals=role.direct_refs(n))==EXPECTED_HELD.get(a,"clear_role_only"),"exact_role_disposition")
    return meta,nodes

def hold_manifest(filings,evidence,evidence_path):
    # Shape matches #531's reader, but raw source review only. This is NOT
    # signed release input: current ledger and broader scope are unverified.
    need(len(filings)==12 and len(evidence)==1637,"manifest_scope")
    payload=evidence_path.read_bytes()
    decoded=[b.parse(x) for x in gzip.decompress(payload).splitlines()]
    need(decoded==evidence,"manifest_evidence_byte_scope")
    sha=b.sha(payload)
    indexed=role.unique_evidence(evidence)
    seen=set();hold=[]
    for f in filings:
        a=f["accession"];n=f["source_position_count"]
        need(a in SCOPE and a not in seen and n==SCOPE[a][1],"manifest_filing")
        seen.add(a)
        decision=EXPECTED_HELD.get(a,"clear_role_only")
        for i in range(1,n+1):
            e=indexed.get((a,i))
            need(e is not None and e["normalized_sha256"]==f["normalized_sha256"] and role.role_join_disposition(e,e)==decision and e["role_gate_status"]==decision,"manifest_evidence_scope")
        if decision!="clear_role_only":
            hold.append({"accession":a,"normalized_archive_sha256":f["normalized_sha256"],"source_rows":n})
    need(seen==set(SCOPE) and len(hold)==2 and sum(x["source_rows"] for x in hold)==129,"manifest_hold_denominator")
    return {"schema_version":1,"report_period":s.PERIOD,"archive_evidence_sha256":sha,
            "filings":hold,"review_only":True,"production_approved":False,"current_ledger_verified":False}
def current_ledger_check(path,context):
    # Owner's existing full ledger can be independently supplied in review.
    # Pin whole bytes before reading and never clear the canonical hold here.
    raw=path.read_bytes()
    need(b.git(raw)==CURRENT_LEDGER and len(raw)==17443334,"current_ledger_pin")
    j=b.parse(gzip.decompress(raw))
    with patch.multiple(s,SCOPE={k:v[:4] for k,v in SCOPE.items()},SHARD=SHARD):
        actual=s.scope_lineage(j)
    for a,r in actual.items():
        old=context[a]
        need(all(r[k]==old[k] for k in ("accession","cik","form","filing_date","sha256","raw_file","raw_bytes","archive_bytes","normalized_files","release_asset_sha256")),"current_lineage_conflict")
    return {"git_blob":CURRENT_LEDGER,"sha256":b.sha(raw),"verified_accessions":len(actual),"verified":True}

def build(inp,shards,out,current_ledger=None):
    need(not out.exists(),"immutable_output_exists")
    need(not set(SCOPE).intersection(set(s.SCOPE)|set(prev.SCOPE)|set(scope18.SCOPE)),"prior_scope_overlap")
    need(len(set(SCOPE)|set(s.SCOPE)|set(prev.SCOPE)|set(scope18.SCOPE))==32,"retained_shard_bounded_scope")
    for f,sha in HELPERS.items():need(b.git((Path(__file__).parent/f).read_bytes())==sha,"helper_pin:"+f)
    with patch.multiple(s,SCOPE={k:v[:4] for k,v in SCOPE.items()},SHARD=SHARD):
        context=s.scope_lineage(b.ledger(inp/"last-readable-ledger.gz",s.LEDGER))
    current=current_ledger_check(current_ledger,context) if current_ledger else {"git_blob":CURRENT_LEDGER,"verified":False,"verified_accessions":0}
    c=b.parse(gzip.decompress(s.exact(inp/"catalog.json.gz",s.CATALOG)))
    catalog={x[1]:x for x in c if x[0]=="security"};need(len(catalog)==sum(x[0]=="security" for x in c),"catalog_unique")
    need(all(catalog[k][-1]==v for k,v in s.PILOTS.items()),"pilot_catalog")
    s.exact(inp/"market-manifest.json",s.MARKET_MANIFEST)
    shard=shards/(SHARD+".tar");need(b.file_sha(shard)==SHARD,"shard_pin")
    rows=[];fils=[];holds=[];evidence=[];pilots=[];groups=[];counts=Counter();reason=Counter();role_counts=Counter()
    with tarfile.open(shard,"r:") as t,patch.multiple(b,SHARD=SHARD,originals=strict,apply_holds=s.p82.scoped_holds):
        names=Counter(x.name for x in t.getmembers())
        for a,(cik,n,np,sp,report) in sorted(SCOPE.items()):
            r=context[a];norm=s.exact(inp/"13f"/(a+".json.gz"),np);selected=s.exact(inp/"selected"/(cik+"-"+s.PERIOD+".json"),sp)
            no=b.parse(gzip.decompress(norm));s.verify_snapshot(no,b.parse(selected));need(len(no["holdings"])==n,"source_row_count")
            m=t.getmember(r["raw_file"]);need(m.isfile() and names[m.name]==1 and m.size==r["archive_bytes"] and r["raw_bytes"]<=100_000_000,"member_bounds")
            comp=t.extractfile(m).read();need(len(comp)==m.size,"member_size")
            raw=gzip.decompress(comp);meta,rr,gg=b.make_filing(r,raw,comp,norm,np)
            need(meta["reporter_id"]=="cik:"+cik and len(rr)==n,"exact_reporter_rows")
            meta.update(selected_git_blob=sp,selected_sha256=b.sha(selected),current_lineage_verified=False)
            rep,decl,nodes=role.parse_original(raw,meta)
            for i,(x,node,cache) in enumerate(zip(rr,nodes,no["holdings"]),1):
                need(x["ordinal"]==i,"ordinal_scope")
                raw_ok=not any(k.startswith(("cache_","unresolved_row:")) for k in x["holds"])
                need(raw_ok,"source_tuple_reject")
                x["source_raw_tuple_validated"]=True
                literal=role.verify_tuple(node,x,cache)
                ev={"accession":a,"source_row":i,"normalized_sha256":x["normalized_sha256"],
                    "normalized_git_blob":np,"normalized_ordinal_sha256":x["normalized_ordinal_sha256"],
                    "raw_ordinal_xml_sha256":x["raw_source_ordinal_xml_sha256"],"source_sha256":x["source_sha256"],
                    "compressed_member_sha256":x["compressed_member_sha256"],"report_type":rep,"declarations":decl,
                    "raw_manager_literals":literal,"source_verified":True,"reporter_id":meta["reporter_id"],
                    "portfolio_date":meta["portfolio_date"],"official_filing_date":meta["public_filing_date"],"accepted_at":meta["accepted_at"],"canonical_eligible":False}
                status=role.role_join_disposition(ev,ev);need(status==EXPECTED_HELD.get(a,"clear_role_only"),"source_role_status")
                ev["role_gate_status"]=status;evidence.append(ev);role_counts[status]+=1
                reasons=set(s.disposition(x,catalog));reasons.add("current_ledger_and_canonical_overlap_not_verified")
                if status!="clear_role_only":reasons.add(status)
                x.update(role_disposition=status,admission_holds=sorted(reasons),canonical_eligible=False,first_public_disclosure=None,
                    latest_position_specific_update=None,position_event=None,effective_date=None,trade_date=None)
                rows.append(x);reason.update(reasons);counts["validated_tuples"]+=1
                holds.append({"accession":a,"source_row":i,"normalized_sha256":x["normalized_sha256"],"holds":sorted(reasons),"canonical_eligible":False})
                if x.get("security_id_candidate") in s.PILOTS:
                    y=s.projection(x,meta,catalog);y.update(first_public_disclosure_candidate=None,first_public_disclosure_basis="unverified_current_lineage",
                       position_event_candidate=None,admission_holds=sorted(reasons),role_disposition=status,source_witness_class_clear=len(reasons)==1)
                    pilots.append(y);counts["pilot_rows"]+=1;counts["pilot_class_source_clear"]+=len(reasons)==1
            fils.append(meta);groups.extend(dict(g,accession=a) for g in gg)
    need(len(rows)==len(holds)==len(evidence)==1637 and len(fils)==12,"source_denominator")
    need(len({(x["accession"],x["ordinal"]) for x in rows})==1637,"ordinal_unique")
    need(sum(role_counts.values())==1637 and role_counts["clear_role_only"]==1508,"role_denominator")
    need(all(not x["canonical_eligible"] and all(x[key] is None for key in ("first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")) for x in rows),"no_inferred_dates")
    out.mkdir()
    pins={}
    for name,data in [("filing_witnesses",fils),("source_rows",rows),("source_role_evidence",evidence),("held_ordinals",holds),("repeated_source_scopes",groups),
          ("issuer_pilot_diagnostic",sorted(pilots,key=lambda x:(x["security_id"],x["reporter_id"],x["source_row"]))),
          ("reporter_pilot_diagnostic",sorted(pilots,key=lambda x:(x["reporter_id"],x["security_id"],x["source_row"]))),
          ("older_scope_ledger",[context[a] for a in sorted(context)])]:
        pins[name]=portable_jsonl(out/(name+".jsonl.gz"),data)
    manifest=hold_manifest(fils,evidence,out/"source_role_evidence.jsonl.gz")
    need(manifest["archive_evidence_sha256"]==pins["source_role_evidence"]["sha256"],"manifest_evidence_pin")
    mp=out/"review_only_role_hold_manifest.json";mp.write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")
    receipt={"status":"private_source_only_nonproduction_role_witness","main":MAIN,"parent":PARENT,"registry":REGISTRY,
       "lease_comments":[8148782508,8148782880],"source_shard_sha256":SHARD,"older_ledger_pin":s.LEDGER,
       "current_ledger_expected":CURRENT_LEDGER,"current_ledger_verified":current["verified"],"current_ledger_readback":current,"normalized_tree":NORM_TREE,"selected_tree":SEL_TREE,
       "filing_witnesses":fils,"counts":dict(counts),"role_dispositions":dict(role_counts),"hold_reasons":dict(reason),"output_pins":pins,
       "review_only_manifest_sha256":b.file_sha(mp),"review_only_manifest_source_rows":129,"helper_pins":HELPERS,
       "source_tuple_rejects":0,"canonical_admitted":0,"approved_market_denominator":None,"all_held_pending_current_lineage_identity_overlap":1637}
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n");return receipt
if __name__=="__main__":
    c=argparse.ArgumentParser(description=__doc__)
    for k in ("input","shards","output"):c.add_argument("--"+k,type=Path,required=True)
    c.add_argument("--current-ledger",type=Path)
    a=c.parse_args();r=build(a.input,a.shards,a.output,a.current_ledger);print(json.dumps({k:r[k] for k in ("counts","role_dispositions","source_tuple_rejects","canonical_admitted")},sort_keys=True))
