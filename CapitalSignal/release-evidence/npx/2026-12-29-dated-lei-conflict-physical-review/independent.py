"""Independent lxml source/SQL replay. Full cache mode and portable raw witness mode."""
import argparse,collections, gzip, hashlib, io,json,pathlib,re,sqlite3,tarfile
from lxml import etree as X
P=pathlib.Path
def sha(b):return hashlib.sha256(b).hexdigest()
def fsha(p):
 with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def text(node,k):
 x=node.xpath('./*[local-name()=$k]',k=k)
 assert len(x)<=1,(k,len(x))
 return (x[0].text or '').strip() if x else ''
def lei_valid(a):
 if len(a)!=20 or not a.isascii() or not a.isalnum() or a.upper()!=a:return 0
 rem=0
 for c in a:
  for d in (str(ord(c)-55) if c.isalpha() else c):rem=(rem*10+int(d))%97
 return int(rem==1)
def verify(z,meta,w,target):
 raw=gzip.decompress(z)
 assert len(raw)==meta['raw_bytes'] and sha(raw)==meta['sha256']
 header=raw.partition(b'</SEC-HEADER>')[0]
 for tag,value in [('ACCESSION NUMBER',meta['accession']),('CONFORMED SUBMISSION TYPE',meta['form']),('FILED AS OF DATE',meta['filing_date'].replace('-','')),('CONFORMED PERIOD OF REPORT',w['report_date'].replace('-',''))]:
  assert re.search(rb'^'+re.escape(tag.encode())+rb':\s*'+re.escape(value.encode())+rb'\s*$',header,re.M), (tag,meta['accession'])
 assert re.search(rb'CENTRAL INDEX KEY:\s*'+meta['cik'].zfill(10).encode()+rb'\b',header)
 doc=re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S)
 roots=[X.fromstring(b,parser=X.XMLParser(resolve_entities=False,no_network=True)) for b in doc if b'http://www.sec.gov/edgar/nport' in b[:3000]]
 roots=[r for r in roots if X.QName(r).localname=='edgarSubmission']
 assert len(roots)==1
 root=roots[0];g=root.xpath('//*[local-name()="formData"]/*[local-name()="genInfo"]');assert len(g)==1
 g=g[0]
 for k,col in [('repPdDate','report_date'),('regCik','registrant_cik'),('regLei','registrant_lei'),('regName','registrant_name'),('seriesId','series_id'),('seriesLei','series_lei')]:assert text(g,k)==w[col],(k,meta['accession'])
 assert root.xpath('string(//*[local-name()="headerData"]/*[local-name()="submissionType"])')==meta['form']
 obs=[]
 for n,x in enumerate(root.xpath('//*[local-name()="invstOrSec"]'),1):
  c=text(x,'cusip')
  if c not in target:continue
  ids=x.xpath('./*[local-name()="identifiers"]/*[local-name()="isin"]/@value')
  i=ids[0] if len(ids)==1 else ''
  l=text(x,'lei')
  struct=int(any('deriv' in X.QName(y).localname.lower() or X.QName(y).localname in ('debtSec','repurchaseAgrmt') for y in x if isinstance(y.tag,str)))
  obs.append((meta['accession'],n,c,i,text(x,'name'),text(x,'title'),l,text(x,'assetCat'),text(x,'issuerCat'),text(x,'units'),text(x,'payoffProfile'),lei_valid(l),len(ids),int(i in target[c]),struct))
 return obs
