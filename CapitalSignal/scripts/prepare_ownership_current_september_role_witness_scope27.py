#!/usr/bin/env python3
"""Private source-backed current September 13F candidates from a pinned screen.
Strict source/selected tuple acceptance only; no production, role attribution,
current-ledger completion, identity admission or inferred position clocks.
"""
import argparse, collections, gzip, hashlib, json, tarfile
from pathlib import Path
from unittest.mock import patch
import prepare_ownership_current_september_role_witness_scope26 as prior26
import prepare_ownership_current_september_role_witness_scope25 as prior25
import prepare_ownership_current_september_role_witness_scope24 as prior24
import prepare_ownership_current_september_role_witness_scope23 as prev

s,b,role,need,p14=prev.s,prev.b,prev.role,prev.need,prev.p14
MAIN="d3dab71cb6f0fbd86370acaf35212abed9766bf0"
PARENT="b8daeafe9b174d26c3b276b201a71ad9a15c7a67"
REGISTRY="503de3d72766f0e5ad8991ffe2be1258e05fc84c"
CURRENT_LEDGER="3f5cc9ec4d04760f262efbed0cfc762dda33b612"
NORM_TREE="506d97d87fa9d26cd7e72b6c190b8b3179f37dda"
SEL_TREE="f5ae78f796d2ea3025ec4b5b0107a53e2d17b264"
SHARD=prev.SHARD
LEASE=[8161695992,8161696309]
SCOPE={"0002013703-26-000006":["0002013703",118,"4a05c115cfaaea9ff673bbed580522124178f01c","1861f8716ce144452004570de114da832e8c963e","13F HOLDINGS REPORT"],"0001776296-26-000004":["0001776296",119,"7a310e48b4116e986aac6f6b08aa0d003ac54ca2","f3946282c649ac7867f95032b92eb042868b40b7","13F HOLDINGS REPORT"],"0001486083-26-000004":["0001486083",122,"56c7f6a649c3b7e49a9f280be3368833949cb202","e46bff95eee03d6b0901431e863b9c729eff9ed9","13F HOLDINGS REPORT"],"0001104659-26-119579":["0001593038",123,"561620638c8acc41f216aa655154e66534b0ab86","249d539fa3d45511527b89cae3055442c600d8ec","13F HOLDINGS REPORT"],"0001730889-26-000007":["0001730889",123,"c89aacd21df42cf72dad25fcb7548b4a1b7e4ec7","d19a36e68460ec0b1a47f3655a6ca057eb9c45c4","13F HOLDINGS REPORT"],"0001713521-26-000010":["0001713521",111,"72b8fc4ffec604b40f37977b2a81fdb962ee3cbd","426336e528f5544b9f361281a3be7819628fd858","13F HOLDINGS REPORT"],"0002000324-26-005964":["0001260468",112,"baa877ca312e4f08dd4138387a48f5e320600561","dbfcb3adb7a6607e1533f3e4acb095dd50210a5f","13F HOLDINGS REPORT"],"0001990099-26-000006":["0001990099",111,"933fcf9780676ab5b845c9441396db7c2ec20c91","db5d435179bdaf0ebb7f4fabbaf44e8b63c41589","13F HOLDINGS REPORT"],"0001104659-26-119263":["0001658509",111,"e18750c4b4ff17ea19fc36c1b9be7a37f11a2ad2","7af1e68a6992f260878ee79274138c6ae177aa85","13F HOLDINGS REPORT"],"0001835669-26-000007":["0001835669",117,"15cbe98129d4ef36b5d13cb54920e6d3e850558a","2500c9d7111c72f1a40da83d73b1a42fa887f80c","13F HOLDINGS REPORT"],"0001125243-26-000004":["0001125243",106,"49eee7bf5d6899c60946ca93f365d1cb3c08abc5","5b63f4394240461bb8716cf23c5c12c2ba180cc0","13F HOLDINGS REPORT"],"0002047823-26-000005":["0002047823",107,"b5a8593d82924616d7106e39d03db8328dc87c6b","3becbb56a536680efc8781f182a809fa0bf30c76","13F HOLDINGS REPORT"],"0002008513-26-000007":["0002008513",106,"bc6d44fd71d6bf1df712260b8ac6672b0de23f85","0c5aab0846ac2e5f2d088e7429185c85dca7b870","13F HOLDINGS REPORT"],"0001104659-26-119398":["0001992193",109,"2b23c309d17774dc7ce4b1a87f040d932283c533","e3cb2875ba4d8551382165acf4bc8fb004a91fa5","13F HOLDINGS REPORT"],"0002085853-26-001329":["0001906202",106,"cd8fa3d1d3677488b894d96d41fdb51cb6985793","b53b25b679569bf5af709bef8c015fa6e9e5479a","13F HOLDINGS REPORT"],"0001964922-26-000005":["0001964922",105,"0ada8966fdd5e4b5faefdbf42715e8a72528041f","4907f80d68c3740df7ad8217382d8209a8c603ab","13F HOLDINGS REPORT"],"0001754960-26-000957":["0000945625",101,"2463f7e26b86f75d6be99690da69e156f92c3afb","24daaefe8c0bb82a63e256e2a118799215492be7","13F HOLDINGS REPORT"],"0001962457-26-000005":["0001962457",102,"c9697942bce28b8499b1fb0965692971c8a8e4e2","2b400f090013b6ca6b3df8957437c848443278be","13F HOLDINGS REPORT"],"0001802365-26-000005":["0001802365",100,"a37b96d852f28a0731b54ebe1f9e8d8e7b70290f","0e5a8501918a4e1de4fec7d7d09cdad0b68b177f","13F HOLDINGS REPORT"],"0001104659-26-119592":["0001802955",105,"67bfdf6a0fca0d8626c642f1330929d940fa1592","f43aaf52bf6df76ac0b2a69fdcf7e7e040fa3836","13F HOLDINGS REPORT"],"0001420506-26-002381":["0002009743",98,"323fd81e901c46bc290b1f4b265d63d9f22c04c5","bcad6472449fb90adb1a102997b2c7e46d8c1127","13F HOLDINGS REPORT"],"0001845950-26-000007":["0001845950",97,"614784a63f764f3d9f82fdad225ac49172aabdee","c0f1f548edba94995ab038bd60fb62d1c45ce101","13F HOLDINGS REPORT"],"0001902024-26-000005":["0001902024",96,"5af503e82be5c03c63c308c7bde2929ba60b9c69","0223e02e98844e94abb5fd29848b6f653d9217dd","13F HOLDINGS REPORT"],"0001104659-26-119586":["0001957370",98,"72ecb2b646aaf78d991f72272476ad166ebeba2a","a3b852306c80bc144a8e6363f8d8aa9d9d388471","13F HOLDINGS REPORT"],"0001623707-26-000006":["0001623707",98,"6dfb0964a9869d038d30cc8c783f8f039bb956ac","e72c118f90087c3ef4d2d562300f3cca5c856204","13F HOLDINGS REPORT"],"0001839545-26-000008":["0001839545",90,"ae488e3a68abfdf95a3e762bde65a423f2d2dda5","2e9d20fe09e1155a86d86653a42fd40c8a756bc6","13F HOLDINGS REPORT"],"0001625800-26-000007":["0001625800",93,"0b1595e91ab92342980a2011651e89f22723111e","d0e607de58a5d31b631b448090d272e6bfa5a2f2","13F HOLDINGS REPORT"],"0001214659-26-013316":["0002035883",85,"b2db51aac6723bab01e1543fec8ae3e8847b9881","2c44cf4f3bb8dc5f13e9a59037e4f9060bf2cf81","13F HOLDINGS REPORT"],"0001765380-26-000427":["0002111802",95,"bf6a28b14953e68860e271b8fd28cc91ef9d404c","90337b68751465677069395a3d5f48a9517e6bf6","13F HOLDINGS REPORT"],"0001705819-26-000085":["0002023166",90,"5c7818baa29113523c41783ce2380aa09b21874c","b42b8a0e518001f6e119ca7446026585cd6db237","13F HOLDINGS REPORT"],"0001910174-26-000006":["0001910174",80,"31d89298dac95c1cd799f4231f9ed3d87f6eb3f5","39384cd500abd8e3f412ebd62c1593f43445eb8d","13F HOLDINGS REPORT"],"0002085853-26-001331":["0001943004",82,"be6c0d7cb377be748e43d0a917e2a77199627ab7","fdc76308dd97292ac4eb87138f06360281c58b10","13F HOLDINGS REPORT"],"0002007960-26-000005":["0002007960",83,"2fcba29f6f80b9d26cc35bc64d837b2348194e4c","ea93f60c0b462b051d736e6e2ee61925074b858e","13F HOLDINGS REPORT"],"0001999898-26-000005":["0001999898",79,"8face0d598b0cdce2767d336cf8e55d3a1bb5e33","a9b1375294211b4d7d9198341441a7d0e2f4cd5d","13F HOLDINGS REPORT"],"0001420506-26-002377":["0001910146",81,"ce4440f6a324314e0dbcce7a578e7b71673622a2","ab8a3502f71d44800beca621089cfbafe304f179","13F HOLDINGS REPORT"],"0001725547-26-000369":["0001696494",73,"b0bf671d22440f406dafeef85cc311d747f09898","e7d30909e29c11fb0400650d2db3b673e6e8f3c4","13F HOLDINGS REPORT"],"0002073679-26-000171":["0001776821",75,"f728c374ddcf754564505d01882827e2da071d69","51ece8c4f6406ab8094804eb986591dfd13119a2","13F HOLDINGS REPORT"],"0002000324-26-005966":["0002162587",75,"4f3495c3ed782f77f3447acefc6bd40bc3dc57db","0622fe35bb9b54cb769bb299ec23652173103ec5","13F HOLDINGS REPORT"],"0002085853-26-001325":["0001802994",79,"5bc7c0d127e8a8d259c6c489de89eac6b8e7d366","1eb516ee18fb39a865d9319d742a5110cd9e65cf","13F HOLDINGS REPORT"],"0001172661-26-004726":["0002061178",78,"ac1a97ba004a0db40410cecba48446c490b643dd","a4bd34bfdd173a9f8603a723c3a8132729f9ad3a","13F HOLDINGS REPORT"],"0001754960-26-000955":["0001912451",73,"d065b7e46529c9b2c8195e58c22a3521916a6fb2","fd98f5401d10543e8686621a3918df680935735d","13F HOLDINGS REPORT"],"0002017692-26-000004":["0002017692",71,"90283ff01e7d56385db5ab941c83ff632881c964","da795d5eb2f4a5ddfc2559f3cfae6cf2ec257617","13F HOLDINGS REPORT"],"0001871112-26-000005":["0001871112",69,"94804050fd9857c9298d377945a8d1a699c77493","b13eb1a231222c3e9484d1a8a79f82a1d6263202","13F HOLDINGS REPORT"],"0001993022-26-000006":["0001993022",73,"ad8957b64eb82937db45b02a79a47316cd2a59e4","12c0b289af29d5f70b724b33dcc4febd116fb593","13F HOLDINGS REPORT"],"0001802891-26-000004":["0001802891",73,"6a104af9cdb0bfb541ee59769176d52564c3aabd","f1dc57812ab0632af4f359b20403ceff522f46d6","13F HOLDINGS REPORT"],"0001104659-26-119587":["0002027462",65,"c554ff8768a30670010ce5dee7de3278ca859719","4fc4212fd8ede0bde8fe170ffbce136d91ec4eb3","13F HOLDINGS REPORT"],"0001172661-26-004729":["0002056719",68,"e3885afbf62351521439c7a20e3058847aecfbbd","2b0957d4946c908a6d91bbc8b467aeb7a5880191","13F HOLDINGS REPORT"],"0001910934-26-000005":["0001910934",69,"f26611c6391ce736ceec312b22dbedee17ec2ba6","ff0da4be215e7c629a7a9aeaa59445f2b9b0cc2a","13F HOLDINGS REPORT"],"0001854428-26-000007":["0001854428",67,"9b8983cfedc8a74acc6fddd549aa49a5e2004f7c","2a97f4d81fb73a30cc65fd70bae1563830537c4f","13F HOLDINGS REPORT"],"0001140361-26-040921":["0001058231",67,"167c33772c76ec8493a0329e96d37450d7a7ea04","9956c0dde0456e1a0bc36efb60c1d8e2a80992f4","13F HOLDINGS REPORT"],"0002109808-26-000005":["0002109808",64,"a54160b4d2a077512adf98f1dcdaef0c794af3fb","60f8a7048b8cfb21167f21b488b0846a0e7c77b7","13F HOLDINGS REPORT"],"0001104659-26-119647":["0001759545",65,"89b9ab1952a01b9f34c89568adbd7fafcec0a5fd","d93ab1e025123b5b6ea270a67a892e2c3d8e1c7b","13F HOLDINGS REPORT"],"0002085853-26-001337":["0001430022",65,"8a9101a230c0f94b01fa523874ca398bcb334e93","43fc8d8dfaffedc0b8ca60f679a2947d5e6a075b","13F HOLDINGS REPORT"],"0001214659-26-013326":["0002082922",63,"c91b674695d347e3b94cb002394ad8032ecf629b","f15a2cf47b9c829a8043d7ce6f5ecafd2b4d1d07","13F HOLDINGS REPORT"],"0002036388-26-000014":["0002036388",65,"d968a5c84dc15b2139f720bc9dedd12113f5f118","88da88b263feb01fbe612d0464b27835473a37c1","13F HOLDINGS REPORT"],"0001427196-26-000005":["0001427196",56,"6d7cf6e59ed617c95784666da249775ff3b515ef","f8a55d20117f89ad5e60997b07e434b68c5f2c81","13F HOLDINGS REPORT"],"0002020582-26-000007":["0002020582",62,"e6b4e040e5757a6882ab62467617d10c60b2296f","ddef1c5fd98f6db59906b9aa240fed4d3710b300","13F HOLDINGS REPORT"],"0002022609-26-000005":["0002022609",63,"a4ce309d89591b373a6af383d7f4dd7517c47d8c","f58ad454f8a0ae38c8c1ca0bb707435b590e4817","13F HOLDINGS REPORT"],"0001079738-26-000018":["0001079738",60,"3dedbcda6836b23bedab06e4cb9476d810673a64","8bb1bfd1d02756e45959364d2214e617d9f634e3","13F HOLDINGS REPORT"],"0001801876-26-000007":["0001801876",56,"21023dcaebb53b590af2e8538d061ce98c67ebee","aedceb47df0ea2e981baf120dcd9bc50e41f7f22","13F HOLDINGS REPORT"]}
SCREEN_SHA="5eb4975e93daa271d0efaf138abe7a6362ab790d0255a04ca16f57d0b8ccc647"
HELPERS={**prior26.HELPERS,"prepare_ownership_current_september_role_witness_scope26.py":"6a3777bd8c21a1c42b9bc46df36c39fabcda7ed8"}
REPORTED=sum(v[1] for v in SCOPE.values())
HOLD="current_ledger_and_canonical_overlap_not_verified"

