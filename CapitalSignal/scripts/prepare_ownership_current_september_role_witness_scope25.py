#!/usr/bin/env python3
"""Private source-backed current September 13F candidates from a pinned screen.
Strict source/selected tuple acceptance only; no production, role attribution,
current-ledger completion, identity admission or inferred position clocks.
"""
import argparse, collections, gzip, hashlib, json, tarfile
from pathlib import Path
from unittest.mock import patch
import prepare_ownership_current_september_role_witness_scope24 as prior24
import prepare_ownership_current_september_role_witness_scope23 as prev

s,b,role,need,p14=prev.s,prev.b,prev.role,prev.need,prev.p14
MAIN="4dd88412f9e18ba1d2eea6f5b8c5b2d981308f24"
PARENT="f1d888b4bac5697e3348872cdc6eac3e3b939810"
REGISTRY="3a2413b70630d63d7a0e5d320476b12a72cb7a5d"
CURRENT_LEDGER="3f5cc9ec4d04760f262efbed0cfc762dda33b612"
NORM_TREE="506d97d87fa9d26cd7e72b6c190b8b3179f37dda"
SEL_TREE="f5ae78f796d2ea3025ec4b5b0107a53e2d17b264"
SHARD=prev.SHARD
LEASE=[8158604527,8158604946]
SCOPE={"0001544599-26-000008":["0001544599",669,"09a6b021d3f33beff062a5e8d0dde7916c49c0e2","aa15bb4698ea99d17680aa2059677444f5f12c45","13F HOLDINGS REPORT"],"0001420506-26-002388":["0002044208",644,"4abc584b25357dd595c0edbf1ac53b3ddef4d3a5","a6a63064bf4c639254d562e49b04902ffb83d19d","13F HOLDINGS REPORT"],"0001601539-26-000010":["0001601539",671,"92b57aba316918d2fad957956cbe803a7e480ee3","09608fa4f8b8d2c4eb1500a946a076ef7c27722a","13F HOLDINGS REPORT"],"0001398344-26-018978":["0001803519",638,"0728837b5331f54c6dba1524c8821700c5341532","913f171384ff2b3d2992c13e9ae003a6594cdf7d","13F HOLDINGS REPORT"],"0001784235-26-000006":["0001784235",617,"9730589002763bb48eb14138c0e7ad4e42e6995f","42f7710d20f650983e15532118980cf3a73aee69","13F HOLDINGS REPORT"],"0001172661-26-004739":["0001797678",628,"6e2d069908a87bd91f84c29dfba97d0af412f7c5","3889c379cba08f285b41bb05dcad1adaf2cc8b49","13F HOLDINGS REPORT"],"0001193125-26-435555":["0001277303",607,"779259beae0e3b5e1a6d58544af2ef7cb11b8555","e0bf9394490550565aabf751d1384a6f4a4708ae","13F HOLDINGS REPORT"],"0001056859-26-000011":["0001056859",582,"197308a5bf464ef6bf5e553baacd3870506976ce","8f654160d0e4489af65d1cb6939e198aeef6b528","13F HOLDINGS REPORT"],"0001018674-26-000006":["0001018674",523,"28e2a115b653fd2f960dae031eb66474b60cc825","02c7c732781973c8cb8558fefa6f32ea6ef0052d","13F HOLDINGS REPORT"],"0001621915-26-000005":["0001621915",478,"ebe3ea3544509ded7fdb0751c675537355f35846","ade84aeedd7b529a32745a1a3185d7546197ef47","13F HOLDINGS REPORT"],"0001697953-26-000007":["0001697953",516,"dd3710cb18c6547f2d954fe40025d307a541612f","3d1da1a354faedd96367f242a561fe7319c8705c","13F HOLDINGS REPORT"],"0001172661-26-004738":["0001704404",519,"151863265169bfbe51e0d854199f71895954c162","6b2c655fd52003b5498bfc45ce5df4229513a7b5","13F HOLDINGS REPORT"],"0001812792-26-000013":["0001812792",475,"f4e6c818124f59a8f8c4fdb8194db110aa00cb7c","3f8c6c4c6905a1fc08308dae406cb28a0679fe44","13F HOLDINGS REPORT"],"0001799544-26-000005":["0001799544",457,"68cb1884f094e49e9e35895c271af462a047cbea","ee3bb56f9a3a8207f6040cad8c4abd06c6fb9742","13F HOLDINGS REPORT"],"0001725547-26-000368":["0001800465",463,"b67820538de4f831a8921fb03be90e688d673758","ee8925e4577aa47b69b553ea9a37d576e3cbfbef","13F HOLDINGS REPORT"],"0001849561-26-000005":["0001849561",406,"e1d516b4075514e4bede67b1648da5eb3250edf7","753f85fb04e462ad6bbed0e6ffc8098298f7ed85","13F HOLDINGS REPORT"],"0001845998-26-000006":["0001845998",449,"e863226551a72c495296e52f5e9d5e660095293c","06b049f086abb642061b9c29c2997a7eec49d341","13F HOLDINGS REPORT"],"0000905729-26-000171":["0001599084",374,"ed7d346e3128172284da9206e760d8cea81b1614","c39685b4a7a7bd2a2e149c9e501f233d0857a02b","13F HOLDINGS REPORT"],"0001771605-26-000005":["0001771605",372,"5877a3db8f5da4b17dc34727a1726f2158a7e551","a03152fe6bcb256402636a51bafe2fb077b13396","13F HOLDINGS REPORT"],"0001731732-26-000006":["0001731732",327,"9f38fa8fd1f028ca45fbd8fe2926b7db6cdccc70","85ffe5b352cb0d71c8a90b738a4c9b21661277fa","13F HOLDINGS REPORT"],"0002019946-26-000006":["0002019946",365,"26f430373044e0e2a548a7ef40183b99c1cd7920","8d06c7b3d47c426c5c56077ad1519446a6d6b998","13F HOLDINGS REPORT"],"0001944755-26-000005":["0001944755",272,"39001dcb562cdb5ffbcf0d859f7d2db399c59134","513db428d73eede14e81f353cc0a2d7d11a300b7","13F HOLDINGS REPORT"],"0000897069-26-001874":["0001145255",287,"9ee51b19c5a26083119fe6030759133a739d20f9","9c8c9e48e29452f0a146762711b5757a1b4f582d","13F HOLDINGS REPORT"],"0001009254-26-000006":["0001009254",282,"366f390e9855f7c8b27bebb99d8445fbe23daa13","4b5046070fc7e4c1a0c5dd7b261752531353d534","13F HOLDINGS REPORT"]}
SCREEN_SHA="5eb4975e93daa271d0efaf138abe7a6362ab790d0255a04ca16f57d0b8ccc647"
HELPERS={**prior24.HELPERS,"prepare_ownership_current_september_role_witness_scope24.py":"8a41ff6ed3ad76925fa97f3f3f7edc09fc3db996"}
REPORTED=sum(v[1] for v in SCOPE.values())
HOLD="current_ledger_and_canonical_overlap_not_verified"

