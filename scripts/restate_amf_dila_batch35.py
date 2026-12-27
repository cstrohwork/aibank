"""R48 four pinned source scope corrections, no fresh source GET."""
import argparse,hashlib,json
from pathlib import Path
from unittest.mock import patch
import fetch_amf_dila_threshold as f
from stage_amf_dila_batch35 import NAMES,paths,digest,dump,check,replay,OFFSET
from stage_amf_dila_batch27 import copy_top
NAMES=NAMES+['thirtythird']
GUARD='d7dae75e9ac0e4bc3c10d8e2f5b49641b28248e5ea1f278702abe25cca5e8b54'
EXPECTED={
 '642571_20260817':('226C1232','Morgan Stanley','3018573','3018573','2026-07-30','2026-08-05','5.04','4.91','FR0000051807','59874365','61507920'),
 '642559_20260817':('226C1207','The Goldman Sachs Group, Inc','13641589','13641589','2026-07-29','2026-07-29','5.55','4.93','FR0013176526','245607624','276898916'),
 '642569_20260817':('226C1230','Goldman Sachs International','13222771','13222771','2026-07-30','2026-08-04','7.14','4.95','FR0013451333','185270000','267305894'),
 '642568_20260817':('226C1229','BlackRock, Inc.','6010584','6010584','2026-08-04','2026-08-05','6.13','5.004','FR0000130452','98000000','120115073'),
}
HOLDS={'642566_20260817','642563_20260817','642570_20260817'}
PARTIAL='642569_20260817'
def main(p,q):
    for n,h in PINS.items():assert digest(p/n)==h,n
    old=json.loads((p/'receipt.json').read_text());check(p,old)
    pages=[f.validate_index(x.read_bytes(),12)['results'] for x in paths(p,NAMES)+[p/'prior-index.json',p/'index.json']]
    key=lambda r:(r['uin_idt_uin'],r['uin_dat_amf'],f.source_url(r))
    assert all(key(a[-1])==key(b[0]) for a,b in zip(pages,pages[1:]))
    ids=[r['uin_idt_uin'] for i,page in enumerate(pages) for r in (page[1:] if i else page)]
    assert len(ids)==len(set(ids))==379
    assert hashlib.sha256(('\n'.join(sorted(ids))+'\n').encode()).hexdigest()==GUARD
    copy_top(p,q)
    with patch.object(f,'get',side_effect=AssertionError('no source GET')):
        r=f.batch(q,offset=OFFSET,limit=12,prior_index=q/'prior-index.json',earlier_indexes=paths(q,NAMES))
    assert {k:v for k,v in r.items() if k!='results'}=={k:v for k,v in old.items() if k!='results'}
    check(q,r);changes={}
    for a,b in zip(old['results'],r['results']):
        id=a['source_record_id']
        assert all(a[k]==b[k] for k in ('source_record_id','sha256','retrieved_at','source_url'))
        d=q/'staged/amf_dila_threshold_notice'/b['sha256']
        if id in EXPECTED:
            number,name,n,v,cross,receipt,cp,vp,isin,den,vden=EXPECTED[id]
            row=json.loads((d/'positions.jsonl').read_text())
            assert b['notice_number']==number and row['reported_holder_name']==name and row['reported_isin']==isin
            assert row['reported_threshold_share_equivalent_count']==n and row['reported_threshold_voting_rights_total']==v
            assert row['reported_threshold_position_date']==cross and row['declaration_received_date']==receipt
            assert row['reported_capital_interest_pct']==cp and row['reported_voting_rights_pct']==vp
            assert row['reported_capital_denominator']==den and row['voting_rights_denominator']==vden
            if id==PARTIAL:
                assert 'reported_individual_threshold_scope_basis' in row
                hold=json.loads((d/'quarantine.jsonl').read_text())
                assert hold['reason']=='non_crossing_scope_narrative_table_amount_conflict'
                assert hold['reported_narrative_equivalent_count']=='13589052' and hold['reported_table_equivalent_count']=='3589052'
            if id=='642568_20260817':
                assert row['reported_excluded_client_share_equivalent_count']=='640712'
                assert row['reported_excluded_client_amount_footnote']==2
            assert row['ultimate_parent_id'] is None and row['shares'] is None and row['trade_date'] is None
            assert a['counts']['positions']==0 and a['counts']['quarantined']==1 and b['counts']['positions']==1 and b['counts']['quarantined']==int(id==PARTIAL)
            changes[id]={'source_record_id':id,'old_source_raw_sha256':a['sha256'],'old_counts':a['counts'],'new_counts':b['counts'],'old_manifest_sha256':a['manifest_sha256'],'new_manifest_sha256':b['manifest_sha256'],'reported_holder_name':name,'explicit_position_date':cross,'explicit_declaration_received_date':receipt,'reported_nonadditive_share_equivalents':n,'reported_nonadditive_vote_equivalents':v}
        else:
            assert a==b
            assert (b['counts']['quarantined']>0)==(id in HOLDS)
    assert len(changes)==4 and sum(x['counts']['positions'] for x in r['results'])==8 and sum(x['counts']['quarantined'] for x in r['results'])==4
    replay(q,r,OFFSET,NAMES)
    dump(q/'recovery-status.json',{'source':'DILA/AMF public threshold notices','original_artifact_id':17900597136,'original_run_id':51918623612,
      'original_receipt_sha256':digest(p/'receipt.json'),'restated_receipt_sha256':digest(q/'receipt.json'),'retained_original_source_documents':11,
      'changed_documents':changes,'remaining_held_sources':sorted(HOLDS|{PARTIAL}),'new_positions':4,'resolved_whole_holds':4,'remaining_whole_holds':3,'remaining_partial_holds':1,
      'quarantine_rows':4,'logical_source_requests':0,'canonical_eligible':0,'canonical_merge_performed':False,'offline_replayed_manifests':11,
       'source_scope_policy':'MS and VALEO controlled-company nonadditive aggregates, individual FDJ GSI crossing with conflicting non-crossing parent held, EIFFAGE client/fund aggregate with expressly excluded retained-vote client amount. CDC and compound/concert declarations remain held.',
      'license':'DILA Open Licence; attribution, correction and privacy duties','results':r['results']})

