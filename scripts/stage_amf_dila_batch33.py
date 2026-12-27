"""R45 France DILA bounded disjoint source stage after immutable R44 restatement."""
import argparse, hashlib, json, shutil, time, subprocess
from pathlib import Path
from unittest.mock import patch
import fetch_amf_dila_threshold as f
from stage_amf_dila_batch32 import NAMES, paths,digest,dump,check,replay

NAMES=NAMES+['thirtieth']
EXPECTED_CHAIN='6594cb724dbecd94e85ec9e1ffc0ed2bb69fc232a8b73d16c247537686189301'
ANCHOR='642615_20260817'
ANCHOR_TIME='2026-08-17T11:31:04+00:00'
OFFSET=345
PREVIOUS_ARTIFACT=17892739507
PREVIOUS_RUN=51899641326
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
    replay(p,old,334,NAMES)
    recovery=json.loads((p/'recovery-status.json').read_text())
    assert recovery['restated_receipt_sha256']==digest(p/'receipt.json')
    assert recovery['new_positions']==2 and recovery['logical_source_requests']==0
    assert len(recovery['remaining_held_sources'])==2
    expected={v['source_record_id']:v for v in recovery['remaining_held_sources']}
    held=[]
    for row in old['results']:
        if not row['counts']['quarantined']:continue
        id=row['source_record_id']; witness=expected[id]
        assert witness['manifest_sha256']==row['manifest_sha256'] and witness['raw_pdf_sha256']==row['sha256']
        holds=[json.loads(line)['reason'] for line in (p/'staged/amf_dila_threshold_notice'/row['sha256']/'quarantine.jsonl').read_text().splitlines()]
        held.append(dict(witness,held_reasons=holds))
    assert len(held)==2
    return {'prior_artifact_id':PREVIOUS_ARTIFACT,'prior_receipt_sha256':digest(p/'receipt.json'),
      'prior_documents_replayed':11,'prior_positions_unchanged':12,'prior_whole_holds_retained':1,'prior_partial_hold_retained':1,
      'reviewed_holds':held,'logical_source_requests':0,'canonical_merge_performed':False}

def acquire(p,q):
    ids=guard(p)
    prior_review=review_prior(p)
    q.mkdir()
    dump(q/'prior-review.json',prior_review)
    for x in paths(p,NAMES):shutil.copy2(x,q/x.name)
    shutil.copy2(p/'prior-index.json',q/'thirtyfirst-index.json')
    shutil.copy2(p/'index.json',q/'prior-index.json')
    names=NAMES+['thirtyfirst']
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
        dump(q/'amf-batch33-status.json',{'canonical_eligible':0,'canonical_merge_performed':False,'budget':b,'error':err});raise RuntimeError(err)
    assert r['anchor']['previous_ids']==sorted(ids) and r['anchor']['excluded_anchor_id']==ANCHOR
    assert not set(ids)&{x['source_record_id'] for x in r['results']}
    assert 0<len(r['results'])<=11 and b['logical_requests']<=12 and b['catalogue_queries']==1 and b['document_requests']==len(r['results'])
    check(q,r)
    all_ok=all(x['status']=='staged' for x in r['results'])
    if all_ok:replay(q,r,OFFSET,names)
    dump(q/'amf-batch33-status.json',{'source':'DILA/AMF public category 023000 threshold notices','prior_effective_artifact_id':PREVIOUS_ARTIFACT,
        'prior_review_sha256':digest(q/'prior-review.json'),'source_category_document_denominator':r['source_category_document_denominator'],
        'budget':b,'anchor':r['anchor'],'canonical_eligible':0,'canonical_merge_performed':False,
        'offline_replayed_manifests':len(r['results']) if all_ok else 0,
        'license':'DILA Open Licence; attribution, correction and privacy duties; no individual personal holder data onward dissemination','results':r['results']})
    assert all_ok,'partial source result; retain and correct same-raw offline only'

