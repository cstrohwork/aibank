"""R46 France DILA bounded disjoint source stage after immutable R45 restatement."""
import argparse, hashlib, json, shutil, time, subprocess
from pathlib import Path
from unittest.mock import patch
import fetch_amf_dila_threshold as f
from stage_amf_dila_batch33 import NAMES, paths,digest,dump,check,replay

NAMES=NAMES+['thirtyfirst']
EXPECTED_CHAIN='2b8b5c3790c9228e517974ca6490ec1843b19cf1764b7aa337a48478ca27d550'
ANCHOR='642602_20260817'
ANCHOR_TIME='2026-08-17T11:18:05+00:00'
OFFSET=356
PREVIOUS_ARTIFACT=17896060232
PREVIOUS_RUN=51905865347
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
    replay(p,old,345,NAMES)
    recovery=json.loads((p/'recovery-status.json').read_text())
    assert recovery['restated_receipt_sha256']==digest(p/'receipt.json')
    assert recovery['new_positions']==5 and recovery['logical_source_requests']==0
    assert recovery['remaining_held_sources']==[]
    assert len(old['results'])==11 and sum(x['counts']['positions'] for x in old['results'])==11 and sum(x['counts']['quarantined'] for x in old['results'])==0
    return {'prior_artifact_id':PREVIOUS_ARTIFACT,'prior_receipt_sha256':digest(p/'receipt.json'),
      'prior_documents_replayed':11,'prior_positions_unchanged':11,'reviewed_holds':[],
      'logical_source_requests':0,'canonical_merge_performed':False}

def acquire(p,q):
    ids=guard(p)
    prior_review=review_prior(p)
    q.mkdir()
    dump(q/'prior-review.json',prior_review)
    for x in paths(p,NAMES):shutil.copy2(x,q/x.name)
    shutil.copy2(p/'prior-index.json',q/'thirtysecond-index.json')
    shutil.copy2(p/'index.json',q/'prior-index.json')
    names=NAMES+['thirtysecond']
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
        dump(q/'amf-batch34-status.json',{'canonical_eligible':0,'canonical_merge_performed':False,'budget':b,'error':err});raise RuntimeError(err)
    assert r['anchor']['previous_ids']==sorted(ids) and r['anchor']['excluded_anchor_id']==ANCHOR
    assert not set(ids)&{x['source_record_id'] for x in r['results']}
    assert 0<len(r['results'])<=11 and b['logical_requests']<=12 and b['catalogue_queries']==1 and b['document_requests']==len(r['results'])
    check(q,r)
    all_ok=all(x['status']=='staged' for x in r['results'])
    if all_ok:replay(q,r,OFFSET,names)
    dump(q/'amf-batch34-status.json',{'source':'DILA/AMF public category 023000 threshold notices','prior_effective_artifact_id':PREVIOUS_ARTIFACT,
        'prior_review_sha256':digest(q/'prior-review.json'),'source_category_document_denominator':r['source_category_document_denominator'],
        'budget':b,'anchor':r['anchor'],'canonical_eligible':0,'canonical_merge_performed':False,
        'offline_replayed_manifests':len(r['results']) if all_ok else 0,
        'license':'DILA Open Licence; attribution, correction and privacy duties; no individual personal holder data onward dissemination','results':r['results']})
    assert all_ok,'partial source result; retain and correct same-raw offline only'

