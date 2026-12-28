#!/usr/bin/env python3
"""Immutable source-role witness for 19 bounded role-risk or role-clear retained Sep original reports, never admission."""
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
import prepare_ownership_current_september_role_witness_scope20 as scope20
import prepare_ownership_current_september_role_witness_scope21 as scope21
from prepare_ownership_current_october_missing_selected_scope12 import portable_jsonl
s,b,role,need=prev.s,prev.b,prev.role,prev.need
MAIN="8ffcad2f488153fa2b8068db7af43de501e5a5d4"
PARENT="f44b8b3796862cc13f7a75eed2eefe4f63f676c9"
REGISTRY="ba4f157c33d0f8708205bbf1a060cb9673170db2"
CURRENT_LEDGER="abd7de2f0eec89c0aa0e2c03661dd61671cc7b6e"
NORM_TREE="bdcd4107e5cf3e3f42ef74f3b4c70f5242146a29"
SEL_TREE="f5ae78f796d2ea3025ec4b5b0107a53e2d17b264"
SCOPE={"0001843309-26-000012":["0001843309",78,"310f3be84a86ad66846971da4fcad3f3c78203d0","a8eb1e97453240bca48ab5c242bd7e5c2eae216a","13F HOLDINGS REPORT"],"0001509508-26-000004":["0001509508",77,"c1448a9c68538eff1dcd37c28d177de93c2436ef","1772f5505ac1bee59f0a7c2c0edfed20fa812dc4","13F HOLDINGS REPORT"],"0002027449-26-000005":["0002027449",77,"b27cc17a3e307a8041eadf057fb63c07ff4b3f61","a9f6a9945a0dcbc9350a36b626c7b4c4f69366b2","13F HOLDINGS REPORT"],"0002085853-26-001335":["0002046147",69,"3744465f49ac24f599092b98ba63effae544a393","c5501b7fe3f18f0b3e3f62fd61e5cdc59443467c","13F HOLDINGS REPORT"],"0001726609-26-000008":["0001726609",65,"99e7b5497611f5a4362c51b6767a53a3117300cb","f5d2949878d960b5b837f11f5e186a70d6788d2c","13F HOLDINGS REPORT"],"0001928877-26-000010":["0001928877",64,"b3f569e596f05045c2fc57aae6e77336a4b58fcf","6d9e5bc297903bed7cdd43d3e83bc1f0f1d99178","13F HOLDINGS REPORT"],"0002053892-26-000005":["0002053892",62,"50361e49f4bebada383aff21f6aec453ce055610","889b4d38a509366a76fb802a938c37758b9dddb1","13F HOLDINGS REPORT"],"0002007613-26-000007":["0002007613",62,"f35e85487bd4d19d592542d09e6718d36e5eb295","3c2f2ce0382e1eda90fd37346e73105a98fca7a6","13F HOLDINGS REPORT"],"0002085853-26-001333":["0001943071",59,"b8f6aed68e61ff975b903053e535c3a4b4001201","3a5b46872ef5f274819005e5612e6b27ca8144be","13F COMBINATION REPORT"],"0001799006-26-000004":["0001799006",51,"f5423adcfa1c54930c3568a7e126aa1ecfcf5e0d","30f5f75f10710c1a90c917347a057546ecb50f02","13F HOLDINGS REPORT"],"0000929638-26-004067":["0001542927",42,"f45d89e408326fa3a12c3fefbd5577c60139f105","748bafa3db6aacd8a5497ce09463caebaa07131b","13F HOLDINGS REPORT"],"0001172661-26-004733":["0002031708",20,"2d4233d7a5dfd7c3f89255dd41e7e7970efc5603","59eef04ebd66894b9f2f32bc7ca0fbd0ed52a748","13F COMBINATION REPORT"],"0001213900-26-118416":["0001803169",4,"bc9877941b32d79a246c0e454597a6e26fe0385c","1896b5620a496bdfb1600641b664c00465793f53","13F HOLDINGS REPORT"],"0001104659-26-119432":["0001767432",3,"38b6f920dba12e4da454995989088dcb0240594a","eaefd1da2fa07c3479fd78bdd8b68f1939abd6c4","13F HOLDINGS REPORT"],"0002006397-26-000014":["0002006397",3,"442f8d1e464b706a5396f45b55f6cd026ef6176e","f1b44d008bf934dd8960a4f7455a2964fec2e3dc","13F HOLDINGS REPORT"],"0001999371-26-023758":["0002106200",1,"85f27516021e226dde0b9de2473aaae1a1909d86","067104ba5ad02f2281b2c90a1b57121bd1dbee7a","13F HOLDINGS REPORT"],"0001628280-26-068135":["0001963355",3279,"a9d9875778bde5b193621abc87ac804e2199c1b6","4ccfbb8834c2dc7f8578212e92a5b3b84c0737e3","13F HOLDINGS REPORT"],"0001812090-26-000005":["0001812090",2108,"08a3c288c8407a67767d4fcc3f8fd9df0b2ec838","d72fbfcdc50fd2f015a02168e134b0c6c6dbc6d4","13F HOLDINGS REPORT"],"0002109813-26-000005":["0002109813",1769,"d23dbb4b336cab8ff8132f8dbcbc095bfec93308","1d2816b3b4e63f8c0f78839874cec63cba109702","13F HOLDINGS REPORT"]}
SHARD="e33bbd764542ba2482fceb8b689bd3f18e19be503b47c092941a0cde90b8a390"
EXPECTED_COUNTS={"0001843309-26-000012":{"hold_zero_reference_not_valid_sequence":78},"0001509508-26-000004":{"hold_zero_reference_not_valid_sequence":77},"0002027449-26-000005":{"hold_zero_reference_not_valid_sequence":77},"0002085853-26-001335":{"hold_unresolved_filing_manager_scope":51,"hold_declared_reference_not_direct_attribution":18},"0001726609-26-000008":{"hold_unresolved_filing_manager_scope":45,"hold_declared_reference_not_direct_attribution":20},"0001928877-26-000010":{"hold_zero_reference_not_valid_sequence":64},"0002053892-26-000005":{"hold_zero_reference_not_valid_sequence":62},"0002007613-26-000007":{"hold_zero_reference_not_valid_sequence":62},"0002085853-26-001333":{"hold_partial_report_scope":59},"0001799006-26-000004":{"hold_zero_reference_not_valid_sequence":51},"0000929638-26-004067":{"hold_declared_reference_not_direct_attribution":31,"hold_unresolved_filing_manager_scope":11},"0001172661-26-004733":{"hold_partial_report_scope":20},"0001213900-26-118416":{"hold_declared_reference_not_direct_attribution":4},"0001104659-26-119432":{"hold_unresolved_filing_manager_scope":3},"0002006397-26-000014":{"hold_declared_reference_not_direct_attribution":3},"0001999371-26-023758":{"hold_declared_reference_not_direct_attribution":1},"0001628280-26-068135":{"clear_role_only":3279},"0001812090-26-000005":{"clear_role_only":2108},"0002109813-26-000005":{"clear_role_only":1769}}
REJECTED_RAW={"0001005354-26-000009":"manager_reference_literal"}
HELPERS={**p14.HELPERS,**p15.HELPERS,**prev.HELPERS, "prepare_ownership_current_september_role_witness_scope18.py":"d661367fd6e0fad4a3b7a66c691d6a31d70b0856", "prepare_ownership_current_september_clean_roles_scope17.py":"02fde5ce0204ff4a2ca919838602b782d8a96899",
 "prepare_ownership_current_september_manager_role_scope14.py":"54c5e93dd0e02a2bb8fe427775bcd351d38314f6",
 "prepare_ownership_current_september_invalid_manager_scope15.py":"42ccbd06600f609ee7e102309cd9a9cc088b07ab"}
