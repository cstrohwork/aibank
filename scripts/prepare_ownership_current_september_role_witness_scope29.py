#!/usr/bin/env python3
"""Private #75 current September source reconciliation against the retained Nov16 shard.
Exact raw and generation-normalized/selected tuple evidence; no canonical writes.
"""
import argparse, collections, gzip, json, tarfile
from pathlib import Path
from unittest.mock import patch
import prepare_ownership_current_september_role_witness_scope28 as prev
s,b,role,need,p14=prev.s,prev.b,prev.role,prev.need,prev.p14
MAIN="d4f5188c2dc9caf272e78a429acb0a9990ffffc6"
PARENT="2294654f228593b5c7bfa035b4e3afaae35b7788"
REGISTRY="d9d65c153c9dfbed4664aec71d41026a4c8ae0c8"
CURRENT_LEDGER="1dee38a55f06795a8a6383547141d6b2a5516ffd"
GENERATION="08d015f5ab479d2a"
GENERATION_SOURCE="36c55cd914744ef39ea236e316a8118cbfaea16e"
MARKET_MANIFEST="8bda8de92ecc1ccb2b2c265b08a2a7a6144daaec"
NORM_TREE="c37f3e15619384992e8c9df4d4646b14b1eb53bc"
SEL_TREE="f5ae78f796d2ea3025ec4b5b0107a53e2d17b264"
SHARD="ae670dc77ba006629d3f43dde42ab04122820033faa2a66d9e4b154482a7ba81"
LEASE=[8164818648,8164819063]
SCOPE={"0001362033-26-000013":["0001362033",1814,"df97be679276c87d89b467001e1a57e45fdbece2","c57b11fbfdab7f3960e638dbc52af95298e490ae","13F HOLDINGS REPORT"],"0001455915-26-000011":["0001455915",1119,"c122576a8a1d33d198c96613990ffcdd25f3340b","c1cb341a339ef5e7a616f3f8003edb71328c5782","13F HOLDINGS REPORT"],"0001214659-26-014366":["0001900923",945,"01ba533e6f50d5fcbc32c497bfbd5b968f25eec0","a440db80bcf6bb7d91c138375606cea2c143f99f","13F HOLDINGS REPORT"],"0001446179-26-000009":["0001446179",802,"bbd77ae1e05a9399d883fab07cc11d8d322a3603","417d8feb2db037be811c5c5802e65ac689d74cf2","13F HOLDINGS REPORT"],"0001257391-26-000008":["0001257391",731,"a40dafdad75376fd407859a9c7f7c2f5748ae6ab","2902a1b571ab2565bbf0daabd1ef7ad73841ae6f","13F HOLDINGS REPORT"],"0001420506-26-002797":["0001819697",705,"7c63c73935ac5116f454f88cdea076e62f9f0692","9f11d674f38ce35333f0b1881e366cda260ae8db","13F HOLDINGS REPORT"],"0001448574-26-000004":["0001448574",703,"a0740f14e6802d2e9608f5f9e124f4c2c1fff257","ac7eee0fdfe069f6fb8fd19db959f231118e2ee9","13F HOLDINGS REPORT"],"0001420506-26-002793":["0001741224",632,"298dd4d6faa8ce0f8cc93e1921613c0a34f171d6","5513c6ee778bb599feddbf5f2d4e625809be9181","13F HOLDINGS REPORT"],"0001346554-26-000092":["0001346554",594,"69d66e98717ad541adbbe2309dc9e6a87fcff4bb","9644f29e26bf174343a051389aeea3ed2c9923bb","13F HOLDINGS REPORT"],"0001398344-26-020161":["0002042502",570,"d8e7190d560b8b95d410f3fa84a4ecb042c668a6","52da1804bd92cfbb05a8bce9acf42eab1159728b","13F HOLDINGS REPORT"],"0001214659-26-014304":["0001420473",550,"630d59ab891ac9946ec040efe71d9adc49c0b853","34ce6da380ab587473fe18d27bfe2809b5b29bfe","13F HOLDINGS REPORT"],"0001420506-26-002783":["0001218275",495,"872d2c34f0d0fc963f9f1cd4b4eb0b5e425a4f76","7c63e7ee2ecc1be723d39a63a7bebd671afb8cc2","13F HOLDINGS REPORT"],"0001420506-26-002829":["0001725690",473,"0fa83becdd546c7659920fef96f6700401e80922","05f66205101a61ed9d8fc979e2250d25da6e91eb","13F HOLDINGS REPORT"],"0001214659-26-014355":["0002093311",417,"5794c1ab1bd15253c552a57cd361e24832df482b","78e576f29f58b0fa23ab5025a421fb166a5499a4","13F HOLDINGS REPORT"],"0001398344-26-020133":["0001901403",380,"5224503b1e80330187f7b9b00e733e65613d75bb","1d8581328cc9357d40656e6498460f9843514391","13F HOLDINGS REPORT"],"0001420506-26-002896":["0001641447",356,"91f94c50455b3233d2b339d4bce00181e29c16ae","6c55306bd6d4c8177c9ab736384d8621c2153a2c","13F HOLDINGS REPORT"],"0001214659-26-014373":["0002078837",345,"2bcd5eabf4c5174e580a59e4151f8fd0a0634f2b","17d482bdcdec1a0367466b8f58ad5e48e159fdea","13F HOLDINGS REPORT"],"0001328062-26-000008":["0001328062",312,"6efceb33346e579501b4b5c4c0a965567294cd74","8d8700237931679d69aad0cfea082d2cfb94f7c6","13F HOLDINGS REPORT"],"0001445911-26-000006":["0001445911",300,"ccc7e244c7b8ab688b1226ead5494cc6ab0e2080","664b11b528de3e5625c7a034912b9eea8597068f","13F HOLDINGS REPORT"],"0001420506-26-002778":["0001590228",288,"7ef0348145e9fdd0ce73e7d20a69b186acbf46f2","54180cc6f0ead1d9d5c9430f007971f8a53a9cf8","13F HOLDINGS REPORT"],"0001214659-26-014453":["0002130988",286,"15d4f7588d2ac6d012939a77a2fafbe87ebdf08f","8ef97070e28c9b652e22004b90f3b68eb11a0255","13F HOLDINGS REPORT"],"0001352467-26-000007":["0001352467",278,"0f3fbbd1a420b6dd7f4b8f7e4bfd5d99ee9ee5f7","611aa0998c7939baa8eaea1be7f475acaa688c1c","13F HOLDINGS REPORT"],"0001420506-26-002884":["0002023744",263,"73d72cfedac2af5911b0304229d895b1c57a46e9","9a0b6f459f64319f29cbd3dce27675a04299497b","13F HOLDINGS REPORT"],"0001420506-26-002746":["0001750980",259,"faf1f1dde17c96b392d6102612d9daf2bba8783f","6c714993bb5a296cf86d9d1f3cb15c9f6c56317f","13F HOLDINGS REPORT"],"0001398344-26-020172":["0001504304",244,"8dd6ba4e5e5637ba20aac3d46beb18a8da1d5561","f53417e028a42945321ca10d5740cc315cd78c77","13F HOLDINGS REPORT"],"0001389574-26-000006":["0001389574",216,"194b4575a5d64608163a7375b7a5aece0245521f","8db964f369f3115437e439bb1e0fc5e700db96fe","13F HOLDINGS REPORT"],"0001214659-26-014357":["0001535521",191,"80103a1f1423ce7ef17ad54ec6906621db20a2be","a1dcd6e13a93f0a76812fec319dfbb09a316675d","13F HOLDINGS REPORT"],"0001420506-26-002788":["0002017744",175,"8b78718ea348741572ba252ea821b66b301470af","ddfd45c0069536b1b4f22edbf48cd0e5d478d3b9","13F HOLDINGS REPORT"],"0001420506-26-002881":["0001778253",172,"6d05940098b24d0b10684537ec92ca2cb235ba14","60f4570dc73348dfd9b173de9a390315c548e2a9","13F HOLDINGS REPORT"],"0001214659-26-014211":["0001619899",169,"e3cb53741e35284a58cf3f6ddd10bcb0564acfa2","b2f50078c065751e97a68d2d9c566dc4cd3a30b3","13F HOLDINGS REPORT"],"0001420506-26-002901":["0001632551",169,"8887f0703e845db15c030708f308d4e3452a92e5","5f7b63728fc6ba86bee80d08b9a4a56fefdf1c37","13F HOLDINGS REPORT"],"0001214659-26-014212":["0001578177",165,"8f8416d652cf78ad0d3959bf95f14a789f5f60db","0f61cd32882b5aaef4a257560eb4bfcb34a7312b","13F HOLDINGS REPORT"]}
GENERATION_PINS={"0001420506-26-002793":"298dd4d6faa8ce0f8cc93e1921613c0a34f171d6","0001448574-26-000004":"a0740f14e6802d2e9608f5f9e124f4c2c1fff257","0001446179-26-000009":"bbd77ae1e05a9399d883fab07cc11d8d322a3603","0001257391-26-000008":"a40dafdad75376fd407859a9c7f7c2f5748ae6ab","0001214659-26-014366":"01ba533e6f50d5fcbc32c497bfbd5b968f25eec0","0001420506-26-002797":"7c63c73935ac5116f454f88cdea076e62f9f0692","0001455915-26-000011":"c122576a8a1d33d198c96613990ffcdd25f3340b","0001362033-26-000013":"df97be679276c87d89b467001e1a57e45fdbece2","0001398344-26-020133":"5224503b1e80330187f7b9b00e733e65613d75bb","0001214659-26-014304":"630d59ab891ac9946ec040efe71d9adc49c0b853","0001420506-26-002896":"91f94c50455b3233d2b339d4bce00181e29c16ae","0001214659-26-014355":"5794c1ab1bd15253c552a57cd361e24832df482b","0001398344-26-020161":"d8e7190d560b8b95d410f3fa84a4ecb042c668a6","0001420506-26-002783":"872d2c34f0d0fc963f9f1cd4b4eb0b5e425a4f76","0001420506-26-002829":"0fa83becdd546c7659920fef96f6700401e80922","0001346554-26-000092":"69d66e98717ad541adbbe2309dc9e6a87fcff4bb","0001328062-26-000008":"6efceb33346e579501b4b5c4c0a965567294cd74","0001214659-26-014453":"15d4f7588d2ac6d012939a77a2fafbe87ebdf08f","0001214659-26-014373":"2bcd5eabf4c5174e580a59e4151f8fd0a0634f2b","0001352467-26-000007":"0f3fbbd1a420b6dd7f4b8f7e4bfd5d99ee9ee5f7","0001420506-26-002778":"7ef0348145e9fdd0ce73e7d20a69b186acbf46f2","0001420506-26-002746":"faf1f1dde17c96b392d6102612d9daf2bba8783f","0001420506-26-002884":"73d72cfedac2af5911b0304229d895b1c57a46e9","0001445911-26-000006":"ccc7e244c7b8ab688b1226ead5494cc6ab0e2080","0001214659-26-014211":"e3cb53741e35284a58cf3f6ddd10bcb0564acfa2","0001389574-26-000006":"194b4575a5d64608163a7375b7a5aece0245521f","0001420506-26-002901":"8887f0703e845db15c030708f308d4e3452a92e5","0001398344-26-020172":"8dd6ba4e5e5637ba20aac3d46beb18a8da1d5561","0001420506-26-002881":"6d05940098b24d0b10684537ec92ca2cb235ba14","0001420506-26-002788":"8b78718ea348741572ba252ea821b66b301470af","0001214659-26-014212":"8f8416d652cf78ad0d3959bf95f14a789f5f60db","0001214659-26-014357":"80103a1f1423ce7ef17ad54ec6906621db20a2be"}
HELPERS={**prev.HELPERS,"prepare_ownership_current_september_role_witness_scope28.py":"ce6696ff0a22a1afeed8e957ee9a4923202ffeb2"}
REPORTED=sum(v[1] for v in SCOPE.values())
HOLD=prev.HOLD