def screen_scope(path, ledger):
    need(b.file_sha(path)==SCREEN_SHA,"prior_screen_pin")
    rr=[b.parse(x) for x in gzip.decompress(path.read_bytes()).splitlines()]
    need(len(rr)==len({x["accession"] for x in rr})==220,"prior_screen_roster")
    clear=[x for x in rr if x["screen"]=="clear_screen_only"]
    need(len(clear)==195 and sum(x["reported_rows"] for x in clear)==42576,"screen_denominator")
    remaining=[x for x in clear if x["accession"] not in prior24.SCOPE]
    need(len(remaining)==183 and sum(x["reported_rows"] for x in remaining)==27487,"remaining_prior_denominator")
    idx=collections.defaultdict(list)
    for a,v in ledger.items():
        if v.get("form","").startswith("13F") and v.get("filing_date","")>=s.PERIOD:
            idx[v.get("cik")].append(a)
    eligible=[x for x in remaining if idx[x["cik"]]==[x["accession"]]]
    need(len(eligible)==181,"older_ledger_unique_candidate_denominator")
    need(set(SCOPE)=={x["accession"] for x in sorted(eligible,key=lambda x:(-x["reported_rows"],x["accession"]))[:24]},"scope_not_exact_top24")
    prior=set().union(*(set(k.SCOPE)|set(getattr(k,"REJECTED_RAW",{})) for k in prev.MODS),set(prev.SCOPE),set(prev.REJECTS))
    need(not set(SCOPE)&(prior|set(prior24.SCOPE)),"prior_scope_overlap")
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
    ledger=b.ledger(inp/"last-readable-ledger.gz",s.LEDGER)
    chosen=screen_scope(inp/"namespace_screen.jsonl.gz",ledger)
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
      "source_shard_sha256":SHARD,"prior_screen_sha256":SCREEN_SHA,"older_ledger_pin":s.LEDGER,"current_ledger_expected":CURRENT_LEDGER,"current_ledger_expected_bytes":17538036,
      "current_ledger_verified":False,"normalized_tree":NORM_TREE,"selected_tree":SEL_TREE,"prior_screen_clear_filings":183,"prior_screen_clear_reported_rows":27487,"prior_unique_older_ledger_candidates":181,
      "scoped_filings":len(SCOPE),"reported_rows":REPORTED,"remaining_screen_only_filings":183-len(SCOPE),"remaining_screen_only_reported_rows":27487-REPORTED,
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
