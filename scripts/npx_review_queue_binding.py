#!/usr/bin/env python3
"""Bind the independently reviewed N-PX queue to exact source modes and current roster.

Read-only review evidence. Never selects canonical rows, changes eligibility,
performs acquisition, or touches production. --verify rebuilds from evidence,
not from a caller-supplied queue hash. All assertions are mandatory.
"""
import argparse, collections, gzip, json, pathlib, re, sqlite3, tarfile
from contextlib import closing, ExitStack
from npx_cross_cycle_review import BASE, LEDGER, GAP, CURRENT, calendar, amendment_header, read_original, decision
from npx_series_scope_review import source_proof, scope_decision
from npx_all_series_cross_cycle import review_one
from npx_series_sqlite_parity import fsha, sha, canon, TABLE_KEYS
from npx_series_sqlite_rollup import rollup as series_rollup
from npx_cross_cycle_sqlite_rollup import rollup as cross_rollup

DISJOINT='disjoint_explicit_header_series_class'
ALL='all_series_header_plus_explicit_summary_and_ballot_series'
PINS={
 'series-scope-review':'7409e17d231a9c7cf27a65e45c014c9eba9664c62ac1007854b45b60be31bd81',
 'series-sqlite-rollup':'e054d0b9670970de95945cee554531268cb8112be15c92465611d5c9b46a3f9c',
 'cross-cycle-initial-review':'ebc076c38e0f6d8baf153fe1ebfe97564f514ac1baaa6af4e498dfa5589f12e3',
 'cross-cycle-all-series-review':'318aacce2085cc71c7f6d5f0dd68adb93de0cfe817da05bb9a5b88c65b22f647',
 'cross-cycle-sqlite-rollup':'7545b454881565ac753f45daae450391e8684c6ace1e75917975908301b6806a',
}
def load(p):return json.loads(p.read_bytes())
def digest(x):return sha(canon(x).encode())
def require_exact(expected,received):
    if not __debug__:raise RuntimeError('assertions required')
    if canon(expected)!=canon(received):raise ValueError('bound queue differs from freshly recomputed evidence')
def guard_roster(cik,source_filings,sql_roster,ledger_rows,archive,gap):
    keys=sorted(f['accession'] for f in source_filings)
    assert len(keys)==len(set(keys))
    shared={a for a,r in archive.items() if r['cik']==cik[4:]}
    isolated={a for a,r in gap.items() if r['cik']==cik[4:]}
    assert sorted(shared|isolated)==keys,'new or missing CIK roster accession'
    assert all(k in archive for k in keys), 'unarchived roster source'
    assert sorted(r['accession'] for r in ledger_rows)==keys
    by={x['accession']:x for x in ledger_rows}
    expected=[]
    for f in sorted(source_filings,key=lambda v:v['accession']):
        a=f['accession'];s=archive[a];r=by[a]
        assert (s['sha256'],s['source'],s['form'],s['filing_date'],s['release_asset_sha256'],s['status'])==(f['source_raw_sha256'],f['source_url'],f['form'],f['filing_date'],f['source_asset_sha256'],'archived')
        assert (r['source_raw_sha256'],r['source_url'],r['form'],r['report_period'],r['report_type'],r['amendment_type'],r['as_filed_proposals'],r['annual_proposals'],r['source_error'],r['archive_status'])==(f['source_raw_sha256'],f['source_url'],f['form'],f['period'],f['report_type'],f['amendment_type'],f['ballots'],0,None,'archived')
        if a in gap:assert (gap[a]['sha256'],gap[a]['source'])==(s['sha256'],s['source'])
        expected.append([a,f['form'],'archived',f['period'],'notice' if f['report_type']=='FUND NOTICE REPORT' else 'parsed',f['amendment_type'],f['ballots'],0])
    assert sql_roster==expected,'physical roster receipt mismatch'
    return expected

