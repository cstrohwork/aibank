#!/usr/bin/env python3
"""Private source-backed current September 13F candidates from a pinned screen.
Strict source/selected tuple acceptance only; no production, role attribution,
current-ledger completion, identity admission or inferred position clocks.
"""
import argparse, collections, gzip, hashlib, json, tarfile
from pathlib import Path
from unittest.mock import patch
import prepare_ownership_current_september_role_witness_scope25 as prior25
import prepare_ownership_current_september_role_witness_scope24 as prior24
import prepare_ownership_current_september_role_witness_scope23 as prev

s,b,role,need,p14=prev.s,prev.b,prev.role,prev.need,prev.p14
MAIN="946ffbbfabb8a4a8e32febcf08e86153e06a4c37"
PARENT="1b5a971e32c70a7f2431dd00326b7f83c318fbaf"
REGISTRY="d0332e590d3d1f03e91bb2d055cf0384c4bbd4b2"
CURRENT_LEDGER="3f5cc9ec4d04760f262efbed0cfc762dda33b612"
NORM_TREE="506d97d87fa9d26cd7e72b6c190b8b3179f37dda"
SEL_TREE="f5ae78f796d2ea3025ec4b5b0107a53e2d17b264"
SHARD=prev.SHARD
LEASE=[8160118530,8160118911]
SCOPE={"0002085853-26-001324":["0001964758",265,"6772d10208020cbfb9942564fffcda929be87a70","d2e7f8acda27a76d24a42df265f8445190e8fc7c","13F HOLDINGS REPORT"],"0002017259-26-000014":["0002017259",271,"7b8fa68cb78aa4339dd71adcbd15c65028544034","571370259c21d3358f242b9bb978f08980d0b918","13F HOLDINGS REPORT"],"0002070972-26-000005":["0002070972",272,"8018d2f4d07c34a3ac58b188a34d6bb6508ba825","6b82bcf9fcec57b6ca0b57ac1c8f730f4f40a734","13F HOLDINGS REPORT"],"0002123735-26-000005":["0002123735",271,"7310abf79b29fba78f410824e2863bf7e3d41878","eec1bbce98f21fe69187d03f1bca3585832793c4","13F HOLDINGS REPORT"],"0001940869-26-000007":["0001940869",254,"50ff169e21593e1e9583f69e8f6bc4d2c6727910","e4ca8cd81599eb2414a98c93df1edcea57c2b2e7","13F HOLDINGS REPORT"],"0001193125-26-435471":["0001313559",252,"9108ebc57937a5759a3b74cbb01dc571344ebd8a","6eb97e375c6d91f15afa5aa11ec7d9a8ba2f485a","13F HOLDINGS REPORT"],"0001580642-26-007181":["0001456133",232,"63776a93721e57c208bb43fe32fba6fecb932965","7547bee79735ed3ef18a81664945054959bc1681","13F HOLDINGS REPORT"],"0001960860-26-000005":["0001960860",236,"cbe91afbccc9cb49b36cfadf533be19381d784b2","09a6cb54e3fb2087db39739def2ee70ab7ba37e7","13F HOLDINGS REPORT"],"0001616328-26-000008":["0001616328",240,"766ae10a6fcebf16636cb3dc20ac694cc59ea3e9","f8eb489498057183b4d595fa676b8011c8dc1284","13F HOLDINGS REPORT"],"0001800379-26-000005":["0001800379",239,"c7a4ef74e6c859b2c5561db6e6c9022b6c426085","20e1c26e1d1bbed42b36bea4b3acfb941764ed46","13F HOLDINGS REPORT"],"0001811827-26-000008":["0001811827",210,"809ec6df14eb798bfe00e866cd5b6a96833059de","d9f7302e52ac53b46d6afddb77e429fd282cfcf6","13F HOLDINGS REPORT"],"0001172661-26-004727":["0001893261",224,"50f18282dc3ff0a15a6f10a58dd5e8a1a5e97b36","2726e3b8451a3ed197478f9212810cac6768ef1d","13F HOLDINGS REPORT"],"0002030055-26-000006":["0002030055",204,"7d432603c0aecd7ac96d58e5b397f6dc78515be2","7784b5332147f0811ccc76218bd66893997c2913","13F HOLDINGS REPORT"],"0001104659-26-119585":["0001988563",195,"ac8e1be72f5cf6ebe55abb7e333d63b54d97beed","2024eca98f44247cf9d1ba1b784db0e48bcff267","13F HOLDINGS REPORT"],"0001172661-26-004730":["0002015131",212,"7b2525294cc731318314c3d3fe859a2a2779bf14","09748c8557cbcc5e9496304b6a2d862481e24018","13F HOLDINGS REPORT"],"0001287618-26-000007":["0001287618",180,"12f5ddabe6fe389a91cc88b8705d5ee3ef5c19d7","f1f5615f12d2a5c6d2a2392734c00ed8b6c289e5","13F HOLDINGS REPORT"],"0001818391-26-000005":["0001818391",194,"83478787e2b90a2f89aea4bc139f6c5ec2643c36","27476b3df08a5bcb8323d0060304321f8f604229","13F HOLDINGS REPORT"],"0002009886-26-000005":["0002009886",193,"e3f3283155201d5dd45b8a77e47d606c36180e9a","7dda7c0eac076814ca8ac595a80701d72f750394","13F HOLDINGS REPORT"],"0001870012-26-000001":["0001870012",190,"f0c67be87b5a7553e9c48500ddb39959ca877bb1","eee28ec4e8c0c8b859400cbeda27c454a0f5c345","13F HOLDINGS REPORT"],"0001104659-26-119258":["0002012614",174,"c520a9f26894d65697b4bf3d45bf2e0355e388d2","325d565c686ad68df9975ef8a228bed5bee3d8b8","13F HOLDINGS REPORT"],"0001695818-26-000006":["0001695818",171,"0fd4f36d194683c449fea347b3affe2d1f2d4f0a","9a545239eb32c80bd6503bb836490bfb70ad7fc8","13F HOLDINGS REPORT"],"0001752758-26-000008":["0001752758",170,"42b77eb2f7f1f26d473655a41d024722fc609070","c5e4881b0126153621bd0d71236f15959769bf95","13F HOLDINGS REPORT"],"0001927796-26-000005":["0001927796",170,"12c036fbed69d117d18627308b1f267ac5139ef7","4003043e9e46cb295a19103480723d1ec1693e04","13F HOLDINGS REPORT"],"0001794467-26-000011":["0001794467",169,"624c3266c11301187b4b7fddef66e29bdd8e93bf","a55ad456c8ff9ce6db43fb72a20829f2af277677","13F HOLDINGS REPORT"],"0001729755-26-000005":["0001729755",170,"0fe2b1bb702565b1b8d0f0fbf1b75a0ac087c44a","41cd284c23ae804f2319a7bb7a7cb208731ee84c","13F HOLDINGS REPORT"],"0001848704-26-000004":["0001848704",169,"ae1ae2825271e8c00e893a17b82fecc321cddfbc","74ffddb9cda19436c045c1db1b209a54841fb129","13F HOLDINGS REPORT"],"0001172661-26-004735":["0001576102",164,"737471bb87d27e243d3ca152eac503238bd024e5","b4e4c661358a1fc4c007d3715e89bdc6e364bdee","13F HOLDINGS REPORT"],"0001172661-26-004725":["0001766286",150,"b1243bf5a1203fb77b47fa920dac529b8dcae531","493e42828308922f8b1b7107a30b61b44ba2b5dc","13F HOLDINGS REPORT"],"0002001016-26-000001":["0002001016",155,"ff70bcaba6cebd5f866b0023d33f34f3c11abb4e","bc0c511f49310109c851dccc25539294140a17cf","13F HOLDINGS REPORT"],"0002008703-26-000005":["0002008703",166,"ff7bc01d3bb16e03f588c4c3f3e3b853c264b52d","af4e2da03c9e08cc262cef43cb604db917d10252","13F HOLDINGS REPORT"],"0002001526-26-000006":["0002001526",139,"1da5504a61edb61a5648df93f69d4a0e59c39452","b854c980d3a322789c0289285d88fbb19fe9cd91","13F HOLDINGS REPORT"],"0002085853-26-001326":["0002031991",147,"20795890b54611a7aa47b59ec3f800f5eb890d5f","5cf17bef5cc0393fa67538a56859a14e954009df","13F HOLDINGS REPORT"],"0001973921-26-000006":["0001973921",143,"219037a23a5d47d58d0b3c8436efb0dc7543c00d","4f95e9f922abe6c063a17e50b08fc4d3e10a6ad2","13F HOLDINGS REPORT"],"0002085853-26-001336":["0002111347",141,"3357ffcdf6738c5569b7b76b4b9cc0c19eaf06fc","ef2af941d1ed23fa9279fb6ecbc8e6c5fdd4fa2d","13F HOLDINGS REPORT"],"0001398344-26-018977":["0001905198",144,"2d08e193667c64721f1cbadb1e779a2b7b3d0876","18f62dbe0d71147a6d54faf6619b947de7c3df68","13F HOLDINGS REPORT"],"0001909904-26-000007":["0001909904",134,"1adc0b4add012839e6b42a670fcb6eb7989797c1","afe09cb6fcf0d6e06f677c5075399e1f0357814c","13F HOLDINGS REPORT"],"0001172661-26-004736":["0002109834",131,"39812f6b9f73ebd4f85082203c93817edd33ab51","98936a2c6ae713fab9384c027084472571cc75ca","13F HOLDINGS REPORT"],"0001172661-26-004732":["0001730774",132,"4d8f4fd815fb17eb5248b6c119c62498fc338ae9","689005a068a353fbf9ec69c141905a2b0d1edf50","13F HOLDINGS REPORT"],"0002135125-26-000006":["0002135125",135,"25251b1f256545d1e199b7e22077cde4dae0bc20","857bcd90b3ce8f3aa4bd00499065f80a2c612a0f","13F HOLDINGS REPORT"],"0001976780-26-000006":["0001976780",135,"dccf1b61ff16723c52cdb48c618c4218902a9fc8","5f6d04c41dc22f0f7c38eb9d0220bbba6f710762","13F HOLDINGS REPORT"],"0001140361-26-041001":["0000740272",129,"6102b0668312e7a9b93275f6bda29d7117122600","ae75f549793b4a004ee7fbc40cbbfa3592261978","13F HOLDINGS REPORT"],"0001731447-26-000006":["0001731447",129,"21111d66bfd9338e79b714fbcc84957af34b74cb","b293a9becb6ad0b288ad00a7a1562a52fa8b0aef","13F HOLDINGS REPORT"],"0001731260-26-000004":["0001731260",130,"c2b6d98f2077b82ea59ee1893ee600b46f2a44ca","7672299ee60f79a3e34d3d8153e0910f6d160c37","13F HOLDINGS REPORT"],"0001911735-26-000004":["0001911735",131,"c5967727fa9b19ad22dce42a32037e8da416e523","1cd3d1d8fa05fdce9984b2ff3a78e2dc786d694d","13F HOLDINGS REPORT"],"0001193125-26-436263":["0000919219",129,"467a3fc4dabddfb6c82aa6d4172d45b258985a91","c9655e700ee543f8dd4072c52a4145aaf6329b34","13F HOLDINGS REPORT"],"0001844278-26-000006":["0001844278",124,"dac09cab0e7f90f73a3b502c1d65928226ffcd89","324b347abc10d31325145156a064c13d8aef0c31","13F HOLDINGS REPORT"],"0002055328-26-000005":["0002055328",128,"f706e84c1a3883d729f6b8db37e08aa567eb823b","e2b105f55f31b216c80ccaca93cec07d7c7109da","13F HOLDINGS REPORT"],"0001747749-26-000009":["0001747749",125,"5f4d08880ecaa4dc2c61317b2e483f52fb890dd2","3a023b078c7ac7db016667f6ed922cf81ba07161","13F HOLDINGS REPORT"]}
SCREEN_SHA="5eb4975e93daa271d0efaf138abe7a6362ab790d0255a04ca16f57d0b8ccc647"
HELPERS={**prior25.HELPERS,"prepare_ownership_current_september_role_witness_scope25.py":"e8d8ab52c188ffdfd1bfcd8df3da299660f50e82"}
REPORTED=sum(v[1] for v in SCOPE.values())
HOLD="current_ledger_and_canonical_overlap_not_verified"

