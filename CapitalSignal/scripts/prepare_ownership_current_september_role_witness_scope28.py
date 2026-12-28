#!/usr/bin/env python3
"""Private source-backed current September 13F candidates from a pinned screen.
Strict source/selected tuple acceptance only; no production, role attribution,
current-ledger completion, identity admission or inferred position clocks.
"""
import argparse, collections, gzip, hashlib, json, tarfile
from pathlib import Path
from unittest.mock import patch
import prepare_ownership_current_september_role_witness_scope27 as prior27
import prepare_ownership_current_september_role_witness_scope26 as prior26
import prepare_ownership_current_september_role_witness_scope25 as prior25
import prepare_ownership_current_september_role_witness_scope24 as prior24
import prepare_ownership_current_september_role_witness_scope23 as prev

s,b,role,need,p14=prev.s,prev.b,prev.role,prev.need,prev.p14
MAIN="5c823dc498004ea27e63e257e9412877e104c3d3"
PARENT="718cc96373c8e0bc17653ddab758b812ad705ef5"
REGISTRY="ad9d4f1f23d3f63d9551673d9445df277896fbcf"
CURRENT_LEDGER="1b296d0685acd8d63501530ef155374c2bd7df32"
NORM_TREE="506d97d87fa9d26cd7e72b6c190b8b3179f37dda"
SEL_TREE="f5ae78f796d2ea3025ec4b5b0107a53e2d17b264"
SHARD=prev.SHARD
LEASE=[8163225366,8163225716]
SCOPE={"0001904664-26-000005":["0001904664",47,"bc90c0eee1a2a34425c1d6860225f1ad91640516","dffc9883223a7ce24cd32fea23ad9204fdfdce33","13F HOLDINGS REPORT"],"0002085853-26-001327":["0002013788",54,"a3ba5b912ff9319833c131b3443302a6dde2420c","ac508de709e4c7cd8ecdf98b3f268c0b976204c5","13F HOLDINGS REPORT"],"0001999144-26-000005":["0001999144",47,"5c3439ff1af2acd61434570d47e712e29d19b1e1","c105bf53b035cc92333f145a2a4129e608533f07","13F HOLDINGS REPORT"],"0001104659-26-119287":["0001692820",50,"67246440697d539e11dae3c2b938e10bd33f9ec1","2df689e33fdadc9f54915d1ac5d06adf31dd24ea","13F HOLDINGS REPORT"],"0001906719-26-000011":["0001906719",52,"5740ac2854fc1f601a74f3bc36e1f9dcaadd6b95","76bc998a3e8186d05acccbcbedf617fa666c5c33","13F HOLDINGS REPORT"],"0002123857-26-000006":["0002123857",47,"596bff49500c9ce43afe0f039d31e337a599a3e5","f2a48f9e4391f5317ac72af29c88ba7c809de6eb","13F HOLDINGS REPORT"],"0002042930-26-000007":["0002042930",46,"7853b61448d7d1b9d494b25cbcd003344810e35c","048c60616c4900e073128df82d81070cfa7770c4","13F HOLDINGS REPORT"],"0002110914-26-000004":["0002110914",47,"ee05b91fe3cb97942f44e53b0e2b4c914007074c","a2d76dec0778c0e4be7915de4057c28af232e81a","13F HOLDINGS REPORT"],"0001716983-26-000005":["0001716983",45,"e8cd0019e2f8190f6589cfd90669a3a73b70779d","1ccae94df28431f720fe4feee5f70921749b3ec1","13F HOLDINGS REPORT"],"0001780365-26-000006":["0001780365",44,"8bb6bfdd8f9dbe664d148554752b43ca2675554a","5890b5b192cf7b9184d6c0944c8043b2c935dabe","13F HOLDINGS REPORT"],"0001566531-26-000002":["0001566531",39,"d0bb096da072088bb525deb02b92d7d134203ff5","0385312141226f2aaeddaf44483e02fc38b77c23","13F HOLDINGS REPORT"],"0001666582-26-000005":["0001666582",37,"1f6354c1ab52fed4c286b1ec93419c05abcf9bfd","c3749439b2f6acfac09f4276a7a65284985f05ed","13F HOLDINGS REPORT"],"0001695959-26-000004":["0001695959",38,"171a332e52003e0bb1ca2b598e0caab7a18cc8c0","f63f8539ba602b51ad4cf3e9829c0b8c790d874c","13F HOLDINGS REPORT"],"0001214659-26-013324":["0002057078",43,"1388d1a9073db67856b76cf1663a8dc11b07de48","0e2dc586bb5c330c9e2180d47f87132d71c08cb2","13F HOLDINGS REPORT"],"0001860790-26-000006":["0001860790",43,"849e5ce856c32f67360650cdc938eab8b7c99689","cf014932753f43a5d474f4f2522dd194409a7a2a","13F HOLDINGS REPORT"],"0001214659-26-013301":["0001510668",34,"82bdc198b5363d8be6b405b95586fd2528830206","ddc39bd8ac7419938c31915a417d34b1bd3aa355","13F HOLDINGS REPORT"],"0001535839-26-000008":["0001535839",36,"24cf73df7472c26d8f6b49aa4aacd5dec591cdb9","0c216e11d6974fd2908ed0d304c1518b4b32cb8d","13F HOLDINGS REPORT"],"0001601407-26-000006":["0001601407",32,"7cb4aadd4409545f4557de960d0bf6bc5c17cd93","4c19c61f8bdb0a4f2951e17558b8ca77d9f2c311","13F HOLDINGS REPORT"],"0001896447-26-000006":["0001896447",35,"a50c11079f3cdea484def7a75ef8592c39245408","ffc985c9ac0ed37467532ee5362b5d028b6af1ce","13F HOLDINGS REPORT"],"0001754960-26-000956":["0001908893",33,"0b17dd00fdc2f672ae74e883db6697d090ee23e6","e936921b98fc530e0508c196749df88a4461fed6","13F HOLDINGS REPORT"],"0001987720-26-000004":["0001987720",28,"cdae165cf28e5e4bc3666192a965211297b516d9","8fabe6c1ce1f66ab7af53517d2db0a16a6373e1c","13F HOLDINGS REPORT"],"0001951167-26-000006":["0001951167",30,"c2c2dc499782c7b4718a2df6b4daeaa713021ec3","0829b324d6b6c5a22131a9a0f352c2c94dcf1a88","13F HOLDINGS REPORT"],"0001762294-26-000006":["0001762294",31,"4d7ad9207045c3c0c5780f7bb246663bab8e0f37","6282a5364f8bea860545cff82bed28cbb03053a7","13F HOLDINGS REPORT"],"0002044679-26-000005":["0002044679",30,"0983163c1ea6e3bcd4e198889a7544c560253620","56daebba3c104e3b0313ec8b91dd9a45bb3df306","13F HOLDINGS REPORT"],"0001420506-26-002386":["0001898824",28,"eabe9a4fa335c0b936d852b86bb58cab4ac41dda","42dcacbdfd974f7f5bcdc4796a5f3d2554cbd186","13F HOLDINGS REPORT"],"0001420506-26-002390":["0001823823",26,"397d4c9c22b5e13b889bfd40f313f7e05e2e5e0f","01dc1592d98c2e810f0cac5a523dd99444afbc3d","13F HOLDINGS REPORT"],"0001833078-26-000024":["0001833078",23,"06bb4b2a11045a87107ecadc884c8a5697256f6c","3e25f563896c7f560cd6d7f409600ec9951e0b8d","13F HOLDINGS REPORT"],"0001891892-26-000005":["0001891892",24,"13c7c277e0619cdf043b747010fc7728d624e0e1","eed80ad6c34d61ff608c6734ade1cdc3de917307","13F HOLDINGS REPORT"],"0001420506-26-002379":["0001950607",21,"f022b5d7bc204ea6778fa774ae321946cf2a58be","0352d5c298ca1430cb8904a48d00e5ae8e4ccea7","13F HOLDINGS REPORT"],"0001869456-26-000005":["0001869456",23,"a80799a885253073864189181586d30353c8ebac","08d69ef4afd079cb29ed2f0448945bfc4c5865cc","13F HOLDINGS REPORT"],"0001754960-26-000958":["0001914668",16,"c2ff6759294a77203015f0e676f182c49c57db52","f0e5c6a25e21bf2367ec2d5d25481592e11df629","13F HOLDINGS REPORT"],"0001869683-26-000006":["0001869683",19,"ac4da0e50a9f83b8cb1ab32fbb1344dda45e812f","ebdb09721aedc7b40e6231d3f655f32e5ff11be1","13F HOLDINGS REPORT"],"0000078003-26-000135":["0000078003",20,"1fbf5b5641f0b124df5d6b1a3e454292efb0af24","79cc7ad1008c4f05d5c18143922ffe423f9bf3d9","13F HOLDINGS REPORT"],"0001573575-26-000009":["0001573575",18,"c39574fa97035e55e0184b60731cf0206ed90fc8","56099eba75932dc7fd70b6d615520fafc9c07213","13F HOLDINGS REPORT"],"0002107832-26-000005":["0002107832",19,"d7e2b935b76a53d099c17caaac737783d9ae2df5","fdd78c9c3a093bb82c9472ce56f6d2b6d8c495df","13F HOLDINGS REPORT"],"0001011438-26-000621":["0002055276",14,"cce89867c1b011b1ec50f8ae9eabc46ccdd3fbd5","8ada58b419d362ebbeb8899b3cab2b69e8ee0407","13F HOLDINGS REPORT"],"0002085853-26-001328":["0002004131",14,"c192a77081fb24bb5f4c8b6505f212afacd40a87","b4f32665d8fd3bcd30432e848df243571073529a","13F HOLDINGS REPORT"],"0001754960-26-000954":["0001848530",14,"49cdbd0b67f5de41e168ff522f6eb97cfb6b4c2b","aa0d2315457c1d5be631c64a907e14ced892cb4b","13F HOLDINGS REPORT"],"0001999371-26-023717":["0002109292",13,"f80fb940dc8b1b5426dec333f0d0567c93ba0bba","9897b0248a318e13cac5d479530f7bd4750ab9db","13F HOLDINGS REPORT"],"0001140361-26-041046":["0001036288",15,"a8c9a39302ad61ee7fd49eb1a315b0580693ddcc","6f81d47458ebb8d7747454602e6fd39bfc8c5637","13F HOLDINGS REPORT"],"0001910344-26-000007":["0001910344",8,"b6f4210729b22cdec78d2d0cf36e3c8546f0250a","d904af6f543b5bb7f86e9330083ea417e31f7d65","13F HOLDINGS REPORT"],"0001999371-26-023762":["0001582384",5,"038ce4788480c1a671cc8b0221361e7ea93b7d50","dda3db8b30886e71a2e410e52cc7631e0be5df6f","13F HOLDINGS REPORT"],"0000945621-26-001318":["0001844008",9,"b34f705c15f0d99250f19c48eb5870b30bd0995c","65ffa19392dacd500efaeaaea805e700cc0453ad","13F HOLDINGS REPORT"],"0001493152-26-049215":["0001630798",8,"a71489412402ca92d359e0e78d65c027be2d55c5","40f99285c130ee00be9571f73ea4442355b32874","13F HOLDINGS REPORT"],"0000929638-26-004061":["0000905591",4,"334cec927ba94223255480f018bbdd7c229d9074","4b9c84507ad724f584fa2679606e51699e0e097b","13F HOLDINGS REPORT"],"0001214816-26-000217":["0001214816",3,"554abe6c90f60f2449c648f5e767a232df2549c0","e43584112b17de6ff3cbf2e3cad6e5727486b83b","13F HOLDINGS REPORT"],"0001213900-26-113214":["0002107413",1,"5963c7037299372642588483c666bcc77f6709b0","5c2b60a07b8376b3512191d47dc7d769b9d385ea","13F HOLDINGS REPORT"],"0001795816-26-000012":["0001795816",1,"a67c2132aaa9a4459d4c969c0c314dfe1b5e6834","a4d26376daf73a623d442995f79501d4f3aa9086","13F HOLDINGS REPORT"],"0001140361-26-041050":["0001713833",2,"49db5a05fa76e5e65f7ee32ca269f6fe17d61d36","fb09b86970e66329f1be518391c6cef184d1ee06","13F HOLDINGS REPORT"]}
SCREEN_SHA="5eb4975e93daa271d0efaf138abe7a6362ab790d0255a04ca16f57d0b8ccc647"
HELPERS={**prior27.HELPERS,"prepare_ownership_current_september_role_witness_scope27.py":"111767f65a69da638d6e2938b315e356dd5c407c"}
REPORTED=sum(v[1] for v in SCOPE.values())
HOLD="current_ledger_and_canonical_overlap_not_verified"

