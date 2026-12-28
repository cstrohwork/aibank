"""Independent raw SQLite parity for a narrow source-reviewed series-restatement hold.
No canonical selection, no production write.
"""
import argparse,collections,gzip,json,pathlib,re,shutil,sqlite3,tarfile,tempfile,xml.etree.ElementTree as ET
from contextlib import closing
import npx_voting as v
from npx_cross_cycle_review import BASE,LEDGER,calendar,read_original
from npx_series_sqlite_parity import SOURCE,ARCHIVE,MAX_DB,MAX_GZIP,compare_rows,uri,fsha,sha,canon,tag,direct,values
from npx_series_restatement_review import roster_ok,source,compare,decide

def direct_sql(db,a,raw):
    docs=[ET.fromstring(x) for x in re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S|re.I)]
    nodes=[y for x in docs if tag(x)=='proxyVoteTable' for y in x if tag(y)=='proxyTable']
    counts=collections.Counter()
    for i,x in enumerate(nodes,1):
        fields=direct(x);sql=db.execute('SELECT raw_fields FROM proposals WHERE accession=? AND ordinal=?',(a,i)).fetchone()
        assert sql and json.loads(sql[0])==fields
        splits=[direct(z) for z in x.iter() if tag(z)=='voteRecord']
        sql=db.execute('SELECT split_ordinal,raw_fields FROM vote_splits WHERE accession=? AND ordinal=? ORDER BY split_ordinal',(a,i)).fetchall()
        assert [(n,json.loads(r)) for n,r in sql]==list(enumerate(splits,1))
        for t,c,n in (('proposal_categories','category','categoryType'),('proposal_series','series_id','voteSeries'),('proposal_managers','manager_reference','voteManager')):
            vals=values(x,n);actual=[y[0] for y in db.execute(f'SELECT {c} FROM {t} WHERE accession=? AND ordinal=? ORDER BY {c}',(a,i))]
            assert vals==actual;counts[t]+=len(vals)
        counts.update(proposals=1,vote_splits=len(splits),raw_proposal_fields=len(fields),raw_split_fields=sum(map(len,splits)))
    return dict(counts)

