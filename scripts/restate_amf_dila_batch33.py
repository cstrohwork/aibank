"""R45 batch33 exact same-raw five grammatical repairs; zero additional source GET."""
import argparse,hashlib,json
from pathlib import Path
from unittest.mock import patch
import fetch_amf_dila_threshold as f
from stage_amf_dila_batch33 import NAMES,paths,digest,dump,check,replay,OFFSET
from stage_amf_dila_batch27 import copy_top
NAMES=NAMES+['thirtyfirst']
GUARD='2b8b5c3790c9228e517974ca6490ec1843b19cf1764b7aa337a48478ca27d550'
EXPECTED={
 '642612_20260817':('226C1278','Goldman Sachs International','2965426','2026-08-05','2026-08-11','4.95','4.82','FR0000051807','59874365','61507515',True),
 '642611_20260817':('226C1277','Goldman Sachs International','13784162','2026-08-06','2026-08-11','7.44','5.16','FR0013451333','185270000','267384783',True),
 '642604_20260817':('226C1271','Morgan Stanley','3094234','2026-08-03','2026-08-07','5.17','5.03','FR0000051807','59874365','61507515',False),
 '642603_20260817':('226C1270','Goldman Sachs International','3024933','2026-08-04','2026-08-10','5.05','4.92','FR0000051807','59874365','61507515',True),
 '642602_20260817':('226C1269','Goldman Sachs International','13282697','2026-08-05','2026-08-11','7.17','4.97','FR0013451333','185270000','267384783',True),
}

def main(p,q):
    for n,h in PINS.items():assert digest(p/n)==h,n
    old=json.loads((p/'receipt.json').read_text());check(p,old)
    pages=[f.validate_index(x.read_bytes(),12)['results'] for x in paths(p,NAMES)+[p/'prior-index.json',p/'index.json']]
    key=lambda r:(r['uin_idt_uin'],r['uin_dat_amf'],f.source_url(r))
    assert all(key(a[-1])==key(b[0]) for a,b in zip(pages,pages[1:]))
    ids=[r['uin_idt_uin'] for i,page in enumerate(pages) for r in (page[1:] if i else page)]
    assert len(ids)==len(set(ids))==357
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
            number,name,n,cross,receipt,cp,vp,isin,den,vden,individual=EXPECTED[id]
            row=json.loads((d/'positions.jsonl').read_text())
            assert b['notice_number']==number and row['reported_holder_name']==name and row['reported_isin']==isin
            assert row['reported_threshold_share_equivalent_count']==row['reported_threshold_voting_rights_total']==n
            assert row['reported_threshold_position_date']==cross and row['declaration_received_date']==receipt
            assert row['reported_capital_interest_pct']==cp and row['reported_voting_rights_pct']==vp
            assert row['reported_capital_denominator']==den and row['voting_rights_denominator']==vden
            assert individual==('reported_individual_threshold_scope_basis' in row)
            assert row['ultimate_parent_id'] is None and row['shares'] is None and row['trade_date'] is None
            assert a['counts']['positions']==0 and a['counts']['quarantined']==1 and b['counts']['positions']==1 and b['counts']['quarantined']==0
            changes[id]={'source_record_id':id,'old_source_raw_sha256':a['sha256'],'old_counts':a['counts'],'new_counts':b['counts'],'old_manifest_sha256':a['manifest_sha256'],'new_manifest_sha256':b['manifest_sha256'],'reported_holder_name':name,'explicit_position_date':cross,'explicit_declaration_received_date':receipt,'reported_nonadditive_share_equivalents':n,'reported_nonadditive_vote_equivalents':n}
        else:assert a==b
    assert len(changes)==5 and sum(x['counts']['positions'] for x in r['results'])==11 and sum(x['counts']['quarantined'] for x in r['results'])==0
    replay(q,r,OFFSET,NAMES)
    dump(q/'recovery-status.json',{'source':'DILA/AMF public threshold notices','original_artifact_id':17895427603,'original_run_id':51905461144,
      'original_receipt_sha256':digest(p/'receipt.json'),'restated_receipt_sha256':digest(q/'receipt.json'),'retained_original_source_documents':11,
      'changed_documents':changes,'remaining_held_sources':[],'new_positions':5,'resolved_whole_holds':5,'remaining_whole_holds':0,'remaining_partial_holds':0,
      'quarantine_rows':0,'logical_source_requests':0,'canonical_eligible':0,'canonical_merge_performed':False,'offline_replayed_manifests':11,
      'source_scope_policy':'Four GSI individual threshold rows and independently corroborated separate non-crossing parent table excluded; no parent identity or inferred beneficial position. Morgan Stanley exact nested corporate declarant scope; derivative components not additional holdings.',
      'license':'DILA Open Licence; attribution, correction and privacy duties','results':r['results']})
