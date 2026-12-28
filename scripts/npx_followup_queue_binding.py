#!/usr/bin/env python3
"""Bind later original-series cohorts to exact source/SQL evidence, separately
from the independently reviewed 16,490-row rehearsal. Never admit annual rows.
"""
import argparse, collections, gzip, json, pathlib, sqlite3, tarfile
from contextlib import closing
from npx_review_queue_binding import guard_roster,bound_entry,digest,DISJOINT,require_exact
from npx_cross_cycle_review import BASE,LEDGER,GAP,calendar,read_original,amendment_header
from npx_series_scope_review import source_proof,scope_decision,base_roster_ok
from npx_series_sqlite_parity import fsha
PINS=(
 ('27ba392d589e2b4eb80a81ef3c732634faae117ab25d9ab8809be34eb3d3f00b','97a6544ceb9bdb74966555379e8d0f54d16be0752b499ed546df9838612ef3d6','78aaa1cb24796d2fb06493bf4772ad75e8aabea59e67dca00cf834d243cb2665'),
 ('aead1969742473acff94ddb0e42ce1490d4437af80781033e1ffe32907cc7594','fb6100ea27d9959e4be457f4eba2de91e39c6da36291eb2c4d1ed7d0bcdfbe06','2eaf69d05b96f12f20b424c0c7d2a38b8f8a10788d51e7715c3476c7921258ca'),
 ('c4479200dd7484c3d3427518fabd8b547fba14e5657792c16ecda161b0c3f7e0','3913eb16828ef611eaaf56a13f318723713f0ecdd049de6e1918697f0c4f6598','28288bc73de15f19f0ad375d1e371bc9fb8081f74963ca71b47f8a3929b33adb'))
PRIOR='1820de4d2880bc3f59fbc4d46957085df467f5eb5a962a4edbfe135f50f45095'
def load(p):return json.loads(p.read_bytes())
def unique_roster(seen,keys):
    assert len(keys)==len(set(keys)) and not set(keys)&seen, 'overlapping or repeated accession roster'
    seen.update(keys)
