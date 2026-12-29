import collections,gzip,hashlib,json,pathlib,tarfile,sqlite3
P=pathlib.Path;root=P('npx-run');run=root/'run31';cs={'0001489933','0002043597','0001355064'}
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
ledger=json.load((root/'ledger.json').open()); state=json.load(gzip.open(run/'archive_state.json.gz'));old=json.load(gzip.open(root/'run29/archive_state.json.gz'))
f=lambda x:x['filing_date'].startswith('2026') and x['form'] in ('N-PX','N-PX/A')
assert {a:x for a,x in old.items() if f(x)}=={a:x for a,x in state.items() if f(x)}
assert len(state)==197749 and sha(run/'archive_state.json.gz')=='05383c48150459083e3512b64ad9348b3453319907f8de2e25337a74520fc82f'
tar_paths={p.name[4:-4]:p for p in root.glob('**/sec-*.tar')};by=collections.defaultdict(list)
for l in ledger:
 c=l['reporting_investor_id'][4:]
 if c not in cs:continue
 a=l['accession'];x=state[a];assert l['source_raw_sha256']==x['sha256'] and x['raw_bytes']<25_000_000
 by[x['release_asset_sha256']].append((l,x))
records=[];assets=[]
for digest,ls in by.items():
 p=tar_paths[digest[:24]];assert sha(p)==digest
 with tarfile.open(p) as tar:
  mb=tar.extractfile('MANIFEST.json').read();m=json.loads(mb);assets.append({'tar':str(p.relative_to(root)),'sha256':digest,'bytes':p.stat().st_size,'manifest_sha256':hashlib.sha256(mb).hexdigest(),'source_asset_url':ls[0][1]['release_asset_url']})
  for l,x in ls:
   a=l['accession'];e=[v for v in m if v['accession']==a];assert len(e)==1 and (e[0]['member'],e[0]['source'],e[0]['sha256'])==(x['raw_file'],x['source'],x['sha256'])
   ms=[v for v in tar.getmembers() if v.name==x['raw_file']];assert len(ms)==1 and ms[0].isfile() and ms[0].size==x['archive_bytes']
   b=tar.extractfile(ms[0]).read(); raw=gzip.decompress(b);assert len(raw)==x['raw_bytes'] and hashlib.sha256(raw).hexdigest()==x['sha256']
   p=run/'originals'/(a+'.txt.gz');assert not p.exists();p.write_bytes(b)
   records.append({'accession':a,'source':x,'ledger':l,'gzip_sha256':sha(p),'gzip_bytes':len(b),'tar_manifest_entry':e[0]})
assert len(records)==13 and set(r['accession'] for r in records)=={a for a,x in state.items() if f(x) and x['cik'] in cs}
(run/'source_manifest.json').write_text(json.dumps({'assets':assets,'records':records,'archive':{'main':'f65decc29021e96d71a1fc53af4c0be88b0b824a','raw_bytes':(run/'archive_state.json.gz').stat().st_size,'sha256':sha(run/'archive_state.json.gz'),'git_blob':'f650817a462b2d11e586777cf65c69926b2678dc','broad':len(state),'calendar':12280,'calendar_exact_previous':True}},indent=2)+'\n')
print(len(records),len(assets),sum(x['source']['raw_bytes'] for x in records))