def screen_scope(path, ledger):
    need(b.file_sha(path)==SCREEN_SHA,"prior_screen_pin")
    rr=[b.parse(x) for x in gzip.decompress(path.read_bytes()).splitlines()]
    need(len(rr)==len({x["accession"] for x in rr})==220,"prior_screen_roster")
    clear=[x for x in rr if x["screen"]=="clear_screen_only"]
    need(len(clear)==195 and sum(x["reported_rows"] for x in clear)==42576,"screen_denominator")
    remaining=[x for x in clear if x["accession"] not in prior24.SCOPE and x["accession"] not in prior25.SCOPE]
    need(len(remaining)==159 and sum(x["reported_rows"] for x in remaining)==15866,"remaining_prior_denominator")
    idx=collections.defaultdict(list)
    for a,v in ledger.items():
        if v.get("form","").startswith("13F") and v.get("filing_date","")>=s.PERIOD:
            idx[v.get("cik")].append(a)
    eligible=[x for x in remaining if idx[x["cik"]]==[x["accession"]]]
    need(len(eligible)==157,"older_ledger_unique_candidate_denominator")
    need(set(SCOPE)=={x["accession"] for x in sorted(eligible,key=lambda x:(-x["reported_rows"],x["accession"]))[:48]},"scope_not_exact_top48")
    prior=set().union(*(set(k.SCOPE)|set(getattr(k,"REJECTED_RAW",{})) for k in prev.MODS),set(prev.SCOPE),set(prev.REJECTS))
    need(not set(SCOPE)&(prior|set(prior24.SCOPE)|set(prior25.SCOPE)),"prior_scope_overlap")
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
      "current_ledger_verified":False,"normalized_tree":NORM_TREE,"selected_tree":SEL_TREE,"prior_screen_clear_filings":159,"prior_screen_clear_reported_rows":15866,"prior_unique_older_ledger_candidates":157,
      "scoped_filings":len(SCOPE),"reported_rows":REPORTED,"remaining_screen_only_filings":159-len(SCOPE),"remaining_screen_only_reported_rows":15866-REPORTED,
      "filing_witnesses":fils,"validated_tuples":len(rows),"role_clear_only":len(evidence),"canonical_admitted":0,"rejected_filings":len(rejects),"excluded_rows":excluded,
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
