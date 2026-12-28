#!/usr/bin/env python3
"""Immutable source-role witness for 10 new retained Sep manager-role-held original reports, never admission."""
import argparse,gzip,json,tarfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch
import prepare_ownership_current_september_clean_roles_scope17 as prev
import prepare_ownership_current_september_role_witness_scope18 as scope18
import prepare_ownership_current_september_role_witness_scope19 as scope19
import prepare_ownership_current_september_amendment_overlap_scope13 as scope13
import prepare_ownership_current_september_manager_role_scope14 as p14
import prepare_ownership_current_september_invalid_manager_scope15 as p15
from prepare_ownership_current_october_missing_selected_scope12 import portable_jsonl
s,b,role,need=prev.s,prev.b,prev.role,prev.need
MAIN="8283addffd829ac22814157eb1db76999336f875"
PARENT="f002ca98f892ca43590a7fc67bb8a06d9f30433d"
REGISTRY="550282513e8320b1dc395fbdcd825da698cc8e70"
CURRENT_LEDGER="f334c95546d4779b31a43d545abe873de19c1f13"
NORM_TREE="bdcd4107e5cf3e3f42ef74f3b4c70f5242146a29"
SEL_TREE="f5ae78f796d2ea3025ec4b5b0107a53e2d17b264"
SCOPE={'0002012031-26-000005': ['0002012031', 908, '177eb69e88e4c4486d204817aa27d213eff7b044', '297f25e2e5daa4477d4f7a179f145b44a939b700', '13F HOLDINGS REPORT'], '0001764970-26-000007': ['0001764970', 392, 'b914e49c333ca112bca9ed9150b7df282a3c1aca', '2e7fd00977e591bec3760d4bac7a5890da5ee461', '13F HOLDINGS REPORT'], '0002003557-26-000005': ['0002003557', 288, 'ee431eade2ed9ae663c1037fa90eb90023d979be', '28bbb4eea04b4c157df6a31136e6e23b7dc6cc35', '13F HOLDINGS REPORT'], '0002015721-26-000002': ['0002015721', 218, 'd6a07ed3a9739ecb2f673f62e9ced355a8899b15', 'ab0c445f36a7216adc7de667b64d3b4199b0fe7b', '13F HOLDINGS REPORT'], '0001540944-26-000005': ['0001540944', 158, '9dcb6eebee0db8cf085414d6da11c81f9eaf55a7', 'f05e05a554d5a67c3a940d3e2afacbf225246839', '13F HOLDINGS REPORT'], '0002012674-26-000006': ['0002012674', 125, '292f9e87079b1f1dbf4f943fa8a37c4d4a0a0351', '6d90063f8c3dea8553b1347830c4d6291fdc6132', '13F HOLDINGS REPORT'], '0001664656-26-000006': ['0001664656', 119, 'c57724577bfd33760ace60983579142decd8f621', '53703d7ad406a0bf0412a4d860dcc75a8b15e796', '13F HOLDINGS REPORT'], '0001894921-26-000005': ['0001894921', 106, '689daf0548194e2c556cf3e557b9c4d2ccadcaa8', '4cab3d09723588a8941338be13f40047fdcba160', '13F HOLDINGS REPORT'], '0001789310-26-000004': ['0001789310', 95, '727427d54384d63a9dc77fc178818305736b40b9', '15296e8e0a1ed99afa12a893f4a8ec249c69e143', '13F HOLDINGS REPORT'], '0001104659-26-119380': ['0002000314', 557, '9af81026d94e9c33ea6137565019375c8abd348a', 'c2cc6acb0fa40b8ca0b39e3f15dddf6598aa7a07', '13F HOLDINGS REPORT']}
SHARD="e33bbd764542ba2482fceb8b689bd3f18e19be503b47c092941a0cde90b8a390"
DECLARED="0001104659-26-119380"
ZERO=set(SCOPE)-{DECLARED}
EXPECTED_HELD={a:("hold_declared_reference_not_direct_attribution" if a==DECLARED else "hold_zero_reference_not_valid_sequence") for a in SCOPE}
REJECTED_RAW={"0001765380-26-000426":"cover_count_value",
 "0002010029-26-000006":"manager_reference_literal",
 "0001911726-26-000005":"manager_reference_literal",
 "0001801263-26-000005":"manager_role_cik_scope",
 "0001661245-26-000005":"manager_role_cik_scope",
 "0001890149-26-000004":"manager_scalar_cik",
 "0000039263-26-000051":"manager_scalar_cik"}
