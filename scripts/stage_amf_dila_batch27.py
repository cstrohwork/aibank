"""Independent bounded source-only r39 staged acquisition/restatement. No DB writes."""
import argparse, hashlib, json, shutil, time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import fetch_amf_dila_threshold as f

NAMES="first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth twentyfirst twentysecond twentythird twentyfourth".split()
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True)+"\n")
def paths(p, names): return [p/(n+'-index.json') for n in names]
def guard(p):
    for name, sha in PINS.items():
        assert digest(p/name)==sha,name
    pages=[f.validate_index(x.read_bytes(),f.MAX_DOCS)['results'] for x in paths(p,NAMES)+[p/'prior-index.json',p/'index.json']]
    key=lambda r:(r['uin_idt_uin'],r['uin_dat_amf'],f.source_url(r))
    assert all(key(a[-1])==key(b[0]) for a,b in zip(pages,pages[1:]))
    ids=[r['uin_idt_uin'] for i,page in enumerate(pages) for r in (page[1:] if i else page)]
    assert len(ids)==len(set(ids))==280
    assert hashlib.sha256(('\n'.join(sorted(ids))+'\n').encode()).hexdigest()=='529ffbc253d23dc123c8c124acf3daff0d24790c24bf41d2ac133fb0c36ca90f'
    assert pages[-1][-1]['uin_idt_uin']=='646612_20260921' and pages[-1][-1]['uin_dat_amf']=='2026-09-21T09:23:49+00:00'
    return ids

def check(p,r):
    for x in r['results']:
        if x['status']!='staged':continue
        d=p/'staged/amf_dila_threshold_notice'/x['sha256']
        assert digest(d/'manifest.json')==x['manifest_sha256']
        assert digest(p/(x['source_record_id']+'-'+x['sha256']+'.pdf'))==x['sha256']
        m=json.loads((d/'manifest.json').read_text())
        for n,e in m['files'].items():
            a=d/n
            assert a.stat().st_size==e['bytes'] and digest(a)==e['sha256']
            if e['rows'] is not None:assert len(a.read_bytes().splitlines())==e['rows']
        rows=[json.loads(y) for y in (d/'positions.jsonl').read_text().splitlines()]
        assert all(all(a[k] is None for k in ('shares','trade_date','portfolio_as_of_date','original_public_filing_date','latest_position_specific_amendment_date','ultimate_parent_id','native_currency','market_value','reported_share_class','voting_rights')) and a['aggregation_eligibility'].startswith('withheld_nonadditive') for a in rows)
        doc=json.loads((d/'source_documents.jsonl').read_text())
        assert doc['source_record_id']==x['source_record_id'] and doc['source_index_sha256']==r['index_sha256']

def copy_top(p,q):
    q.mkdir()
    for k in p.glob('*'):
        if k.is_file() and k.suffix in ('.pdf','.json'):
            shutil.copy2(k,q/k.name)

def replay(p,r,offset,names):
    with TemporaryDirectory() as tmp:
        q=Path(tmp)/'replay';copy_top(p,q)
        with patch.object(f,'get',side_effect=AssertionError('source refetch forbidden')):
            assert f.batch(q,offset=offset,limit=12,prior_index=q/'prior-index.json',earlier_indexes=paths(q,names))==r
        for a in (p/'staged').rglob('*'):
            if a.is_file():assert a.read_bytes()==(q/a.relative_to(p)).read_bytes()

