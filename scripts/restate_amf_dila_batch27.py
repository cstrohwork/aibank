"""Reviewed exact-raw batch27 interpretation only, zero source GETs."""
import argparse,hashlib,json
from pathlib import Path
from unittest.mock import patch
import fetch_amf_dila_threshold as f
from stage_amf_dila_batch27 import NAMES, paths,digest,dump,check,copy_top,replay

NAMES=NAMES+['twentyfifth']
PINS={'eighteenth-index.json': '5b3adf458cd4abdd4705aa5a792a8d9737f5871515442fd6bb1605a3daf65d28', 'eighth-index.json': '3522dc4aa715d460429f3be32af3ca554b45803da4e1cdac60ce09c64e723c18', 'eleventh-index.json': 'cdddf15a743a42a3bacd4b51be1cb310983ba00633e83926836e4940e11b81f1', 'fifteenth-index.json': '720ef28008620472611ee7842d0e3ec29f6dcd95ab6bb360ccc196b739d7ea94', 'fifth-index.json': 'fa5743dee7e1b419bad0b5ac0aa2fc92906b3cde7fdfbf6407a57812654f8241', 'first-index.json': '7d2f5981b45d2f8cf2c520b97f93ba455816c6435119c5962cabd685a6c5868f', 'fourteenth-index.json': 'e74108b253000636c8ebe2b9be4f97b5ce9872757f2d00dafd50dca4a26b1ffd', 'fourth-index.json': '896bddbf0bb570c1e94371072fcd0b2854c51b1a5799b2687dec5bb980652266', 'nineteenth-index.json': '77d6712d122e7f67d345ad90e39ffafab8fe2d92e790536d5cbbf3f56f124d3a', 'ninth-index.json': 'ddd9720dfde50de32007d9b04e7469062f2e28069f9fde8c9df9a1e6e074ad79', 'prior-index.json': 'dbe0532f7cf2df42cebe3a40ea7d88d3e21265549547520660d7b08e8309ba17', 'second-index.json': '8bac0de7c95de8696f019ee6de4e241d2b2aa14264786bb7545fdfe6fe189145', 'seventeenth-index.json': '58bf537f6f409c02b09292f5f54be921796137928eb390af06ad27fe2ec7bca8', 'seventh-index.json': 'a16bb9836a0afffe4846971efdd4ae8f090933abe0fa1f9cc5a61b7b781acc9b', 'sixteenth-index.json': '2adceb71404995029855452168365a363973aa220516fa35dde42c3c3c4e2142', 'sixth-index.json': '565f3cf3b7f73d9bf1d2a638eef86163f6a42eaf981c6cf77c3d5000ac77a681', 'tenth-index.json': 'd433821813faede17e1683d6ee16317f7e3e4d3f601e9f0110ee00817db24b4a', 'third-index.json': 'a2862abf907010825e7c07c8f147574a0a0b1922e30e1b61a9457d64083826ab', 'thirteenth-index.json': '99e64b860fe118861732e837554bfb92fa51c113543ad2336d6b2989dde7cca9', 'twelfth-index.json': '2aa8252594b38dccb5be3af51a347607a2023ba82a8e3f414c6548da7f5cd07e', 'twentieth-index.json': '0b126ea97a8c858e440abc471b379e8abbc8b46755df663ae13f867a611bcaeb', 'twentyfifth-index.json': 'ca9917bc7c85bd412f8ac4a778cdc19c026a27229c93406932b48cc4d83e5108', 'twentyfirst-index.json': 'd95d717ffea94df7b9088d4dd6213f03aee9c33bdb474be783e8f31b0fc87df8', 'twentyfourth-index.json': 'd9cb1d2c3a93a81af6ef4844821c597e55bcab2229c8340987f5ea0a3f1b906a', 'twentysecond-index.json': 'ffb9d479cb9c1c9a61031080349b79c53089bc36476adf654d67a5edaabea08f', 'twentythird-index.json': '267ef03b865a780be50c91ed71e13e510579252c49618cc639da1afd238ce4c6', 'index.json': '8e1d8d65a56d7f84e274e09804d9667407b0e44acdd9f262b852edd208047d20', 'receipt.json': '52880e606020d0131793806c19db4fd2484a11d1251493710e13f3d568d66238', 'amf-batch27-status.json': '0321ce8ab3b0e6f137bd9e8079410d5f0fe4a66c4e358fb89291bd3103ebb3d3', 'budget.json': '3c1c911317a7c4ab88d425423516e3e478d596044a71ef1fc9da002a2516ad82'}
def main(p,q):
    for name,sha in PINS.items():assert digest(p/name)==sha,name
    indexes=paths(p,NAMES)+[p/'prior-index.json',p/'index.json']
    pages=[f.validate_index(x.read_bytes(),12)['results'] for x in indexes]
    key=lambda r:(r['uin_idt_uin'],r['uin_dat_amf'],f.source_url(r))
    assert all(key(a[-1])==key(b[0]) for a,b in zip(pages,pages[1:]))
    ids=[r['uin_idt_uin'] for i,page in enumerate(pages) for r in (page[1:] if i else page)]
    assert len(ids)==len(set(ids))==291
    assert hashlib.sha256(('\n'.join(sorted(ids))+'\n').encode()).hexdigest()=='e7d508e9b512c038ab6d5275cc233bdb9ed5b7e6e8acf683e007b0b8b04cf6e6'
    old=json.loads((p/'receipt.json').read_text());check(p,old)
    copy_top(p,q)
    with patch.object(f,'get',side_effect=AssertionError('no source refetch')):
        r=f.batch(q,offset=279,limit=12,prior_index=q/'prior-index.json',earlier_indexes=paths(q,NAMES))
    assert {k:v for k,v in r.items() if k!='results'}=={k:v for k,v in old.items() if k!='results'}
    check(q,r)
    expected={'646605_20260921':('2884929','2026-09-02',0),'646603_20260921':('39204392','2026-09-02',0),'646596_20260921':('1815087','2026-09-01',1)}
    changes=[]
    for a,b in zip(old['results'],r['results']):
        assert a['source_record_id']==b['source_record_id'] and a['sha256']==b['sha256'] and a['retrieved_at']==b['retrieved_at'] and b['status']=='staged'
        id=a['source_record_id']
        if id in expected:
            number,date,nq=expected[id]
            d=q/'staged/amf_dila_threshold_notice'/b['sha256']
            rows=[json.loads(x) for x in (d/'positions.jsonl').read_text().splitlines()]
            assert len(rows)==1 and rows[0]['reported_threshold_share_equivalent_count']==number and rows[0]['reported_threshold_position_date']==date
            assert a['counts']['positions']==0 and b['counts']['positions']==1 and b['counts']['quarantined']==nq
            if id=='646596_20260921':
                hold=json.loads((d/'quarantine.jsonl').read_text())
                assert hold['reported_assimilation_subset_equivalent_count']=='1251394' and hold['reported_assimilation_component_sum']=='1420643'
            if id=='646603_20260921':assert 'reported_self_declaring_fund_scope_basis' in rows[0]
        elif id=='646601_20260921':
            assert a['counts']==b['counts']
            d=q/'staged/amf_dila_threshold_notice'/b['sha256']
            rows=[json.loads(x) for x in (d/'positions.jsonl').read_text().splitlines()]
            assert len(rows)==1 and 'reported_declarant_client_fund_mandate_basis' in rows[0]
            prior=json.loads((p/'staged/amf_dila_threshold_notice'/a['sha256']/'positions.jsonl').read_text())
            assert {k:v for k,v in rows[0].items() if k!='reported_declarant_client_fund_mandate_basis'}==prior
        else:assert a==b
        if a!=b:changes.append({'source_record_id':id,'old_counts':a['counts'],'new_counts':b['counts'],'old_manifest_sha256':a['manifest_sha256'],'new_manifest_sha256':b['manifest_sha256']})
    assert len(r['results'])==11 and len(changes)==4
    assert sum(x['counts']['positions'] for x in r['results'])==11 and sum(x['counts']['quarantined'] for x in r['results'])==3
    replay(q,r,279,NAMES)
    dump(q/'recovery-status.json',{'source':'DILA/AMF public category 023000 threshold notices','original_artifact_id':17881025444,'original_run_id':51868222699,
      'original_receipt_sha256':digest(p/'receipt.json'),'restated_receipt_sha256':digest(q/'receipt.json'),'retained_original_source_documents':11,
      'changed_documents':changes,'new_positions':3,'resolved_whole_holds':3,'new_partial_holds':1,'remaining_whole_holds':2,'quarantine_rows':3,
      'logical_source_requests':0,'canonical_eligible':0,'canonical_merge_performed':False,'offline_replayed_manifests':11,
      'license':'DILA Open Licence; attribution, correction and privacy duties','results':r['results']})
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('prior',type=Path);ap.add_argument('output',type=Path);a=ap.parse_args();main(a.prior,a.output)