HELPERS={**p14.HELPERS,**p15.HELPERS,**prev.HELPERS, "prepare_ownership_current_september_role_witness_scope18.py":"d661367fd6e0fad4a3b7a66c691d6a31d70b0856", "prepare_ownership_current_september_clean_roles_scope17.py":"02fde5ce0204ff4a2ca919838602b782d8a96899",
 "prepare_ownership_current_september_manager_role_scope14.py":"54c5e93dd0e02a2bb8fe427775bcd351d38314f6",
 "prepare_ownership_current_september_invalid_manager_scope15.py":"42ccbd06600f609ee7e102309cd9a9cc088b07ab"}
HELPERS.update({"prepare_ownership_current_september_role_witness_scope19.py":"da7a903289c3db78b935f3f57097912167742a87", "prepare_ownership_current_september_amendment_overlap_scope13.py":"dde0cdcc683a20b9366760b762ffbe5c33ba2c17"})
def strict(raw,r):
    a=r["accession"]
    if a in ZERO:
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
    need(len(filings)==10 and len(evidence)==2966,"manifest_scope")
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
    need(seen==set(SCOPE) and len(hold)==10 and sum(x["source_rows"] for x in hold)==2966,"manifest_hold_denominator")
    return {"schema_version":1,"report_period":s.PERIOD,"archive_evidence_sha256":sha,
            "filings":hold,"review_only":True,"production_approved":False,"current_ledger_verified":False}
def current_ledger_check(path,context):
    # Owner's existing full ledger can be independently supplied in review.
    # Pin whole bytes before reading and never clear the canonical hold here.
    raw=path.read_bytes()
    need(b.git(raw)==CURRENT_LEDGER and len(raw)==17478453 and b.sha(raw)=="f82786947603729f42a3e7bb30bfa9f8c503cccd2b86e88fe9c123904010f3fa","current_ledger_pin")
    j=b.parse(gzip.decompress(raw))
    with patch.multiple(s,SCOPE={k:v[:4] for k,v in SCOPE.items()},SHARD=SHARD):
        actual=s.scope_lineage(j)
    for a,r in actual.items():
        old=context[a]
        need(all(r[k]==old[k] for k in ("accession","cik","form","filing_date","sha256","raw_file","raw_bytes","archive_bytes","normalized_files","release_asset_sha256")),"current_lineage_conflict")
    return {"git_blob":CURRENT_LEDGER,"sha256":b.sha(raw),"verified_accessions":len(actual),"verified":True}

def raw_rejection_receipt(ledger,shard):
    import re
    rejects=[]
    with tarfile.open(shard,'r:') as t:
        names=Counter(x.name for x in t.getmembers())
        for a,expected in sorted(REJECTED_RAW.items()):
            r=ledger[a]
            need(r["release_asset_sha256"]==SHARD and r["form"]=="13F-HR","rejected_scope")
            m=t.getmember(r["raw_file"])
            need(m.isfile() and names[m.name]==1 and m.size==r["archive_bytes"],"rejected_member")
            comp=t.extractfile(m).read();raw=gzip.decompress(comp)
            need(b.sha(raw)==r["sha256"] and len(raw)==r["raw_bytes"],"rejected_source_pin")
            n=int(re.search(rb"<tableEntryTotal>(.*?)</tableEntryTotal>",raw).group(1))
            report=re.search(rb"<reportType>(.*?)</reportType>",raw).group(1).decode()
            sc=[r["cik"],n,"","",report]
            try:
                if a=="0001765380-26-000426":
                    with patch.object(p15,"SCOPE",{a:sc[:4]+["invalid_zero_literal"]}),patch.object(p15,"INVALID_ACCESSION",a):
                        p15.strict_current_witness(raw,r)
                else:
                    with patch.object(p14,"SCOPE",{a:sc}):
                        p14.strict_current_witness(raw,r)
            except ValueError as exc:
                need(str(exc)==expected,"rejection_reason_drift")
            else: raise ValueError("rejected_fixture_became_accepted")
            rejects.append({"accession":a,"reporter_cik":r["cik"],"reported_table_rows_not_validated":n,"source_sha256":b.sha(raw),"compressed_member_sha256":b.sha(comp),"reason":expected,"canonical_eligible":False})
    return rejects

