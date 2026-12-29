import collections,gzip,hashlib,json,pathlib,tarfile,shutil
P=pathlib.Path; root=P('npx-run'); run=root/'run30'; (run/'originals').mkdir(exist_ok=True)
cs={'0000225997','0001627853','0000835597','0001547576','0000885709','0001028621','0001597389','0001997645'}
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
ledger=json.load((root/'ledger.json').open()); state=json.load(gzip.open(root/'run29/archive_state.json.gz'));tar_paths={f.name[4:-4]:f for f in root.glob('**/*.tar')}; by_asset=collections.defaultdict(list)
for l in ledger:
 if l['reporting_investor_id'][4:] not in cs:continue
 a=l['accession'];x=state[a]; assert l['source_raw_sha256']==x['sha256'] and x['raw_bytes']<25_000_000 and l['form']=='N-PX' and l['report_period']=='2026-06-30' and l['disposition'] in ('notice_no_ballot','same_cycle_multiple_reports')
 by_asset[x['release_asset_sha256']].append((l,x))
assert set(l['reporting_investor_id'][4:] for v in by_asset.values() for l,x in v)==cs
assets=[];records=[]
for digest,ls in by_asset.items():
 p=tar_paths[digest[:24]]; assert sha(p)==digest
 with tarfile.open(p) as tar:
  mb=tar.extractfile('MANIFEST.json').read(); manifest=json.loads(mb);assets.append({'tar':str(p.relative_to(root)),'sha256':digest,'bytes':p.stat().st_size,'manifest_sha256':hashlib.sha256(mb).hexdigest(),'source_asset_url':ls[0][1]['release_asset_url']})
  for l,x in ls:
   a=l['accession']; m=[m for m in manifest if m['accession']==a];assert len(m)==1 and m[0]['member']==x['raw_file'] and m[0]['source']==x['source'] and m[0]['sha256']==x['sha256']; members=[m for m in tar.getmembers() if m.name==x['raw_file']];assert len(members)==1 and members[0].isfile() and members[0].size==x['archive_bytes'];dest=run/'originals'/(a+'.txt.gz'); assert not dest.exists()
   with tar.extractfile(members[0]) as src,dest.open('wb') as dst:shutil.copyfileobj(src,dst)
   raw=gzip.decompress(dest.read_bytes());assert len(raw)==x['raw_bytes'] and hashlib.sha256(raw).hexdigest()==x['sha256'];records.append({'accession':a,'source':x,'ledger':l,'gzip_sha256':sha(dest),'gzip_bytes':dest.stat().st_size,'tar_manifest_entry':m[0]})
(run/'series_manifest.json').write_text(json.dumps({'assets':assets,'records':records,'scope':'Complete eight known same-cycle filer rosters; no admission'},indent=2)+'\n');print(len(assets),len(records),sum(x['source']['raw_bytes'] for x in records))
