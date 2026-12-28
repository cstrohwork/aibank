#!/usr/bin/env python3
"""Read-only raw shard parity for source-proven cross-cycle review candidates.

Recheck complete calendar CIK rosters, original and older restatement, source
cover and XML ordinals, all replayed SQL fields and metrics. Never admit rows.
"""
import argparse,collections,gzip,json,pathlib,re,shutil,sqlite3,tarfile,tempfile,xml.etree.ElementTree as ET
from contextlib import closing
import npx_voting as v
from npx_series_scope_review import source_proof
from npx_all_series_cross_cycle import all_series_scope,review_one
from npx_cross_cycle_review import CURRENT,BASE,LEDGER,calendar,known_roster,read_original,amendment_header,decision,MAX_ASSETS,MAX_TAR
from npx_series_sqlite_parity import SOURCE,ARCHIVE,MAX_GZIP,MAX_DB,sha,fsha,tag,direct,values,uri,canon,compare_rows

def guard_roster(db,g,ledger,state,protected):
    cik=g['cik'][4:];fs=g['filings'];keys=sorted(f['accession'] for f in fs)
    rows=[x for x in ledger if x['reporting_investor_id']==g['cik']]
    assert known_roster(rows) and keys==sorted(r['accession'] for r in rows)
    assert keys==sorted(a for a,r in calendar(state).items() if r['cik']==cik)
    assert decision(fs,protected)==g['decision'] and g['decision']['future_review_eligible']
    actual=db.execute("""SELECT i.accession,i.form,i.archive_status,f.report_period,f.parse_state,f.amendment_type,f.proposal_count,
      EXISTS(SELECT 1 FROM ingestion_errors e WHERE e.accession=i.accession)
      FROM archive_inventory i LEFT JOIN filings f USING(accession) WHERE filer_cik=? ORDER BY i.accession""",(cik,)).fetchall()
    expected=[(f['accession'],f['form'],'archived',f['period'],'parsed',f['amendment_type'],f['ballots'],0) for f in sorted(fs,key=lambda f:f['accession'])]
    assert actual==expected,(cik,actual,expected)
    return actual

def direct_xml(db,a,raw,f):
    docs=re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S|re.I);assert docs and len(docs)==len(re.findall(rb'<XML>',raw,re.I)) and not any(re.search(rb'<!DOCTYPE|<!ENTITY',d,re.I) for d in docs)
    roots=[ET.fromstring(d) for d in docs];cover,=[r for r in roots if tag(r)=='edgarSubmission']
    assert values(cover,'reportType')==[f['report_type']] and values(cover,'cik')==[f['cik']]
    declared=all_series_scope(cover);assert declared==f['cover_series']
    ballots=[y for x in roots if tag(x)=='proxyVoteTable' for y in x if tag(y)=='proxyTable'];assert len(ballots)==f['ballots']
    import hashlib
    seq=hashlib.sha256();counts=collections.Counter();all_series=set();missing=unknown=0
    for ordinal,node in enumerate(ballots,1):
        fields=direct(node);actual=db.execute('SELECT raw_fields FROM proposals WHERE accession=? AND ordinal=?',(a,ordinal)).fetchone()
        assert actual and json.loads(actual[0])==fields,(a,ordinal,'proposal')
        splits=[direct(x) for x in node.iter() if tag(x)=='voteRecord']
        actual=db.execute('SELECT split_ordinal,raw_fields FROM vote_splits WHERE accession=? AND ordinal=? ORDER BY split_ordinal',(a,ordinal)).fetchall()
        assert [(i,json.loads(j)) for i,j in actual]==list(enumerate(splits,1)),(a,ordinal,'splits')
        for table,col,token in (('proposal_categories','category','categoryType'),('proposal_series','series_id','voteSeries'),('proposal_managers','manager_reference','voteManager')):
            expected=values(node,token);actual=[x[0] for x in db.execute(f'SELECT {col} FROM {table} WHERE accession=? AND ordinal=? ORDER BY {col}',(a,ordinal))]
            assert actual==expected,(a,ordinal,table)
            counts[table]+=len(actual)
        series=values(node,'voteSeries');missing+=not series;unknown+=bool(set(series)-set(declared))
        all_series.update(series);seq.update((canon([ordinal,series])+'\n').encode())
        counts.update({'proposal_rows':1,'split_rows':len(splits),'raw_proposal_fields':len(fields),'raw_split_fields':sum(map(len,splits))})
    assert (missing,unknown)==(f['missing_row_series'],f['unknown_row_series'])
    assert seq.hexdigest()==f['source_series_ordinal_sha256']
    if f['period']==CURRENT:
        assert not missing and not unknown and all_series==set(declared) and values(cover,'otherIncludedManagersCount')==['0']
    return dict(counts,missing_row_series=missing,unknown_row_series=unknown)

