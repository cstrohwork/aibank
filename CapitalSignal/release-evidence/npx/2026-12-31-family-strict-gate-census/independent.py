"""Independent native SQL comparison to earlier complete source ordinal receipt."""
import collections,datetime,decimal,hashlib,json,pathlib,re,sqlite3,sys,zipfile,zlib,time
D=decimal.Decimal
def packed(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def fh(p):
 with pathlib.Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def demand(x,msg):
 if not x:raise AssertionError(msg)
def leaf(group):return {x[0]:x[2] for x in group if not x[3]}
def qty(v):
 if v is None or not v or v.upper() in ('N/A','NA','NONE'):return None
 try:a=D(v)
 except decimal.InvalidOperation:raise ValueError('invalid reported shares')
 if not a.is_finite() or a<0:raise ValueError('invalid reported shares')
 return str(a)
def valid_date(v):
 if not v:return False
 for fmt in ('%Y-%m-%d','%m/%d/%Y','%Y%m%d'):
  try:datetime.datetime.strptime(v,fmt);return True
  except ValueError:pass
 return False
def cusip(v):
 v=(v or '').upper();alpha='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#'
 if not re.fullmatch(r'[0-9A-Z*@#]{9}',v) or v=='000000000':return False
 n=0
 for j,c in enumerate(v[:8]):
  x=alpha.index(c)*(2 if j%2 else 1);n+=x//10+x%10
 return v[-1]==str(-n%10)
def isin(v):
 v=(v or '').upper()
 if not re.fullmatch('[A-Z]{2}[A-Z0-9]{9}[0-9]',v):return False
 ds=''.join(str(ord(c)-55) if c.isalpha() else c for c in v)
 s=0
 for j,c in enumerate(ds[::-1]):
  x=int(c)*(2 if j%2 else 1);s+=x//10+x%10
 return s%10==0
def identity(c,i):
 c=(c or '').upper();i=(i or '').upper()
 if not i.startswith(('US','CA')) or not isin(i):return 'outside_comparison_scope'
 b=i[2:11]
 if not cusip(b):return 'embedded_cusip_checksum_invalid'
 if not cusip(c):return 'reported_cusip_invalid' if c else 'reported_cusip_missing'
 return 'pair_consistent' if c==b else 'pair_discordant'
def audit_metrics(d,splits):
 total=qty(d.get('sharesVoted'));loan=qty(d.get('sharesOnLoan'))
 amounts=[qty(v.get('sharesVoted')) for v in splits]
 standard={x:x for x in ('FOR','AGAINST','ABSTAIN','WITHHOLD')}
 standard.update({a:b for b,options in [('ONE_YEAR',('ONE YEAR','1 YEAR')),('TWO_YEARS',('TWO YEARS','2 YEARS')),('THREE_YEARS',('THREE YEARS','3 YEARS')),('NOT_VOTED',('NO VOTE','NOT VOTED','DID NOT VOTE'))] for a in options})
 zero=(total is not None and D(total)==0 and bool(amounts) and all(x is not None and D(x)==0 for x in amounts))
 detail=[]
 for s,a in zip(splits,amounts):
  v=' '.join(s.get('howVoted','').upper().split());c=standard.get(v,'UNRESOLVED')
  if zero and v in ('DO NOT VOTE','NO SHARES VOTED'):c='NOT_VOTED'
  if c=='NOT_VOTED' and (a is None or D(a)!=0):c='UNRESOLVED'
  detail.append([c,a])
 complete=bool(amounts) and None not in amounts;ss=sum(map(D,amounts),D(0)) if complete else None
 cast=set(standard.values())-{'NOT_VOTED'}
 classified=sum((D(a) for c,a in detail if c in cast and a is not None),D(0))
 ambiguous=any(c=='UNRESOLVED' and (a is None or D(a)!=0) for c,a in detail)
 if total is None:status='missing_reported_total'
 elif complete and ss!=D(total):status='numeric_mismatch'
 elif D(total)==0 and (not detail or complete and ss==0):status='zero_voted'
 elif not complete:status='missing_vote_detail'
 elif ambiguous or classified!=D(total):status='unresolved_direction'
 else:status='reconciled'
 return dict(status=status,reported_voted=total,reported_loaned=loan,split_sum=str(ss) if ss is not None else None,classified_voted=str(classified) if status in ('reconciled','zero_voted','unresolved_direction') else None,unresolved_direction_shares=str(D(total)-classified) if status=='unresolved_direction' else None,trusted_voted=total if status in ('reconciled','zero_voted') else None,explicit_no_vote=int(any(c=='NOT_VOTED' for c,a in detail)),split_classifications=detail)
def gate(d,splits):
 i=d.get('issuerName','');v=d.get('voteDescription','')
 if i.upper() in ('NONE','0','N/A','') and v.upper() in ('NONE','0','N/A',''):return 'placeholder'
 if not i or not v or not valid_date(d.get('meetingDate')):return 'reject'
 try:
  parent=qty(d.get('sharesVoted'));amounts=[qty(s.get('sharesVoted')) for s in splits]
  if parent is not None and amounts and None not in amounts and sum(map(D,amounts),D(0))!=D(parent):return 'reject'
  qty(d.get('sharesOnLoan'))
 except ValueError:return 'reject'
 return 'pass'
def main(zpath,prior,out):
 start=time.monotonic();out.mkdir(parents=True,exist_ok=True)
 demand(fh(prior)=='f81e4f4076aac2c1a95bf624137a6a323296a88bd285476c42352a773c15d32a','prior physical pin')
 with zipfile.ZipFile(zpath) as z:
  demand(sorted(z.namelist())==['manifest.json','report.json','review.sqlite'],'zip membership')
  demand(z.testzip() is None,'ZIP CRC');z.extractall(out)
 m=json.loads((out/'manifest.json').read_bytes());report=json.loads((out/'report.json').read_bytes())
 for k,v in m.items():demand((out/k).stat().st_size==v['bytes'] and fh(out/k)==v['sha256'],'manifest pin '+k)
 db=sqlite3.connect((out/'review.sqlite').resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
 demand(db.execute('pragma integrity_check').fetchone()==('ok',) and not db.execute('pragma foreign_key_check').fetchall(),'native integrity and FK')
 db.execute('attach database ? as prior',(prior.resolve().as_uri()+'?mode=ro&immutable=1',))
 for query in ('select accession,ordinal,content_sha256 from ballot except select accession,ordinal,content_sha256 from prior.ballot','select accession,ordinal,content_sha256 from prior.ballot except select accession,ordinal,content_sha256 from ballot'):
  demand(db.execute(query).fetchone() is None,'prior ordinal/content difference')
 rows=collections.Counter();splits_n=collections.Counter();groups=0;directions=collections.Counter();recommend=collections.Counter();digests={};rejected=collections.defaultdict(list)
 sql='select b.accession,b.ordinal,b.content_sha256,b.gate,b.gate_error,b.metric,b.metric_error,b.identifier,b.split_n,b.literal,b.metrics,p.fields from ballot b join prior.ballot p on b.accession=p.accession and b.ordinal=p.ordinal order by b.accession,b.ordinal'
 for a,o,content,g,e,ms,me,iden,n,l,mj,prior_fields in db.execute(sql):
  lit=json.loads(l);metrics=json.loads(mj);f=json.loads(zlib.decompress(prior_fields))
  rs=lit.pop('voteRecords');d=leaf([x for v in lit.values() for x in v]);ss=[leaf(x[3]) for x in rs]
  for k,v in lit.items():
   demand(sha(packed(v))==f[k] if v else k not in f,'direct field group '+a+' '+str(o)+' '+k);groups+=1
  for k in ('howVoted','sharesVoted','managementRecommendation'):
   flat=[[v[0],v[1],v[2]] for r in rs for v in r[3] if v[0]==k]
   per=[[v[2] for v in r[3] if v[0]==k] for r in rs]
   demand(sha(packed(flat))==f['@split_'+k] and sha(packed(per))==f['@split_'+k+'_per_record'],'split literal group');groups+=2
  demand(n==len(ss) and g==gate(d,ss) and iden==identity(d.get('cusip'),d.get('isin')),'independent gate and ID')
  try:expected=audit_metrics(d,ss)
  except ValueError:expected=None
  demand(metrics==expected and ms==(expected['status'] if expected is not None else 'quantity_error') and ((me is None)==(expected is not None)),'independent metrics')
  demand((e is not None)==(g=='reject'),'strict error presence')
  if g=='reject':rejected[a].append([o,e,ms])
  rows[a,g,ms,iden]+=1;splits_n[a]+=n
  for s in ss:
   directions[a,s.get('howVoted','')]+=1;recommend[a,s.get('managementRecommendation','')]+=1
  h=digests.setdefault(a,hashlib.sha256());h.update(packed([o,content.hex(),g,e,ms,me,iden,n,sha(l.encode()),sha(mj.encode())])+b'\n')
 demand(sum(rows.values())==358141,'all previous rows')
 for a,r in report['result'].items():
  demand(sum(v for (a0,g,ms,iden),v in rows.items() if a0==a)==r['source_proposals'],'report source row count')
  demand(splits_n[a]==r['split_records'] and digests.get(a,hashlib.sha256()).hexdigest()==r['row_digest'],'report source SQL digest')
  for label,i in [('gate_counts',1),('metric_counts',2),('identifier_counts',3)]:
   c=collections.Counter()
   for k,v in rows.items():
    if k[0]==a:c[k[i]]+=v
   demand(dict(c)==r[label],'report group count')
  strict=report['sources'][a]['strict_stream'];rej=rejected[a]
  demand((strict['state']=='rejected_transaction_if_ingested')==bool(rej),'strict source vs independent reject')
  if rej:demand(strict['error']==rej[0][1] and strict['accepted_callbacks_before_reject']<=rej[0][0],'first strict failure')
 summary={'zip_sha256':fh(zpath),'zip_bytes':zpath.stat().st_size,'manifest_sha256':fh(out/'manifest.json'),'manifest':m,'prior_sqlite_sha256':fh(prior),'literal_group_checks':groups,'exact_prior_ballots':sum(rows.values()),'splits':sum(splits_n.values()),'joint_counts':[[*k,v] for k,v in sorted(rows.items())],'literal_direction_counts':[[*k,v] for k,v in sorted(directions.items())],'literal_recommendation_counts':[[*k,v] for k,v in sorted(recommend.items())],'rejected_rows':dict(rejected),'archive':report['archive'],'assets':report['assets'],'sources':report['sources'],'result':report['result'],'producer_seconds':report['seconds'],'independent_seconds':round(time.monotonic()-start,3),'canonical_admissions':0,'annual_admissions':0,'served_admissions':0}
 print(json.dumps(summary,sort_keys=True))
if __name__=='__main__':main(pathlib.Path(sys.argv[1]),pathlib.Path(sys.argv[2]),pathlib.Path(sys.argv[3]))