HELPERS.update({"prepare_ownership_current_september_role_witness_scope19.py":"da7a903289c3db78b935f3f57097912167742a87", "prepare_ownership_current_september_amendment_overlap_scope13.py":"dde0cdcc683a20b9366760b762ffbe5c33ba2c17"})
HELPERS["prepare_ownership_current_september_role_witness_scope20.py"]="74111044013bb0c3dbd4852c2996f2df952dc7fb"
HELPERS["prepare_ownership_current_september_role_witness_scope21.py"]="99d2eeb53a9f7e8977a6a5b0aef7f352d9934633"
TUPLE_REJECT={"0001928877-26-000010":{3,4,10,32,36,39,54}}
ZERO={a for a,c in EXPECTED_COUNTS.items() if set(c)=={"hold_zero_reference_not_valid_sequence"}}

def assert_role_counts(accession, observed):
    need(dict(observed)==EXPECTED_COUNTS[accession] and sum(observed.values())==SCOPE[accession][1] and (all(k.startswith("hold_") for k in observed) or set(observed)=={"clear_role_only"}),"exact_role_disposition")

def strict(raw,r):
    a=r["accession"]
    if a in ZERO:
        with patch.object(p15,"SCOPE",{a:SCOPE[a][:4]+["invalid_zero_literal"]}),patch.object(p15,"INVALID_ACCESSION",a):
            meta,nodes=p15.strict_current_witness(raw,r)
    else:
        with patch.object(p14,"SCOPE",SCOPE):
            meta,nodes=p14.strict_current_witness(raw,r)
    # Independently compare reported scope and the role predicate's exact raw
    # literal, not normalized field omission. Holds are never auto-approved.
    report,declared,replayed=role.parse_original(raw,meta)
    need(report==SCOPE[a][4] and declared==meta["other_manager_roles"],"report_role_scope")
    need(len(replayed)==len(nodes),"role_ordinal_scope")
    observed=Counter(role.classify_role(source_verified=True,report_type=report,declarations=declared,raw_literals=role.direct_refs(n)) for n in replayed)
    assert_role_counts(a,observed)
    return meta,nodes

