#!/usr/bin/env python3
"""Immutable source-role witness for 14 retained Sep original reports, never admission."""
import argparse,gzip,json,tarfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch
import prepare_ownership_current_september_clean_roles_scope17 as prev
import prepare_ownership_current_september_manager_role_scope14 as p14
import prepare_ownership_current_september_invalid_manager_scope15 as p15
from prepare_ownership_current_october_missing_selected_scope12 import portable_jsonl
s,b,role,need=prev.s,prev.b,prev.role,prev.need
MAIN="cd911743dab01121bc140c2d13ce05ff9624a114"
PARENT="c90211b3b27ea90b6b3a22c071b627bb8c73123b"
REGISTRY="164d08d5ccf88746e10323ef63c49e07b9fb3456"
CURRENT_LEDGER="d6cbde0f80b81b253fd65e083ad98fb67b9ffab2"
NORM_TREE="3aa10e08eec262531c238e30134fac6e14aba732"
SEL_TREE="f5ae78f796d2ea3025ec4b5b0107a53e2d17b264"
SCOPE={"0001214659-26-014220":["0002117787",140,"01db4f0a40eec4bf75ac2c9f1338ffdf0a118149","27efe7d726e423b49716fffdea6f5c20ac5e92c0","13F HOLDINGS REPORT"],"0001214659-26-014387":["0001588456",198,"7efe6d13a8ee19382dd29b02f4be799fedf15b14","aae3961970d54feaf5b542e1cd1492ac89931f5d","13F HOLDINGS REPORT"],"0001214659-26-014409":["0001847769",132,"68e2f96ed8d2a1d2b12af2a8f4201b4e485daeff","0d86df52c2b64aea954bce4c51146b2572816c08","13F HOLDINGS REPORT"],"0001350694-26-000004":["0001350694",974,"a68bd231184edf36feb0b82bb52a89e1a1bec9fa","fef8ae722a385f2e43be7bac873bdd3466264248","13F HOLDINGS REPORT"],"0001376474-26-000734":["0002133991",97,"2225b2b2d34643bef794622dd1d13a883d2224a2","b6b9efb0a3797dcdd99b0aa8a549bce93c0f28bc","13F HOLDINGS REPORT"],"0001386935-26-000006":["0001386935",576,"edeab2d22224baa79082e53e0d7bbb0381926517","d9687318cc0866586117a742b3db12040f0beb7d","13F HOLDINGS REPORT"],"0001398344-26-020089":["0000769963",519,"1a94de6dd2585c37dd3f44c905fc2d62a816d441","2b27168c0403eb625659c3bcec7cd10d8a57413c","13F HOLDINGS REPORT"],"0001398344-26-020162":["0001695078",351,"4d310516c1abc12da5b298f290e5eb9ce4e454f3","4e9ba6977189830171cae8bd74cbc50438187090","13F HOLDINGS REPORT"],"0001398344-26-020192":["0002105684",141,"6fa3c678baad90d50a0f20444bad7986bb231e76","9fe4db0744adff297d80cdafddef08d8619bbf16","13F COMBINATION REPORT"],"0001420506-26-002728":["0002024264",294,"42e3a89870f38bf97a6a0d92d3a8750e75dd638d","2bc29c8f61e5d5453af20e61af0e36d51caeaccb","13F HOLDINGS REPORT"],"0001420506-26-002751":["0001643833",161,"1ed8e62779b399db176940f57c00ebaad1baeb60","d70102ac7f8f7b0a7b6cb5ed0a141f73c1b8518e","13F HOLDINGS REPORT"],"0001420506-26-002848":["0002022427",480,"e47230550c67b154e64c5f2388b070cd61b6c147","62d19d44fd46e3dd7c37da07b5c0de261a793680","13F HOLDINGS REPORT"],"0001493152-26-052370":["0001792430",38,"172cd288251d3178b2177e6664bd958d21bb254e","161f233d9169e7c052c1d49d0d30ebb261a8c847","13F HOLDINGS REPORT"],"0001493152-26-052489":["0001599637",102,"ccff9f3aacbc5ce502a961c75bc3bb90f1198663","9b13b6be95eaee4688a02169956aa5627143c999","13F HOLDINGS REPORT"]}
ZERO="0001386935-26-000006"
EXPECTED_HELD={ZERO:"hold_zero_reference_not_valid_sequence",
 "0001398344-26-020162":"hold_unresolved_filing_manager_scope",
 "0001398344-26-020192":"hold_partial_report_scope"}
