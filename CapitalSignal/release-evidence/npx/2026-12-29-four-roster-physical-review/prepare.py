"""Reopen four immutable partitions and extract exact previously unattempted rosters.
No candidate creation, shared writes, acquisition, or admission."""
import collections,gzip,hashlib,json,pathlib,sqlite3,tarfile,sys
P=pathlib.Path
BASE='42728648cfe5532c9a1eb8d1e6bd02b4e450bd18ade684378487b3ca66929d46'
LEDGER='567612b9c9631405c2743431f6d16c04d7db617ab307e45349ca3856b4c49f27'
ARCHIVE='bbc1c358cb5a8eff1134f94fbdde7ec7e623db6f369dc60879d93d2b5202a40b'
PARTS={13:'run28',25:'run33',32:'run34',56:'run28'}
CIKS={'0001606477','0000902584','0001556505','0001026144'}
TABLES=('archive_inventory','filings','proposals','vote_splits','proposal_categories','proposal_series','proposal_managers','ingestion_errors','proposal_vote_metrics','vote_split_classifications','vote_eligibility','annual_votes')
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def h(b):return hashlib.sha256(b).hexdigest()
def j(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def cal(s):return s['filing_date'].startswith('2026') and s['form'] in ('N-PX','N-PX/A')
def prepare(root,out,pins):
 if not __debug__:raise RuntimeError('assertions required')
 remote=json.load(pins.open())
 assert remote['repository_release']['id']==499819268 and remote['repository_release']['tag']=='npx-partition-candidate-52145596191-1'
 assets={a['name']:a for a in remote['repository_release']['assets']}
 assert len(assets)==8
 arcfile=root/'run36/archive_state.json.gz';ledfile=root/'ledger.json'
 assert sha(arcfile)==ARCHIVE and sha(ledfile)==LEDGER
 arc=json.load(gzip.open(arcfile));current={a:s for a,s in arc.items() if cal(s)}
 ledger=json.load(ledfile.open());assert len(arc)==198300 and len(current)==12280 and len(ledger)==12306
 selected=[r for r in ledger if r['reporting_investor_id'][4:] in CIKS]
 assert len(selected)==15 and sum(r['as_filed_proposals'] for r in selected)==13144 and all(r['annual_proposals']==0 and r['disposition']!='ingestion_held' for r in selected)
 assert {r['accession'] for r in selected}=={a for a,s in current.items() if s['cik'] in CIKS}
 # Scope deduplication by historical source-review rosters, not by filename or counts alone.
 previous=set()
 for f in sorted(root.glob('run*/source_manifest.json'))+list(root.glob('run*/series_manifest.json')):
  if f.parent==out:continue
  prior=json.load(f.open())
  for rec in prior.get('records',[]):
   c=rec.get('source',{}).get('cik') or rec.get('ledger',{}).get('reporting_investor_id','')[4:]
   if c:previous.add(c)
  previous.update(x for x in prior.get('complete_rosters',[]) if isinstance(x,str))
 assert not (CIKS&previous)
 parts=[]
 for part,folder in PARTS.items():
  base=root/folder;mp=base/f'p{part:02}.json';gp=base/f'p{part:02}.sqlite.gz';dp=base/f'p{part:02}.sqlite'
  m=json.load(mp.open());ma=assets[f'npx-p{part:02}.json'];ga=assets[f'npx-p{part:02}.sqlite.gz']
  assert 'sha256:'+sha(mp)==ma['digest'] and mp.stat().st_size==ma['size']
  assert 'sha256:'+sha(gp)==ga['digest']=='sha256:'+m['gzip_sha256'] and gp.stat().st_size==ga['size']==m['gzip_bytes']
  assert sha(dp)==m['database_sha256']
  with gzip.open(gp,'rb') as z:assert hashlib.file_digest(z,'sha256').hexdigest()==m['database_sha256']
  assert m['partition']==part and m['partition_count']==64 and m['baseline_sha256']==BASE and m['source_commit']=='2da90c74c596dacc09481d019dd32cb9615f2004'
  with ro(dp) as d:
   assert d.execute('pragma quick_check').fetchall()==[('ok',)] and not d.execute('pragma foreign_key_check').fetchall()
   counts={t:d.execute('select count(*) from '+t).fetchone()[0] for t in TABLES}
   assert all(counts[t]==m[t] for t in counts if t in m)
   rs={r['accession']:r for r in ledger if int(r['reporting_investor_id'][4:])%64==part}
   iv=d.execute('select accession,filer_cik,filer_name,form,filing_date,source_url,archive_status,raw_sha256 from archive_inventory').fetchall()
   assert len(iv)==len(rs)==counts['archive_inventory'] and {x[0] for x in iv}==set(rs)
   annual=dict(d.execute('select accession,count(*) from annual_votes group by accession'))
   prop=dict(d.execute('select accession,count(*) from proposals group by accession'))
   fil=dict((a,(p,t,am,s,n)) for a,p,t,am,s,n in d.execute('select accession,report_period,report_type,amendment_type,parse_state,proposal_count from filings'))
   errors=dict(d.execute('select accession,error from ingestion_errors'))
   for a,c,n,form,fd,url,st,raw in iv:
    r=rs[a]
    assert (c,n,form,fd,url,st,raw)==(r['reporting_investor_id'][4:],r['filer_name'],r['form'],r['filing_date'],r['source_url'],r['archive_status'],r['source_raw_sha256'])
    if a in current:assert (c,form,fd,url,st,raw)==(current[a]['cik'],current[a]['form'],current[a]['filing_date'],current[a]['source'],current[a]['status'],current[a]['sha256'])
    assert annual.get(a,0)==(r['annual_proposals'] or 0) and prop.get(a,0)==(r['as_filed_proposals'] or 0)
    if r['disposition']=='ingestion_held':assert a not in fil and errors[a]==r['source_error']
    else:assert a not in errors and fil[a]==(r['report_period'],r['report_type'],r['amendment_type'],r['parse_state'],r['as_filed_proposals'])
   parts.append({'partition':part,'relative_db_path':str(dp.relative_to(root)),'manifest_asset':ma,'gzip_asset':ga,'database_sha256':m['database_sha256'],'database_bytes':dp.stat().st_size,'rows':counts,'full_inventory_matched':len(rs),'baseline_sha256':BASE,'source_commit':m['source_commit'],'archive_commit':m['archive_commit']})
  print('partition',part,'verified',counts['archive_inventory'],flush=True)
 paths={p.name[4:-4]:p for p in root.rglob('sec-*.tar')}
 by=collections.defaultdict(list)
 for r in selected:
  s=current[r['accession']];assert (s['sha256'],s['source'],s['cik'])==(r['source_raw_sha256'],r['source_url'],r['reporting_investor_id'][4:]);assert s['status']=='archived' and s['raw_bytes']<15_000_000
  by[s['release_asset_sha256']].append((r,s))
 records=[];source_assets=[];(out/'originals').mkdir(exist_ok=False)
 for digest,items in sorted(by.items()):
  p=paths[digest[:24]];assert sha(p)==digest
  with tarfile.open(p) as t:
   mb=t.extractfile('MANIFEST.json').read();m=json.loads(mb);source_assets.append({'sha256':digest,'bytes':p.stat().st_size,'manifest_sha256':h(mb),'source_asset_url':items[0][1]['release_asset_url']})
   for r,s in items:
    a=r['accession'];e=[x for x in m if x['accession']==a];assert len(e)==1 and (e[0]['member'],e[0]['source'],e[0]['sha256'])==(s['raw_file'],s['source'],s['sha256'])
    ms=[x for x in t.getmembers() if x.name==s['raw_file']];assert len(ms)==1 and ms[0].isfile() and ms[0].size==s['archive_bytes']
    z=t.extractfile(ms[0]).read();raw=gzip.decompress(z);assert len(raw)==s['raw_bytes'] and h(raw)==s['sha256']
    (out/'originals'/f'{a}.txt.gz').write_bytes(z);records.append({'source':s,'ledger':r,'tar_manifest_entry':e[0],'gzip_sha256':h(z),'gzip_bytes':len(z)})
 result={'current_archive_metadata':remote,'last_physical_archive':{'main':'7c1b259fe47f246df8abd7de6389468e71801c35','git':'3dc298676a24f5e2baf1205b7af1f0b4687d1db4','sha256':ARCHIVE,'calendar':12280,'broad':198300,'scope':'not current main equality'},'ledger_sha256':LEDGER,'previous_rosters_count':len(previous),'complete_rosters':sorted(CIKS),'partitions':parts,'assets':source_assets,'records':sorted(records,key=lambda x:x['source']['accession'])}
 (out/'source_manifest.json').write_text(json.dumps(result,indent=2)+'\n')
 print('verified',len(records),'raw originals,',sum(x['source']['raw_bytes'] for x in records),'bytes,',len(source_assets),'source tars')
if __name__=='__main__':prepare(*map(P,sys.argv[1:]))