def prior_scope():
    p=prev.prev
    return set().union(*(set(k.SCOPE)|set(getattr(k,"REJECTED_RAW",{})) for k in p.MODS),
                       set(p.SCOPE),set(p.REJECTS),set(prev.SCOPE),set(prev.prior24.SCOPE),
                       set(prev.prior25.SCOPE),set(prev.prior26.SCOPE),set(prev.prior27.SCOPE))
def census(ledger,tar,names):
    idx=collections.defaultdict(list)
    for a,v in ledger.items():
        if v.get("form","").startswith("13F") and v.get("filing_date","")>=s.PERIOD:idx[v["cik"]].append(a)
    prior=prior_scope()
    screen=[]
    with patch.object(prev.prev,"SHARD",SHARD):
        for a,v in ledger.items():
            if v.get("release_asset_sha256")!=SHARD or v.get("form")!="13F-HR" or v.get("filing_date","")<s.PERIOD or idx[v["cik"]]!=[a] or a in prior or not v.get("normalized_files"):continue
            raw,comp=prev.prev.read_raw(tar,names,v)
            d=prev.prev.screen_raw(raw)
            screen.append(dict(d,accession=a,cik=v["cik"],source_sha256=b.sha(raw),compressed_member_sha256=b.sha(comp),canonical_eligible=False))
    need(len(screen)==210,"raw_screen_denominator")
    clear=sorted((x for x in screen if x["screen"]=="clear_screen_only"),key=lambda x:(-x["reported_rows"],x["accession"]))
    need(len(clear)==182 and sum(x["reported_rows"] for x in clear)==21767,"clear_screen_denominator")
    need(set(SCOPE)=={x["accession"] for x in clear[:32]} and not set(SCOPE)&prior,"exact_disjoint_priority_scope")
    need(all((x["cik"],x["reported_rows"])==tuple(SCOPE[x["accession"]][:2]) for x in clear[:32]),"selected_counts")
    return screen,clear