def build(validation,archive,proof,ledger,gap,baseline,assets,raw_dirs,release):
    if not __debug__:raise RuntimeError('assertions required')
    p=load(proof);assert p['calendar_rows_exact'] and p['catalogue_pins_exact'] and p['archive_sha256']==fsha(archive)
    state=calendar(json.loads(gzip.decompress(archive.read_bytes())));assert len(state)==12276
    lr=load(ledger);assert digest(lr)==LEDGER and len(lr)==12306
    led={r['accession']:r for r in lr};by=collections.defaultdict(list)
    for r in lr:by[r['reporting_investor_id']].append(r)
    assert fsha(gap)==GAP;gapstate=load(gap)['captured'];assert set(led)==set(state)|set(gapstate)
    assert fsha(baseline)==BASE
    with closing(sqlite3.connect(baseline.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as b:
        protected={x[0] for x in b.execute('SELECT accession FROM filings UNION SELECT accession FROM ingestion_errors')}
        counts={t:b.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('filings','proposals','vote_splits','ingestion_errors')}
    assert counts=={'filings':107,'proposals':619817,'vote_splits':660390,'ingestion_errors':3}
    old=validation/'2026-12-28-npx-review-queue-binding.json';assert fsha(old)==PRIOR
    prior=load(old);assert prior['canonical_admission'] is False and prior['current_rows']==16490
    seen={f['accession'] for g in prior['groups'] for f in g['entries']};assert len(seen)==18
    all_ciks={g['cik'] for g in prior['groups']}
    assets={fsha(a):a for a in assets};metadata=load(release);assert metadata['id']==499819268
    meta={a['name']:a for a in metadata['assets']};results=[];raw_pins={};metrics=collections.Counter();issuers=collections.Counter();totals=collections.Counter()
    for label,pins in zip(('series-followup','series-followup-0913a','series-followup-0913b'),PINS):
        paths=[validation/('2026-12-28-npx-'+label+s+'.json') for s in ('','-independent','-sqlite')]
        assert tuple(map(fsha,paths))==pins
        r,i,s=map(load,paths);assert r['admitted_annual_rows']==i['admitted_rows']==s['annual_rows_added']==0 and i['review_sha256']==s['review_sha256']==pins[0]
        assert i['source_rows']==r['source_ballots'] and i['candidate_rows']==s['candidate_rows']==r['future_review_candidate_rows'] and i['integrity']=='ok' and i['admission_constraint_rejected']
        assert r['ledger_sequence_sha256']==LEDGER and r['baseline_sha256']==BASE and s['baseline_sha256']==BASE
        sql={}
        for part in s['raw_partitions']:
            n=part['partition'];desc={k:part[k] for k in ('partition','manifest_sha256','gzip_sha256','database_sha256','gzip_bytes','database_bytes')}
            if n in raw_pins:assert raw_pins[n]==desc
            else:
                for ext,pin in [('json',part['manifest_sha256']),('sqlite.gz',part['gzip_sha256'])]:
                    name=f'npx-p{n:02}.{ext}';local=next(d/name for d in raw_dirs if (d/name).is_file())
                    assert fsha(local)==pin and meta[name]['digest']=='sha256:'+pin and meta[name]['size']==local.stat().st_size
                    if ext=='json':assert load(local)['database_sha256']==desc['database_sha256']
                raw_pins[n]=desc
            for g in part['groups']:assert g['cik'] not in sql;sql[g['cik']]=(n,g)
        assert set(sql)=={g['cik'] for g in r['groups'] if g['decision']['eligible_for_future_review']}
        for g in r['groups']:
            cik=g['cik'];assert cik not in all_ciks;all_ciks.add(cik)
            fs=g['filings'];unique_roster(seen,[f['accession'] for f in fs])
            totals['source_rows']+=sum(f['ballots'] for f in fs);totals['source_filings']+=len(fs);totals['source_groups']+=1
            if cik not in sql:continue
            n,sg=sql[cik];roster=guard_roster(cik,fs,sg['roster'],by[cik],state,gapstate)
            assert base_roster_ok(by[cik]) and scope_decision(fs,protected)==g['decision']
            fsql={f['accession']:f for f in sg['filings']};assert set(fsql)=={f['accession'] for f in fs}
            entries=[]
            for f in fs:
                a=f['accession'];ss=fsql[a]
                with tarfile.open(assets[f['source_asset_sha256']],'r:') as t:raw=read_original(t,state[a])
                header=amendment_header(raw);assert source_proof(raw,led[a],state[a])|{'amendment_header':header}==f
                for k,v in {'form':f['form'],'report_type':f['report_type'],'report_period':f['period'],'source_url':f['source_url'],'source_sha256':f['source_raw_sha256'],'cover_series':f['cover_series'],'source_series_ordinal_sha256':f['source_series_ordinal_sha256'],'amendment_header':header,'scope_mode':DISJOINT,'annual_rows':0,'canonical_admission':False,'class_level_vote_allocation':None,'eligible_share_denominator':None}.items():assert ss[k]==v,(a,k)
                assert sum(ss['metric_statuses'].values())==f['ballots']==ss['table_counts']['proposals']
                e=bound_entry(f,header,ss,DISJOINT,{})
                entries.append(e|{'metric_statuses':ss['metric_statuses'],'issuer_rows':ss['issuer_rows']})
                metrics.update(ss['metric_statuses']);issuers.update(ss['issuer_rows'])
            results.append({'cik':cik,'roster_sha256':digest(roster),'complete_roster':roster,'sql_partition':n,'source_review_sha256':pins[0],'sql_receipt_sha256':pins[2],'entries':entries})
    assert (len(results),sum(len(g['entries']) for g in results),sum(metrics.values()))==(9,18,10588)
    return {'scope':'Source-bound additional review-only queue, distinct from previous 16,490 rehearsal. No canonical or hosted approval.','latest_archive':p,'prior_bound_sha256':PRIOR,'prior_review_rows_excluded':16490,'input_pins':PINS,'baseline_sha256':BASE,'baseline_counts':counts,'raw_partition_pins':[raw_pins[n] for n in sorted(raw_pins)],'source_totals':dict(totals),'review_groups':len(results),'review_filings':18,'review_rows':10588,'metrics':dict(metrics),'issuer_rows':dict(issuers),'annual_rows_added':0,'canonical_admission':False,'groups':results}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('validation','archive','proof','ledger','gap','baseline','release','output'):p.add_argument('--'+n,type=pathlib.Path,required=True)
    p.add_argument('--asset',dest='assets',action='append',type=pathlib.Path,required=True)
    p.add_argument('--raw-dir',dest='raw_dirs',action='append',type=pathlib.Path,required=True)
    p.add_argument('--verify',action='store_true');a=vars(p.parse_args());out=a.pop('output');verify=a.pop('verify')
    result=build(**a)
    if verify:require_exact(result,load(out))
    else:
        assert not out.exists();out.write_text(json.dumps(result,indent=2)+'\n')
    print({k:v for k,v in result.items() if k not in ('groups','raw_partition_pins','input_pins','latest_archive')})
