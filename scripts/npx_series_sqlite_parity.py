#!/usr/bin/env python3
"""Verify separate-original series candidates against immutable raw release SQL.
One shard at a time; never modifies raw DB or annual admission. Direct XML field
and ordinal evidence, strict parser replay including classifications, roster
and baseline gates; a review receipt is not release authorization.
"""
import argparse,collections,gzip,hashlib,io,json,pathlib,re,shutil,sqlite3,tarfile,tempfile,xml.etree.ElementTree as ET
from contextlib import closing
from npx_series_scope_review import scope_decision,source_proof
import npx_voting as v

SOURCE='2da90c74c596dacc09481d019dd32cb9615f2004'
ARCHIVE='54ca353f091ed93e0c672bf37ccc2898c00fc351'
BASE='42728648cfe5532c9a1eb8d1e6bd02b4e450bd18ade684378487b3ca66929d46'
MAX_GZIP=150_000_000
MAX_DB=2_000_000_000
MAX_RAW=15_000_000
TABLE_KEYS={
 'archive_inventory':('accession',),
 'filings':('accession','report_period','report_type','amendment_type','raw_sha256','parse_state','proposal_count'),
 'proposals':('accession','ordinal'), 'vote_splits':('accession','ordinal','split_ordinal'),
 'proposal_categories':('accession','ordinal','category'), 'proposal_series':('accession','ordinal','series_id'),
 'proposal_managers':('accession','ordinal','manager_reference'),
 'proposal_vote_metrics':('accession','ordinal'), 'vote_split_classifications':('accession','ordinal','split_ordinal'),
 'vote_eligibility':('accession','ordinal'), 'ingestion_errors':('accession',)
}
def sha(b):return hashlib.sha256(b).hexdigest()
def fsha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def tag(x):return x.tag.rsplit('}',1)[-1]
def direct(x):return {tag(c):(c.text or '').strip() for c in x if not len(c)}
def values(x,n):return sorted({y.text.strip() for y in x.iter() if tag(y)==n and y.text and y.text.strip()})
def uri(p):return p.resolve().as_uri()+'?mode=ro&immutable=1'
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False)
def sha_rows(rows):return sha(canon(rows).encode())

def guard_group(db,g,protected,state):
    cik=g['cik'][4:];a=sorted(f['accession'] for f in g['filings'])
    assert a==g['calendar_roster_accessions'] and len(a)==len(set(a)) and not set(a)&protected
    assert scope_decision(g['filings'],protected)==g['decision'] and g['decision']['eligible_for_future_review']
    assert sorted(k for k,r in state.items() if r['cik']==cik and r.get('form') in ('N-PX','N-PX/A') and r['filing_date'].startswith('2026'))==a
    actual=db.execute('''SELECT i.accession,i.form,i.archive_status,f.report_period,f.parse_state,f.amendment_type,f.proposal_count,
      EXISTS(SELECT 1 FROM ingestion_errors e WHERE e.accession=i.accession)
      FROM archive_inventory i LEFT JOIN filings f USING(accession) WHERE filer_cik=? ORDER BY i.accession''',(cik,)).fetchall()
    expected=[(f['accession'],'N-PX','archived',f['period'],'notice' if f['report_type']=='FUND NOTICE REPORT' else 'parsed',None,f['ballots'],0) for f in sorted(g['filings'],key=lambda f:f['accession'])]
    assert actual==expected,(cik,actual,expected)
    return actual

def compare_rows(db,replay,a):
    counts={}; hash_pins={}
    for table,order in TABLE_KEYS.items():
        cols=','.join(order) if table=='filings' else '*'
        sql=f'SELECT {cols} FROM {table} WHERE accession=? ORDER BY '+','.join(order)
        actual=db.execute(sql,(a,)).fetchall();expected=replay.execute(sql,(a,)).fetchall()
        assert actual==expected,(a,table,len(actual),len(expected))
        counts[table]=len(actual);hash_pins[table]=sha_rows(actual)
    return counts,hash_pins