def manifest(inp):
    m=b.parse(s.exact(inp/"current-market-manifest.json",MARKET_MANIFEST))
    need(m["source_revision"]==GENERATION_SOURCE and m["build_fingerprint"].startswith(GENERATION) and
        m["published"]["firm"]["position_rows"]==3435920 and m["published"]["fund"]["position_rows"]==607439,"generation_reference_pin")
    need(set(GENERATION_PINS)==set(SCOPE) and all(GENERATION_PINS[a]==SCOPE[a][2] for a in SCOPE),"generation_source_blob_mismatch")
    return m

def build(inp,shards,out):
    need(not out.exists(),"immutable_output_exists")
    for f,sha in HELPERS.items():need(b.git((Path(__file__).parent/f).read_bytes())==sha,"helper_pin:"+f)
    m=manifest(inp)
    ledger=b.ledger(inp/"last-readable-ledger.gz",s.LEDGER)
    with patch.multiple(s,SCOPE={k:v[:4] for k,v in SCOPE.items()},SHARD=SHARD):
        context=s.scope_lineage(ledger)
    c=b.parse(gzip.decompress(s.exact(inp/"catalog.json.gz",s.CATALOG)));catalog={x[1]:x for x in c if x[0]=="security"}
    need(len(catalog)==sum(x[0]=="security" for x in c) and all(catalog[k][-1]==v for k,v in s.PILOTS.items()),"older_catalog")
    s.exact(inp/"market-manifest.json",s.MARKET_MANIFEST)
    shard=shards/(SHARD+".tar");need(b.file_sha(shard)==SHARD,"shard_pin")
    rows=[];fils=[];holds=[];evidence=[];pilots=[];groups=[];rejects=[]
    with tarfile.open(shard,"r:") as t:
        names=collections.Counter(x.name for x in t.getmembers())
        screen,clear=census(ledger,t,names)
        chosen={x["accession"]:x for x in clear[:32]}
        with patch.multiple(b,SHARD=SHARD,originals=prev.strict,apply_holds=s.p82.scoped_holds),patch.object(prev,"SCOPE",SCOPE),patch.object(prev.prev,"SHARD",SHARD):
            for a,(cik,n,np,sp,report) in sorted(SCOPE.items()):
                r=context[a];raw,comp=prev.prev.read_raw(t,names,r)
                need(b.sha(raw)==chosen[a]["source_sha256"] and b.sha(comp)==chosen[a]["compressed_member_sha256"],"screen_to_raw_pin")
                norm=s.exact(inp/"13f"/(a+".json.gz"),np);sel=s.exact(inp/"selected"/(cik+"-"+s.PERIOD+".json"),sp)
                v=prev.verify_filing(a,r,raw,comp,norm,sel,catalog)
                if "rejection" in v:rejects.append(dict(v["rejection"],generation_normalized_blob=GENERATION_PINS[a]));continue
                fils.append(dict(v["meta"],generation_normalized_blob=GENERATION_PINS[a]));rows.extend(v["rows"]);holds.extend(v["holds"])
                evidence.extend(v["evidence"]);pilots.extend(v["pilots"]);groups.extend(v["groups"])
    excluded=sum(x["reported_table_rows_excluded"] for x in rejects)
    need(len(rows)==len(holds)==len(evidence)==REPORTED-excluded and len(fils)+len(rejects)==len(SCOPE),"source_denominator")
    need(len({(x["accession"],x["ordinal"]) for x in rows})==len(rows),"ordinal_unique")
    need(all(not x["canonical_eligible"] and HOLD in x["admission_holds"] and all(x[k] is None for k in ("first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")) for x in rows),"no_inferred_dates")
    issuer=sorted(pilots,key=lambda x:(x["security_id"],x["reporter_id"],x["source_row"]))
    reporter=sorted(pilots,key=lambda x:(x["reporter_id"],x["security_id"],x["source_row"]))
    need(sorted(issuer,key=lambda x:(x["accession"],x["source_row"]))==sorted(reporter,key=lambda x:(x["accession"],x["source_row"])),"reciprocal_pilot")
    out.mkdir();pins={}
    for name,data in [("raw_screen",sorted(screen,key=lambda x:x["accession"])),("whole_filing_rejections",rejects),("filing_witnesses",fils),("source_rows",rows),("source_role_evidence",evidence),("held_ordinals",holds),("repeated_source_scopes",groups),("issuer_pilot_diagnostic",issuer),("reporter_pilot_diagnostic",reporter),("older_scope_ledger",[context[a] for a in sorted(context)])]:
        pins[name]=prev.prev.prev.portable_jsonl(out/(name+".jsonl.gz"),data)
    receipt={"status":"private_current_generation_source_pin_reconciliation_not_canonical","main":MAIN,"registry":REGISTRY,"parent":PARENT,"lease_comments":LEASE,
      "source_shard_sha256":SHARD,"older_ledger_pin":s.LEDGER,"current_ledger_expected":CURRENT_LEDGER,"current_ledger_expected_bytes":17579186,"current_ledger_verified":False,
      "current_generation":GENERATION,"generation_source":GENERATION_SOURCE,"current_manifest_git_blob":MARKET_MANIFEST,"comparison_market_rows":sum(m["published"][k]["position_rows"] for k in ("firm","fund")),
      "generation_normalized_git_pins":GENERATION_PINS,"normalized_tree":NORM_TREE,"selected_tree":SEL_TREE,"current_market_host_row_readback":False,
      "raw_screen_filings":len(screen),"raw_screen_counts":dict(collections.Counter(x["screen"] for x in screen)),"clear_screen_filings":len(clear),"clear_screen_reported_rows":sum(x["reported_rows"] for x in clear),
      "scoped_filings":len(SCOPE),"reported_rows":REPORTED,"remaining_clear_filings":len(clear)-len(SCOPE),"remaining_clear_reported_rows":sum(x["reported_rows"] for x in clear[32:]),
      "validated_tuples":len(rows),"role_clear_only":len(evidence),"canonical_admitted":0,"rejected_filings":len(rejects),"excluded_rows":excluded,
      "rejection_reasons":dict(collections.Counter(x["reason"] for x in rejects)),"rejected_ordinals":sum(len(x.get("rejected_ordinals",[])) for x in rejects),
      "rejected_ordinal_diagnostic_counts":dict(collections.Counter(y["diagnostic_literal_difference"] for x in rejects for y in x.get("rejected_ordinals",[]))),
      "reciprocal_pilot_rows":len(pilots),"pilot_by_ticker":dict(collections.Counter(x["ticker_candidate"] for x in pilots)),
      "pilot_class_source_clear":sum(x["source_witness_class_clear"] for x in pilots),"hold_reasons":dict(collections.Counter(h for x in holds for h in x["holds"])),
      "output_pins":pins,"helper_pins":HELPERS,"approved_market_denominator":None,"all_held_pending_current_lineage_identity_overlap":len(rows)}
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    return receipt
if __name__=="__main__":
    c=argparse.ArgumentParser(description=__doc__)
    for k in ("input","shards","output"):c.add_argument("--"+k,type=Path,required=True)
    a=c.parse_args();r=build(a.input,a.shards,a.output)
    print(json.dumps({k:r[k] for k in ("scoped_filings","reported_rows","validated_tuples","rejected_filings","excluded_rows","rejection_reasons","rejected_ordinals","reciprocal_pilot_rows","pilot_class_source_clear","canonical_admitted","remaining_clear_filings","remaining_clear_reported_rows")},sort_keys=True))