def screen_scope(path, ledger):
    need(b.file_sha(path)==SCREEN_SHA,"prior_screen_pin")
    rr=[b.parse(x) for x in gzip.decompress(path.read_bytes()).splitlines()]
    need(len(rr)==len({x["accession"] for x in rr})==220,"prior_screen_roster")
    clear=[x for x in rr if x["screen"]=="clear_screen_only"]
    need(len(clear)==195 and sum(x["reported_rows"] for x in clear)==42576,"screen_denominator")
    remaining=[x for x in clear if x["accession"] not in prior24.SCOPE and x["accession"] not in prior25.SCOPE and x["accession"] not in prior26.SCOPE and x["accession"] not in prior27.SCOPE]
    need(len(remaining)==51 and sum(x["reported_rows"] for x in remaining)==2045,"remaining_prior_denominator")
    idx=collections.defaultdict(list)
    for a,v in ledger.items():
        if v.get("form","").startswith("13F") and v.get("filing_date","")>=s.PERIOD:
            idx[v.get("cik")].append(a)
    eligible=[x for x in remaining if idx[x["cik"]]==[x["accession"]]]
    need(len(eligible)==49,"older_ledger_unique_candidate_denominator")
    need(set(SCOPE)=={x["accession"] for x in sorted(eligible,key=lambda x:(-x["reported_rows"],x["accession"]))[:49]},"scope_not_exact_final49")
    prior=set().union(*(set(k.SCOPE)|set(getattr(k,"REJECTED_RAW",{})) for k in prev.MODS),set(prev.SCOPE),set(prev.REJECTS))
    need(not set(SCOPE)&(prior|set(prior24.SCOPE)|set(prior25.SCOPE)|set(prior26.SCOPE)|set(prior27.SCOPE)),"prior_scope_overlap")
    chosen={x["accession"]:x for x in clear if x["accession"] in SCOPE}
    for a,x in chosen.items():
        cik,n,_,_,rep=SCOPE[a]
        need((x["cik"],x["reported_rows"],x["table_direct_rows"],x["report_type"])==(cik,n,n,rep)
             and x["namespaced_manager_elements"]==x["local_name_manager_elements"]==x["declared_included_managers"]==0,"screen_candidate_shape")
    lineage_holds=[dict(accession=x["accession"],cik=x["cik"],reported_rows=x["reported_rows"],older_ledger_accessions=sorted(idx[x["cik"]]),reason="multiple_older_ledger_vintages_not_resolved",canonical_eligible=False) for x in remaining if x not in eligible]
    need(len(lineage_holds)==2 and sum(x["reported_rows"] for x in lineage_holds)==729,"lineage_hold_conservation")
    return chosen, sorted(lineage_holds,key=lambda x:x["accession"])

