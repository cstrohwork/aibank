#!/usr/bin/env python3
"""Private retained-archive namespace risk census and whole-filing 13F holds.

No inference from a screening pass, no role attribution or admission, no acquisition.
"""
import argparse, collections, gzip, hashlib, json, re, tarfile
from pathlib import Path
from unittest.mock import patch
import prepare_ownership_current_september_role_witness_scope22 as prev

s,b,role,need=prev.s,prev.b,prev.role,prev.need
p14,p15=prev.p14,prev.p15
MAIN="c2118ce4898d5036c9ebc77679558c722135f819"
REGISTRY="ba4f157c33d0f8708205bbf1a060cb9673170db2"
PARENT="026ba1c6718395b93496ed65ee8c23c6638347a4"
CURRENT_LEDGER="3319130d02e5af11ba4c50b8486a4a2800e7003a"
NORM_TREE=prev.NORM_TREE
SEL_TREE=prev.SEL_TREE
SHARD=prev.SHARD
LEASE=[8155218491,8155218918]
SCOPE={"0002081278-26-000007":["0002081278",439,"e3547802433ddc5cc336ba1c51eeb3ce317f04a8","bb9c01a474fe5df2374552d0d5781b3e4c0170fd","13F HOLDINGS REPORT"],"0002112951-26-000005":["0002112951",33,"26d2505a49b7486849f71f053f29554fca0f3671","2480e839a877a7ed91d3e07645d9a71d4423df59","13F HOLDINGS REPORT"],"0001102256-26-000005":["0001102256",351,"e78f2e5ba21a2f9ac9a61b6e11cd34627d93e6df","087c64572f1aea27d216718722015dff70a32422","13F HOLDINGS REPORT"],"0001956244-26-000006":["0001956244",31,"4e86871620284a9da349fc804d0fe3178fb1e382","1a58ce1575ded6cf2cb484deaaedefcd62d95d35","13F HOLDINGS REPORT"],"0001973259-26-000005":["0001973259",1155,"6cd07cc67f04b227f2e4efd36f407935b2629f0a","c52c28d7aad565b0867f28b6c0cc30d91ad71e98","13F HOLDINGS REPORT"]}
EXPECTED_COUNTS={a:{"hold_zero_reference_not_valid_sequence":v[1]} for a,v in SCOPE.items()}
REJECTS={
 "0001666736-26-000011":("manager_reference_literal",403,403,403,0),
 "0001668256-26-000008":("manager_reference_undeclared_or_repeated",184,184,22,0),
 "0001420506-26-002383":("manager_reference_literal",925,925,925,925),
 "0001575677-26-000011":("manager_reference_literal",97,97,97,0),
 "0001602905-26-000009":("manager_reference_literal",425,425,425,0),
 "0001689144-26-000004":("manager_reference_literal",328,328,297,0),
 "0001831132-26-000008":("manager_reference_literal",22,22,22,0),
 "0001994495-26-000006":("manager_reference_literal",126,126,126,0),
 "0001600403-26-000005":("cover_count_value",230,229,0,0),
 "0001339270-26-000005":("cover_count_value",0,1,0,0),
 "0001767151-26-000005":("cover_count_value",314,313,0,0),
 "0001836021-26-000005":("cover_count_value",0,1,0,0),
}
ROSTERS=((298,"08b5279ac9ba99fc9cc04d286f108c0e242fac964fc612800e957af4d63f79e3"),
 (78,"d9c202bc8da343d3fd1af78de47d4d9ce7a005ed7f5db59f82787f42f902df4f"),
 (220,"d84caebac97620783d1fc938c1ad43856be8ce2f042b763af3b4e4c540c48d6c"))
