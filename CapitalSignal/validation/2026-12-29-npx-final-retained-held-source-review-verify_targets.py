import gzip,hashlib,json,pathlib,tarfile,shutil
P=pathlib.Path;root=P('run29')
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def git(p):
 b=p.read_bytes();return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
def readgzip(p):
 h=hashlib.sha256();n=0
 with gzip.open(p,'rb') as f:
  while b:=f.read(1024*1024):h.update(b);n+=len(b)
 return h.hexdigest(),n
a=root/'archive_state.json.gz';assert git(a)=='041483502f27589d177fced2dcc0d177727a933e'
assert sha(a)=='86f8e6b64331eeeb01750b7cb9211797fb611ab23af56bd1dc2b4e952a503f61'
s=json.load(gzip.open(a));assert len(s)==197381
targets=json.load(open(root/'targets.json'));assert len(targets)==16
led={x['accession']:x for x in json.load(open('ledger.json')) if x['source_error']};assert len(led)==419
sources=[];assets=[]
for p in sorted((root/'assets').glob('*.tar')):
 h=sha(p);assert p.stat().st_size<=200000000
 selected=[x for x in targets if x['retained_asset_sha256']==h];assert selected
 with tarfile.open(p,'r') as t:
  manifest_bytes=t.extractfile('MANIFEST.json').read()
  manifest=json.loads(manifest_bytes)
  assets.append({'filename':p.name,'tar_sha256':h,'tar_bytes':p.stat().st_size,'manifest_sha256':hashlib.sha256(manifest_bytes).hexdigest(),'manifest_records':len(manifest),'asset_url':selected[0]['retained_asset']})
  for x in selected:
   ac=x['accession'];r=s[ac];lh=led[ac]
   assert lh['source_raw_sha256']==r['sha256']==x['raw_sha256']
   assert r['raw_bytes']==x['raw_bytes'] and r['source']==x['source'] and r['release_asset_sha256']==h and r['release_asset_url']==x['retained_asset']
   m=[m for m in manifest if m['accession']==ac];assert len(m)==1
   m=m[0];assert m['source']==r['source'] and m['sha256']==r['sha256'] and m['member']==r['raw_file']
   ms=[m for m in t.getmembers() if m.name==r['raw_file']];assert len(ms)==1
   tm=ms[0];assert tm.isfile() and tm.size==r['archive_bytes']
   dest=root/'originals'/(ac+'.txt.gz')
   with t.extractfile(tm) as src,dest.open('wb') as dst:shutil.copyfileobj(src,dst,1024*1024)
   assert readgzip(dest)==(r['sha256'],r['raw_bytes'])
   sources.append({'accession':ac,'archive_record':r,'ledger_record':lh,'retained_tar_name':p.name,'retained_tar_sha256':h,'manifest_entry':m,'portable_member':str(dest),'gzip_bytes':dest.stat().st_size,'gzip_sha256':sha(dest),'raw_bytes':r['raw_bytes'],'raw_sha256':r['sha256']})
assert len(assets)==7 and len(sources)==16 and len({s['accession'] for s in sources})==16
out={'scope':'Exact archive and retained tar member verification only, all source holds preserved. No admission.','archive_git':git(a),'archive_sha256':sha(a),'archive_bytes':a.stat().st_size,'archive_total':len(s),'source_count':len(sources),'tar_assets':assets,'sources':sources}
(root/'originals-manifest.json').write_text(json.dumps(out,indent=2)+'\n')
print('VERIFIED',len(assets),'tar assets',len(sources),'raw originals',sum(s['raw_bytes'] for s in sources),'bytes',flush=True)