PINS={'642615_20260817.json': 'd6fcbfb1f4dcda9ac0a8ce6b9a7a87a05262e29cfe208c5bfe1a3cc13166cbed', '642617_20260817.json': 'c6aa25cde13c37c9946496e4a9f05c70119f4155141d1f6010c59e870ac722fd', '642619_20260817.json': '033fd464675e86d3ee4ff5ebfc3e9cb6466c808bc341d147ca9a83047e417925', '642620_20260817.json': '193562ca1219ca30bcb1c9c9832eb5cd1f449221ea7a9ef5c3ebf2980cf49030', '642621_20260817.json': 'ae2c5668328b47869a955877e12a8ddcaf3d3ef2a10e1ba085100ca62cb06d79', '642622_20260817.json': 'ea4c6843cc30d5c49850ae342100f2df757f0fa5581eec2151cc401eb89574fd', '642623_20260817.json': '2c18d4decd60cc19e870581fbd071b19afbe36bae75b83fb926c82557c00471d', '643298_20260824.json': 'e5ecedc29fa8b79a3a0e732bbe6ede8cb7ef5e1bb286ff1f61214bf4182d488a', '643300_20260824.json': '5599ad2d793d153fb74ff3f97d502ef5ff9daf5b020142fa5895f85e8e5bf02c', '643307_20260824.json': 'e26383525f4ceee26823b1a78f74e967068324bf25fad67300948cc51f50a0e6', '643309_20260824.json': '7124b9428fd62f9547cc18a2cea20117c23ee0db023946e8668d4c537aba77d7', 'amf-batch32-status.json': '60bb2a911817b905e07a95ac4c6af82a97b671b4a6c532f416aee9b0ad9ef6e1', 'budget.json': 'bd5aea7369a8c32a4012bb9797f2b43a766acdaaa121d40a0dda58dfe05800ef', 'eighteenth-index.json': '5b3adf458cd4abdd4705aa5a792a8d9737f5871515442fd6bb1605a3daf65d28', 'eighth-index.json': '3522dc4aa715d460429f3be32af3ca554b45803da4e1cdac60ce09c64e723c18', 'eleventh-index.json': 'cdddf15a743a42a3bacd4b51be1cb310983ba00633e83926836e4940e11b81f1', 'fifteenth-index.json': '720ef28008620472611ee7842d0e3ec29f6dcd95ab6bb360ccc196b739d7ea94', 'fifth-index.json': 'fa5743dee7e1b419bad0b5ac0aa2fc92906b3cde7fdfbf6407a57812654f8241', 'first-index.json': '7d2f5981b45d2f8cf2c520b97f93ba455816c6435119c5962cabd685a6c5868f', 'fourteenth-index.json': 'e74108b253000636c8ebe2b9be4f97b5ce9872757f2d00dafd50dca4a26b1ffd', 'fourth-index.json': '896bddbf0bb570c1e94371072fcd0b2854c51b1a5799b2687dec5bb980652266', 'index-checkpoint.json': '5f0830e86bd38a3ed8c93eb5b52c0027c2ce08ecffcd6d38e5f93b22f144275b', 'index.json': '9b4d27413d786f9b72451ac17f7a95a05a865e00a1b5d51f143ba03bf0b77dea', 'nineteenth-index.json': '77d6712d122e7f67d345ad90e39ffafab8fe2d92e790536d5cbbf3f56f124d3a', 'ninth-index.json': 'ddd9720dfde50de32007d9b04e7469062f2e28069f9fde8c9df9a1e6e074ad79', 'prior-index.json': '82a0d3a6c58e315302b6ad280e55c11777cb9706a142b9495847a6cd1fe57b1e', 'prior-review.json': '44e75c1cb34a7c717f6f18beeaf1157cae20c3e000cb88600ad3c87d0ac1a271', 'receipt.json': 'bc85ded2aa533a2081e98e84958de47deeea59899970a0cc307af25a32ff69fc', 'recovery-status.json': '6a0ae7ed3286b264d2f79ed91c45b51cd887f99cfb648b2a64f0ea2590b13d32', 'second-index.json': '8bac0de7c95de8696f019ee6de4e241d2b2aa14264786bb7545fdfe6fe189145', 'seventeenth-index.json': '58bf537f6f409c02b09292f5f54be921796137928eb390af06ad27fe2ec7bca8', 'seventh-index.json': 'a16bb9836a0afffe4846971efdd4ae8f090933abe0fa1f9cc5a61b7b781acc9b', 'sixteenth-index.json': '2adceb71404995029855452168365a363973aa220516fa35dde42c3c3c4e2142', 'sixth-index.json': '565f3cf3b7f73d9bf1d2a638eef86163f6a42eaf981c6cf77c3d5000ac77a681', 'tenth-index.json': 'd433821813faede17e1683d6ee16317f7e3e4d3f601e9f0110ee00817db24b4a', 'third-index.json': 'a2862abf907010825e7c07c8f147574a0a0b1922e30e1b61a9457d64083826ab', 'thirteenth-index.json': '99e64b860fe118861732e837554bfb92fa51c113543ad2336d6b2989dde7cca9', 'thirtieth-index.json': 'eb4bef792e819f5d8076e186d5d37a51e89f1e7118037cf67f459fc188bc0ad6', 'twelfth-index.json': '2aa8252594b38dccb5be3af51a347607a2023ba82a8e3f414c6548da7f5cd07e', 'twentieth-index.json': '0b126ea97a8c858e440abc471b379e8abbc8b46755df663ae13f867a611bcaeb', 'twentyeighth-index.json': 'c9136052eb792d43f203e462b3798dc65909d8b67a3f293c162de92f9e7fbfcd', 'twentyfifth-index.json': 'ca9917bc7c85bd412f8ac4a778cdc19c026a27229c93406932b48cc4d83e5108', 'twentyfirst-index.json': 'd95d717ffea94df7b9088d4dd6213f03aee9c33bdb474be783e8f31b0fc87df8', 'twentyfourth-index.json': 'd9cb1d2c3a93a81af6ef4844821c597e55bcab2229c8340987f5ea0a3f1b906a', 'twentyninth-index.json': '7147ce3cb790ed496161c911c424e27c3a37e51e576114295d08917c9e2677d0', 'twentysecond-index.json': 'ffb9d479cb9c1c9a61031080349b79c53089bc36476adf654d67a5edaabea08f', 'twentyseventh-index.json': '8e1d8d65a56d7f84e274e09804d9667407b0e44acdd9f262b852edd208047d20', 'twentysixth-index.json': 'dbe0532f7cf2df42cebe3a40ea7d88d3e21265549547520660d7b08e8309ba17', 'twentythird-index.json': '267ef03b865a780be50c91ed71e13e510579252c49618cc639da1afd238ce4c6'}
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('prior',type=Path);a.add_argument('output',type=Path)
    n=a.parse_args();acquire(n.prior,n.output)