HELPERS={**prev.HELPERS,"prepare_ownership_current_september_role_witness_scope22.py":"8cbafc48a2bc5072f3f2584e4d5cb23612125ac3"}
MODS=(prev,prev.s,prev.prev,prev.scope13,prev.scope18,prev.scope19,prev.scope20,prev.scope21,p14,p15)
def scope_rosters(ledger):
    all_a={r["accession"] for r in ledger.values() if r.get("release_asset_sha256")==SHARD and r.get("form")=="13F-HR"}
    prior=set().union(*(set(k.SCOPE)|set(getattr(k,"REJECTED_RAW",{})) for k in MODS))
    seen=all_a&prior;remaining=all_a-prior
    def pin(xs):return len(xs),hashlib.sha256(("\n".join(sorted(xs))+"\n").encode()).hexdigest()
    need(tuple(map(pin,(all_a,seen,remaining)))==ROSTERS,"exact_shard_roster")
    need(not set(SCOPE)&set(REJECTS) and set(SCOPE)|set(REJECTS)<=remaining,"previous_or_duplicate_scope")
    return sorted(remaining)

def read_raw(t,names,r):
    need(r["release_asset_sha256"]==SHARD and r["form"]=="13F-HR","raw_scope")
    member=t.getmember(r["raw_file"])
    need(member.isfile() and names[member.name]==1 and member.size==r["archive_bytes"] and r["raw_bytes"]<=100_000_000,"raw_member")
    comp=t.extractfile(member).read();raw=gzip.decompress(comp)
    need(len(comp)==member.size and len(raw)==r["raw_bytes"] and b.sha(raw)==r["sha256"],"raw_sha")
    return raw,comp

def screen_raw(raw):
    header=raw.split(b"<DOCUMENT>",1)[0]
    dates=re.findall(rb"^CONFORMED PERIOD OF REPORT:[ \t]*(\d{8})\r?$",header,re.M)
    if dates!=[b"20260930"]:
        return dict(screen="other_or_missing_period",literal_periods=[v.decode() for v in dates])
    primary=role.xml_document(raw,{b"13F-HR"});body=role.only(primary,"formData")
    cover=role.only(body,"coverPage");summary=role.only(body,"summaryPage")
    report=role.literal(cover,"reportType")
    tab=role.xml_document(raw,{b"INFORMATION TABLE",b"INFORMATION TABLE/A"})
    need(tab.tag==role.TNS+"informationTable","table_namespace")
    literal=collections.Counter(str(x.text) for x in tab.iter() if x.tag==role.TNS+"otherManager")
    refs=sum(x.tag.rsplit("}",1)[-1].lower()=="othermanager" for x in tab.iter())
    ns=sum(literal.values());bare=len(re.findall(rb"<otherManager>",raw))
    included=int(role.literal(summary,"otherIncludedManagersCount"));reported=int(role.literal(summary,"tableEntryTotal"))
    status=("reported_count_mismatch" if reported!=len(tab) else
            "role_risk" if refs or report!="13F HOLDINGS REPORT" or included else "clear_screen_only")
    return dict(screen=status,literal_periods=["20260930"],report_type=report,reported_rows=reported,table_direct_rows=len(tab),
        namespaced_manager_elements=ns,local_name_manager_elements=refs,bare_regex_matches=bare,
        declared_included_managers=included,manager_literal_counts=dict(literal))

def census(ledger,t,names):
    rows=[];rejects=[]
    for a in scope_rosters(ledger):
        r=ledger[a];raw,comp=read_raw(t,names,r)
        d=screen_raw(raw);d.update(accession=a,cik=r["cik"],source_sha256=b.sha(raw),compressed_member_sha256=b.sha(comp),
                    raw_bytes=len(raw),compressed_bytes=len(comp),canonical_eligible=False)
        if a in REJECTS:
            expected,n,actual,ns,bare=REJECTS[a]
            need((d["reported_rows"],d["table_direct_rows"],d["namespaced_manager_elements"],d["bare_regex_matches"])==(n,actual,ns,bare),"rejection_source_screen_drift")
            try:
                with patch.object(p14,"SCOPE",{a:[r["cik"],n,"","",d["report_type"]]}):p14.strict_current_witness(raw,r)
            except ValueError as exc:need(str(exc)==expected,"strict_raw_rejection_drift")
            else:raise ValueError("strict_raw_rejection_became_accepted")
            rejects.append({**d,"reason":expected,"reported_table_rows_not_validated":n})
        elif a in SCOPE:
            need(d["screen"]=="role_risk" and d["manager_literal_counts"]=={"0":SCOPE[a][1]},"zero_reference_drift")
        else:
            need(d["screen"] in ("clear_screen_only","other_or_missing_period"),"unexpected_new_risk")
        rows.append(d)
    counts=collections.Counter(x["screen"] for x in rows)
    need(counts=={"clear_screen_only":195,"role_risk":13,"reported_count_mismatch":4,"other_or_missing_period":8},"screen_conservation")
    need(len(rejects)==12 and len(rows)==220,"screen_denominator")
    return rows,rejects

