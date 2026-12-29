"""Read-only independent row replay; no imports from identity_review."""
from pathlib import Path
from collections import Counter
from xml.dom.minidom import parseString
import re, json, sqlite3, gzip, hashlib, sys, datetime
p=Path(sys.argv[1] if len(sys.argv)>1 else '.')
def read(n):return (p/n).read_bytes()
def sha(b):return hashlib.sha256(b).hexdigest()
def git(b):return hashlib.sha1(f'blob {len(b)}\x00'.encode()+b).hexdigest()
def db(n):
 c=sqlite3.connect((p/n).resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
 assert list(c.execute('pragma integrity_check'))==[('ok',)]
 assert not list(c.execute('pragma foreign_key_check'))
 return c
def txt(node):return ''.join(x.data for x in node.childNodes if x.nodeType==x.TEXT_NODE).strip()
def direct(node):return {x.localName:txt(x) for x in node.childNodes if x.nodeType==x.ELEMENT_NODE and not x.getElementsByTagName('*')}
def checksum_c(s):
 d={k:v for v,k in enumerate('0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#')}
 terms=[d[k]*(2 if a%2 else 1) for a,k in enumerate(s)]
 return len(s)==9 and s[-1].isdigit() and sum(t//10+t%10 for t in terms)%10==0
def checksum_i(s):
 digits=[]
 for a in s: digits.extend(map(int,str(int(a,36))))
 return sum((v*2-9 if v>4 else v*2) if (len(digits)-i)%2==0 else v for i,v in enumerate(digits))%10==0
def n(v):return ''.join(c for c in v.upper() if c.isascii() and c.isalnum())
def alias(v):return ''.join({'CORP':'CORPORATION','INC':'INCORPORATED','CO':'COMPANY','LTD':'LIMITED'}.get(x,x) for x in re.findall(r'[A-Z0-9]+',v.upper()))
def relation(a,b):return 'literal_name_normalized' if n(a)==n(b) else 'controlled_suffix_alias' if alias(a)==alias(b) else 'name_differs'

pins=json.loads(read('input-pins.json')); ar=json.loads(read('archive-extract.json')); report=json.loads(read('identity-review-summary.json'))
a='0001903883-26-000002'; src=ar[a]; raw=gzip.decompress(read('source-original-member.gz'))
assert sha(raw)==src['sha256'] and sha(read('identity-review.sqlite'))==report['review_sqlite_sha256']
source=db('slice.sqlite'); reader=db('reader.sqlite'); review=db('identity-review.sqlite')
for f in ('slice.sqlite','reader.sqlite'):
 assert sha(read(f))==json.loads(read('artifact-manifest.json'))[f]['raw_sha256']
dom=parseString(re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S)[1].strip())
pr=[]; sec=set(); splits=[]; cats=[]
for ordinal, node in enumerate(dom.getElementsByTagNameNS('*','proxyTable'),1):
 v=direct(node); c,s,name=v['cusip'],v['isin'],v['issuerName']; date=datetime.datetime.strptime(v['meetingDate'],'%m/%d/%Y').date().isoformat()
 pr.append((a,ordinal,c,s,name,date,src['source'],src['sha256']))
 sec.add((c,s,name,int(checksum_c(c)),int(checksum_i(s)),int(s[2:-1]==c) if s.startswith(('US','CA')) else None,None))
 assert checksum_c(c) and checksum_i(s)
 splits += [(a,ordinal,i,json.dumps(direct(r),sort_keys=True)) for i,r in enumerate(node.getElementsByTagNameNS('*','voteRecord'),1)]
 cats += [(a,ordinal,txt(x)) for x in node.getElementsByTagNameNS('*','categoryType')]
assert pr==list(review.execute('select * from proposal_identity order by ordinal'))
assert sec==set(review.execute('select * from source_security'))
assert splits==list(source.execute('select accession,ordinal,split_ordinal,raw_fields from vote_splits order by ordinal,split_ordinal'))
assert sorted(cats)==list(source.execute('select * from proposal_categories order by accession,ordinal,category'))
assert [(r[0],r[1],r[4],'cusip:'+r[2],r[5],r[6],r[7]) for r in pr]==list(reader.execute('select accession,ordinal,issuer_name,security_id,meeting_date,source_url,source_raw_sha256 from proposal order by ordinal'))
assert reader.execute('select count(*) from proposal where eligible_shares is not null or eligible_not_voted is not null or participation_rate is not null').fetchone()[0]==0
assert reader.execute('select count(*) from filing_disposition where form="N-PX" and same_period_filing_count=1 and filer_has_amendment=0 and filer_has_unresolved=0').fetchone()[0]==1
assert ar['complete_shelton_npx_roster']==[src]
cs={x[2] for x in pr}
obs=[]
for acc,h in pins['normalized_git_shas'].items():
 b=read(acc+'.json.gz'); assert git(b)==h
 d=json.loads(gzip.decompress(b)); r=ar[acc]
 assert d['accession']==acc and d['cik']==d['manager_cik']==r['cik'] and d['form']==r['form'] and d['source']==r['source'] and d['filing_date']==r['filing_date']
 for i,x in enumerate(d['holdings'],1):
  if x['cusip'] in cs:
   obs.append((acc,i,r['cik'],x['cusip'],x['issuer'],x['class'] or '',x['share_type'] or '',x['put_call'] or '',d['report_date'],d['filing_date'],d['source'],h,r['sha256'],int(r['cik']==src['cik']),int((x['put_call'] or '')=='' and x['share_type']=='SH')))
assert set(obs)==set(review.execute('select * from observation')) and len(obs)==602
pairs={(r[0],r[1],o[0],o[1],relation(r[4],o[4]),int(max(o[8],o[9])<=r[5]),int(o[8]=='2026-06-30')) for r in pr for o in obs if r[2]==o[3]}
assert pairs==set(review.execute('select * from proposal_observation')) and len(pairs)==653
assert sum(x[5] for x in pairs)==167
assert not any(o[13] for o in obs if o[3]=='49271V100')
assert any(o[3]=='67066G104' and o[13] and o[14] for o in obs)
assert any(o[3]=='49271V100' and not o[13] and o[14] for o in obs)
assert git(read('issuers.json'))==pins['issuers_git_sha']
leads=json.loads(read('issuers.json'))
expected={(c,s,name,x['cik'],x['ticker'],x['name'],relation(name,x['name']),pins['issuers_git_sha']) for c,s,name,*_ in sec for x in leads if relation(name,x['name'])!='name_differs'}
assert expected==set(review.execute('select * from current_name_lead')) and len(expected)==210
assert review.execute('select count(*) from source_security where canonical_security_id is not null').fetchone()[0]==0
assert not checksum_c('67066G105') and not checksum_i('US67066G1041') # altered checksums
assert all(o[14]==0 for o in obs if o[7])
assert all(x[5]==0 for x in pairs if x[6]) # June 30 reports filed after all original meetings
assert len([x for x in sec if x[5] is None])==6
assert not list(review.execute('select * from metadata where key="scope" and value!="source_identifier_review_only"'))
print(json.dumps({'independent_read_only_replay':'pass','proposals':len(pr),'splits':len(splits),'categories':len(cats),'literal_security_tuples':len(sec),'observation_rows':len(obs),'proposal_observation_pairs':len(pairs),'public_by_meeting_pairs':sum(x[5] for x in pairs),'current_name_leads':len(expected),'canonical_admissions':0,'negative_checks':'altered check digits, option segregation, all cycle-end reports post-meeting, KDP no same-filer observations, foreign NSIN not assumed, eligibility null','review_sqlite_sha256':sha(read('identity-review.sqlite'))},indent=2))