def hold_manifest(filings,evidence,evidence_path):
    # Shape matches #531's reader, but raw source review only. This is NOT
    # signed release input: current ledger and broader scope are unverified.
    need(len(filings)==18 and len(evidence)==7829,"manifest_scope")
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
        observed=Counter()
        for i in range(1,n+1):
            e=indexed.get((a,i))
            need(e is not None and e["normalized_sha256"]==f["normalized_sha256"],"manifest_evidence_scope")
            decision=role.role_join_disposition(e,e)
            need(decision==e["role_gate_status"] and (decision.startswith("hold_") or decision=="clear_role_only"),"manifest_evidence_scope")
            observed[decision]+=1
        assert_role_counts(a,observed)
        if "clear_role_only" not in observed:
            hold.append({"accession":a,"normalized_archive_sha256":f["normalized_sha256"],"source_rows":n})
    need(seen==set(SCOPE)-set(TUPLE_REJECT) and len(hold)==15 and sum(x["source_rows"] for x in hold)==673,"manifest_hold_denominator")
    return {"schema_version":1,"report_period":s.PERIOD,"archive_evidence_sha256":sha,
            "filings":hold,"review_only":True,"production_approved":False,"current_ledger_verified":False}
def current_ledger_check(path,context):
    # Owner's existing full ledger can be independently supplied in review.
    # Pin whole bytes before reading and never clear the canonical hold here.
    raw=path.read_bytes()
    need(b.git(raw)==CURRENT_LEDGER and len(raw)==17499264 and b.sha(raw)=="380b1088ce67334f88656fb84b7d5664e7530e8978d7908cf80ab4a67f87a13b","current_ledger_pin")
    j=b.parse(gzip.decompress(raw))
    with patch.multiple(s,SCOPE={k:v[:4] for k,v in SCOPE.items()},SHARD=SHARD):
        actual=s.scope_lineage(j)
    for a,r in actual.items():
        old=context[a]
        need(all(r[k]==old[k] for k in ("accession","cik","form","filing_date","sha256","raw_file","raw_bytes","archive_bytes","normalized_files","release_asset_sha256")),"current_lineage_conflict")
    return {"git_blob":CURRENT_LEDGER,"sha256":b.sha(raw),"verified_accessions":len(actual),"verified":True}