PINS={'642559_20260817.json': '88dff34f55830989e681a157ded14dbd4f83057302a699bc58e3893b43e8f04b', '642560_20260817.json': 'd101d1923228aafa8d55c9168678879e79bb9d1f48e5d36bcf1c99a4f40dfee1', '642561_20260817.json': '4ffd2357687819e6e8685b3b8c21c4d7f009146bd1fb75cf8b81a7b6fda45d07', '642563_20260817.json': 'e7409709aba30e43c7f4ebb396ec967e2f609a30ba9af4f0a4ed9a93310b1b71', '642565_20260817.json': '03bedf0ca6a4e8927594ba90b54d9e6b1a396a8e92b92d3c34ae5a82adc116fa', '642566_20260817.json': 'b006bd2ac9b15864bb56df794e969f67f1b60d90328ed465776103d488864447', '642567_20260817.json': '7fb3553cdb124f41e0743726c729372de7e088dc55a3d4ce6df3249c08cf8651', '642568_20260817.json': '5a2af98125c040918ff13a4deaa6caa87b1be9e09ed535b864e67fbf1b1beb2a', '642569_20260817.json': 'f8a163797247481140cf825ddfcdf8f2ea7d65bdef60c90af14f4f234a331c81', '642570_20260817.json': '5e006d3fcb44d28cd4405c01dc18fc61e4b4a7399ab068788e7669eced5e3773', '642571_20260817.json': 'e8f1c1e6bf58884711f35c6d720dccc7d8ef2e020cbe3a0de29515fe15d4ed81', 'amf-batch35-status.json': '5a800cce8acbc33f5f396eb0f9ac3f56f408965dbbc9c2b80cf2e80ecf687b04', 'budget.json': 'cd4ba6b15f54b9cb4ef32b3503776a7b4fc2332a2f5e129a4d4b4800f1aca961', 'eighteenth-index.json': '5b3adf458cd4abdd4705aa5a792a8d9737f5871515442fd6bb1605a3daf65d28', 'eighth-index.json': '3522dc4aa715d460429f3be32af3ca554b45803da4e1cdac60ce09c64e723c18', 'eleventh-index.json': 'cdddf15a743a42a3bacd4b51be1cb310983ba00633e83926836e4940e11b81f1', 'fifteenth-index.json': '720ef28008620472611ee7842d0e3ec29f6dcd95ab6bb360ccc196b739d7ea94', 'fifth-index.json': 'fa5743dee7e1b419bad0b5ac0aa2fc92906b3cde7fdfbf6407a57812654f8241', 'first-index.json': '7d2f5981b45d2f8cf2c520b97f93ba455816c6435119c5962cabd685a6c5868f', 'fourteenth-index.json': 'e74108b253000636c8ebe2b9be4f97b5ce9872757f2d00dafd50dca4a26b1ffd', 'fourth-index.json': '896bddbf0bb570c1e94371072fcd0b2854c51b1a5799b2687dec5bb980652266', 'index-checkpoint.json': '35c4bfcd137c57668f37933fe1560afd3832156a0f427f2c5af51a2ef477264e', 'index.json': 'd2697b5e0df216104f6f678dad19c3b3b6f57540428b39303ccefab9b06a6580', 'nineteenth-index.json': '77d6712d122e7f67d345ad90e39ffafab8fe2d92e790536d5cbbf3f56f124d3a', 'ninth-index.json': 'ddd9720dfde50de32007d9b04e7469062f2e28069f9fde8c9df9a1e6e074ad79', 'prior-index.json': '7b67e036a38211fc8b097d56dbbddf263670466efe9adf01ccea691088f0048e', 'prior-review.json': '4a006f5359f09000894911e46dfdd785a97e970f28b8dbea1904407742c224dd', 'receipt.json': '2e23a9465cb0a439c8f18575fc95f8c5ec7ff5c33f5fd46660b85d1b88c32700', 'second-index.json': '8bac0de7c95de8696f019ee6de4e241d2b2aa14264786bb7545fdfe6fe189145', 'seventeenth-index.json': '58bf537f6f409c02b09292f5f54be921796137928eb390af06ad27fe2ec7bca8', 'seventh-index.json': 'a16bb9836a0afffe4846971efdd4ae8f090933abe0fa1f9cc5a61b7b781acc9b', 'sixteenth-index.json': '2adceb71404995029855452168365a363973aa220516fa35dde42c3c3c4e2142', 'sixth-index.json': '565f3cf3b7f73d9bf1d2a638eef86163f6a42eaf981c6cf77c3d5000ac77a681', 'tenth-index.json': 'd433821813faede17e1683d6ee16317f7e3e4d3f601e9f0110ee00817db24b4a', 'third-index.json': 'a2862abf907010825e7c07c8f147574a0a0b1922e30e1b61a9457d64083826ab', 'thirteenth-index.json': '99e64b860fe118861732e837554bfb92fa51c113543ad2336d6b2989dde7cca9', 'thirtieth-index.json': 'eb4bef792e819f5d8076e186d5d37a51e89f1e7118037cf67f459fc188bc0ad6', 'thirtyfirst-index.json': '82a0d3a6c58e315302b6ad280e55c11777cb9706a142b9495847a6cd1fe57b1e', 'thirtysecond-index.json': '9b4d27413d786f9b72451ac17f7a95a05a865e00a1b5d51f143ba03bf0b77dea', 'thirtythird-index.json': '9c07a2a4118bf06a0e311dd7f1240cd56cd2d22de05595f313770bd82386b9f2', 'twelfth-index.json': '2aa8252594b38dccb5be3af51a347607a2023ba82a8e3f414c6548da7f5cd07e', 'twentieth-index.json': '0b126ea97a8c858e440abc471b379e8abbc8b46755df663ae13f867a611bcaeb', 'twentyeighth-index.json': 'c9136052eb792d43f203e462b3798dc65909d8b67a3f293c162de92f9e7fbfcd', 'twentyfifth-index.json': 'ca9917bc7c85bd412f8ac4a778cdc19c026a27229c93406932b48cc4d83e5108', 'twentyfirst-index.json': 'd95d717ffea94df7b9088d4dd6213f03aee9c33bdb474be783e8f31b0fc87df8', 'twentyfourth-index.json': 'd9cb1d2c3a93a81af6ef4844821c597e55bcab2229c8340987f5ea0a3f1b906a', 'twentyninth-index.json': '7147ce3cb790ed496161c911c424e27c3a37e51e576114295d08917c9e2677d0', 'twentysecond-index.json': 'ffb9d479cb9c1c9a61031080349b79c53089bc36476adf654d67a5edaabea08f', 'twentyseventh-index.json': '8e1d8d65a56d7f84e274e09804d9667407b0e44acdd9f262b852edd208047d20', 'twentysixth-index.json': 'dbe0532f7cf2df42cebe3a40ea7d88d3e21265549547520660d7b08e8309ba17', 'twentythird-index.json': '267ef03b865a780be50c91ed71e13e510579252c49618cc639da1afd238ce4c6'}

if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("prior",type=Path);a.add_argument("output",type=Path);n=a.parse_args();main(n.prior,n.output)
