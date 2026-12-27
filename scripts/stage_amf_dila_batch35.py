"""R47 France DILA bounded disjoint source stage after immutable R47 same-raw restatement."""
import argparse, hashlib, json, shutil, time, subprocess
from pathlib import Path
from unittest.mock import patch
import fetch_amf_dila_threshold as f
from stage_amf_dila_batch34 import NAMES, paths,digest,dump,check,replay

NAMES=NAMES+['thirtysecond']
EXPECTED_CHAIN='25d2d37208e51ee37aeabcf7c5021568bf5ddcd4779dbbcb28b796898aa8d413'
ANCHOR='642572_20260817'
ANCHOR_TIME='2026-08-17T10:09:49+00:00'
OFFSET=367
PREVIOUS_ARTIFACT=17896894414 # original source vintage; restated in same run
PREVIOUS_RUN=51911939419
def guard(p):
    for name,sha in PINS.items():assert digest(p/name)==sha,name
    pages=[f.validate_index(x.read_bytes(),f.MAX_DOCS)['results'] for x in paths(p,NAMES)+[p/'prior-index.json',p/'index.json']]
    key=lambda r:(r['uin_idt_uin'],r['uin_dat_amf'],f.source_url(r))
    assert all(key(a[-1])==key(b[0]) for a,b in zip(pages,pages[1:]))
    ids=[r['uin_idt_uin'] for i,page in enumerate(pages) for r in (page[1:] if i else page)]
    assert len(ids)==len(set(ids))==OFFSET+1
    assert hashlib.sha256(('\n'.join(sorted(ids))+'\n').encode()).hexdigest()==EXPECTED_CHAIN
    assert pages[-1][-1]['uin_idt_uin']==ANCHOR and pages[-1][-1]['uin_dat_amf']==ANCHOR_TIME
    return ids

def review_prior(p):
    old=json.loads((p/'receipt.json').read_text());check(p,old)
    replay(p,old,356,NAMES)
    recovery=json.loads((p/'recovery-status.json').read_text())
    assert recovery['restated_receipt_sha256']==digest(p/'receipt.json')
    assert recovery['new_positions']==4 and recovery['logical_source_requests']==0
    assert recovery['remaining_held_sources']==['642575_20260817','642596_20260817']
    assert len(old['results'])==11 and sum(x['counts']['positions'] for x in old['results'])==9 and sum(x['counts']['quarantined'] for x in old['results'])==2
    return {'prior_artifact_id':PREVIOUS_ARTIFACT,'prior_receipt_sha256':digest(p/'receipt.json'),
      'prior_documents_replayed':11,'prior_positions_unchanged':9,'reviewed_holds':recovery['remaining_held_sources'],
      'logical_source_requests':0,'canonical_merge_performed':False}

def acquire(p,q):
    ids=guard(p)
    prior_review=review_prior(p)
    q.mkdir()
    dump(q/'prior-review.json',prior_review)
    for x in paths(p,NAMES):shutil.copy2(x,q/x.name)
    shutil.copy2(p/'prior-index.json',q/'thirtythird-index.json')
    shutil.copy2(p/'index.json',q/'prior-index.json')
    names=NAMES+['thirtythird']
    calls=[];original=f.get;start=time.monotonic()
    def measured(url):
        if len(calls)>=12:raise RuntimeError('source budget exhausted')
        calls.append(url)
        return original(url)
    err=None
    try:
        with patch.object(f,'get',side_effect=measured):
            r=f.batch(q,offset=OFFSET,limit=12,prior_index=q/'prior-index.json',earlier_indexes=paths(q,names))
    except Exception as e:
        err=type(e).__name__+': '+str(e)
        r=None
    b={'logical_requests':len(calls),'catalogue_queries':sum('/records?' in u for u in calls),'document_requests':sum('/records?' not in u for u in calls),
       'duration_seconds':round(time.monotonic()-start,3),'max_source_attempts':len(calls)*2,'max_bytes_each':f.MAX_BYTES,'raw_pdf_bytes':sum(x.stat().st_size for x in q.glob('*.pdf'))}
    dump(q/'budget.json',b)
    if r is None:
        dump(q/'amf-batch35-status.json',{'canonical_eligible':0,'canonical_merge_performed':False,'budget':b,'error':err});raise RuntimeError(err)
    assert r['anchor']['previous_ids']==sorted(ids) and r['anchor']['excluded_anchor_id']==ANCHOR
    assert not set(ids)&{x['source_record_id'] for x in r['results']}
    assert 0<len(r['results'])<=11 and b['logical_requests']<=12 and b['catalogue_queries']==1 and b['document_requests']==len(r['results'])
    check(q,r)
    all_ok=all(x['status']=='staged' for x in r['results'])
    if all_ok:replay(q,r,OFFSET,names)
    dump(q/'amf-batch35-status.json',{'source':'DILA/AMF public category 023000 threshold notices','prior_effective_artifact_id':PREVIOUS_ARTIFACT,
        'prior_review_sha256':digest(q/'prior-review.json'),'source_category_document_denominator':r['source_category_document_denominator'],
        'budget':b,'anchor':r['anchor'],'canonical_eligible':0,'canonical_merge_performed':False,
        'offline_replayed_manifests':len(r['results']) if all_ok else 0,
        'license':'DILA Open Licence; attribution, correction and privacy duties; no individual personal holder data onward dissemination','results':r['results']})
    assert all_ok,'partial source result; retain and correct same-raw offline only'