def restate(p,q):
    guard(p)
    old=json.loads((p/'receipt.json').read_text())
    check(p,old)
    copy_top(p,q)
    with patch.object(f,'get',side_effect=AssertionError('source refetch forbidden')):
        r=f.batch(q,offset=268,limit=12,prior_index=q/'prior-index.json',earlier_indexes=paths(q,NAMES))
    assert {k:v for k,v in r.items() if k!='results'}=={k:v for k,v in old.items() if k!='results'}
    check(q,r)
    expected={'646629_20260921':(['2919420'],['2026-09-08'],0),'646622_20260921':(['3065365'],['2026-09-04'],0),
              '646620_20260921':(['1766988'],['2026-09-04'],0),'646615_20260921':(['13352864','14586264'],['2026-09-03','2026-09-04'],1)}
    changes=[]
    for a,b in zip(old['results'],r['results']):
        assert a['source_record_id']==b['source_record_id'] and a['sha256']==b['sha256'] and a['retrieved_at']==b['retrieved_at'] and b['status']=='staged'
        if a['source_record_id'] in expected:
            nums,dates,nq=expected[a['source_record_id']]
            d=q/'staged/amf_dila_threshold_notice'/b['sha256']
            rows=[json.loads(x) for x in (d/'positions.jsonl').read_text().splitlines()]
            assert [x['reported_threshold_share_equivalent_count'] for x in rows]==nums
            assert [x['reported_threshold_position_date'] for x in rows]==dates
            assert b['counts']['positions']==len(nums) and b['counts']['quarantined']==nq and a['counts']['positions']==0
            changes.append({'source_record_id':a['source_record_id'],'old_counts':a['counts'],'new_counts':b['counts'],'old_manifest_sha256':a['manifest_sha256'],'new_manifest_sha256':b['manifest_sha256']})
        else:assert a==b
    assert len(r['results'])==len(old['results'])==11 and len(changes)==4
    assert sum(b['counts']['positions'] for b in r['results'])==11 and sum(b['counts']['quarantined'] for b in r['results'])==3
    replay(q,r,268,NAMES)
    dump(q/'recovery-status.json',{'source':'DILA/AMF public category 023000 threshold notices','original_artifact_id':17877323236,'original_run_id':51861654435,
        'original_receipt_sha256':digest(p/'receipt.json'),'restated_receipt_sha256':digest(q/'receipt.json'),'retained_original_source_documents':11,
        'changed_documents':changes,'new_positions':5,'resolved_whole_holds':4,'new_partial_holds':1,'remaining_whole_holds':2,
        'quarantine_rows':3,'logical_source_requests':0,'canonical_eligible':0,'canonical_merge_performed':False,'offline_replayed_manifests':11,
        'license':'DILA Open Licence; attribution, correction and privacy duties','results':r['results']})

def acquire(p,q):
    ids=guard(p);q.mkdir()
    for x in paths(p,NAMES):shutil.copy2(x,q/x.name)
    shutil.copy2(p/'prior-index.json',q/'twentyfifth-index.json')
    shutil.copy2(p/'index.json',q/'prior-index.json')
    names=NAMES+['twentyfifth']
    calls=[];original=f.get;start=time.monotonic()
    def measured(url):
        calls.append(url)
        assert len(calls)<=12
        return original(url)
    err=None
    try:
        with patch.object(f,'get',side_effect=measured):
            r=f.batch(q,offset=279,limit=12,prior_index=q/'prior-index.json',earlier_indexes=paths(q,names))
    except Exception as e:
        err=type(e).__name__+': '+str(e)
        r=None
    b={'logical_requests':len(calls),'catalogue_queries':sum('/records?' in u for u in calls),'document_requests':sum('/records?' not in u for u in calls),
       'duration_seconds':round(time.monotonic()-start,3),'max_source_attempts':len(calls)*2,'max_bytes_each':f.MAX_BYTES,'raw_pdf_bytes':sum(x.stat().st_size for x in q.glob('*.pdf'))}
    dump(q/'budget.json',b)
    if r is None:
        dump(q/'amf-batch27-status.json',{'canonical_eligible':0,'canonical_merge_performed':False,'budget':b,'error':err});raise RuntimeError(err)
    assert r['anchor']['previous_ids']==sorted(ids) and r['anchor']['excluded_anchor_id']=='646612_20260921'
    assert not set(ids)&{x['source_record_id'] for x in r['results']}
    assert 0<len(r['results'])<=11 and b['logical_requests']<=12 and b['catalogue_queries']==1 and b['document_requests']==len(r['results'])
    check(q,r)
    all_ok=all(x['status']=='staged' for x in r['results'])
    if all_ok:replay(q,r,279,names)
    dump(q/'amf-batch27-status.json',{'source':'DILA/AMF public category 023000 threshold notices','prior_effective_artifact_id':17877323236,
        'source_category_document_denominator':r['source_category_document_denominator'],'budget':b,'anchor':r['anchor'],'canonical_eligible':0,
        'canonical_merge_performed':False,'offline_replayed_manifests':len(r['results']) if all_ok else 0,
        'license':'DILA Open Licence; attribution, correction and privacy duties; no individual personal holder data onward dissemination','results':r['results']})
    assert all_ok,'partial source result; retain and correct same-raw offline only'