def test_dispositions(db):
 d=db.execute('select * from proposal_disposition').fetchall()
 assert len(d)==205
 for p in d:
  rows=db.execute('select o.*,s.report_date,s.filing_date,s.registrant_cik from security_observation o join source s using(accession) where cusip=? and isin=?',(p['cusip'],p['isin'])).fetchall()
  a=[x for x in rows if lei_valid(x['issuer_lei']) and x['isin_count']==1 and x['exact_proposal_isin']==1 and x['asset_category']=='EC' and x['units']=='NS' and x['payoff_profile']=='Long' and x['non_equity_structure']==0]
  le={x['issuer_lei'] for x in a}; t=p['meeting_date']
  before=sum(x['filing_date']<t for x in a);same=sum(x['report_date']==t for x in a)
  status='no_strict_lei_observation' if not a else 'conflicting_valid_lei_hold' if len(le)>1 else 'exact_report_date_review_not_continuity' if same else 'prior_public_observation_not_continuity' if before else 'prior_report_later_or_same_day_disclosure' if any(x['report_date']<t for x in a) else 'later_observation_only'
  assert (p['strict_observations'],p['distinct_valid_leis'],p['distinct_registrants'],p['public_before_meeting'],p['meeting_day_filed'],p['meeting_day_report'],p['prior_report'],p['later_report'],p['status'])==(len(a),len(le),len({x['registrant_cik'] for x in a}),before,sum(x['filing_date']==t for x in a),same,sum(x['report_date']<t for x in a),sum(x['report_date']>t for x in a),status)
  assert p['canonical_issuer_id'] is None and p['canonical_security_id'] is None
 return len(d)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--base',default='run41');ap.add_argument('--portable',action='store_true');a=ap.parse_args();base=P(a.base)
 db=sqlite3.connect('file:'+str(base/'dated-lei-review.sqlite')+'?mode=ro&immutable=1',uri=True);db.row_factory=sqlite3.Row
 assert db.execute('pragma quick_check').fetchone()[0]=='ok' and not db.execute('pragma foreign_key_check').fetchall()
 target=collections.defaultdict(set)
 for c,i in db.execute('select distinct cusip,isin from proposal'):target[c].add(i)
 assert len(target)==187
 sr=json.load(open(base/'scan-receipt.json'));meta=sr['matched_archive_records']
 selected=set()
 if a.portable:
  selected=set(json.load(open(base/'portable-sources.json'))['accessions'])
  pool=selected
 else:
  # Exact, bounded deterministic coverage of controls, each conflicting LEI, and earliest/meeting-date samples.
  for c,i in db.execute('select cusip,isin from proposal_disposition where distinct_valid_leis>1 group by 1,2'):
   for l, in db.execute('select distinct issuer_lei from strict_observation where cusip=? and isin=?',(c,i)):
    choices=[x[0] for x in db.execute('select distinct accession from strict_observation where cusip=? and isin=? and issuer_lei=?',(c,i,l))]
    selected.add(min(choices,key=lambda z:(meta[z]['archive_bytes'],z)))
  for c,t in db.execute('select cusip,meeting_date from proposal_disposition where meeting_day_report>0 or cusip in ("67066G104","49271V100")'):
   for filt,order in [('filing_date<?','filing_date,report_date,accession'),('report_date=?','filing_date,accession'),('report_date>?','report_date,filing_date,accession')]:
    x=db.execute(f'select accession from strict_observation where cusip=? and {filt} order by {order} limit 1',(c,t)).fetchone()
    if x:selected.add(x[0])
  # All selected sources remain unmodified originals, not reconstructed row fragments.
  assert sum(meta[z]['archive_bytes'] for z in selected)<12*1024**2
  (base/'portable-sources.json').write_text(json.dumps({'accessions':sorted(selected),'compressed_bytes':sum(meta[z]['archive_bytes'] for z in selected)},indent=2)+'\n')
  (base/'originals').mkdir(exist_ok=True)
  pool=set(meta)
  idx=json.load(open('run40/cache-index.json')); groups=collections.defaultdict(list)
  for acc in pool:groups[meta[acc]['release_asset_url'].split('/')[-1]].append(acc)
 n=0;rows=0
 def check(acc,z):
  nonlocal n,rows
  m=meta[acc]; w=db.execute('select * from source where accession=?',(acc,)).fetchone()
  assert w['raw_sha256']==m['sha256'] and w['asset_sha256']==m['release_asset_sha256'] and w['member']==m['raw_file'] and w['source_url']==m['source'] and w['form']==m['form'] and w['filing_date']==m['filing_date']
  actual=verify(z,m,w,target);sql=[tuple(x) for x in db.execute('select * from security_observation where accession=? order by ordinal',(acc,))]
  assert actual==sql,(acc,len(actual),len(sql))
  n+=1;rows+=len(actual)
  if not a.portable and acc in selected:(base/'originals'/f'{acc}.txt.gz').write_bytes(z)
 if a.portable:
  for acc in sorted(pool):check(acc,(base/'originals'/f'{acc}.txt.gz').read_bytes())
 else:
  for name,rr in sorted(groups.items()):
   path=next(p for p in idx['tar_paths'][name] if P(p).is_file());assert fsha(path)==meta[rr[0]]['release_asset_sha256']
   with tarfile.open(path) as tf:
    allm=collections.defaultdict(list)
    for m in tf:allm[m.name].append(m)
    for acc in sorted(rr):
     m=meta[acc];mm=allm[m['raw_file']];assert len(mm)==1 and mm[0].size==m['archive_bytes'];check(acc,tf.extractfile(mm[0]).read())
   print(name,n,rows,flush=True)
 assert n==len(pool)
 if not a.portable:
  assert rows==db.execute('select count(*) from security_observation').fetchone()[0]
  assert len(sr['holds'])==0
  assert db.execute('select count(*) from scan_ledger').fetchone()[0]==sr['counts']['hash_verified']
 result={'sources_replayed':n,'exact_source_sql_rows_replayed':rows,'proposal_dispositions_independently_recomputed':test_dispositions(db),'portable_sources':len(selected),'canonical_admissions':0,'sql_quick_check':'ok','foreign_key_violations':0,'sqlite_sha256':fsha(base/'dated-lei-review.sqlite'),'mode':'portable exact raw subset' if a.portable else 'all matched cached originals'}
 (base/('portable-replay.json' if a.portable else 'independent.json')).write_text(json.dumps(result,indent=2)+'\n');print(result,flush=True)
if __name__=='__main__':main()
