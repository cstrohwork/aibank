#!/usr/bin/env python3
"""#227 final disjoint bounded US statement cohort growth, retained data only."""
import argparse, collections, json
from pathlib import Path
from unittest.mock import patch
import prepare_us_fundamental_same_filing_yoy as core
from prepare_us_fundamental_same_filing_yoy_200_289 import census, digest_roster, exact_receipt

PARENT='121ea5ede069c5b61b47be0efd84b445a196c3ec'
SOURCES=(('113-124','fade825f08f08764a2f54bda21269ec75b224bd1','8049c875eb9e33bded36f5137e8c3e37aa9b8e91d7a6f8b9f7df387f5d320854',45,12,'2026-12-27'),
 ('125-144','be82379f78d25c7db06871e67e3dd49eae272deb','3785178064509d9ce30db4c7a97035e7c13b909c345f9666592b62b5fde825d1',77,20,'2026-12-28'),
 ('145-169','7560928301819af7b4db4adb288d8d51d5b16791','618d2dd54d7773a338dc79f039138115cbf7a7edeb72bc273b08182ca32a8626',99,25,'2026-12-28'),
 ('170-199','7dacc6957350bec9c7c1b2278a95466504d4ffdf','2742d76596d8fbfc5512492f4228dc5f9284a708219221d4a4176efe9abde0c1',116,30,'2026-12-28'))
PRIOR=(('e418841d8eb5d41c24b385ec5561976f1c860afd02beb2a89133f559dfdc9ec5',308,79),('d36239dee3b791c674299af8994ef694714443b0c92edac4c8cf4079aec9116b',356,90))
ROSTER_SHA='cc8ff9e2450014cc79f9e05bdb0a01804efb0bff48c1f8352dee870201f7190e'
LEASE=[8151685956,8151686361,8151686655]

def verify_scope(priors,recs):
    seen=set();new=set()
    for prior,(_,n,cohorts) in zip(priors,PRIOR,strict=True):
        cs=census(prior['cohorts'],n,cohorts);core.need(not cs.intersection(seen),'prior overlapping CIK');seen.update(cs)
    for rec,(_,_,_,n,cohorts,_) in zip(recs,SOURCES,strict=True):
        cs=census(rec['cohorts'],n,cohorts);core.need(not cs.intersection(seen|new),'overlapping prior/new CIK roster');new.update(cs)
    core.need(len(seen)==664 and len(new)==337 and len(seen|new)==1001 and digest_roster(new)==ROSTER_SHA,'bounded exact new roster')
    return new,seen|new

def source_cohort(st,cache,d,s):
    # Retain each immutable statement scope's original as-of date. Do not
    # increase a vintage simply because this calculation ran a day later.
    with patch.object(core,'ASOF',s[5]):
        c=core.cohort(st/d['path'],cache,d)
    core.need(c['as_of']==s[5] and all(r['as_of']==s[5] for r in c['rows']),'source cutoff consistency')
    c.update(source_revision=s[1],source_receipt_sha256=s[2]);return c

def build(inputs,cache,prior,out):
    previous=[exact_receipt(p,s[0]) for p,s in zip(prior,PRIOR,strict=True)]
    paths=[x/f'{s[5]}-us-current-statement-outside-prior-{s[0]}-receipt.json' for x,s in zip(inputs,SOURCES,strict=True)]
    recs=[exact_receipt(p,s[2]) for p,s in zip(paths,SOURCES,strict=True)]
    scope,full=verify_scope(previous,recs)
    core.need(not out.exists(),'immutable output exists');out.mkdir()
    counts=collections.Counter();freq=collections.Counter();dates=collections.Counter();evn=0;available=set();outputs=[]
    for st,ca,rec,s in zip(inputs,cache,recs,SOURCES,strict=True):
        for d in rec['cohorts']:
            c=source_cohort(st,ca,d,s)
            for r in c['rows']:
                dates[r['as_of']]+=1
                if r['status']=='available':available.add(r['cik']);freq[r['period_type']]+=1
            counts.update(c['coverage']['status_counts']);evn+=len(c['evidence'])
            index=d['path'].split('-')[-1].split('.')[0]
            outputs.append({**core.write(out/f'2026-12-28-us-same-filing-yoy-{index}.json',c),'coverage':c['coverage'],'ciks':d['ciks'],'source_revision':s[1],'source_as_of':s[5]})
    core.need(len(outputs)==87 and sum(counts.values())==337*16 and sum(freq.values())==counts['available'] and dates=={'2026-12-27':720,'2026-12-28':4672},'metric denominator/cutoff')
    return core.write(out/'2026-12-28-us-same-filing-yoy-113-199-receipt.json',dict(schema_version=1,catalog_version=core.VERSION,prepared_on='2026-12-28',source_as_of_slots=dict(dates),parent=PARENT,prior_growth_receipt_pins=[core.pin(p) for p in prior],source_receipts=[dict(scope=s[0],revision=s[1],source_as_of=s[5],**core.pin(p)) for s,p in zip(SOURCES,paths,strict=True)],lease_comments=LEASE,roster_sha256=ROSTER_SHA,candidate_issuer_denominator=len(scope),full_bounded_outside_prior_candidate_roster=len(full),full_roster_sha256=digest_roster(full),approved_us_denominator=None,metric_slot_denominator=sum(counts.values()),statuses=dict(counts),available_frequency=dict(freq),issuer_with_any_available=len(available),structural_rejects=0,canonical_admitted=0,evidence_items=evn,cohorts=outputs))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--statements',type=Path,nargs=4,required=True);p.add_argument('--cache',type=Path,nargs=4,required=True);p.add_argument('--prior',type=Path,nargs=2,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.prior,a.output))