def bound_entry(f,header,sql,mode,prior):
    assert mode in (DISJOINT,ALL) and f['cover_series'] and not f['scope_error']
    assert set(header)=={'is_amendment','amendment_no','amendment_type'}
    if mode==DISJOINT:
        assert f['form']=='N-PX' and f['period']==CURRENT and f['amendment_type'] is None
        assert all(set(s)=={'include_all_classes','class_ids','series_name','series_lei'} and type(s['include_all_classes']) is bool and isinstance(s['class_ids'],list) for s in f['cover_series'].values())
    else:
        assert f['review_scope_mode']==ALL and header==f['amendment_header']
        assert all(set(s)=={'series_name','series_lei','class_ids','class_allocation'} and s['class_ids'] is None and s['class_allocation']=='not_enumerated_by_source' for s in f['cover_series'].values())
    current=f['period']==CURRENT
    if current:
        assert f['form']=='N-PX' and header['is_amendment'] in (None,'N') and header['amendment_no'] is None and header['amendment_type'] is None
    else:
        assert mode==ALL and f['form']=='N-PX/A' and header['amendment_type']=='RESTATEMENT' and header['is_amendment']=='Y' and re.fullmatch('[1-9][0-9]*',header['amendment_no'] or '')
    assert re.fullmatch('[0-9a-f]{64}',f['source_series_ordinal_sha256']) and re.fullmatch('[0-9a-f]{64}',f['source_row_sha256'])
    assert set(sql['table_row_sha256'])==set(TABLE_KEYS) and sql['annual_rows']==sql['table_counts']['vote_eligibility']==sql['table_counts']['ingestion_errors']==0
    out=dict(prior)
    for k,v in {'accession':f['accession'],'cik':'cik:'+f['cik'],'report_period':f['period'],'form':f['form'],'report_type':f['report_type'],'source_url':f['source_url'],'raw_sha256':f['source_raw_sha256'],'cover_series':f['cover_series'],'source_series_ordinal_sha256':f['source_series_ordinal_sha256'],'as_filed_proposals':f['ballots'],'raw_table_digests':sql['table_row_sha256'],'canonical_admission':False}.items():
        if k in prior:assert prior[k]==v,(f['accession'],k)
        out[k]=v
    return out|{'scope_mode':mode,'amendment_header':header,'source_row_sha256':f['source_row_sha256'],'source_asset_sha256':f['source_asset_sha256'],'source_receipt_filing_sha256':digest(f),'sql_filing_receipt_sha256':digest(sql),'class_level_vote_allocation':None,'eligible_share_denominator':None,'disposition':'review_only' if current else 'historical_hold'}