PINS={'642572_20260817.json': '29dafd6bae31beebe3ca76ec9282f10c28f4233eef30b6ae0db71f6de1f52d65', '642573_20260817.json': '0823309884258ce617abf83e1ec90cc2586817cf34e0349efb76b85b9fc239ae', '642574_20260817.json': 'bbca8edf9acb1d4a51866f724cc58d4d056c5262a460f2bd35c7c6ef05f84cd5', '642575_20260817.json': '2e19cb7b950eac16c2e9ffd747b22b595384b642776bdc1f360bdde304145bbf', '642593_20260817.json': 'e6b79cc521d76255716a36aaae7544c10a009aff4948c4f096a70726e207d43b', '642595_20260817.json': '50a1ac67c58349fc1c001503e5339468493eebbf73320b3f05289503a9105062', '642596_20260817.json': 'c693b4e53ab30b1ab5f492ede9ef88cb28d98b8e41f08540a0357e142c73fffc', '642597_20260817.json': '9656d2c4d609e6af644591094214a1d43b86abd758a4b0cbd1de44a665755c80', '642598_20260817.json': '80c5df98e079880144d82de6c3e5c55a446fd4a297ab0fb1f6f9a7075c832596', '642599_20260817.json': '8d49f16d5a5939a04ce9f55da1d86c9183ef3da5b7e8682bec048dc41d902329', '642600_20260817.json': 'f72cf6f5e310f3c3460c2c1e3561b872103ef96aeb91968e9a810c7da7abb4b5', 'amf-batch34-status.json': '905f10b11131e7f2d772c8a279d94be98554d650ad84413a5a616fee12ccdc2b', 'budget.json': '512ec25d7fa1ffbab03c64ec70474d4b4f51797926629cc19e85b9ae88717c96', 'eighteenth-index.json': '5b3adf458cd4abdd4705aa5a792a8d9737f5871515442fd6bb1605a3daf65d28', 'eighth-index.json': '3522dc4aa715d460429f3be32af3ca554b45803da4e1cdac60ce09c64e723c18', 'eleventh-index.json': 'cdddf15a743a42a3bacd4b51be1cb310983ba00633e83926836e4940e11b81f1', 'fifteenth-index.json': '720ef28008620472611ee7842d0e3ec29f6dcd95ab6bb360ccc196b739d7ea94', 'fifth-index.json': 'fa5743dee7e1b419bad0b5ac0aa2fc92906b3cde7fdfbf6407a57812654f8241', 'first-index.json': '7d2f5981b45d2f8cf2c520b97f93ba455816c6435119c5962cabd685a6c5868f', 'fourteenth-index.json': 'e74108b253000636c8ebe2b9be4f97b5ce9872757f2d00dafd50dca4a26b1ffd', 'fourth-index.json': '896bddbf0bb570c1e94371072fcd0b2854c51b1a5799b2687dec5bb980652266', 'index-checkpoint.json': '4e3a7a6f0d90f9225749a508ad1979ef17d8d729885140a55601a522122465e8', 'index.json': '7b67e036a38211fc8b097d56dbbddf263670466efe9adf01ccea691088f0048e', 'nineteenth-index.json': '77d6712d122e7f67d345ad90e39ffafab8fe2d92e790536d5cbbf3f56f124d3a', 'ninth-index.json': 'ddd9720dfde50de32007d9b04e7469062f2e28069f9fde8c9df9a1e6e074ad79', 'prior-index.json': '9c07a2a4118bf06a0e311dd7f1240cd56cd2d22de05595f313770bd82386b9f2', 'prior-review.json': '86a2cb09ed1af63a3265790de158e0c81d26167391b696ae22954128b9113c11', 'receipt.json': '1fca416d5ad2808271f182dffc24a68f8c267b5e3317bd23916865372f6a4edc', 'recovery-status.json': '9b452561aabc741859a1dec8359be576af8e07bfb1e114ecd2ffed761faa25e4', 'second-index.json': '8bac0de7c95de8696f019ee6de4e241d2b2aa14264786bb7545fdfe6fe189145', 'seventeenth-index.json': '58bf537f6f409c02b09292f5f54be921796137928eb390af06ad27fe2ec7bca8', 'seventh-index.json': 'a16bb9836a0afffe4846971efdd4ae8f090933abe0fa1f9cc5a61b7b781acc9b', 'sixteenth-index.json': '2adceb71404995029855452168365a363973aa220516fa35dde42c3c3c4e2142', 'sixth-index.json': '565f3cf3b7f73d9bf1d2a638eef86163f6a42eaf981c6cf77c3d5000ac77a681', 'tenth-index.json': 'd433821813faede17e1683d6ee16317f7e3e4d3f601e9f0110ee00817db24b4a', 'third-index.json': 'a2862abf907010825e7c07c8f147574a0a0b1922e30e1b61a9457d64083826ab', 'thirteenth-index.json': '99e64b860fe118861732e837554bfb92fa51c113543ad2336d6b2989dde7cca9', 'thirtieth-index.json': 'eb4bef792e819f5d8076e186d5d37a51e89f1e7118037cf67f459fc188bc0ad6', 'thirtyfirst-index.json': '82a0d3a6c58e315302b6ad280e55c11777cb9706a142b9495847a6cd1fe57b1e', 'thirtysecond-index.json': '9b4d27413d786f9b72451ac17f7a95a05a865e00a1b5d51f143ba03bf0b77dea', 'twelfth-index.json': '2aa8252594b38dccb5be3af51a347607a2023ba82a8e3f414c6548da7f5cd07e', 'twentieth-index.json': '0b126ea97a8c858e440abc471b379e8abbc8b46755df663ae13f867a611bcaeb', 'twentyeighth-index.json': 'c9136052eb792d43f203e462b3798dc65909d8b67a3f293c162de92f9e7fbfcd', 'twentyfifth-index.json': 'ca9917bc7c85bd412f8ac4a778cdc19c026a27229c93406932b48cc4d83e5108', 'twentyfirst-index.json': 'd95d717ffea94df7b9088d4dd6213f03aee9c33bdb474be783e8f31b0fc87df8', 'twentyfourth-index.json': 'd9cb1d2c3a93a81af6ef4844821c597e55bcab2229c8340987f5ea0a3f1b906a', 'twentyninth-index.json': '7147ce3cb790ed496161c911c424e27c3a37e51e576114295d08917c9e2677d0', 'twentysecond-index.json': 'ffb9d479cb9c1c9a61031080349b79c53089bc36476adf654d67a5edaabea08f', 'twentyseventh-index.json': '8e1d8d65a56d7f84e274e09804d9667407b0e44acdd9f262b852edd208047d20', 'twentysixth-index.json': 'dbe0532f7cf2df42cebe3a40ea7d88d3e21265549547520660d7b08e8309ba17', 'twentythird-index.json': '267ef03b865a780be50c91ed71e13e510579252c49618cc639da1afd238ce4c6'}
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('prior',type=Path);a.add_argument('output',type=Path)
    n=a.parse_args();acquire(n.prior,n.output)

