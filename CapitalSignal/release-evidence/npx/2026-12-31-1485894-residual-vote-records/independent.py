"""Native readback of exact stored source witnesses; independently reconstruct field groups."""
import collections,decimal,gzip,hashlib,json,pathlib,sqlite3,zipfile,zlib
def packed(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def fh(p):
 with pathlib.Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def walk(t,tag):
 if t[0]==tag:yield t
 for c in t[3]:yield from walk(c,tag)
def groups(t):
 by=collections.defaultdict(list)
 for v in t[3]:by[v[0]].append(v)
 f={k:sha(packed(v)) for k,v in by.items()}
 f['@root']=sha(packed(t[:3]));f['@direct_order']=sha(packed([v[0] for v in t[3]]))
 recs=list(walk(t,'voteRecord'))
 for k in ('howVoted','sharesVoted','managementRecommendation'):
  f['@split_'+k]=sha(packed([[v[0],v[1],v[2]] for rr in recs for v in rr[3] if v[0]==k]))
  f['@split_'+k+'_per_record']=sha(packed([[v[2] for v in rr[3] if v[0]==k] for rr in recs]))
 return f
def direct(t,keys):return {k:[v for v in t[3] if v[0]==k] for k in keys}
def literal(t,k):return [v[2] for v in t[3] if v[0]==k and not v[3]]
p=pathlib.Path('retained');prior=pathlib.Path('/dev/shm/npx-r92/retained/review.sqlite')
assert fh(prior)=='f81e4f4076aac2c1a95bf624137a6a323296a88bd285476c42352a773c15d32a'
with zipfile.ZipFile('retained.zip') as z:
 assert sorted(z.namelist())==['manifest.json','report.json','review.sqlite'] and z.testzip() is None;z.extractall(p)
m=json.loads((p/'manifest.json').read_bytes())
for n,v in m.items():assert (p/n).stat().st_size==v['bytes'] and fh(p/n)==v['sha256']
r=json.loads((p/'report.json').read_bytes());db=sqlite3.connect((p/'review.sqlite').resolve().as_uri()+'?mode=ro&immutable=1',uri=True);assert db.execute('pragma integrity_check').fetchone()==('ok',) and not db.execute('pragma foreign_key_check').fetchall()
db.execute("attach database 'file:"+str(prior)+"?mode=ro&immutable=1' as prior")
ledger=json.loads(gzip.decompress(pathlib.Path('prior-ledger.gz').read_bytes()));scope={}
for pair in ledger:
 for e in pair['contexts']:
  for side,acc in [('original',pair['original']),('amendment',pair['amendment'])]:
   for group in e['sides'][side]['residual_groups']:
    for row in group['candidate_ordinals']:
     scope[acc,row['ordinal']]=(row,group,e)
assert len(scope)==31
sql_rows=[];splits=0;vector=hashlib.sha256();counts=collections.Counter();actual={}
for acc,o,payload in db.execute('select accession,ordinal,payload from ballot order by accession,ordinal'):
 q=json.loads(payload);tree=q['tree'];assert q['ordinal']==o and not q['canonical_admission'] and not q['annual_admission'] and q['eligible_shares'] is None and q['nonvoted_shares'] is None
 old,group,e=scope[acc,o];d=sha(packed(tree));f=groups(tree);assert d==old['content_sha256']==q['content_sha256'] and f==old['group_hashes']
 order=[v[0] for v in tree[3]];ctx=q['context'];assert sha(packed(ctx))==e['context_sha256']==q['context_sha256']
 pr=sha(packed([{k:v for k,v in f.items() if k not in ('isin','voteSource','@direct_order')},[k for k in order if k not in ('isin','voteSource')]]))
 assert pr==group['projection_sha256']==q['projection_sha256']
 prior_d,prior_k,prior_f,prior_ctx=db.execute('select content_sha256,context_sha,fields,context from prior.ballot where accession=? and ordinal=?',(acc,o)).fetchone()
 assert prior_d.hex()==d and prior_k.hex()==q['context_sha256'] and json.loads(zlib.decompress(prior_f))==f and json.loads(zlib.decompress(prior_ctx))==ctx
 assert q['direct']==direct(tree,q['direct'].keys())
 assert [literal(tree,k)[0] for k in ['issuerName','cusip','meetingDate','voteDescription']]==ctx[:4]
 assert sorted(v[2] for v in walk(tree,'voteSeries') if v[2])==ctx[4]
 assert sorted(v[2] for v in walk(tree,'voteManager') if v[2])==ctx[5]
 recs=list(walk(tree,'voteRecord'));split_rows=db.execute('select ordinal,payload from split where accession=? and ballot_ordinal=? order by ordinal',(acc,o)).fetchall()
 assert len(recs)==len(split_rows)==len(q['splits'])
 for i,(rec,(oi,sp),p0) in enumerate(zip(recs,split_rows,q['splits']),1):
  sp=json.loads(sp);assert sp==p0 and oi==i==sp['ordinal'] and sp['tree']==rec and not sp['effective_admission']
  assert sp['field_subtrees']==direct(rec,('howVoted','sharesVoted','managementRecommendation'))
  assert sp['literal']=={k:literal(rec,k) for k in ('howVoted','sharesVoted','managementRecommendation')}
  counts[acc,packed(sp['literal']).decode()]+=1;splits+=1
 sql_rows.append([acc,o,d,len(recs)]);vector.update(packed([acc,o,q])+b'\n');actual[acc,o]=q
assert set(actual)==set(scope) and len(actual)==31
result={'ballots':31,'splits':splits,'source_rows':sql_rows,'literal_split_vector_counts':[[a,v,n] for (a,v),n in sorted(counts.items())],'row_vector_sha256':vector.hexdigest(),'canonical_admissions':0,'annual_admissions':0}
assert result==r['result']
assert db.execute('select count(*) from split').fetchone()==(splits,)
# Exact raw proposal/split readback and literal direction share summaries, not effective votes.
observations=[]
for (acc,o),q in sorted(actual.items()):
 t=q['tree'];ps=literal(t,'sharesVoted');loan=literal(t,'sharesOnLoan');d=[s['literal'] for s in q['splits']]
 shares=[s['sharesVoted'] for s in d]
 try:
  assert len(ps)==1 and all(len(x)==1 for x in shares) and all(decimal.Decimal(x[0]).is_finite() for x in shares) and decimal.Decimal(ps[0]).is_finite()
  total=sum((decimal.Decimal(x[0]) for x in shares),decimal.Decimal(0));relation='equal' if total==decimal.Decimal(ps[0]) else 'different';total=str(total)
 except (AssertionError,decimal.InvalidOperation):relation='not_comparable';total=None
 observations.append({'accession':acc,'ordinal':o,'issuer':q['context'][0],'cusip':q['context'][1],'series':q['context'][4],'context_sha256':q['context_sha256'],'proposal_shares_literal':ps,'loaned_shares_literal':loan,'split_records_literal':d,'split_share_sum':total,'proposal_split_relation':relation,'vote_source':literal(t,'voteSource'),'isin':literal(t,'isin'),'eligible_shares':None,'nonvoted_shares':None,'effective_admission':False})
out={'zip_sha256':fh('retained.zip'),'zip_bytes':pathlib.Path('retained.zip').stat().st_size,'manifest_sha256':fh(p/'manifest.json'),'manifest':m,'prior_sqlite_sha256':fh(prior),'result':result,'archive':r['archive'],'assets':r['assets'],'sources':r['sources'],'seconds':r['seconds'],'observations':observations}
print(json.dumps(out))