def direct_xml_parity(db,a,raw,f):
    docs=re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S|re.I);assert docs and len(docs)==len(re.findall(rb'<XML>',raw,re.I)) and not any(re.search(rb'<!DOCTYPE|<!ENTITY',d,re.I) for d in docs)
    roots=[ET.fromstring(d) for d in docs];cover,=[r for r in roots if tag(r)=='edgarSubmission']
    assert values(cover,'reportType')==[f['report_type']] and values(cover,'cik')==[f['cik']]
    declared=set(values(cover,'seriesId'));assert declared==set(values(cover,'idOfSeries'))==set(f['cover_series'])
    ballots=[y for x in roots if tag(x)=='proxyVoteTable' for y in x if tag(y)=='proxyTable'];assert len(ballots)==f['ballots']
    series_hash=hashlib.sha256();counts=collections.Counter();all_series=set()
    for ordinal,node in enumerate(ballots,1):
        fields=direct(node)
        actual=db.execute('SELECT raw_fields FROM proposals WHERE accession=? AND ordinal=?',(a,ordinal)).fetchone()
        assert actual and json.loads(actual[0])==fields,(a,ordinal,'proposal')
        splits=[direct(x) for x in node.iter() if tag(x)=='voteRecord']
        actual=db.execute('SELECT split_ordinal,raw_fields FROM vote_splits WHERE accession=? AND ordinal=? ORDER BY split_ordinal',(a,ordinal)).fetchall()
        assert [(i,json.loads(j)) for i,j in actual]==list(enumerate(splits,1)),(a,ordinal,'splits')
        for table,col,token in (('proposal_categories','category','categoryType'),('proposal_series','series_id','voteSeries'),('proposal_managers','manager_reference','voteManager')):
            expected=values(node,token);actual=[x[0] for x in db.execute(f'SELECT {col} FROM {table} WHERE accession=? AND ordinal=? ORDER BY {col}',(a,ordinal))]
            assert actual==expected,(a,ordinal,table)
            counts[table]+=len(actual)
        series=values(node,'voteSeries');assert series and set(series)<=declared
        assert not values(node,'otherManager') and not values(node,'voteManager')
        all_series.update(series);series_hash.update((canon([ordinal,series])+'\n').encode())
        counts.update({'proposal_rows':1,'split_rows':len(splits),'raw_proposal_fields':len(fields),'raw_split_fields':sum(map(len,splits))})
    if f['report_type']=='FUND NOTICE REPORT':assert not ballots
    else:assert all_series==declared and values(cover,'otherIncludedManagersCount')==['0']
    assert series_hash.hexdigest()==f['source_series_ordinal_sha256']
    return dict(counts)

