"""Read-only verification of newly shared originals already present in a retained shard.
No candidate changes, no calendar/reporting-period conflation.
"""
import argparse,collections,gzip,json,pathlib,sqlite3,tarfile,tempfile,shutil
from contextlib import closing
import npx_voting as v
from npx_cross_cycle_review import BASE,LEDGER,calendar,read_original
from npx_series_sqlite_parity import SOURCE,ARCHIVE,MAX_DB,MAX_GZIP,fsha,sha,canon,uri,compare_rows

def guard_calendar(db,cik,ledger,shared,gap):
    expected=[r for r in ledger if r['reporting_investor_id']=='cik:'+cik]
    keys={r['accession'] for r in expected}
    assert keys=={a for a,s in (shared|gap).items() if s['cik']==cik}
    q=db.execute("""SELECT i.accession,i.form,f.report_period,f.parse_state,f.proposal_count,
       (SELECT count(*) FROM annual_votes v WHERE v.accession=i.accession)
       FROM archive_inventory i LEFT JOIN filings f USING(accession) WHERE filer_cik=? ORDER BY i.accession""",(cik,)).fetchall()
    assert q==[(r['accession'],r['form'],r['report_period'],r['parse_state'],r['as_filed_proposals'],r['annual_proposals']) for r in sorted(expected,key=lambda r:r['accession'])]
    return q

def run(archive,adoption,byte_receipt,ledger_path,gap_receipt,assets,baseline,metadata,manifest,compressed,output):
    if not __debug__:raise RuntimeError('assertions required')
    if output.exists():raise FileExistsError(output)
    a=json.loads(adoption.read_bytes());b=json.loads(byte_receipt.read_bytes())
    assert a['current_snapshot']['sha256']==b['archive_sha256']==fsha(archive) and b['adoption_receipt_sha256']==fsha(adoption)
    assert not a['candidate_change_required'] and b['new_annual_rows']==0
    shared=calendar(json.loads(gzip.decompress(archive.read_bytes())));gap=json.loads(gap_receipt.read_bytes())['captured']
    from npx_archive_adoption_recheck import GAP_SHA
    assert fsha(gap_receipt)==GAP_SHA
    assert len(set(shared)|set(gap))==12306
    ledger=json.loads(ledger_path.read_bytes());assert sha(canon(ledger).encode())==LEDGER
    led={x['accession']:x for x in ledger};assert set(led)==set(shared)|set(gap)
    keys={r['accession'] for r in b['results']};assert keys==set(a['added']) and len(keys)==len(b['results'])
    parts={int(shared[k]['cik'])%64 for k in keys};part,=parts
    pins={fsha(x):x for x in assets};assert set(pins)=={x['sha256'] for x in b['shared_assets']}
    meta=json.loads(metadata.read_bytes());assert meta['id']==499819268
    mp,gp=[next(x for x in meta['assets'] if x['name']==f'npx-p{part:02d}'+s) for s in ('.json','.sqlite.gz')]
    m=json.loads(manifest.read_bytes())
    assert (m['source_commit'],m['archive_commit'],m['baseline_sha256'],m['partition'],m['partition_count'])==(SOURCE,ARCHIVE,BASE,part,64)
    assert manifest.stat().st_size==mp['size'] and fsha(manifest)==mp['digest'].removeprefix('sha256:')
    assert compressed.stat().st_size==gp['size']==m['gzip_bytes']<=MAX_GZIP and fsha(compressed)==gp['digest'].removeprefix('sha256:')==m['gzip_sha256']
    assert fsha(baseline)==BASE
    with closing(sqlite3.connect(uri(baseline),uri=True)) as db:
        bc={t:db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('filings','proposals','vote_splits','ingestion_errors')}
        assert bc=={'filings':107,'proposals':619817,'vote_splits':660390,'ingestion_errors':3}
    assert shutil.disk_usage(output.parent).free>=MAX_DB+1_000_000_000
    results=[];rosters={}
    with tempfile.TemporaryDirectory(dir=output.parent) as td:
        dbp=pathlib.Path(td)/'source.sqlite'
        with gzip.open(compressed,'rb') as z,dbp.open('wb') as out:
            n=0
            while x:=z.read(1024*1024):
                n+=len(x)
                if n>MAX_DB:raise ValueError('database exceeds cap')
                out.write(x)
        assert fsha(dbp)==m['database_sha256']
        with closing(sqlite3.connect(uri(dbp),uri=True)) as db:
            assert db.execute('PRAGMA quick_check').fetchone()==('ok',) and db.execute('PRAGMA foreign_key_check').fetchone() is None
            for t in ('archive_inventory','filings','proposals','vote_splits','proposal_series','proposal_categories','annual_votes','ingestion_errors'):
                assert db.execute('SELECT count(*) FROM '+t).fetchone()==(m[t],)
            for f in b['results']:
                k=f['accession'];s=shared[k];r=led[k];cik=s['cik']
                if cik not in rosters:rosters[cik]=guard_calendar(db,cik,ledger,shared,gap)
                assert (f['report_period'],f['as_filed_rows'],f['existing_annual_rows'])==(r['report_period'],r['as_filed_proposals'],r['annual_proposals'])
                assert f['raw_bytes_exact'] and f['gzip_bytes_exact'] and s['sha256']==r['source_raw_sha256']==f['source_raw_sha256']
                with tarfile.open(pins[s['release_asset_sha256']],'r:') as t:raw=read_original(t,s)
                with closing(v.open_db(':memory:')) as replay:
                    v.inventory(replay,[(k,s)]);assert v.ingest(replay,k,raw)
                    counts,digests=compare_rows(db,replay,k)
                annual=db.execute('SELECT report_period,voting_year,count(*) FROM annual_votes WHERE accession=? GROUP BY report_period,voting_year',(k,)).fetchall()
                assert annual==[(r['report_period'],int(r['report_period'][:4]),r['annual_proposals'])] or annual==[(r['report_period'],r['report_period'][:4],r['annual_proposals'])]
                assert counts['proposals']==r['as_filed_proposals'] and counts['vote_eligibility']==counts['ingestion_errors']==0
                results.append({'accession':k,'source_url':s['source'],'source_sha256':s['sha256'],'filing_date':r['filing_date'],'reporting_period':r['report_period'],'table_counts':counts,'table_row_sha256':digests,'existing_annual_by_period':annual,'current_june_2026_rows':r['annual_proposals'] if r['report_period']=='2026-06-30' else 0})
    data={'scope':'Actual adopted source bytes and immutable raw SQL; no new admission or changed reporting cycle.','archive_sha256':fsha(archive),'adoption_receipt_sha256':fsha(adoption),'byte_receipt_sha256':fsha(byte_receipt),'p':part,'manifest_sha256':fsha(manifest),'gzip_sha256':fsha(compressed),'database_sha256':m['database_sha256'],'database_bytes':n,'baseline_counts':bc,'baseline_sha256':BASE,'rosters':rosters,'results':results,'new_rows':0}
    output.write_text(json.dumps(data,indent=2)+'\n');print(json.dumps(data,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('archive','adoption','byte_receipt','ledger_path','gap_receipt','baseline','metadata','manifest','compressed','output'):p.add_argument('--'+n.replace('_','-'),type=pathlib.Path,required=True)
    p.add_argument('--asset',dest='assets',action='append',type=pathlib.Path,required=True);run(**vars(p.parse_args()))