def strict(raw,r):
    with patch.object(p14,"SCOPE",SCOPE):
        meta,nodes=p14.strict_current_witness(raw,r)
    report,declared,replayed=role.parse_original(raw,meta)
    need(report=="13F HOLDINGS REPORT" and declared=={} and meta["other_manager_roles"]=={},"full_role_report")
    need(len(replayed)==len(nodes)==SCOPE[r["accession"]][1],"role_ordinal_scope")
    need(all(role.classify_role(source_verified=True,report_type=report,declarations=declared,raw_literals=role.direct_refs(n))=="clear_role_only" for n in replayed),"source_role_not_clear")
    return meta,nodes

def discrepancy(x):
    if x["reason"]!="source_security_class":
        return "non_security_class_tuple_mismatch"
    a,c=x["raw_cusip"],x["normalized_cusip"]
    b,d=x["raw_class"],x["normalized_class"]
    if not all(isinstance(v,str) for v in (a,b,c,d)):
        return "missing_or_nontext_literal"
    if a!=c and a.isascii() and a.upper()==c and b==d:
        return "ascii_cusip_case_only"
    if a==c and b!=d and b.rstrip(" ")==d:
        return "trailing_ascii_class_padding_only"
    if a!=c and a.isascii() and a.upper()==c and b!=d and b.rstrip(" ")==d:
        return "case_and_padding_only"
    return "other_security_class_literal_disagreement"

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
        for item in mismatches:item["diagnostic_literal_difference"]=discrepancy(item)
        return {"rejection":dict(rejection(a,r,comp,np,sp,n,"source_tuple_mismatch","strict_ordinal"),rejected_ordinals=mismatches)}
    need(len(rows)==len(evidence)==len(holds)==n,"verified_filing_denominator")
    return dict(meta=meta,rows=rows,evidence=evidence,holds=holds,pilots=pilots,groups=[dict(g,accession=a) for g in gg])

