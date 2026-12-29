"""Verify current main, exact checkpoint manifests and retained originals; no writes to source."""
import collections,gzip,hashlib,json,pathlib,sqlite3,tarfile
P=pathlib.Path;root=P('npx-run');run=root/'run38'
MAIN='672d60cf653ad2419c5bc50b629730705d2e4d82';GIT='83d62e986f16be912fdd83bace214cab2656d328';ARCHIVE='4c1f26f6d24d1eab944c910a616c1c27f982fd061e7a81d6e45fe936a1ba79db'
PARTS={9:('7eb13db40901d156b8314bfaaaf1f3d0b6d15cd5b907ba7aaea17344b641573b','f549651f9c3e9e11e565ffef6af6df54ba340c289244e27077620cef67b55073',13259818),25:('1b5c9aae939f4d534f12bc7ab7351f8985e1e84d66ee682088adfae936467630','4f2f8b86bcec74a2698387a1a76c53456036a1a903218e8e32fa9bffb9b243de',14756165)}
CS={'0001218761','0002142745','0001356249','0000819673','0001031008','0001768928','0000851680','0002058915','0001717027','0001340579','0001342947','0000926243'}
TABLES=('archive_inventory','filings','proposals','vote_splits','proposal_categories','proposal_series','proposal_managers','ingestion_errors','proposal_vote_metrics','vote_split_classifications','vote_eligibility','annual_votes')
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def h(b):return hashlib.sha256(b).hexdigest()
def j(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def f(s):return s['filing_date'].startswith('2026') and s['form'] in ('N-PX','N-PX/A')
PARTS.update({32:('30d738daff2a510e958e174636e2819dfdcc499ab81cc9a6594bed34207ce707','693f9f60b97bafb383587b873e71f82945d8d7b6bc74797b68fe426aa0100bbe',29588996),35:('d0ba34c129417171b5add944e0fc7df0b4ce26d5553de2eb4516fe2e0bd815be','f7c3c168707830af21c16984f19e243d0965f8a21bb00e510024c5a5f7a6abb6',21421497)})
assert __debug__
arcfile=root/'run36/archive_state.json.gz'
assert sha(arcfile)=='bbc1c358cb5a8eff1134f94fbdde7ec7e623db6f369dc60879d93d2b5202a40b'
arc=json.load(gzip.open(arcfile));cur={a:s for a,s in arc.items() if f(s)}
assert len(arc)==198300 and len(cur)==12280
arcproof={'main':'7c1b259f','git_blob':'3dc298676a24f5e2baf1205b7af1f0b4687d1db4','sha256':sha(arcfile),'broad_objects':len(arc),'calendar_2026':len(cur),'scope':'last physically retrieved archive; not current main accession proof','current_main_metadata_blob':'1b8e29085fb2eecdc8f746839ec6bfe44969cf36'}
ledger=json.load((root/'ledger.json').open());assert len(ledger)==12306
# Check every physical inventory and ledger accession in the two retained partitions, not only samples.
parts=[]
for part,(mh,gh,gs) in PARTS.items():
 base=root/('run33' if part in (9,25) else 'run34');mp=base/f'p{part:02}.json';gp=base/f'p{part:02}.sqlite.gz';dp=base/f'p{part:02}.sqlite';m=json.load(mp.open());assert sha(mp)==mh and sha(gp)==gh==m['gzip_sha256'] and gp.stat().st_size==gs==m['gzip_bytes'] and sha(dp)==m['database_sha256']
 with gzip.open(gp,'rb') as z:assert hashlib.file_digest(z,'sha256').hexdigest()==m['database_sha256']
 assert m['partition']==part and m['partition_count']==64 and m['baseline_sha256']=='42728648cfe5532c9a1eb8d1e6bd02b4e450bd18ade684378487b3ca66929d46'
 with ro(dp) as d:
  assert d.execute('pragma quick_check').fetchall()==[('ok',)] and not d.execute('pragma foreign_key_check').fetchall()
  counts={t:d.execute('select count(*) from '+t).fetchone()[0] for t in TABLES}
  assert all(counts[t]==m[t] for t in counts if t in m)
  rs={r['accession']:r for r in ledger if int(r['reporting_investor_id'][4:])%64==part}
  inventory=d.execute('select accession,filer_cik,filer_name,form,filing_date,source_url,archive_status,raw_sha256 from archive_inventory').fetchall()
  assert len(inventory)==len(rs)==counts['archive_inventory'] and {x[0] for x in inventory}==set(rs)
  annual=dict(d.execute('select accession,count(*) from annual_votes group by accession'));prop=dict(d.execute('select accession,count(*) from proposals group by accession'));fil=dict((a,(p,t,am,s,n)) for a,p,t,am,s,n in d.execute('select accession,report_period,report_type,amendment_type,parse_state,proposal_count from filings'));errors=dict(d.execute('select accession,error from ingestion_errors'))
  for a,c,n,form,fd,url,st,raw in inventory:
   r=rs[a];assert (c,n,form,fd,url,st,raw)==(r['reporting_investor_id'][4:],r['filer_name'],r['form'],r['filing_date'],r['source_url'],r['archive_status'],r['source_raw_sha256'])
   if a in cur:assert (c,form,fd,url,st,raw)==(cur[a]['cik'],cur[a]['form'],cur[a]['filing_date'],cur[a]['source'],cur[a]['status'],cur[a]['sha256'])
   assert annual.get(a,0)==(r['annual_proposals'] or 0) and prop.get(a,0)==(r['as_filed_proposals'] or 0)
   if r['disposition']=='ingestion_held':assert a not in fil and errors[a]==r['source_error']
   else:assert a not in errors and fil[a]==(r['report_period'],r['report_type'],r['amendment_type'],r['parse_state'],r['as_filed_proposals'])
  parts.append({'partition':part,'release_tag':'npx-partition-candidate-52145596191-1','manifest_sha256':mh,'gzip_sha256':gh,'gzip_bytes':gs,'database_sha256':m['database_sha256'],'database_bytes':dp.stat().st_size,'rows':counts,'full_ledger_accessions_checked':len(rs),'ledger_digest':h(j(sorted(rs.values(),key=lambda x:x['accession'])).encode()),'physical_integrity':'quick_check ok, foreign_key_check empty','source_commit':m['source_commit'],'baseline_sha256':m['baseline_sha256']})
# Exact complete selected CIKs across current archive and retained ledger.
selected=[r for r in ledger if r['reporting_investor_id'][4:] in CS]
assert len(selected)==26 and {r['accession'] for r in selected}=={a for a,s in cur.items() if s['cik'] in CS}
paths={p.name[4:-4]:p for p in root.glob('**/sec-*.tar')};by=collections.defaultdict(list)
for r in selected:
 s=cur[r['accession']];assert (s['sha256'],s['source'],s['raw_bytes']<25_000_000)==(r['source_raw_sha256'],r['source_url'],True);assert s['status']=='archived';by[s['release_asset_sha256']].append((r,s))
records=[];assets=[];(run/'originals').mkdir(exist_ok=True)
for digest,items in sorted(by.items()):
 p=paths[digest[:24]];assert sha(p)==digest
 with tarfile.open(p) as t:
  mb=t.extractfile('MANIFEST.json').read();m=json.loads(mb);assets.append({'sha256':digest,'bytes':p.stat().st_size,'manifest_sha256':h(mb),'source_asset_url':items[0][1]['release_asset_url']})
  for r,s in items:
   a=r['accession'];e=[x for x in m if x['accession']==a];assert len(e)==1 and (e[0]['member'],e[0]['source'],e[0]['sha256'])==(s['raw_file'],s['source'],s['sha256']);ms=[x for x in t.getmembers() if x.name==s['raw_file']];assert len(ms)==1 and ms[0].isfile() and ms[0].size==s['archive_bytes'];z=t.extractfile(ms[0]).read();raw=gzip.decompress(z);assert len(raw)==s['raw_bytes'] and h(raw)==s['sha256'];out=run/'originals'/f'{a}.txt.gz';assert not out.exists();out.write_bytes(z);records.append({'source':s,'ledger':r,'tar_manifest_entry':e[0],'gzip_sha256':h(z),'gzip_bytes':len(z),'new_scope':False})
result={'archive':arcproof,'ledger_sha256':sha(root/'ledger.json'),'partitions':parts,'assets':assets,'records':sorted(records,key=lambda x:x['source']['accession']),'complete_rosters':sorted(CS)}
(run/'source_manifest.json').write_text(json.dumps(result,indent=2)+'\n')
print('archive',len(arc),'calendar',len(cur),'partition receipts',parts,'26 exact originals',len(records),'tar assets',len(assets),'raw bytes',sum(v['source']['raw_bytes'] for v in records))
