#!/usr/bin/env python3
"""Read back follow-up review-only candidates against actual immutable SQLite
partitions and original XML; no annual admission, no release or source writes."""
import argparse,collections,gzip,json,pathlib,shutil,sqlite3,tarfile,tempfile
from contextlib import closing
import npx_voting as v
from npx_cross_cycle_review import BASE,LEDGER,GAP,calendar,read_original,amendment_header
from npx_series_scope_review import base_roster_ok,source_proof,scope_decision
from npx_series_sqlite_parity import fsha,sha,canon,uri,compare_rows,direct_xml_parity,guard_group,MAX_DB,MAX_GZIP,SOURCE,ARCHIVE
def load(p):return json.loads(p.read_bytes())
def run(review_path,archive,ledger,gap,baseline,asset,release_metadata,raw_dir,output):
    if not __debug__:raise RuntimeError('assertions required')
    assert not output.exists()
    r=load(review_path);assert r['admitted_annual_rows']==0 and fsha(archive)==r['main_archive_sha256']
    state=calendar(json.loads(gzip.decompress(archive.read_bytes())))
    lr=load(ledger);assert sha(canon(lr).encode())==LEDGER
    assert fsha(gap)==GAP;gap_state=load(gap)['captured'];led={x['accession']:x for x in lr};assert set(state)|set(gap_state)==set(led)
    assert fsha(baseline)==BASE
    with closing(sqlite3.connect(uri(baseline),uri=True)) as db:
        protected={x[0] for x in db.execute('SELECT accession FROM filings UNION SELECT accession FROM ingestion_errors')}
        bcount={t:db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('filings','proposals','vote_splits','ingestion_errors')}
    assert bcount=={'filings':107,'proposals':619817,'vote_splits':660390,'ingestion_errors':3}
    pin=fsha(asset);assert r['retained_assets']==[{'sha256':pin,'bytes':asset.stat().st_size}]
    metadata=load(release_metadata);assert metadata['id']==499819268
    meta={a['name']:a for a in metadata['assets']}
    gs=collections.defaultdict(list)
    for g in r['groups']:
        if g['decision']['eligible_for_future_review']:gs[int(g['cik'][4:])%64].append(g)
    results=[];agg=collections.Counter()
    with tarfile.open(asset,'r:') as tar:
        for n,groups in sorted(gs.items()):
            stem=f'npx-p{n:02d}';m=raw_dir/(stem+'.json');gz=raw_dir/(stem+'.sqlite.gz')
            manifest=load(m)
            for f in (m,gz):assert fsha(f)==meta[f.name]['digest'].removeprefix('sha256:') and f.stat().st_size==meta[f.name]['size']
            assert (manifest['source_commit'],manifest['archive_commit'],manifest['baseline_sha256'],manifest['partition'],manifest['partition_count'])==(SOURCE,ARCHIVE,BASE,n,64)
            assert gz.stat().st_size==manifest['gzip_bytes']<=MAX_GZIP and fsha(gz)==manifest['gzip_sha256']
            rec={'partition':n,'manifest_sha256':fsha(m),'gzip_sha256':fsha(gz),'gzip_bytes':gz.stat().st_size,'database_sha256':manifest['database_sha256'],'groups':[]}
            assert shutil.disk_usage(output.parent).free>=MAX_DB+1_000_000_000
            with tempfile.TemporaryDirectory(prefix=stem+'-',dir=output.parent) as tmp:
                p=pathlib.Path(tmp)/'raw.sqlite';size=0
                with gzip.open(gz,'rb') as z,p.open('wb') as out:
                    while chunk:=z.read(1024*1024):
                        size+=len(chunk);assert size<=MAX_DB;out.write(chunk)
                assert fsha(p)==manifest['database_sha256'];rec['database_bytes']=size
                with closing(sqlite3.connect(uri(p),uri=True)) as db:
                    assert db.execute('PRAGMA quick_check').fetchone()==('ok',) and db.execute('PRAGMA foreign_key_check').fetchone() is None
                    for t in ('archive_inventory','filings','proposals','vote_splits','proposal_series','proposal_categories','ingestion_errors'):
                        assert db.execute('SELECT count(*) FROM '+t).fetchone()==(manifest[t],)
                    for g in groups:
                        cik=g['cik'];keys={k for k,x in state.items() if x['cik']==cik[4:]}|{k for k,x in gap_state.items() if x['cik']==cik[4:]}
                        assert keys==set(g['calendar_roster_accessions']) and base_roster_ok([led[a] for a in keys])
                        roster=guard_group(db,g,protected,state);result={'cik':cik,'roster':roster,'filings':[]}
                        for f in g['filings']:
                            a=f['accession'];s=state[a];raw=read_original(tar,s);ah=amendment_header(raw)
                            assert source_proof(raw,led[a],s)|{'amendment_header':ah}==f and ah['is_amendment'] in (None,'N') and ah['amendment_no'] is None and ah['amendment_type'] is None
                            with closing(v.open_db(':memory:')) as replay:
                                v.inventory(replay,[(a,s)]);assert v.ingest(replay,a,raw)
                                counts,digests=compare_rows(db,replay,a)
                            direct=direct_xml_parity(db,a,raw,f)
                            assert counts['proposals']==f['ballots'] and counts['ingestion_errors']==counts['vote_eligibility']==0
                            assert db.execute('SELECT count(*) FROM annual_votes WHERE accession=?',(a,)).fetchone()==(0,)
                            metrics=dict(db.execute('SELECT status,count(*) FROM proposal_vote_metrics WHERE accession=? GROUP BY status',(a,)))
                            assert sum(metrics.values())==counts['proposals']
                            issuer={ticker:db.execute('SELECT count(*) FROM proposals WHERE accession=? AND security_id=?',(a,'cusip:'+c)).fetchone()[0] for ticker,c in [('NVDA','67066G104'),('KDP','49271V100')]}
                            result['filings'].append({'accession':a,'form':f['form'],'report_type':f['report_type'],'report_period':f['period'],'source_url':f['source_url'],'source_sha256':f['source_raw_sha256'],'scope_mode':'disjoint_explicit_header_series_class','cover_series':f['cover_series'],'source_series_ordinal_sha256':f['source_series_ordinal_sha256'],'amendment_header':ah,'table_counts':counts,'table_row_sha256':digests,'independent_xml_counts':direct,'metric_statuses':metrics,'issuer_rows':issuer,'annual_rows':0,'canonical_admission':False,'class_level_vote_allocation':None,'eligible_share_denominator':None})
                            agg.update(counts);print(n,a,counts['proposals'],'exact',flush=True)
                        rec['groups'].append(result)
            results.append(rec)
    assert agg['proposals']==r['future_review_candidate_rows'] and agg['filings']==sum(len(g['filings']) for groups in gs.values() for g in groups)
    receipt={'scope':'Follow-up exact immutable raw SQLite, direct original XML and complete roster parity; additional review candidates only, no canonical admission.','review_sha256':fsha(review_path),'archive_sha256':fsha(archive),'baseline_sha256':BASE,'baseline_counts':bcount,'raw_partitions':results,'candidate_rows':agg['proposals'],'exact_table_counts':dict(agg),'annual_rows_added':0}
    output.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps({k:v for k,v in receipt.items() if k!='raw_partitions'},indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('review_path','archive','ledger','gap','baseline','asset','release_metadata','raw_dir','output'):p.add_argument('--'+n.replace('_','-'),required=True,type=pathlib.Path)
    run(**vars(p.parse_args()))