def run(review,archive,gap,ledger_path,baseline,metadata,manifest,compressed,assets,output):
    if not __debug__:raise RuntimeError('assertions required')
    if output.exists():raise FileExistsError(output)
    r=json.loads(review.read_bytes());assert r['archive_sha256']==fsha(archive) and r['annual_rows_added']==0
    from npx_archive_adoption_recheck import GAP_SHA
    assert fsha(gap)==GAP_SHA
    state=calendar(json.loads(gzip.decompress(archive.read_bytes())));gaps=json.loads(gap.read_bytes())['captured']
    ledger=json.loads(ledger_path.read_bytes());assert sha(canon(ledger).encode())==LEDGER and {x['accession'] for x in ledger}==set(state)|set(gaps)
    groups=[g for g in r['groups'] if g['cik']=='cik:0001324203'];assert len(groups)==1 and not groups[0]['decision']['future_review_eligible'] and groups[0]['decision']['reasons']==['cover_series_scope_not_exact'] and groups[0]['comparison']['non_series_ordinal_exact']
    part,={int(g['cik'][4:])%64 for g in groups}
    m=json.loads(manifest.read_bytes());meta=json.loads(metadata.read_bytes());assert meta['id']==499819268
    mp,gp=[next(x for x in meta['assets'] if x['name']==f'npx-p{part:02d}'+s) for s in ('.json','.sqlite.gz')]
    assert (m['source_commit'],m['archive_commit'],m['baseline_sha256'],m['partition'],m['partition_count'])==(SOURCE,ARCHIVE,BASE,part,64)
    assert manifest.stat().st_size==mp['size'] and fsha(manifest)==mp['digest'].removeprefix('sha256:')
    assert compressed.stat().st_size==gp['size']==m['gzip_bytes']<=MAX_GZIP and fsha(compressed)==gp['digest'].removeprefix('sha256:')==m['gzip_sha256']
    assert fsha(baseline)==BASE
    with closing(sqlite3.connect(uri(baseline),uri=True)) as db:
        bc={t:db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('filings','proposals','vote_splits','ingestion_errors')}
        assert bc=={'filings':107,'proposals':619817,'vote_splits':660390,'ingestion_errors':3}
        protected={x[0] for x in db.execute('SELECT accession FROM filings UNION SELECT accession FROM ingestion_errors')}
    pins={fsha(p):p for p in assets};assert set(pins)=={f['source_asset_sha256'] for g in groups for f in (g['original'],g['restatement'])}
    assert shutil.disk_usage(output.parent).free>=MAX_DB+1_000_000_000
    results=[]
    with tempfile.TemporaryDirectory(dir=output.parent) as td:
        dbp=pathlib.Path(td)/'raw.sqlite';total=0
        with gzip.open(compressed,'rb') as z,dbp.open('wb') as out:
            while b:=z.read(1024*1024):
                total+=len(b)
                if total>MAX_DB:raise ValueError('database exceeds cap')
                out.write(b)
        assert fsha(dbp)==m['database_sha256']
        with closing(sqlite3.connect(uri(dbp),uri=True)) as db:
            assert db.execute('PRAGMA quick_check').fetchone()==('ok',) and db.execute('PRAGMA foreign_key_check').fetchone() is None
            for t in ('archive_inventory','filings','proposals','vote_splits','proposal_series','proposal_categories','annual_votes','ingestion_errors'):
                assert db.execute('SELECT count(*) FROM '+t).fetchone()==(m[t],)
            for g in groups:
                c=g['cik'];rows=[x for x in ledger if x['reporting_investor_id']==c];assert roster_ok(rows)
                ld={x['accession']:x for x in rows};fs=(g['original'],g['restatement'])
                assert set(ld)=={x['accession'] for x in fs}=={k for k,s in (gaps|state).items() if s['cik']==c[4:]}
                actual=db.execute('''SELECT i.accession,i.form,f.report_period,f.amendment_type,f.parse_state,f.proposal_count
                    FROM archive_inventory i LEFT JOIN filings f USING(accession) WHERE i.filer_cik=? ORDER BY i.accession''',(c[4:],)).fetchall()
                assert actual==[(f['accession'],f['form'],f['period'],f['amendment_type'],'parsed',f['ballots']) for f in sorted(fs,key=lambda f:f['accession'])]
                proofs=[];res=[]
                for f in fs:
                    a=f['accession'];s=state[a]
                    with tarfile.open(pins[s['release_asset_sha256']],'r:') as t:raw=read_original(t,s)
                    p=source(raw,ld[a],s);assert p[0]==f;proofs.append(p)
                    with closing(v.open_db(':memory:')) as replay:
                        v.inventory(replay,[(a,s)]);assert v.ingest(replay,a,raw)
                        counts,pin=compare_rows(db,replay,a)
                    direct_counts=direct_sql(db,a,raw)
                    assert counts['proposals']==f['ballots']==direct_counts['proposals'] and counts['vote_splits']==direct_counts['vote_splits']
                    assert counts['ingestion_errors']==counts['vote_eligibility']==0 and db.execute('SELECT count(*) FROM annual_votes WHERE accession=?',(a,)).fetchone()==(0,)
                    statuses=dict(db.execute('SELECT status,count(*) FROM proposal_vote_metrics WHERE accession=? GROUP BY status',(a,)))
                    assert sum(statuses.values())==f['ballots']
                    issuer={t:db.execute('SELECT count(*) FROM proposals WHERE accession=? AND security_id=?',(a,'cusip:'+k)).fetchone()[0] for t,k in [('NVDA','67066G104'),('KDP','49271V100')]}
                    res.append({'accession':a,'source_url':s['source'],'source_sha256':s['sha256'],'counts':counts,'table_row_sha256':pin,'direct_xml_counts':direct_counts,'metric_statuses':statuses,'issuer_rows':issuer,'annual_rows':0})
                (o,os,of),(a,ac,af)=proofs;cmp=compare(o,os,of,a,ac,af);assert cmp==g['comparison'] and decide(o,a,cmp,protected)==g['decision']
                results.append({'cik':c,'full_roster':actual,'filings':res,'decision':g['decision']})
    receipt={'scope':'Exact retained raw SQL and source parity for retained Keeley class-scope hold. Both original and restatement remain held; no annual admission.','archive_sha256':fsha(archive),'source_review_sha256':fsha(review),'partition':part,'manifest_sha256':fsha(manifest),'gzip_sha256':fsha(compressed),'database_sha256':m['database_sha256'],'database_bytes':total,'baseline_sha256':BASE,'baseline_counts':bc,'groups':results,'held_original_rows':sum(g['decision']['original_rows_preserved'] for g in results),'held_restatement_rows':sum(g['decision']['restatement_rows_preserved'] for g in results),'candidate_restatement_rows':sum(g['decision']['candidate_restatement_rows'] for g in results),'annual_rows_added':0}
    output.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('review','archive','gap','ledger_path','baseline','metadata','manifest','compressed','output'):p.add_argument('--'+n.replace('_','-'),type=pathlib.Path,required=True)
    p.add_argument('--asset',dest='assets',type=pathlib.Path,action='append',required=True);run(**vars(p.parse_args()))
