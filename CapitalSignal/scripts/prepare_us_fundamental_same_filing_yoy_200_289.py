#!/usr/bin/env python3
"""#227 same-filing actual growth, distinct source-pinned 200–289 roster."""
import argparse, collections, hashlib, json
from pathlib import Path
import prepare_us_fundamental_same_filing_yoy as core

PARENT='01ad3c6f263316150058ffdc8ab3fc1b2d51ba78'
SOURCES=(('200-239','380c944053f627d2d71e67618a7ad4dfe14a9320','d30fc1a836d527d5f7471ba0c6afd14882fbafa44d460af018fd9bb5a067e8e4',158,40),
         ('240-289','48894f10a6ad3c89b00138b19a7ddafae50846bf','92a05b2f6fdd8ba9b4adb1af1d0d0b6e0e65733d74c5f3eed63c38bd8e380053',198,50))
PRIOR_SHA='e418841d8eb5d41c24b385ec5561976f1c860afd02beb2a89133f559dfdc9ec5'
ROSTER_SHA='12318488f946e9084623a9f2ce8da690216a9bba97c002d43bcccd813fb2550a'
LEASE=[8150124344,8150124659,8150124982]

def digest_roster(cs):return hashlib.sha256(('\n'.join(sorted(cs))+'\n').encode()).hexdigest()
def census(descs,count,cohorts):
    cs=[c for d in descs for c in d['ciks']]
    core.need(len(cs)==len(set(cs))==count and len(descs)==cohorts,'source scope census')
    core.need(len({d['path'] for d in descs})==cohorts,'scope path uniqueness')
    return set(cs)
def exact_receipt(path,sha):
    core.need(core.pin(path)['sha256']==sha,'immutable receipt pin')
    return json.loads(path.read_bytes())
def verify_scope(prior,sources):
    seen=census(prior['cohorts'],308,79); all_ciks=set()
    for rec,(_,_,_,n,cohorts) in zip(sources,SOURCES,strict=True):
        cs=census(rec['cohorts'],n,cohorts)
        core.need(not cs.intersection(seen|all_ciks),'overlapping prior/new CIK roster')
        all_ciks.update(cs)
    core.need(len(all_ciks)==356 and digest_roster(all_ciks)==ROSTER_SHA,'new exact roster')
    return all_ciks

def build(inputs,cache,prior,out):
    previous=exact_receipt(prior,PRIOR_SHA)
    paths=[x/f'2026-12-28-us-current-statement-outside-prior-{s[0]}-receipt.json' for x,s in zip(inputs,SOURCES,strict=True)]
    recs=[exact_receipt(p,s[2]) for p,s in zip(paths,SOURCES,strict=True)]
    scope=verify_scope(previous,recs)
    core.need(not out.exists(),'immutable output exists');out.mkdir()
    counts=collections.Counter(); freq=collections.Counter(); evn=0; available=set(); outputs=[]
    for st,ca,rec,s in zip(inputs,cache,recs,SOURCES,strict=True):
        for d in rec['cohorts']:
            c=core.cohort(st/d['path'],ca,d);c['source_revision']=s[1]
            c['source_receipt_sha256']=s[2]
            for r in c['rows']:
                if r['status']=='available':
                    available.add(r['cik']); freq[r['period_type']]+=1
            counts.update(c['coverage']['status_counts']);evn+=len(c['evidence'])
            index=d['path'].split('-')[-1].split('.')[0]
            outputs.append({**core.write(out/f'2026-12-28-us-same-filing-yoy-{index}.json',c),'coverage':c['coverage'],'ciks':d['ciks'],'source_revision':s[1]})
    core.need(len(outputs)==90 and sum(counts.values())==356*16 and sum(freq.values())==counts['available'],'metric denominator')
    return core.write(out/'2026-12-28-us-same-filing-yoy-200-289-receipt.json',dict(schema_version=1,catalog_version=core.VERSION,as_of=core.ASOF,
        parent=PARENT,prior_growth_receipt_pin=core.pin(prior),source_receipts=[dict(scope=s[0],revision=s[1],**core.pin(p)) for s,p in zip(SOURCES,paths,strict=True)],
        lease_comments=LEASE,roster_sha256=ROSTER_SHA,candidate_issuer_denominator=len(scope),approved_us_denominator=None,metric_slot_denominator=sum(counts.values()),statuses=dict(counts),available_frequency=dict(freq),issuer_with_any_available=len(available),structural_rejects=0,canonical_admitted=0,evidence_items=evn,cohorts=outputs))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--statements',type=Path,nargs=2,required=True);p.add_argument('--cache',type=Path,nargs=2,required=True)
    p.add_argument('--prior',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.prior,a.output))