HELPERS={**p14.HELPERS,**p15.HELPERS,**prev.HELPERS, "prepare_ownership_current_september_clean_roles_scope17.py":"02fde5ce0204ff4a2ca919838602b782d8a96899",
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
    need(len(filings)==14 and len(evidence)==4203,"manifest_scope")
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
    need(seen==set(SCOPE) and len(hold)==3 and sum(x["source_rows"] for x in hold)==1068,"manifest_hold_denominator")
    return {"schema_version":1,"report_period":s.PERIOD,"archive_evidence_sha256":sha,
            "filings":hold,"review_only":True,"production_approved":False,"current_ledger_verified":False}
def build(inp,shards,out):
    need(not out.exists(),"immutable_output_exists")
    need(not set(SCOPE).intersection(set(s.SCOPE)|set(prev.SCOPE)),"prior_scope_overlap")
    need(len(set(SCOPE)|set(s.SCOPE)|set(prev.SCOPE))==20,"retained_shard_bounded_scope")
    for f,sha in HELPERS.items():need(b.git((Path(__file__).parent/f).read_bytes())==sha,"helper_pin:"+f)
    with patch.object(s,"SCOPE",{k:v[:4] for k,v in SCOPE.items()}):
        context=s.scope_lineage(b.ledger(inp/"last-readable-ledger.gz",s.LEDGER))
    c=b.parse(gzip.decompress(s.exact(inp/"catalog.json.gz",s.CATALOG)))
    catalog={x[1]:x for x in c if x[0]=="security"};need(len(catalog)==sum(x[0]=="security" for x in c),"catalog_unique")
    need(all(catalog[k][-1]==v for k,v in s.PILOTS.items()),"pilot_catalog")
    s.exact(inp/"market-manifest.json",s.MARKET_MANIFEST)
    shard=shards/(s.SHARD+".tar");need(b.file_sha(shard)==s.SHARD,"shard_pin")
    rows=[];fils=[];holds=[];evidence=[];pilots=[];groups=[];counts=Counter();reason=Counter();role_counts=Counter()
    with tarfile.open(shard,"r:") as t,patch.multiple(b,SHARD=s.SHARD,originals=strict,apply_holds=s.p82.scoped_holds):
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
    need(len(rows)==len(holds)==len(evidence)==4203 and len(fils)==14,"source_denominator")
    need(len({(x["accession"],x["ordinal"]) for x in rows})==4203,"ordinal_unique")
    need(sum(role_counts.values())==4203 and role_counts["clear_role_only"]==3135,"role_denominator")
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
       "lease_comments":[8147243544,8147243957],"source_shard_sha256":s.SHARD,"older_ledger_pin":s.LEDGER,
       "current_ledger_expected":CURRENT_LEDGER,"current_ledger_verified":False,"normalized_tree":NORM_TREE,"selected_tree":SEL_TREE,
       "filing_witnesses":fils,"counts":dict(counts),"role_dispositions":dict(role_counts),"hold_reasons":dict(reason),"output_pins":pins,
       "review_only_manifest_sha256":b.file_sha(mp),"review_only_manifest_source_rows":1068,"helper_pins":HELPERS,
       "source_tuple_rejects":0,"canonical_admitted":0,"approved_market_denominator":None,"all_held_pending_current_lineage_identity_overlap":4203}
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n");return receipt
if __name__=="__main__":
    c=argparse.ArgumentParser(description=__doc__)
    for k in ("input","shards","output"):c.add_argument("--"+k,type=Path,required=True)
    a=c.parse_args();r=build(a.input,a.shards,a.output);print(json.dumps({k:r[k] for k in ("counts","role_dispositions","source_tuple_rejects","canonical_admitted")},sort_keys=True))