def screen_scope(path, ledger):
    need(b.file_sha(path)==SCREEN_SHA,"prior_screen_pin")
    rr=[b.parse(x) for x in gzip.decompress(path.read_bytes()).splitlines()]
    need(len(rr)==len({x["accession"] for x in rr})==220,"prior_screen_roster")
    clear=[x for x in rr if x["screen"]=="clear_screen_only"]
    need(len(clear)==195 and sum(x["reported_rows"] for x in clear)==42576,"screen_denominator")
    remaining=[x for x in clear if x["accession"] not in prior24.SCOPE and x["accession"] not in prior25.SCOPE and x["accession"] not in prior26.SCOPE]
    need(len(remaining)==111 and sum(x["reported_rows"] for x in remaining)==7298,"remaining_prior_denominator")
    idx=collections.defaultdict(list)
    for a,v in ledger.items():
        if v.get("form","").startswith("13F") and v.get("filing_date","")>=s.PERIOD:
            idx[v.get("cik")].append(a)
    eligible=[x for x in remaining if idx[x["cik"]]==[x["accession"]]]
    need(len(eligible)==109,"older_ledger_unique_candidate_denominator")
    need(set(SCOPE)=={x["accession"] for x in sorted(eligible,key=lambda x:(-x["reported_rows"],x["accession"]))[:60]},"scope_not_exact_top60")
    prior=set().union(*(set(k.SCOPE)|set(getattr(k,"REJECTED_RAW",{})) for k in prev.MODS),set(prev.SCOPE),set(prev.REJECTS))
    need(not set(SCOPE)&(prior|set(prior24.SCOPE)|set(prior25.SCOPE)|set(prior26.SCOPE)),"prior_scope_overlap")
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
      "current_ledger_verified":False,"normalized_tree":NORM_TREE,"selected_tree":SEL_TREE,"prior_screen_clear_filings":111,"prior_screen_clear_reported_rows":7298,"prior_unique_older_ledger_candidates":109,
      "scoped_filings":len(SCOPE),"reported_rows":REPORTED,"remaining_screen_only_filings":111-len(SCOPE),"remaining_screen_only_reported_rows":7298-REPORTED,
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