def build(validation,archive,archive_receipt,prior_archive,prior_archive_receipt,ledger_path,gap_path,baseline,raw_dirs,source_assets,release_metadata):
    if not __debug__:raise RuntimeError('assertions required')
    paths={k:validation/('2026-12-28-npx-'+k+'.json') for k in PINS}
    for k,p in paths.items():assert fsha(p)==PINS[k],k
    sr=load(paths['series-scope-review']);cr=load(paths['cross-cycle-all-series-review']);initial=load(paths['cross-cycle-initial-review'])
    old=load(paths['series-sqlite-rollup']);queue=load(paths['cross-cycle-sqlite-rollup'])
    pre=[validation/('2026-12-28-npx-series-sqlite-parity-p%02d.json'%p) for p in old['partitions']]
    post=[validation/('2026-12-28-npx-cross-cycle-sqlite-p%02d.json'%p['partition']) for p in queue['partition_receipts']]
    assert series_rollup(paths['series-scope-review'],pre)==old
    assert cross_rollup(paths['cross-cycle-all-series-review'],paths['series-sqlite-rollup'],prior_archive,prior_archive_receipt,ledger_path,post)==queue
    proof=load(archive_receipt);assert proof['archive_sha256']==fsha(archive) and proof['calendar_rows_exact'] and proof['catalogue_pins_exact']
    state=calendar(json.loads(gzip.decompress(archive.read_bytes())));assert len(state)==proof['calendar_npx_now']
    ledger=load(ledger_path);assert len(ledger)==12306 and digest(ledger)==LEDGER
    gap=load(gap_path)['captured'];assert fsha(gap_path)==GAP
    by=collections.defaultdict(list);led={}
    for r in ledger:by[r['reporting_investor_id']].append(r);led[r['accession']]=r
    assert len(led)==len(ledger) and set(state)|set(gap)==set(led)
    assert fsha(baseline)==BASE
    with closing(sqlite3.connect(baseline.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as b:
        protected={x[0] for x in b.execute('SELECT accession FROM filings UNION SELECT accession FROM ingestion_errors')}
        counts={t:b.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('filings','proposals','vote_splits','ingestion_errors')}
    assert counts=={'filings':107,'proposals':619817,'vote_splits':660390,'ingestion_errors':3}
    groups={g['cik']:(DISJOINT,g) for g in sr['groups'] if g['decision']['eligible_for_future_review']}
    cross={g['cik']:(ALL,g) for g in cr['groups'] if g['decision']['future_review_eligible']}
    assert not groups.keys()&cross.keys();groups.update(cross)
    prior_source={f['accession']:f for g in initial['groups'] for f in g['filings']}
    entries={f['accession']:f for f in queue['review_only_current_entries']+queue['historical_held_entries']}
    assert len(entries)==18 and len(groups)==9 and queue['annual_rows_added']==0
    metadata=load(release_metadata);assets={a['name']:a for a in metadata['assets']};raw_pins={};sql_groups={}
    for p in pre+post:
        r=load(p);n=r['partition']
        if n not in raw_pins:
            manifest,gz=('npx-p%02d.json'%n,'npx-p%02d.sqlite.gz'%n)
            for name,pin in ((manifest,r['manifest_sha256']),(gz,r['gzip_sha256'])):
                local=next((d/name for d in raw_dirs if (d/name).is_file()),None)
                assert local and fsha(local)==pin and assets[name]['digest']=='sha256:'+pin and assets[name]['size']==local.stat().st_size,(n,name)
                if name==manifest:
                    m=load(local);assert m['database_sha256']==r['database_sha256'] and m['gzip_sha256']==r['gzip_sha256'] and m['baseline_sha256']==BASE
            raw_pins[n]={k:r[k] for k in ('partition','manifest_sha256','gzip_sha256','database_sha256','gzip_bytes','database_bytes')}
        else:assert all(r[k]==v for k,v in raw_pins[n].items())
        for g in r['groups']:
            assert g['cik'] not in sql_groups
            sql_groups[g['cik']]=(g,n,fsha(p))
    assert set(sql_groups)==set(groups)
    source_paths={fsha(p):p for p in source_assets};needed={f['source_asset_sha256'] for _,g in groups.values() for f in g['filings']}
    assert set(source_paths)==needed and len(source_paths)==len(source_assets)
    output=[];seen=set()
    with ExitStack() as stack:
        tars={h:stack.enter_context(tarfile.open(p,'r:')) for h,p in source_paths.items()}
        for cik,(mode,g) in sorted(groups.items()):
            fs=g['filings'];sg,partition,sql_pin=sql_groups[cik]
            roster=guard_roster(cik,fs,sg['roster'],by[cik],state,gap)
            assert not {f['accession'] for f in fs}&protected
            assert (scope_decision(fs,protected) if mode==DISJOINT else decision(fs,protected))==g['decision']
            sql={f['accession']:f for f in sg['filings']};assert set(sql)=={f['accession'] for f in fs}
            bound=[]
            for f in sorted(fs,key=lambda f:f['accession']):
                a=f['accession'];assert a in entries and a not in seen;seen.add(a)
                raw=read_original(tars[f['source_asset_sha256']],state[a]);header=amendment_header(raw)
                direct=source_proof(raw,led[a],state[a])
                if mode==ALL:
                    direct['amendment_header']=header;assert direct==prior_source[a]
                    direct=review_one(raw,direct)
                assert direct==f,(a,'source replay')
                bound.append(bound_entry(f,header,sql[a],mode,entries[a]))
                print('source and bound roster exact',a,mode,f['ballots'],flush=True)
            output.append({'cik':cik,'scope_mode':mode,'complete_roster':roster,'roster_sha256':digest(roster),'source_group_sha256':digest(g),'sql_partition':partition,'sql_receipt_sha256':sql_pin,'decision':g['decision'],'entries':bound})
    assert seen==set(entries)
    all_entries=[f for g in output for f in g['entries']]
    current=[f for f in all_entries if f['disposition']=='review_only'];held=[f for f in all_entries if f['disposition']=='historical_hold']
    assert (len(current),sum(f['as_filed_proposals'] for f in current),len(held),sum(f['as_filed_proposals'] for f in held))==(16,16490,2,13363)
    return {'scope':'Exact mode-specific source-bound review queue; NOT annual admission or hosted release. Fresh original XML replay and existing immutable SQLite receipts, not a fresh full partition rebuild.','source_review_pins':PINS,'latest_archive':proof,'latest_archive_receipt_sha256':fsha(archive_receipt),'ledger_sequence_sha256':LEDGER,'gap_receipt_sha256':GAP,'baseline_sha256':BASE,'baseline_counts':counts,'release_tag':metadata['tag_name'],'raw_partition_pins':[raw_pins[n] for n in sorted(raw_pins)],'source_asset_pins':sorted(needed),'review_groups':len(output),'current_entries':len(current),'current_rows':16490,'historical_held_entries':len(held),'historical_held_rows':13363,'annual_rows_added':0,'canonical_admission':False,'groups':output}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('validation','archive','archive_receipt','prior_archive','prior_archive_receipt','ledger_path','gap_path','baseline','release_metadata','output'):p.add_argument('--'+n.replace('_','-'),type=pathlib.Path,required=True)
    p.add_argument('--raw-dir',dest='raw_dirs',type=pathlib.Path,action='append',required=True)
    p.add_argument('--source-asset',dest='source_assets',type=pathlib.Path,action='append',required=True)
    p.add_argument('--verify',action='store_true')
    a=vars(p.parse_args());out=a.pop('output');verify=a.pop('verify')
    result=build(**a)
    if verify:require_exact(result,load(out))
    else:
        if out.exists():raise FileExistsError(out)
        out.write_text(json.dumps(result,separators=(',',':'))+'\n')
    print('bound verified',result['current_entries'],result['current_rows'],result['historical_held_entries'],result['historical_held_rows'])