def manager_element_counts(raw):
    """Namespace-aware screening is not a substitute for strict row admission."""
    import re
    table=role.xml_document(raw,{b"INFORMATION TABLE",b"13F INFORMATION TABLE"})
    need(table.tag==role.TNS+"informationTable","namespace_table_scope")
    return (sum(n.tag==role.TNS+"otherManager" for n in table.iter()),len(re.findall(rb"<otherManager>",raw)))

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
                with patch.object(p14,"SCOPE",{a:sc}):
                    p14.strict_current_witness(raw,r)
            except ValueError as exc:
                need(str(exc)==expected,"rejection_reason_drift")
            else: raise ValueError("rejected_fixture_became_accepted")
            scoped,bare=manager_element_counts(raw)
            need(scoped==2029 and bare==0 and n==2029,"namespace_prescreen_rejection_drift")
            rejects.append({"namespace_scoped_manager_elements":scoped,"bare_regex_manager_matches":bare,"accession":a,"reporter_cik":r["cik"],"reported_table_rows_not_validated":n,"source_sha256":b.sha(raw),"compressed_member_sha256":b.sha(comp),"reason":expected,"canonical_eligible":False})
    return rejects

def build(inp,shards,out,current_ledger=None):
    need(not out.exists(),"immutable_output_exists")
    need(not set(SCOPE).intersection(set(s.SCOPE)|set(prev.SCOPE)|set(scope18.SCOPE)|set(scope19.SCOPE)|set(p14.SCOPE)|set(p15.SCOPE)|set(scope13.SCOPE)|set(scope20.SCOPE)|set(scope20.REJECTED_RAW)|set(scope21.SCOPE)|set(scope21.REJECTED_RAW)),"prior_scope_overlap")
    need(not set(REJECTED_RAW).intersection(set(SCOPE)|set(scope20.SCOPE)|set(scope20.REJECTED_RAW)|set(scope21.SCOPE)|set(scope21.REJECTED_RAW)), "rejection_scope_overlap")
    need(len(SCOPE)==19 and sum(v[1] for v in SCOPE.values())==7893,"retained_shard_bounded_scope")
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
    rows=[];fils=[];holds=[];evidence=[];pilots=[];groups=[];tuple_rejects=[];counts=Counter();reason=Counter();role_counts=Counter()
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
            observed=Counter()
            # Recheck every ordinal before allowing a filing into the output.
            # A stray literal whitespace difference is evidence, never a relaxed gate.
            mismatches=[]
            for i,(x,node,cache) in enumerate(zip(rr,nodes,no["holdings"]),1):
                need(x["ordinal"]==i,"ordinal_scope")
                need(not any(k.startswith(("cache_","unresolved_row:")) for k in x["holds"]),"source_tuple_reject")
                x["source_raw_tuple_validated"]=True
                try:
                    role.verify_tuple(node,x,cache)
                except ValueError as exc:
                    mismatches.append({"ordinal":i,"reason":str(exc),
                        "raw_cusip":role.literal(node,"cusip",role.TNS),"normalized_cusip":x["cusip_reported"],
                        "raw_class":role.literal(node,"titleOfClass",role.TNS),"normalized_class":x["class"],
                        "raw_ordinal_xml_sha256":x["raw_source_ordinal_xml_sha256"],
                        "normalized_ordinal_sha256":x["normalized_ordinal_sha256"]})
            if a in TUPLE_REJECT:
                need({e["ordinal"] for e in mismatches}==TUPLE_REJECT[a] and all(e["reason"]=="source_security_class" for e in mismatches),"tuple_rejection_drift")
                tuple_rejects.append({"accession":a,"source_sha256":meta["source_sha256"] if "source_sha256" in meta else b.sha(raw),
                    "compressed_member_sha256":b.sha(comp),"normalized_git_blob":np,"selected_git_blob":sp,
                    "reported_table_rows_excluded":n,"rejected_ordinals":mismatches,"canonical_eligible":False})
                continue
            need(not mismatches,"unexpected_tuple_rejection")
            for i,(x,node,cache) in enumerate(zip(rr,nodes,no["holdings"]),1):
                need(x["ordinal"]==i,"ordinal_scope")
                raw_ok=not any(k.startswith(("cache_","unresolved_row:")) for k in x["holds"])
                need(raw_ok,"source_tuple_reject")
                x["source_raw_tuple_validated"]=True
                try:
                    literal=role.verify_tuple(node,x,cache)
                except ValueError as exc:
                    raise ValueError(f"{a}:{i}:{exc}") from exc
                ev={"accession":a,"source_row":i,"normalized_sha256":x["normalized_sha256"],
                    "normalized_git_blob":np,"normalized_ordinal_sha256":x["normalized_ordinal_sha256"],
                    "raw_ordinal_xml_sha256":x["raw_source_ordinal_xml_sha256"],"source_sha256":x["source_sha256"],
                    "compressed_member_sha256":x["compressed_member_sha256"],"report_type":rep,"declarations":decl,
                    "raw_manager_literals":literal,"source_verified":True,"reporter_id":meta["reporter_id"],
                    "portfolio_date":meta["portfolio_date"],"official_filing_date":meta["public_filing_date"],"accepted_at":meta["accepted_at"],"canonical_eligible":False}
                status=role.role_join_disposition(ev,ev);need(status.startswith("hold_") or status=="clear_role_only","source_role_status");observed[status]+=1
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
            assert_role_counts(a,observed)
            fils.append(meta);groups.extend(dict(g,accession=a) for g in gg)
    need(len(rows)==len(holds)==len(evidence)==7829 and len(fils)==18,"source_denominator")
    need(len({(x["accession"],x["ordinal"]) for x in rows})==7829,"ordinal_unique")
    expected=Counter()
    for a,c in EXPECTED_COUNTS.items():
        if a not in TUPLE_REJECT:expected.update(c)
    need(role_counts==expected,"role_denominator")
    need(all(not x["canonical_eligible"] and all(x[key] is None for key in ("first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")) for x in rows),"no_inferred_dates")
    need(len(tuple_rejects)==1 and tuple_rejects[0]["reported_table_rows_excluded"]==64,"tuple_reject_conservation")
    rejects=raw_rejection_receipt(ledger,shard)
    out.mkdir()
    pins={}
    for name,data in [("filing_witnesses",fils),("source_rows",rows),("source_role_evidence",evidence),("held_ordinals",holds),("repeated_source_scopes",groups),
          ("issuer_pilot_diagnostic",sorted(pilots,key=lambda x:(x["security_id"],x["reporter_id"],x["source_row"]))),
          ("reporter_pilot_diagnostic",sorted(pilots,key=lambda x:(x["reporter_id"],x["security_id"],x["source_row"]))),
          ("older_scope_ledger",[context[a] for a in sorted(context)]),("raw_prescreen_rejections",rejects),("tuple_rejections",tuple_rejects)]:
        pins[name]=portable_jsonl(out/(name+".jsonl.gz"),data)
    manifest=hold_manifest(fils,evidence,out/"source_role_evidence.jsonl.gz")
    need(manifest["archive_evidence_sha256"]==pins["source_role_evidence"]["sha256"],"manifest_evidence_pin")
    mp=out/"review_only_role_hold_manifest.json";mp.write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")
    receipt={"status":"private_source_only_nonproduction_role_witness","main":MAIN,"parent":PARENT,"registry":REGISTRY,
       "lease_comments":[8153530606,8153530999],"source_shard_sha256":SHARD,"older_ledger_pin":s.LEDGER,
       "current_ledger_expected":CURRENT_LEDGER,"current_ledger_verified":current["verified"],"current_ledger_readback":current,"normalized_tree":NORM_TREE,"selected_tree":SEL_TREE,
       "filing_witnesses":fils,"counts":dict(counts),"role_dispositions":dict(role_counts),"hold_reasons":dict(reason),"output_pins":pins,
       "review_only_manifest_sha256":b.file_sha(mp),"review_only_manifest_source_rows":673,"helper_pins":HELPERS,
       "raw_prescreen_rejected_filings":len(rejects),"raw_prescreen_reported_rows_not_validated":sum(r["reported_table_rows_not_validated"] for r in rejects),"source_tuple_rejects":sum(len(x["rejected_ordinals"]) for x in tuple_rejects),"source_tuple_excluded_filings":len(tuple_rejects),"source_tuple_excluded_rows":sum(x["reported_table_rows_excluded"] for x in tuple_rejects),"canonical_admitted":0,"approved_market_denominator":None,"all_held_pending_current_lineage_identity_overlap":7829}
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n");return receipt
if __name__=="__main__":
    c=argparse.ArgumentParser(description=__doc__)
    for k in ("input","shards","output"):c.add_argument("--"+k,type=Path,required=True)
    c.add_argument("--current-ledger",type=Path)
    a=c.parse_args();r=build(a.input,a.shards,a.output,a.current_ledger);print(json.dumps({k:r[k] for k in ("counts","role_dispositions","source_tuple_rejects","canonical_admitted")},sort_keys=True))

