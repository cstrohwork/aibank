import hashlib,json,gzip,collections,pathlib
sha=lambda x:hashlib.sha256(x).hexdigest()
f=pathlib.Path
rj=f('root.json').read_bytes(); assert sha(rj)=='9c144dc9f56ca90c8d3e90124cea0d4ead66acf6a41899f73f877f4d85b993ed'
r=json.loads(rj);d=f('directory.bin').read_bytes();p=f('pack.bin').read_bytes()
assert sha(d)==r['index_sha256']=='d41a95cdd8477e4b4338828d5d9afe6485ae641de6dea6141eeda6244062f6d9'
assert sha(p)==r['pack_sha256']=='e49731ccdc0eef2470f7555eccfa558dba5fce489dc093247e2d5b5a3177aa13'
dr=[];pr=[];rows=[];groups=set()
def frame(bin,m,ranges):
 i=m['offset'];j=i+m['length'];ranges.append((i,j));b=bin[i:j];assert len(b)==m['length'] and sha(b)==m['sha256'];z=gzip.decompress(b);assert sha(z)==m['raw_sha256'];return json.loads(z)
for k,b in sorted(r['buckets'].items()):
 gs=frame(d,b,dr);assert len(gs)==b['groups']
 for g in gs:
  key=g['period'],g['id'];assert key not in groups;groups.add(key)
  a=[]
  for page in g['pages']:
   x=frame(p,page,pr);assert len(x)==page['rows']
   assert all((row['report_period'],row['reporting_investor_id'])==key for row in x);a+=x
  assert len(a)==g['count'];rows+=a
for rr,n in [(dr,len(d)),(pr,len(p))]:
 pos=0
 for i,j in sorted(rr):assert i==pos and i<j;pos=j
 assert pos==n
assert len(rows)==len({x['accession'] for x in rows})==12306 and len(groups)==11250
rows.sort(key=lambda x:x['accession']);s=json.dumps(rows,sort_keys=True,separators=(',',':'));assert sha(s.encode())=='a757e05fda37863f9e53919f848c05004d0fdfd22d6426eab4957f075882bb60'
f('ledger.json').write_text(s+'\n')
raw=f('archive_state.json.gz').read_bytes();assert sha(raw)=='7fb398f28581e917e70041f543d1000741c217eda2fefa81b64620b0acbd4f16';a=json.loads(gzip.decompress(raw));shared={k:v for k,v in a.items() if v['form'] in ('N-PX','N-PX/A') and v['filing_date'].startswith('2026')};assert len(shared)==12276
for x in rows:
 v=shared.get(x['accession'])
 if v:assert (v['cik'],v['form'],v['filing_date'],v['source'],v['sha256'])==(x['reporting_investor_id'][4:],x['form'],x['filing_date'],x['source_url'],x['source_raw_sha256'])
assert set(shared)<={x['accession'] for x in rows}
h={x['accession'] for x in rows if x['source_error']};assert len(h)==419
prior=json.load(open('2026-12-28-npx-pine-cumulative.json'))
assert len(prior['not_reviewed_accessions'])==190 and set(prior['not_reviewed_accessions'])<=h
assert sum(x['parse_state'] is not None for x in rows)==11887 and sum(x['as_filed_proposals'] or 0 for x in rows)==20762267 and sum(x['annual_proposals'] or 0 for x in rows)==8056120
print('verified exact ledger, 256 directory, 11250 data frames, 12306 source rows, 12276 shared, 419 held; unchanged archive hash')
out={'archive_sha256':sha(raw),'archive_git':hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest(),'archive_bytes':len(raw),'archive_total':len(a),'shared_calendar_count':len(shared),'isolated_count':len(rows)-len(shared),'ledger_sha256':sha(s.encode()),'root_sha256':sha(rj),'dir_sha256':sha(d),'pack_sha256':sha(p),'directory_frames':len(dr),'data_frames':len(pr),'known':len(rows),'loaded':11887,'held':419,'annual_gated':8056120,'as_filed':20762267}
f('ledger-readback.json').write_text(json.dumps(out,indent=2)+'\n')