def build(inp,shards,out,current_ledger=None):
    need(not out.exists(),"immutable_output_exists")
    need(not set(SCOPE).intersection(set(s.SCOPE)|set(prev.SCOPE)|set(scope18.SCOPE)|set(scope19.SCOPE)|set(p14.SCOPE)|set(p15.SCOPE)|set(scope13.SCOPE)),"prior_scope_overlap")
    need(len(SCOPE)==10 and sum(v[1] for v in SCOPE.values())==2966,"retained_shard_bounded_scope")
    for f,sha in HELPERS.items():need(b.git((Path(__file__).parent/f).read_bytes())==sha,"helper_pin:"+f)
    ledger=b.ledger(inp/"last-readable-ledger.gz",s.LEDGER)
    with patch.multiple(s,SCOPE={k:v[:4] for k,v in SCOPE.items()},SHARD=SHARD):
        context=s.scope_lineage(ledger)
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
    need(len(rows)==len(holds)==len(evidence)==2966 and len(fils)==10,"source_denominator")
    need(len({(x["accession"],x["ordinal"]) for x in rows})==2966,"ordinal_unique")
    need(sum(role_counts.values())==2966 and role_counts["hold_zero_reference_not_valid_sequence"]==2409 and role_counts["hold_declared_reference_not_direct_attribution"]==557,"role_denominator")
    need(all(not x["canonical_eligible"] and all(x[key] is None for key in ("first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")) for x in rows),"no_inferred_dates")
    rejects=raw_rejection_receipt(ledger,shard)
    out.mkdir()
    pins={}
    for name,data in [("filing_witnesses",fils),("source_rows",rows),("source_role_evidence",evidence),("held_ordinals",holds),("repeated_source_scopes",groups),
          ("issuer_pilot_diagnostic",sorted(pilots,key=lambda x:(x["security_id"],x["reporter_id"],x["source_row"]))),
          ("reporter_pilot_diagnostic",sorted(pilots,key=lambda x:(x["reporter_id"],x["security_id"],x["source_row"]))),
          ("older_scope_ledger",[context[a] for a in sorted(context)]),("raw_prescreen_rejections",rejects)]:
        pins[name]=portable_jsonl(out/(name+".jsonl.gz"),data)
    manifest=hold_manifest(fils,evidence,out/"source_role_evidence.jsonl.gz")
    need(manifest["archive_evidence_sha256"]==pins["source_role_evidence"]["sha256"],"manifest_evidence_pin")
    mp=out/"review_only_role_hold_manifest.json";mp.write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")
    receipt={"status":"private_source_only_nonproduction_role_witness","main":MAIN,"parent":PARENT,"registry":REGISTRY,
       "lease_comments":[8150270811,8150271160],"source_shard_sha256":SHARD,"older_ledger_pin":s.LEDGER,
       "current_ledger_expected":CURRENT_LEDGER,"current_ledger_verified":current["verified"],"current_ledger_readback":current,"normalized_tree":NORM_TREE,"selected_tree":SEL_TREE,
       "filing_witnesses":fils,"counts":dict(counts),"role_dispositions":dict(role_counts),"hold_reasons":dict(reason),"output_pins":pins,
       "review_only_manifest_sha256":b.file_sha(mp),"review_only_manifest_source_rows":2966,"helper_pins":HELPERS,
       "raw_prescreen_rejected_filings":len(rejects),"raw_prescreen_reported_rows_not_validated":sum(r["reported_table_rows_not_validated"] for r in rejects),"source_tuple_rejects":0,"canonical_admitted":0,"approved_market_denominator":None,"all_held_pending_current_lineage_identity_overlap":2966}
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n");return receipt
if __name__=="__main__":
    c=argparse.ArgumentParser(description=__doc__)
    for k in ("input","shards","output"):c.add_argument("--"+k,type=Path,required=True)
    c.add_argument("--current-ledger",type=Path)
    a=c.parse_args();r=build(a.input,a.shards,a.output,a.current_ledger);print(json.dumps({k:r[k] for k in ("counts","role_dispositions","source_tuple_rejects","canonical_admitted")},sort_keys=True))