PINS = {'eighteenth-index.json': '5b3adf458cd4abdd4705aa5a792a8d9737f5871515442fd6bb1605a3daf65d28', 'eighth-index.json': '3522dc4aa715d460429f3be32af3ca554b45803da4e1cdac60ce09c64e723c18', 'eleventh-index.json': 'cdddf15a743a42a3bacd4b51be1cb310983ba00633e83926836e4940e11b81f1', 'fifteenth-index.json': '720ef28008620472611ee7842d0e3ec29f6dcd95ab6bb360ccc196b739d7ea94', 'fifth-index.json': 'fa5743dee7e1b419bad0b5ac0aa2fc92906b3cde7fdfbf6407a57812654f8241', 'first-index.json': '7d2f5981b45d2f8cf2c520b97f93ba455816c6435119c5962cabd685a6c5868f', 'fourteenth-index.json': 'e74108b253000636c8ebe2b9be4f97b5ce9872757f2d00dafd50dca4a26b1ffd', 'fourth-index.json': '896bddbf0bb570c1e94371072fcd0b2854c51b1a5799b2687dec5bb980652266', 'nineteenth-index.json': '77d6712d122e7f67d345ad90e39ffafab8fe2d92e790536d5cbbf3f56f124d3a', 'ninth-index.json': 'ddd9720dfde50de32007d9b04e7469062f2e28069f9fde8c9df9a1e6e074ad79', 'prior-index.json': 'ca9917bc7c85bd412f8ac4a778cdc19c026a27229c93406932b48cc4d83e5108', 'second-index.json': '8bac0de7c95de8696f019ee6de4e241d2b2aa14264786bb7545fdfe6fe189145', 'seventeenth-index.json': '58bf537f6f409c02b09292f5f54be921796137928eb390af06ad27fe2ec7bca8', 'seventh-index.json': 'a16bb9836a0afffe4846971efdd4ae8f090933abe0fa1f9cc5a61b7b781acc9b', 'sixteenth-index.json': '2adceb71404995029855452168365a363973aa220516fa35dde42c3c3c4e2142', 'sixth-index.json': '565f3cf3b7f73d9bf1d2a638eef86163f6a42eaf981c6cf77c3d5000ac77a681', 'tenth-index.json': 'd433821813faede17e1683d6ee16317f7e3e4d3f601e9f0110ee00817db24b4a', 'third-index.json': 'a2862abf907010825e7c07c8f147574a0a0b1922e30e1b61a9457d64083826ab', 'thirteenth-index.json': '99e64b860fe118861732e837554bfb92fa51c113543ad2336d6b2989dde7cca9', 'twelfth-index.json': '2aa8252594b38dccb5be3af51a347607a2023ba82a8e3f414c6548da7f5cd07e', 'twentieth-index.json': '0b126ea97a8c858e440abc471b379e8abbc8b46755df663ae13f867a611bcaeb', 'twentyfirst-index.json': 'd95d717ffea94df7b9088d4dd6213f03aee9c33bdb474be783e8f31b0fc87df8', 'twentyfourth-index.json': 'd9cb1d2c3a93a81af6ef4844821c597e55bcab2229c8340987f5ea0a3f1b906a', 'twentysecond-index.json': 'ffb9d479cb9c1c9a61031080349b79c53089bc36476adf654d67a5edaabea08f', 'twentythird-index.json': '267ef03b865a780be50c91ed71e13e510579252c49618cc639da1afd238ce4c6', 'index.json': 'dbe0532f7cf2df42cebe3a40ea7d88d3e21265549547520660d7b08e8309ba17', 'receipt.json': '9abe1173559a76c9336f166b6b0888e193241d071aa0686262a05b73cd263d38', 'recovery-status.json': '103d0474c411d4bb68ec908a41aacb8235557def3010c43a093e2aace2eb9c06', 'amf-batch26-status.json': '1faee2fdec935a02a385ad825485e1eed0fc2689dc1a9fa6a6158ac4547ef0ec', 'budget.json': '60825af62aabfe1d29140772ab8ffdce421c13a268d9c0af8766dbc4d1d337a1'}
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('mode',choices=('restate','acquire'));a.add_argument('prior',type=Path);a.add_argument('output',type=Path)
    n=a.parse_args();(restate if n.mode=='restate' else acquire)(n.prior,n.output)