PINS={'642602_20260817.json': '645445d5347d79efb77965a930f202a211be5cb6dbfed7b531590c1796d32637', '642603_20260817.json': 'bc8bf99c8d4d6498d7e0a227f2fb547f530cb65efd5b914043adb5c4d90c86ee', '642604_20260817.json': '0dcc954cdb60b66128a9054606fe4c521f219a93e7e391b9ad48a4669e9b1316', '642606_20260817.json': 'e1ebe0312c832a7b1a679b555068c0f63a53cfe9cef874cf552eea6c1bfa6d47', '642607_20260817.json': '602e1d451366ca3dda52bb79b38d27843bf13c9e9b9351077531468406b6ac4f', '642608_20260817.json': '149b55caefbb476d23c77057899f3cea3e4d00993e5c23e67e42bfb2a9921684', '642609_20260817.json': '7075d6a2153bd6072bae99f11342db0c8168c859bcaed4332aeece8cba4b20d0', '642610_20260817.json': 'ca03ee6d1395e4368d8c836ac22e43fce71fcf4e140bfcc604611e33024a3cae', '642611_20260817.json': '0aa73a920897dc49dadf3087b2e888b2ce8be12fa74e7299a71c949a2e9d11c8', '642612_20260817.json': 'e110b1c9f40f069cb4545a398d47c8c805dbd317db4a7e40d125224b0e9b3e58', '642613_20260817.json': '9668cd01fa1a83f6302dfe313b2aab28e55250cc686295b7ab1264723a91de55', 'amf-batch33-status.json': '99c7f876d33dba28228071fad0c294107271cb81b9c53694923ebed941e96e16', 'budget.json': 'bc5e36e6e45e95e14737ce2dd29603d152808ffd561c0027820e1cc092989c3c', 'eighteenth-index.json': '5b3adf458cd4abdd4705aa5a792a8d9737f5871515442fd6bb1605a3daf65d28', 'eighth-index.json': '3522dc4aa715d460429f3be32af3ca554b45803da4e1cdac60ce09c64e723c18', 'eleventh-index.json': 'cdddf15a743a42a3bacd4b51be1cb310983ba00633e83926836e4940e11b81f1', 'fifteenth-index.json': '720ef28008620472611ee7842d0e3ec29f6dcd95ab6bb360ccc196b739d7ea94', 'fifth-index.json': 'fa5743dee7e1b419bad0b5ac0aa2fc92906b3cde7fdfbf6407a57812654f8241', 'first-index.json': '7d2f5981b45d2f8cf2c520b97f93ba455816c6435119c5962cabd685a6c5868f', 'fourteenth-index.json': 'e74108b253000636c8ebe2b9be4f97b5ce9872757f2d00dafd50dca4a26b1ffd', 'fourth-index.json': '896bddbf0bb570c1e94371072fcd0b2854c51b1a5799b2687dec5bb980652266', 'index-checkpoint.json': 'aa74b761c8399903e5fcdc956abfd46ae785b3e3d66f0f783bbf737cae4a7010', 'index.json': '9c07a2a4118bf06a0e311dd7f1240cd56cd2d22de05595f313770bd82386b9f2', 'nineteenth-index.json': '77d6712d122e7f67d345ad90e39ffafab8fe2d92e790536d5cbbf3f56f124d3a', 'ninth-index.json': 'ddd9720dfde50de32007d9b04e7469062f2e28069f9fde8c9df9a1e6e074ad79', 'prior-index.json': '9b4d27413d786f9b72451ac17f7a95a05a865e00a1b5d51f143ba03bf0b77dea', 'prior-review.json': 'e9db27f9364faef24822bd3ad2ec2fc72aefe2d5552b7b6c0171df0ae78bdcf2', 'receipt.json': '2aa1274d2a912e1ef20d5697b28fb3dc79ab56b39e65225c571a9a681d0f76d7', 'recovery-status.json': 'eda1493ffdfd1f9979ae02092f215e71347768c6d3a2b5e3616bad1760cc860b', 'second-index.json': '8bac0de7c95de8696f019ee6de4e241d2b2aa14264786bb7545fdfe6fe189145', 'seventeenth-index.json': '58bf537f6f409c02b09292f5f54be921796137928eb390af06ad27fe2ec7bca8', 'seventh-index.json': 'a16bb9836a0afffe4846971efdd4ae8f090933abe0fa1f9cc5a61b7b781acc9b', 'sixteenth-index.json': '2adceb71404995029855452168365a363973aa220516fa35dde42c3c3c4e2142', 'sixth-index.json': '565f3cf3b7f73d9bf1d2a638eef86163f6a42eaf981c6cf77c3d5000ac77a681', 'tenth-index.json': 'd433821813faede17e1683d6ee16317f7e3e4d3f601e9f0110ee00817db24b4a', 'third-index.json': 'a2862abf907010825e7c07c8f147574a0a0b1922e30e1b61a9457d64083826ab', 'thirteenth-index.json': '99e64b860fe118861732e837554bfb92fa51c113543ad2336d6b2989dde7cca9', 'thirtieth-index.json': 'eb4bef792e819f5d8076e186d5d37a51e89f1e7118037cf67f459fc188bc0ad6', 'thirtyfirst-index.json': '82a0d3a6c58e315302b6ad280e55c11777cb9706a142b9495847a6cd1fe57b1e', 'twelfth-index.json': '2aa8252594b38dccb5be3af51a347607a2023ba82a8e3f414c6548da7f5cd07e', 'twentieth-index.json': '0b126ea97a8c858e440abc471b379e8abbc8b46755df663ae13f867a611bcaeb', 'twentyeighth-index.json': 'c9136052eb792d43f203e462b3798dc65909d8b67a3f293c162de92f9e7fbfcd', 'twentyfifth-index.json': 'ca9917bc7c85bd412f8ac4a778cdc19c026a27229c93406932b48cc4d83e5108', 'twentyfirst-index.json': 'd95d717ffea94df7b9088d4dd6213f03aee9c33bdb474be783e8f31b0fc87df8', 'twentyfourth-index.json': 'd9cb1d2c3a93a81af6ef4844821c597e55bcab2229c8340987f5ea0a3f1b906a', 'twentyninth-index.json': '7147ce3cb790ed496161c911c424e27c3a37e51e576114295d08917c9e2677d0', 'twentysecond-index.json': 'ffb9d479cb9c1c9a61031080349b79c53089bc36476adf654d67a5edaabea08f', 'twentyseventh-index.json': '8e1d8d65a56d7f84e274e09804d9667407b0e44acdd9f262b852edd208047d20', 'twentysixth-index.json': 'dbe0532f7cf2df42cebe3a40ea7d88d3e21265549547520660d7b08e8309ba17', 'twentythird-index.json': '267ef03b865a780be50c91ed71e13e510579252c49618cc639da1afd238ce4c6'}
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('prior',type=Path);a.add_argument('output',type=Path)
    n=a.parse_args();acquire(n.prior,n.output)