def run(partition,source_receipt,review,archive_path,archive_receipt,ledger_path,baseline,asset_paths,metadata,raw_manifest,raw_gzip,output):
    if not __debug__:raise RuntimeError('assertions required')
    if output.exists():raise FileExistsError(output)
    old=json.loads(source_receipt.read_bytes());r=json.loads(review.read_bytes());p=json.loads(archive_receipt.read_bytes())
    assert r['source_receipt_sha256']==fsha(source_receipt) and r['archive_sha256']==old['archive_sha256']
    assert p['calendar_rows_exact'] and p['catalogue_pins_exact'] and p['archive_sha256']==fsha(archive_path)
    state=json.loads(gzip.decompress(archive_path.read_bytes()));assert len(calendar(state))==12274
    ledger=json.loads(ledger_path.read_bytes());assert sha(canon(ledger).encode())==LEDGER and len(ledger)==12306
    led={x['accession']:x for x in ledger};prior={f['accession']:f for g in old['groups'] for f in g['filings']}
    groups=[g for g in r['groups'] if g['decision']['future_review_eligible'] and int(g['cik'][4:])%64==partition];assert groups
    meta=json.loads(metadata.read_bytes());assert meta['id']==499819268 and meta['tag_name']=='npx-partition-candidate-52145596191-1'
    pins={a['name']:a for a in meta['assets']};stem=f'npx-p{partition:02d}'
    pm=pins[stem+'.json'];pg=pins[stem+'.sqlite.gz']
    assert raw_manifest.stat().st_size==pm['size'] and fsha(raw_manifest)==pm['digest'].removeprefix('sha256:')
    m=json.loads(raw_manifest.read_bytes());assert (m['source_commit'],m['archive_commit'],m['baseline_sha256'],m['partition'],m['partition_count'])==(SOURCE,ARCHIVE,BASE,partition,64)
    assert raw_gzip.stat().st_size==m['gzip_bytes']==pg['size']<=MAX_GZIP and fsha(raw_gzip)==m['gzip_sha256']==pg['digest'].removeprefix('sha256:')
    assert fsha(baseline)==BASE
    with closing(sqlite3.connect(uri(baseline),uri=True)) as b:
        counts={t:b.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('filings','proposals','vote_splits','ingestion_errors')}
        assert counts=={'filings':107,'proposals':619817,'vote_splits':660390,'ingestion_errors':3}
        protected={x[0] for x in b.execute('SELECT accession FROM filings UNION SELECT accession FROM ingestion_errors')}
    assets={fsha(x):x for x in asset_paths};assert set(assets)=={x['sha256'] for x in old['archive_assets']}
    assert sum(x.stat().st_size for x in assets.values())<=MAX_ASSETS and max(x.stat().st_size for x in assets.values())<=MAX_TAR
    assert shutil.disk_usage(output.parent).free>=MAX_DB+1_000_000_000
    results=[];aggregate=collections.Counter()
    with tempfile.TemporaryDirectory(prefix=stem+'-',dir=output.parent) as tmp:
        path=pathlib.Path(tmp)/'raw.sqlite'
        with gzip.open(raw_gzip,'rb') as z,path.open('wb') as out:
            total=0
            while b:=z.read(1024*1024):
                total+=len(b)
                if total>MAX_DB:raise ValueError('database exceeds cap')
                out.write(b)
        assert fsha(path)==m['database_sha256']
        with closing(sqlite3.connect(uri(path),uri=True)) as db:
            assert db.execute('PRAGMA quick_check').fetchone()==('ok',) and db.execute('PRAGMA foreign_key_check').fetchone() is None
            for t in ('archive_inventory','filings','proposals','vote_splits','proposal_series','proposal_categories','annual_votes','ingestion_errors'):
                assert db.execute('SELECT count(*) FROM '+t).fetchone()==(m[t],)
            for g in groups:
                roster=guard_roster(db,g,ledger,state,protected);result={'cik':g['cik'],'roster':roster,'filings':[]}
                for f in g['filings']:
                    a=f['accession'];s=state[a];lr=led[a]
                    assert lr['annual_proposals']==0 and lr['as_filed_proposals']==f['ballots']
                    assert s['sha256']==f['source_raw_sha256'] and s['release_asset_sha256']==f['source_asset_sha256'] and s['source']==f['source_url']
                    with tarfile.open(assets[s['release_asset_sha256']],'r:') as t:raw=read_original(t,s)
                    proof=source_proof(raw,lr,s);proof['amendment_header']=amendment_header(raw)
                    assert proof==prior[a] and review_one(raw,proof)==f
                    with closing(v.open_db(':memory:')) as replay:
                        v.inventory(replay,[(a,s)]);assert v.ingest(replay,a,raw)
                        tc,hashes=compare_rows(db,replay,a)
                    exact=direct_xml(db,a,raw,f)
                    assert tc['proposals']==f['ballots'] and tc['ingestion_errors']==tc['vote_eligibility']==0
                    assert db.execute('SELECT count(*) FROM annual_votes WHERE accession=?',(a,)).fetchone()==(0,)
                    stats=dict(db.execute('SELECT status,count(*) FROM proposal_vote_metrics WHERE accession=? GROUP BY status',(a,)))
                    assert sum(stats.values())==tc['proposals']
                    issuer={t:db.execute('SELECT count(*) FROM proposals WHERE accession=? AND security_id=?',(a,'cusip:'+c)).fetchone()[0] for t,c in [('NVDA','67066G104'),('KDP','49271V100')]}
                    result['filings'].append({'accession':a,'period':f['period'],'form':f['form'],'source_url':s['source'],'source_sha256':s['sha256'],'table_counts':tc,'table_row_sha256':hashes,'independent_xml_counts':exact,'metric_statuses':stats,'issuer_rows':issuer,'annual_rows':0,'duplicate_exact_series_ballot_rows':f['duplicate_exact_series_ballot_rows']})
                    aggregate.update(tc);print('exact',a,f['period'],tc['proposals'],flush=True)
                result['review_candidate_rows']=sum(f['table_counts']['proposals'] for f in result['filings'] if f['period']==CURRENT)
                result['historical_rows_held']=sum(f['table_counts']['proposals'] for f in result['filings'] if f['period']!=CURRENT)
                assert result['review_candidate_rows']==g['decision']['candidate_rows'] and result['historical_rows_held']==g['decision']['historical_source_rows'];results.append(result)
    receipt={'scope':'Source and immutable raw SQLite parity for review ONLY; older restatements remain held; no admission or hosting.','partition':partition,'source_commit':SOURCE,'archive_commit':ARCHIVE,'source_receipt_sha256':fsha(source_receipt),'review_sha256':fsha(review),'latest_archive_sha256':p['archive_sha256'],'manifest_sha256':pm['digest'].removeprefix('sha256:'),'gzip_sha256':pg['digest'].removeprefix('sha256:'),'gzip_bytes':pg['size'],'database_sha256':m['database_sha256'],'database_bytes':total,'baseline_sha256':BASE,'baseline_counts':counts,'groups':results,'exact_table_counts':dict(aggregate),'review_candidate_rows':sum(g['review_candidate_rows'] for g in results),'historical_rows_held':sum(g['historical_rows_held'] for g in results),'annual_rows_added':0}
    output.write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps({k:v for k,v in receipt.items() if k!='groups'},indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--partition',type=int,required=True)
    for n in ('source_receipt','review','archive_path','archive_receipt','ledger_path','baseline','metadata','raw_manifest','raw_gzip','output'):p.add_argument('--'+n.replace('_','-'),type=pathlib.Path,required=True)
    p.add_argument('--asset',action='append',dest='asset_paths',type=pathlib.Path,required=True);run(**vars(p.parse_args()))