def run(partition,review_path,archive_path,archive_receipt,ledger_path,baseline,asset_paths,metadata,raw_manifest,raw_gzip,output):
    if not __debug__:raise RuntimeError('assertions required')
    if output.exists():raise FileExistsError(output)
    review=json.loads(review_path.read_bytes());p=json.loads(archive_receipt.read_bytes())
    assert p['calendar_rows_exact'] and p['catalogue_pins_exact'] and p['archive_sha256']==fsha(archive_path)==review['main_archive_sha256']
    state=json.loads(gzip.decompress(archive_path.read_bytes()))
    ledger=json.loads(ledger_path.read_bytes());assert sha(json.dumps(ledger,sort_keys=True,separators=(',',':')).encode())==review['ledger_sequence_sha256']
    led={x['accession']:x for x in ledger}
    groups=[g for g in review['groups'] if g['decision']['eligible_for_future_review'] and int(g['cik'][4:])%64==partition];assert groups
    meta=json.loads(metadata.read_bytes());assert meta['id']==499819268 and meta['tag_name']=='npx-partition-candidate-52145596191-1'
    pins={a['name']:a for a in meta['assets']};stem=f'npx-p{partition:02d}'
    pm=pins[stem+'.json'];pg=pins[stem+'.sqlite.gz']
    assert raw_manifest.stat().st_size==pm['size'] and fsha(raw_manifest)==pm['digest'].removeprefix('sha256:')
    m=json.loads(raw_manifest.read_bytes()); assert (m['source_commit'],m['archive_commit'],m['baseline_sha256'],m['partition'],m['partition_count'])==(SOURCE,ARCHIVE,BASE,partition,64)
    assert raw_gzip.stat().st_size==m['gzip_bytes']==pg['size']<=MAX_GZIP and fsha(raw_gzip)==m['gzip_sha256']==pg['digest'].removeprefix('sha256:')
    assert fsha(baseline)==BASE
    with closing(sqlite3.connect(uri(baseline),uri=True)) as b:
        bcount={t:b.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('filings','proposals','vote_splits','ingestion_errors')}
        assert bcount=={'filings':107,'proposals':619817,'vote_splits':660390,'ingestion_errors':3}
        protected={x[0] for x in b.execute('SELECT accession FROM filings UNION SELECT accession FROM ingestion_errors')}
    assets={fsha(x):x for x in asset_paths};assert set(assets)=={x['sha256'] for x in review['retained_assets']}
    assert shutil.disk_usage(output.parent).free>=MAX_DB+1_000_000_000
    results=[];aggregate=collections.Counter()
    with tempfile.TemporaryDirectory(prefix=stem+'-',dir=output.parent) as tmp:
        path=pathlib.Path(tmp)/'raw.sqlite'
        with gzip.open(raw_gzip,'rb') as z,path.open('wb') as out:
            total=0
            while b:=z.read(1024*1024):
                total+=len(b)
                if total>MAX_DB:raise ValueError('decompressed database exceeds cap')
                out.write(b)
        assert fsha(path)==m['database_sha256']
        with closing(sqlite3.connect(uri(path),uri=True)) as db:
            assert db.execute('PRAGMA quick_check').fetchone()==('ok',) and db.execute('PRAGMA foreign_key_check').fetchone() is None
            for t in ('archive_inventory','filings','proposals','vote_splits','proposal_series','proposal_categories','ingestion_errors'):
                assert db.execute('SELECT count(*) FROM '+t).fetchone()==(m[t],)
            for g in groups:
                roster=guard_group(db,g,protected,state); result={'cik':g['cik'],'roster':roster,'filings':[]}
                for f in g['filings']:
                    a=f['accession'];s=state[a];r=led[a]
                    assert r['annual_proposals']==0 and r['as_filed_proposals']==f['ballots']
                    assert s['sha256']==f['source_raw_sha256'] and s['release_asset_sha256']==f['source_asset_sha256'] and s['source']==f['source_url'] and s['raw_bytes']<=MAX_RAW
                    with tarfile.open(assets[s['release_asset_sha256']],'r:') as t:
                        members=[m for m in t.getmembers() if m.name.endswith(s['raw_file'])]
                        assert len(members)==1 and members[0].isfile() and members[0].size==s['archive_bytes']
                        with t.extractfile(members[0]) as z:
                            with gzip.GzipFile(fileobj=z) as gz:raw=gz.read(MAX_RAW+1)
                    assert len(raw)==s['raw_bytes'] and sha(raw)==s['sha256']
                    assert source_proof(raw,r,s)==f
                    with closing(v.open_db(':memory:')) as replay:
                        v.inventory(replay,[(a,s)]);assert v.ingest(replay,a,raw)
                        counts,pins2=compare_rows(db,replay,a)
                    exact_xml=direct_xml_parity(db,a,raw,f)
                    assert counts['proposals']==f['ballots'] and counts['ingestion_errors']==counts['vote_eligibility']==0
                    assert db.execute('SELECT count(*) FROM annual_votes WHERE accession=?',(a,)).fetchone()==(0,)
                    stats=dict(db.execute('SELECT status,count(*) FROM proposal_vote_metrics WHERE accession=? GROUP BY status',(a,)))
                    assert sum(stats.values())==counts['proposals']
                    issuer={ticker:db.execute('SELECT count(*) FROM proposals WHERE accession=? AND security_id=?',(a,'cusip:'+cusip)).fetchone()[0] for ticker,cusip in [('NVDA','67066G104'),('KDP','49271V100')]}
                    result['filings'].append({'accession':a,'source_url':s['source'],'source_sha256':s['sha256'],'table_counts':counts,'table_row_sha256':pins2,'independent_xml_counts':exact_xml,'metric_statuses':stats,'issuer_rows':issuer,'annual_rows':0})
                    aggregate.update(counts)
                result['review_candidate_rows']=sum(f['table_counts']['proposals'] for f in result['filings'])
                assert result['review_candidate_rows']==g['decision']['candidate_rows'];results.append(result)
    receipt={'scope':'Exact raw release SQLite and retained source parity, candidate review only, no canonical admission or production.','partition':partition,'source_commit':SOURCE,'archive_commit':ARCHIVE,'review_sha256':fsha(review_path),'current_archive_sha256':p['archive_sha256'],'manifest_sha256':pm['digest'].removeprefix('sha256:'),'gzip_sha256':pg['digest'].removeprefix('sha256:'),'gzip_bytes':pg['size'],'database_sha256':m['database_sha256'],'database_bytes':total,'baseline_sha256':BASE,'baseline_counts':bcount,'groups':results,'exact_table_counts':dict(aggregate),'review_candidate_rows':aggregate['proposals'],'annual_rows_added':0}
    output.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps({k:v for k,v in receipt.items() if k!='groups'},indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--partition',type=int,required=True)
    for n in ('review_path','archive_path','archive_receipt','ledger_path','baseline','metadata','raw_manifest','raw_gzip','output'):p.add_argument('--'+n.replace('_','-'),type=pathlib.Path,required=True)
    p.add_argument('--asset',action='append',dest='asset_paths',type=pathlib.Path,required=True);run(**vars(p.parse_args()))