def build(inp,shards,out):
    need(not out.exists(),"immutable_output_exists")
    for f,sha in HELPERS.items():need(b.git((Path(__file__).parent/f).read_bytes())==sha,"helper_pin:"+f)
    ledger=b.ledger(inp/"last-readable-ledger.gz",s.LEDGER)
    chosen,lineage_holds=screen_scope(inp/"namespace_screen.jsonl.gz",ledger)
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
    for name,data in [("scoped_prior_screen",[chosen[a] for a in sorted(chosen)]),("whole_filing_rejections",rejects),("older_lineage_excluded",lineage_holds),("filing_witnesses",fils),("source_rows",rows),("source_role_evidence",evidence),("held_ordinals",holds),("repeated_source_scopes",groups),("issuer_pilot_diagnostic",issuer),("reporter_pilot_diagnostic",reporter),("older_scope_ledger",[context[a] for a in sorted(context)])]:
        pins[name]=prev.prev.portable_jsonl(out/(name+".jsonl.gz"),data)
    receipt={"status":"private_source_only_nonproduction_role_clear_witness","main":MAIN,"registry":REGISTRY,"parent":PARENT,"lease_comments":LEASE,
      "source_shard_sha256":SHARD,"prior_screen_sha256":SCREEN_SHA,"older_ledger_pin":s.LEDGER,"current_ledger_expected":CURRENT_LEDGER,"current_ledger_expected_bytes":17551053,
      "current_ledger_verified":False,"normalized_tree":NORM_TREE,"selected_tree":SEL_TREE,"prior_screen_clear_filings":51,"prior_screen_clear_reported_rows":2045,"prior_unique_older_ledger_candidates":49,
      "scoped_filings":len(SCOPE),"reported_rows":REPORTED,"remaining_screen_only_filings":51-len(SCOPE),"remaining_screen_only_reported_rows":2045-REPORTED,
      "unexamined_older_ledger_unique_filings":0,"older_lineage_excluded":lineage_holds,"filing_witnesses":fils,"validated_tuples":len(rows),"role_clear_only":len(evidence),"canonical_admitted":0,"rejected_filings":len(rejects),"excluded_rows":excluded,
      "rejection_reasons":dict(collections.Counter(x["reason"] for x in rejects)),"rejected_ordinals":sum(len(x.get("rejected_ordinals",[])) for x in rejects),
      "rejected_ordinal_diagnostic_counts":dict(collections.Counter(y["diagnostic_literal_difference"] for x in rejects for y in x.get("rejected_ordinals",[]))),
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
