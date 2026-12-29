import pathlib,hashlib,json,subprocess,resource
P=pathlib.Path;root=P('run29');archive=root/'archive_state.json.gz'
def fsha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
base=list(sorted(P('CapitalSignal/validation').glob('*review.json')))+[P('batch/review.json'),P('extra-batch/review.json')]+list(sorted(P('run20').glob('c*/review.json')))+list(sorted(P('run21').glob('c*/review.json')))+list(sorted(P('run22').glob('c*/review.json')))+list(sorted(P('run23').glob('c*/review.json')))
seen=set()
for p in base:
 r=json.load(p.open());s={x['accession'] for x in r['records']};assert not s&seen;seen|=s
assert len(seen)==402
resource.setrlimit(resource.RLIMIT_AS,(1250000*1024,1250000*1024))
for i,x in enumerate(json.load(open(root/'targets.json')),1):
 a=x['accession'];t=x['retained_asset'].split('/')[-1][4:-4]
 out=root/f'c{i:02}';out.mkdir();p=root/'assets'/f'sec-{t}.tar';assert p.is_file() and p.stat().st_size<=200000000
 args=sum((['--additional-review',str(x),'--additional-review-sha',fsha(x)] for x in base),[])
 print('Start exact',a,flush=True)
 try:
  with (out/'review.log').open('w') as f:
   subprocess.run(['timeout','300','python',str(root/'patched/scripts/npx_held_row_review.py'),'--archive',str(archive),'--archive-git','041483502f27589d177fced2dcc0d177727a933e','--ledger','ledger.json','--asset',str(p),*args,'--exact-held-accession',a,'--output',str(out/'review.sqlite'),'--receipt',str(out/'review.json')],stdout=f,stderr=subprocess.STDOUT,check=True)
  with (out/'independent.log').open('w') as f:
   subprocess.run(['timeout','300','python',str(root/'patched/scripts/npx_held_row_review_readback.py'),'--archive',str(archive),'--receipt',str(out/'review.json'),'--db',str(out/'review.sqlite'),'--asset',str(p),'--output',str(out/'independent.json')],stdout=f,stderr=subprocess.STDOUT,check=True)
  r=json.load((out/'review.json').open());j=json.load((out/'independent.json').open());assert r['exact_held_accession']==a and j['filings']==1 and len(r['records'])==1 and r['records'][0]['accession']==a and a not in seen
 except Exception as e:
  print('HOLD',a,type(e).__name__,str(e),flush=True);continue
 seen.add(a);base.append(out/'review.json')
 print('Verified',a,r['table_counts'],r['metric_status_diagnostic_counts'],flush=True)