def strict(raw,r):
    with patch.multiple(prev,SCOPE=SCOPE,ZERO=set(SCOPE),EXPECTED_COUNTS=EXPECTED_COUNTS):
        return prev.strict(raw,r)

def verify_filing(a,r,raw,comp,norm,selected,catalog):
    cik,n,np,sp,_=SCOPE[a]
    no=b.parse(gzip.decompress(norm));s.verify_snapshot(no,b.parse(selected));need(len(no["holdings"])==n,"source_row_count")
    meta,rr,gg=b.make_filing(r,raw,comp,norm,np)
    need(meta["reporter_id"]=="cik:"+cik and len(rr)==n,"exact_reporter_rows")
    meta.update(selected_git_blob=sp,selected_sha256=b.sha(selected),current_lineage_verified=False)
    rep,decl,nodes=role.parse_original(raw,meta)
    rows=[];evidence=[];holds=[];pilots=[];mismatches=[]
    for i,(x,node,cache) in enumerate(zip(rr,nodes,no["holdings"]),1):
        need(x["ordinal"]==i,"ordinal_scope")
        try:
            need(not any(k.startswith(("cache_","unresolved_row:")) for k in x["holds"]),"source_tuple_reject")
            x["source_raw_tuple_validated"]=True
            literal=role.verify_tuple(node,x,cache)
        except ValueError as exc:
            mismatches.append({"ordinal":i,"reason":str(exc),"raw_cusip":role.literal(node,"cusip",role.TNS),"normalized_cusip":x["cusip_reported"],
              "raw_class":role.literal(node,"titleOfClass",role.TNS),"normalized_class":x["class"],"raw_ordinal_xml_sha256":x["raw_source_ordinal_xml_sha256"],"normalized_ordinal_sha256":x["normalized_ordinal_sha256"]})
            continue
        ev={"accession":a,"source_row":i,"normalized_sha256":x["normalized_sha256"],"normalized_git_blob":np,
            "normalized_ordinal_sha256":x["normalized_ordinal_sha256"],"raw_ordinal_xml_sha256":x["raw_source_ordinal_xml_sha256"],
            "source_sha256":x["source_sha256"],"compressed_member_sha256":x["compressed_member_sha256"],"report_type":rep,
            "declarations":decl,"raw_manager_literals":literal,"source_verified":True,"reporter_id":meta["reporter_id"],
            "portfolio_date":meta["portfolio_date"],"official_filing_date":meta["public_filing_date"],"accepted_at":meta["accepted_at"],"canonical_eligible":False}
        status=role.role_join_disposition(ev,ev);need(status=="hold_zero_reference_not_valid_sequence","zero_reference_role_hold")
        ev["role_gate_status"]=status;evidence.append(ev)
        reasons=set(s.disposition(x,catalog));reasons.update((status,"current_ledger_and_canonical_overlap_not_verified"))
        x.update(role_disposition=status,admission_holds=sorted(reasons),canonical_eligible=False,first_public_disclosure=None,
                 latest_position_specific_update=None,position_event=None,effective_date=None,trade_date=None)
        rows.append(x);holds.append({"accession":a,"source_row":i,"normalized_sha256":x["normalized_sha256"],"holds":sorted(reasons),"canonical_eligible":False})
        if x.get("security_id_candidate") in s.PILOTS:
            y=s.projection(x,meta,catalog);y.update(first_public_disclosure_candidate=None,first_public_disclosure_basis="unverified_current_lineage",
                 position_event_candidate=None,admission_holds=sorted(reasons),role_disposition=status,source_witness_class_clear=False)
            pilots.append(y)
    # Preserve every literal mismatch as a separate whole-filing quarantine.
    if mismatches:
        return {"tuple_rejection":{"accession":a,"source_sha256":b.sha(raw),"compressed_member_sha256":b.sha(comp),
                  "normalized_git_blob":np,"selected_git_blob":sp,"reported_table_rows_excluded":n,"rejected_ordinals":mismatches,"canonical_eligible":False}}
    need(len(rows)==n==len(evidence)==len(holds),"filing_scope")
    return dict(meta=meta,rows=rows,evidence=evidence,holds=holds,pilots=pilots,groups=[dict(g,accession=a) for g in gg])

