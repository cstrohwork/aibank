#!/usr/bin/env python3
"""Smallest non-held annual vote increment, exact retained original and SQL,
separate from the full-scope immutable predecessor. No deployment or admission."""
import argparse,base64,collections,gzip,hashlib,json,pathlib,re,sqlite3,tarfile,xml.etree.ElementTree as ET
from contextlib import closing
import npx_voting as v
import npx_governance_read_model as model
import npx_range_pack as pack,npx_range_index as idx,npx_search_pack as search
from npx_cross_cycle_review import BASE,LEDGER,GAP,calendar,read_original,amendment_header
from npx_series_sqlite_parity import fsha,sha,uri,compare_rows,values,direct,tag
from npx_review_queue_binding import digest
ACCESSION='0001903883-26-000002';CIK='0001903883';PARTITION=11;PERIOD='2026-06-30'
def load(p):return json.loads(p.read_bytes())
def build(archive,proof,ledger,gap,baseline,asset,manifest,compressed,release,out,static):
    if not __debug__:raise RuntimeError('assertions required')
    out.mkdir(exist_ok=False);p=load(proof);assert p['archive_sha256']==fsha(archive) and p['calendar_rows_exact'] and p['catalogue_pins_exact']
    state=calendar(json.loads(gzip.decompress(archive.read_bytes())));l=load(ledger);assert digest(l)==LEDGER and len(l)==12306
    assert fsha(gap)==GAP;g=load(gap)['captured'];assert set(state)|set(g)=={x['accession'] for x in l}
    assert set(a for a,r in state.items() if r['cik']==CIK)|set(a for a,r in g.items() if r['cik']==CIK)=={ACCESSION}
    r,=[x for x in l if x['reporting_investor_id']=='cik:'+CIK];assert r['accession']==ACCESSION and r['form']=='N-PX' and r['report_period']==PERIOD and r['disposition']=='annual_admitted' and r['annual_proposals']==r['as_filed_proposals']==205 and not r['filer_has_amendment'] and not r['filer_has_unresolved'] and r['same_period_filing_count']==1
    assert fsha(baseline)==BASE
    with closing(sqlite3.connect(uri(baseline),uri=True)) as b:
        assert not b.execute('SELECT accession FROM filings WHERE accession=? UNION SELECT accession FROM ingestion_errors WHERE accession=?',(ACCESSION,ACCESSION)).fetchone()
        counts={t:b.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('filings','proposals','vote_splits','ingestion_errors')}
    assert counts=={'filings':107,'proposals':619817,'vote_splits':660390,'ingestion_errors':3}
    s=state[ACCESSION];assert s['release_asset_sha256']==fsha(asset) and s['sha256']==r['source_raw_sha256'] and s['source']==r['source_url']
    with tarfile.open(asset,'r:') as t:raw=read_original(t,s)
    header=amendment_header(raw);assert header['is_amendment'] in ('N',None) and header['amendment_no'] is None and header['amendment_type'] is None
    meta=load(release);assert meta['id']==499819268;am={a['name']:a for a in meta['assets']};m=load(manifest);assert m['partition']==PARTITION and m['baseline_sha256']==BASE
    for f in (manifest,compressed):assert am[f.name]['digest']=='sha256:'+fsha(f) and am[f.name]['size']==f.stat().st_size
    assert fsha(compressed)==m['gzip_sha256'];rawdb=out/'immutable-p11.sqlite'
    with gzip.open(compressed,'rb') as z,rawdb.open('xb') as f:
        while b:=z.read(1024*1024):
            f.write(b);assert f.tell()<=2_000_000_000
    assert fsha(rawdb)==m['database_sha256']
    slice_db=out/'slice.sqlite'
    with closing(sqlite3.connect(uri(rawdb),uri=True)) as db,closing(v.open_db(slice_db)) as small:
        assert db.execute('PRAGMA quick_check').fetchone()==('ok',) and db.execute('PRAGMA foreign_key_check').fetchone() is None
        actual=db.execute('SELECT accession,form,archive_status,report_period,report_type,amendment_type,parse_state,proposal_count FROM archive_inventory JOIN filings USING(accession) WHERE filer_cik=?',(CIK,)).fetchall();assert actual==[(ACCESSION,'N-PX','archived',PERIOD,r['report_type'],None,'parsed',205)]
        v.inventory(small,[(ACCESSION,s)]);assert v.ingest(small,ACCESSION,raw)
        tables,pins=compare_rows(db,small,ACCESSION);assert tables['proposals']==tables['proposal_vote_metrics']==205 and tables['ingestion_errors']==tables['vote_eligibility']==0
        assert db.execute('SELECT count(*) FROM annual_votes WHERE accession=?',(ACCESSION,)).fetchone()==(205,) and small.execute('SELECT count(*) FROM annual_votes').fetchone()==(205,)
        # independent XML literals vs physical SQL rows, without parser.
        docs=re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S|re.I);assert len(docs)==len(re.findall(rb'<XML>',raw,re.I)) and not any(re.search(rb'<!DOCTYPE|<!ENTITY',d,re.I) for d in docs)
        roots=[ET.fromstring(d) for d in docs];cover,=[x for x in roots if tag(x)=='edgarSubmission'];assert values(cover,'reportType')==[r['report_type']] and values(cover,'cik')==[CIK] and values(cover,'otherIncludedManagersCount')==['0']
        ballots=[y for x in roots if tag(x)=='proxyVoteTable' for y in x if tag(y)=='proxyTable'];assert len(ballots)==205
        for n,x in enumerate(ballots,1):
            assert json.loads(db.execute('SELECT raw_fields FROM proposals WHERE accession=? AND ordinal=?',(ACCESSION,n)).fetchone()[0])==direct(x)
            assert [(i,json.loads(j)) for i,j in db.execute('SELECT split_ordinal,raw_fields FROM vote_splits WHERE accession=? AND ordinal=? ORDER BY split_ordinal',(ACCESSION,n))]==list(enumerate([direct(t) for t in x.iter() if tag(t)=='voteRecord'],1))
            for table,col,tok in [('proposal_categories','category','categoryType'),('proposal_series','series_id','voteSeries'),('proposal_managers','manager_reference','voteManager')]:
                assert [z[0] for z in db.execute(f'SELECT {col} FROM {table} WHERE accession=? AND ordinal=? ORDER BY {col}',(ACCESSION,n))]==values(x,tok)
            assert not values(x,'voteManager') and not values(x,'otherManager')
        issuer={k:small.execute('SELECT count(*) FROM annual_votes WHERE security_id=?',('cusip:'+c,)).fetchone()[0] for k,c in [('NVDA','67066G104'),('KDP','49271V100')]}
        assert all(issuer.values());metrics=dict(small.execute('SELECT status,count(*) FROM proposal_vote_metrics GROUP BY status'))
        mm=v.manifest(small,m['source_commit'])
    rawdb.unlink()
    mm.update(partition=PARTITION,partition_count=64,archive_commit=p['main'],baseline_sha256=BASE,database_sha256=fsha(slice_db),archived=1,unarchived=0,unattempted_archived=0,held_error_accessions=0)
    mp=out/'slice.json';mp.write_text(json.dumps(mm,indent=2)+'\n')
    reader=out/'reader.sqlite';rm=model.build(slice_db,mp,reader)
    scope={'type':'complete_single_accession','accession':ACCESSION,'reporting_investor_id':'cik:'+CIK,'filer_name':r['filer_name'],'report_period':PERIOD,'source_url':s['source'],'source_sha256':s['sha256'],'source_rows':205,'calendar_accessions_known':12306,'full_candidate_annual_rows':8056120,'canonical_rows_released':0}
    index={'schema':1,'scope':'Bounded initial release candidate; one complete accession, not a complete CIK partition or calendar universe','release_scope':scope,'source_commit':m['source_commit'],'archive_commit':p['main'],'partitions':1,'reader_pins':{str(PARTITION):rm['read_database_sha256']},'routes':[]}
    assets=[];models={PARTITION:(reader,rm)}
    for primary,kinds in pack.SUPPORTED.items():
        for kind in sorted(kinds):
            stem=f'npx-range-{kind}-{primary}';data=out/(stem+'.bin');root=out/(stem+'.root.json');directory=out/(stem+'.directory.bin')
            m2=pack.build(models,kind,primary,data);idx.build(data,data.with_suffix('.json'),directory,root)
            # exact all groups decoded from immutable bytes independently of serving.
            for group in m2['groups']:assert len(pack.local_read(data,m2,group['period'],group['id']))==group['count']
            desc=[{'name':a.name,'bytes':a.stat().st_size,'sha256':fsha(a)} for a in (data,root,directory)]
            index['routes'].append({'kind':kind,'scope':primary,'rows':m2['rows'],'group_count':m2['group_count'],'root_sha256':fsha(root),'assets':desc});assets.extend(desc)
    with closing(search.open_stage(out/'search.sqlite')) as directory:
        search.stage(reader,directory);dat=out/'npx-search.bin';root=out/'npx-search.root.json';sm=search.build(directory,dat,root,m['source_commit'],p['main'],[PARTITION])
    desc=[{'name':a.name,'bytes':a.stat().st_size,'sha256':fsha(a)} for a in (dat,root)];index['search']={'rows':sm['rows'],'root_sha256':fsha(root),'assets':desc};assets.extend(desc)
    ip=out/'serving-index.json';ip.write_bytes(pack.encode(index)+b'\n');assets.append({'name':ip.name,'bytes':ip.stat().st_size,'sha256':fsha(ip)})
    assert len(assets)==45 and sum(a['bytes'] for a in assets)<1_500_000
    text={n:(static/n).read_text() for n in ('research.html','research.js','research.css','opposition.css','range-client.mjs')}
    text['research.html']=text['research.html'].replace('Read-only preview. Coverage is verified on query;','Read-only initial release candidate. One complete filing only; coverage is verified on query;')
    config={'releaseTag':'npx-serving-slice-20261228-1','assets':assets,'staticText':text,'embeddedSlice':{a['name']:base64.b64encode((out/a['name']).read_bytes()).decode() for a in assets}}
    module=out/'npx-initial-release-candidate.mjs';module.write_text('export const PREVIEW_CANDIDATE=Object.freeze('+json.dumps(config,separators=(',',':'),ensure_ascii=True)+');\n')
    receipt={'scope':scope,'latest_archive':p,'baseline_sha256':BASE,'baseline_counts':counts,'predecessor_raw_partition':PARTITION,'manifest_sha256':fsha(manifest),'compressed_sha256':fsha(compressed),'database_sha256':m['database_sha256'],'source_asset_sha256':fsha(asset),'source_bytes':len(raw),'amendment_header':header,'exact_table_counts':tables,'table_row_sha256':pins,'issuer_rows':issuer,'metrics':metrics,'raw_slice_sha256':fsha(slice_db),'reader_sha256':fsha(reader),'index_sha256':fsha(ip),'asset_count':len(assets),'asset_bytes':sum(a['bytes'] for a in assets),'module_sha256':fsha(module),'module_gzip_bytes':len(gzip.compress(module.read_bytes(),mtime=0)),'canonical_admission':False}
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('archive','proof','ledger','gap','baseline','asset','manifest','compressed','release','out','static'):p.add_argument('--'+n,type=pathlib.Path,required=True)
    build(**vars(p.parse_args()))