PINS={'642602_20260817.json': '645445d5347d79efb77965a930f202a211be5cb6dbfed7b531590c1796d32637', '642603_20260817.json': 'bc8bf99c8d4d6498d7e0a227f2fb547f530cb65efd5b914043adb5c4d90c86ee', '642604_20260817.json': '0dcc954cdb60b66128a9054606fe4c521f219a93e7e391b9ad48a4669e9b1316', '642606_20260817.json': 'e1ebe0312c832a7b1a679b555068c0f63a53cfe9cef874cf552eea6c1bfa6d47', '642607_20260817.json': '602e1d451366ca3dda52bb79b38d27843bf13c9e9b9351077531468406b6ac4f', '642608_20260817.json': '149b55caefbb476d23c77057899f3cea3e4d00993e5c23e67e42bfb2a9921684', '642609_20260817.json': '7075d6a2153bd6072bae99f11342db0c8168c859bcaed4332aeece8cba4b20d0', '642610_20260817.json': 'ca03ee6d1395e4368d8c836ac22e43fce71fcf4e140bfcc604611e33024a3cae', '642611_20260817.json': '0aa73a920897dc49dadf3087b2e888b2ce8be12fa74e7299a71c949a2e9d11c8', '642612_20260817.json': 'e110b1c9f40f069cb4545a398d47c8c805dbd317db4a7e40d125224b0e9b3e58', '642613_20260817.json': '9668cd01fa1a83f6302dfe313b2aab28e55250cc686295b7ab1264723a91de55', 'amf-batch33-status.json': '99c7f876d33dba28228071fad0c294107271cb81b9c53694923ebed941e96e16', 'budget.json': 'bc5e36e6e45e95e14737ce2dd29603d152808ffd561c0027820e1cc092989c3c', 'eighteenth-index.json': '5b3adf458cd4abdd4705aa5a792a8d9737f5871515442fd6bb1605a3daf65d28', 'eighth-index.json': '3522dc4aa715d460429f3be32af3ca554b45803da4e1cdac60ce09c64e723c18', 'eleventh-index.json': 'cdddf15a743a42a3bacd4b51be1cb310983ba00633e83926836e4940e11b81f1', 'fifteenth-index.json': '720ef28008620472611ee7842d0e3ec29f6dcd95ab6bb360ccc196b739d7ea94', 'fifth-index.json': 'fa5743dee7e1b419bad0b5ac0aa2fc92906b3cde7fdfbf6407a57812654f8241', 'first-index.json': '7d2f5981b45d2f8cf2c520b97f93ba455816c6435119c5962cabd685a6c5868f', 'fourteenth-index.json': 'e74108b253000636c8ebe2b9be4f97b5ce9872757f2d00dafd50dca4a26b1ffd', 'fourth-index.json': '896bddbf0bb570c1e94371072fcd0b2854c51b1a5799b2687dec5bb980652266', 'index-checkpoint.json': 'aa74b761c8399903e5fcdc956abfd46ae785b3e3d66f0f783bbf737cae4a7010', 'index.json': '9c07a2a4118bf06a0e311dd7f1240cd56cd2d22de05595f313770bd82386b9f2', 'nineteenth-index.json': '77d6712d122e7f67d345ad90e39ffafab8fe2d92e790536d5cbbf3f56f124d3a', 'ninth-index.json': 'ddd9720dfde50de32007d9b04e7469062f2e28069f9fde8c9df9a1e6e074ad79', 'prior-index.json': '9b4d27413d786f9b72451ac17f7a95a05a865e00a1b5d51f143ba03bf0b77dea', 'prior-review.json': 'e9db27f9364faef24822bd3ad2ec2fc72aefe2d5552b7b6c0171df0ae78bdcf2', 'receipt.json': '15975ba2bdf5da3d8a8276070d5825cc69e5289226db5d2ee89821d459583399', 'second-index.json': '8bac0de7c95de8696f019ee6de4e241d2b2aa14264786bb7545fdfe6fe189145', 'seventeenth-index.json': '58bf537f6f409c02b09292f5f54be921796137928eb390af06ad27fe2ec7bca8', 'seventh-index.json': 'a16bb9836a0afffe4846971efdd4ae8f090933abe0fa1f9cc5a61b7b781acc9b', 'sixteenth-index.json': '2adceb71404995029855452168365a363973aa220516fa35dde42c3c3c4e2142', 'sixth-index.json': '565f3cf3b7f73d9bf1d2a638eef86163f6a42eaf981c6cf77c3d5000ac77a681', 'tenth-index.json': 'd433821813faede17e1683d6ee16317f7e3e4d3f601e9f0110ee00817db24b4a', 'third-index.json': 'a2862abf907010825e7c07c8f147574a0a0b1922e30e1b61a9457d64083826ab', 'thirteenth-index.json': '99e64b860fe118861732e837554bfb92fa51c113543ad2336d6b2989dde7cca9', 'thirtieth-index.json': 'eb4bef792e819f5d8076e186d5d37a51e89f1e7118037cf67f459fc188bc0ad6', 'thirtyfirst-index.json': '82a0d3a6c58e315302b6ad280e55c11777cb9706a142b9495847a6cd1fe57b1e', 'twelfth-index.json': '2aa8252594b38dccb5be3af51a347607a2023ba82a8e3f414c6548da7f5cd07e', 'twentieth-index.json': '0b126ea97a8c858e440abc471b379e8abbc8b46755df663ae13f867a611bcaeb', 'twentyeighth-index.json': 'c9136052eb792d43f203e462b3798dc65909d8b67a3f293c162de92f9e7fbfcd', 'twentyfifth-index.json': 'ca9917bc7c85bd412f8ac4a778cdc19c026a27229c93406932b48cc4d83e5108', 'twentyfirst-index.json': 'd95d717ffea94df7b9088d4dd6213f03aee9c33bdb474be783e8f31b0fc87df8', 'twentyfourth-index.json': 'd9cb1d2c3a93a81af6ef4844821c597e55bcab2229c8340987f5ea0a3f1b906a', 'twentyninth-index.json': '7147ce3cb790ed496161c911c424e27c3a37e51e576114295d08917c9e2677d0', 'twentysecond-index.json': 'ffb9d479cb9c1c9a61031080349b79c53089bc36476adf654d67a5edaabea08f', 'twentyseventh-index.json': '8e1d8d65a56d7f84e274e09804d9667407b0e44acdd9f262b852edd208047d20', 'twentysixth-index.json': 'dbe0532f7cf2df42cebe3a40ea7d88d3e21265549547520660d7b08e8309ba17', 'twentythird-index.json': '267ef03b865a780be50c91ed71e13e510579252c49618cc639da1afd238ce4c6'}
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('prior',type=Path);a.add_argument('output',type=Path);n=a.parse_args();main(n.prior,n.output)