def build(inp,shards,out):
    need(not out.exists(),"immutable_output_exists")
    for f,sha in HELPERS.items():need(b.git((Path(__file__).parent/f).read_bytes())==sha,"helper_pin:"+f)
    ledger=b.ledger(inp/"last-readable-ledger.gz",s.LEDGER)
    with patch.multiple(s,SCOPE={k:v[:4] for k,v in SCOPE.items()},SHARD=SHARD):context=s.scope_lineage(ledger)
    c=b.parse(gzip.decompress(s.exact(inp/"catalog.json.gz",s.CATALOG)));catalog={x[1]:x for x in c if x[0]=="security"}
    need(len(catalog)==sum(x[0]=="security" for x in c) and all(catalog[k][-1]==v for k,v in s.PILOTS.items()),"catalog")
    s.exact(inp/"market-manifest.json",s.MARKET_MANIFEST)
    shard=shards/(SHARD+".tar");need(b.file_sha(shard)==SHARD,"shard_pin")
    rows=[];fils=[];holds=[];evidence=[];pilots=[];groups=[];tuple_rejects=[]
    with tarfile.open(shard,"r:") as t,patch.multiple(b,SHARD=SHARD,originals=strict,apply_holds=s.p82.scoped_holds):
        names=collections.Counter(x.name for x in t.getmembers())
        screened,rejected=census(ledger,t,names)
        for a,(cik,n,np,sp,report) in sorted(SCOPE.items()):
            r=context[a];raw,comp=read_raw(t,names,r)
            norm=s.exact(inp/"13f"/(a+".json.gz"),np);sel=s.exact(inp/"selected"/(cik+"-"+s.PERIOD+".json"),sp)
            v=verify_filing(a,r,raw,comp,norm,sel,catalog)
            if "tuple_rejection" in v:tuple_rejects.append(v["tuple_rejection"]);continue
            fils.append(v["meta"]);rows.extend(v["rows"]);holds.extend(v["holds"]);evidence.extend(v["evidence"]);pilots.extend(v["pilots"]);groups.extend(v["groups"])
    expected_tuple_rejections={"0001102256-26-000005":(351,178),"0001956244-26-000006":(31,19)}
    need({x["accession"]:(x["reported_table_rows_excluded"],x["rejected_ordinals"][0]["ordinal"]) for x in tuple_rejects}==expected_tuple_rejections and all(len(x["rejected_ordinals"])==1 and x["rejected_ordinals"][0]["reason"]=="source_security_class" for x in tuple_rejects),"literal_quarantine_drift")
    excluded=sum(x["reported_table_rows_excluded"] for x in tuple_rejects)
    need(len(rows)==len(holds)==len(evidence)==2009-excluded and len(fils)+len(tuple_rejects)==5,"source_denominator")
    need(len({(x["accession"],x["ordinal"]) for x in rows})==len(rows),"ordinal_unique")
    need(all(not x["canonical_eligible"] and all(x[k] is None for k in ("first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")) for x in rows),"no_inferred_dates")
    out.mkdir();pins={}
    for name,data in [("namespace_screen",screened),("raw_prescreen_rejections",rejected),("tuple_rejections",tuple_rejects),
          ("filing_witnesses",fils),("source_rows",rows),("source_role_evidence",evidence),("held_ordinals",holds),("repeated_source_scopes",groups),
          ("issuer_pilot_diagnostic",sorted(pilots,key=lambda x:(x["security_id"],x["reporter_id"],x["source_row"]))),
          ("reporter_pilot_diagnostic",sorted(pilots,key=lambda x:(x["reporter_id"],x["security_id"],x["source_row"]))),
          ("older_scope_ledger",[context[a] for a in sorted(context)])]:
        pins[name]=prev.portable_jsonl(out/(name+".jsonl.gz"),data)
    manifest={"schema_version":1,"report_period":s.PERIOD,"archive_evidence_sha256":pins["source_role_evidence"]["sha256"],
          "filings":[{"accession":f["accession"],"normalized_archive_sha256":f["normalized_sha256"],"source_rows":f["source_position_count"]} for f in fils],
          "review_only":True,"production_approved":False,"current_ledger_verified":False}
    need(sum(x["source_rows"] for x in manifest["filings"])==len(evidence) and all(x["role_gate_status"]=="hold_zero_reference_not_valid_sequence" for x in evidence),"hold_manifest_scope")
    mp=out/"review_only_role_hold_manifest.json";mp.write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")
    risk=[x for x in screened if x["screen"]=="role_risk"]
    missed=[x for x in risk if x["namespaced_manager_elements"]>0 and x["bare_regex_matches"]==0]
    receipt={"status":"private_source_only_nonproduction_role_witness","main":MAIN,"parent":PARENT,"registry":REGISTRY,
      "lease_comments":LEASE,"source_shard_sha256":SHARD,"older_ledger_pin":s.LEDGER,"current_ledger_expected":CURRENT_LEDGER,
      "current_ledger_verified":False,"normalized_tree":NORM_TREE,"selected_tree":SEL_TREE,"roster_pins":ROSTERS,
      "screen_counts":dict(collections.Counter(x["screen"] for x in screened)),"namespaced_bare_regex_missed_filings":len(missed),
      "namespaced_bare_regex_missed_elements":sum(x["namespaced_manager_elements"] for x in missed),
      "screen_clear_reported_rows_not_validated":sum(x["reported_rows"] for x in screened if x["screen"]=="clear_screen_only"),
      "filing_witnesses":fils,"validated_tuples":len(rows),"canonical_admitted":0,"role_held":len(evidence),
      "raw_prescreen_rejected_filings":len(rejected),"raw_prescreen_reported_rows_not_validated":sum(x["reported_table_rows_not_validated"] for x in rejected),
      "raw_prescreen_actual_table_rows_not_validated":sum(x["table_direct_rows"] for x in rejected),
      "source_tuple_rejects":sum(len(x["rejected_ordinals"]) for x in tuple_rejects),"source_tuple_excluded_rows":excluded,
      "source_tuple_excluded_filings":len(tuple_rejects),"reciprocal_pilot_rows":len(pilots),
      "hold_reasons":dict(collections.Counter(h for x in holds for h in x["holds"])),"output_pins":pins,
      "review_only_manifest_sha256":b.file_sha(mp),"review_only_manifest_source_rows":len(evidence),"helper_pins":HELPERS,
      "approved_market_denominator":None,"all_held_pending_current_lineage_identity_overlap":len(rows)}
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    return receipt

if __name__=="__main__":
    c=argparse.ArgumentParser(description=__doc__)
    for k in ("input","shards","output"):c.add_argument("--"+k,type=Path,required=True)
    a=c.parse_args();r=build(a.input,a.shards,a.output);print(json.dumps({k:r[k] for k in ("screen_counts","validated_tuples","role_held","source_tuple_rejects","source_tuple_excluded_rows","raw_prescreen_reported_rows_not_validated","namespaced_bare_regex_missed_filings","namespaced_bare_regex_missed_elements","canonical_admitted")},sort_keys=True))
