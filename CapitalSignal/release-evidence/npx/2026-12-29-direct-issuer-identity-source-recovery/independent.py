"""Independent DOM/raw/SQL replay from retained checkpoint; no import of builder.
This proves selected observations; the entire negative scan is bounded cache evidence, not global denominator.
"""
import sqlite3,json,gzip,pathlib,re,hashlib,datetime,collections,sys
from xml.dom.minidom import parseString
P=pathlib.Path; root=P(sys.argv[1] if len(sys.argv)>1 else 'run40'); prior=P(sys.argv[2] if len(sys.argv)>2 else 'run39')
def raw(p):return p.read_bytes()
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(raw(p))
def db(p):
 c=sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
 assert list(c.execute('pragma integrity_check'))==[('ok',)]
 assert not list(c.execute('pragma foreign_key_check'))
 return c
def txt(node):return ''.join(c.data for c in node.childNodes if c.nodeType==c.TEXT_NODE).strip()
def allnodes(n,tag):return [x for x in n.getElementsByTagName('*') if x.localName.lower()==tag.lower()]
def one(n,tag):
 x=allnodes(n,tag);assert len(x)==1,(tag,len(x));return x[0]
def value(n,tag):return txt(one(n,tag))
def date(s):
 for f in ('%m/%d/%Y','%Y%m%d','%Y-%m-%d','%m-%d-%Y'):
  try:return datetime.datetime.strptime(s,f).date().isoformat()
  except ValueError:pass
 raise ValueError(s)
def canon_class(s):
 x=s.upper().strip()
 if re.fullmatch(r'COMMON (?:STOCK|SHARES)(?:,?\s+PAR VALUE\s+\$?[0-9.]+(?:\s+PER SHARE)?)?',x):return 'UNSPECIFIED_COMMON'
 return ''.join(z for z in x if z.isascii() and z.isalnum())
def state(meeting,rows):
 if not rows:return 'no_direct_cover_observation'
 if len({x[2] for x in rows})>1:return 'conflicting_subject_cik_hold'
 if len({canon_class(x[4]) for x in rows})>1:return 'class_title_variance_hold'
 sign={-1 if x[5]<meeting else 1 if x[5]>meeting else 0 for x in rows}
 if 0 in sign:return 'exact_event_day_direct_observation_review'
 if sign=={-1,1}:return 'bracketed_dates_not_effective_interval'
 if sign=={-1}:return 'prior_public_observation_no_effective_interval' if any(x[6]<=meeting for x in rows) else 'prior_event_published_after_meeting'
 return 'later_event_only'

scan=read(root/'scan.json');report=read(root/'summary.json'); staged=db(prior/'identity-review.sqlite'); subject=db(root/'subject-identity.sqlite')
assert sha(raw(root/'subject-identity.sqlite'))==report['sqlite_sha256']
assert sha(raw(prior/'identity-review.sqlite'))==read(prior/'identity-review-summary.json')['review_sqlite_sha256']
original=raw(prior/'source-original-member.gz'); proxy=gzip.decompress(original)
originsha=sha(proxy)
assert originsha==read(prior/'archive-extract.json')['0001903883-26-000002']['sha256']
xmls=re.findall(rb'<XML>\s*(.*?)\s*</XML>',proxy,re.S); npx=parseString(xmls[1])
p0=[]
for i,t in enumerate(allnodes(npx,'proxyTable'),1):
 p0.append(('0001903883-26-000002',i,value(t,'cusip'),value(t,'isin'),value(t,'issuerName'),date(value(t,'meetingDate')),'https://www.sec.gov/Archives/edgar/data/1903883/0001903883-26-000002.txt',originsha))
assert p0==list(staged.execute('select * from proposal_identity order by accession,ordinal'))
targets={x[2] for x in p0}; by=collections.defaultdict(list); actual=[]
for a,r in scan['source_members'].items():
 b=raw(root/r['local_member']); p=gzip.decompress(b)
 assert len(b)==r['archive_bytes'] and sha(b)==r['compressed_sha256'] and len(p)==r['raw_bytes'] and sha(p)==r['sha256']
 # separate subject-company SGML header reader; compare explicit XML subject.
 h=p.split(b'</SEC-HEADER>',1)[0].decode('ascii',errors='replace')
 lines=h.splitlines(); fields={}
 for s in lines:
  if s.startswith(('ACCESSION NUMBER:','CONFORMED SUBMISSION TYPE:','FILED AS OF DATE:')):
   k,v=s.split(':',1);fields[k]=v.strip()
 assert fields['ACCESSION NUMBER']==a and fields['CONFORMED SUBMISSION TYPE']==r['form'] and date(fields['FILED AS OF DATE'])==r['filing_date']
 subj=[]; inside=False
 for line in lines:
  if line.startswith('SUBJECT COMPANY:'):inside=True
  elif line.startswith('FILED BY:'):inside=False
  if inside and line.strip().startswith('CENTRAL INDEX KEY:'):subj.append(line.split(':',1)[1].strip())
 assert len(subj)==1
 docs=[]
 for c in re.findall(rb'<XML>\s*(.*?)\s*</XML>',p,re.S):
  try:d=parseString(c.strip())
  except Exception:continue
  if d.documentElement.localName=='edgarSubmission' and value(d,'submissionType')==r['form']:docs.append(d)
 assert len(docs)==1
 cover=one(docs[0],'coverPageHeader'); info=one(cover,'issuerInfo')
 cik=value(info,'issuerCik'); cs=[x for x in info.getElementsByTagName('*') if x.localName.lower() in ('issuercusipnumber','issuercusip')]; assert len(cs)==1; cu=txt(cs[0]);nm=value(info,'issuerName');title=value(cover,'securitiesClassTitle')
 e=date(value(cover,'dateOfEvent') if r['form'].startswith('SCHEDULE 13D') else value(cover,'eventDateRequiresFilingThisStatement'))
 assert cik==subj[0] and cu in targets and e<=r['filing_date']
 row=(a,cu,cik,nm,title,e,r['filing_date'],r['form'],r['source'],r['sha256'],r['release_asset_sha256'],r['raw_file'])
 actual.append(row);by[cu].append(row)
assert set(actual)==set(subject.execute('select * from source_observation'))
assert len(actual)==len(scan['cover_observations'])==len(scan['source_members'])
pairs=[]; expected=[]
for v in p0:
 a,i,c,isin,name,meeting,url,ss=v; rs=by[c]
 relevant=[x for x in rs if x[5]<=meeting and x[6]<=meeting]; expected.append(v+(state(meeting,rs),len(rs),len(relevant),None,None))
 for x in rs:pairs.append((a,i,x[0],'before_event' if x[5]<meeting else 'after_event' if x[5]>meeting else 'exact_event_day',int(x in relevant)))
assert expected==list(subject.execute('select * from proposal_review order by accession,ordinal'))
assert set(pairs)==set(subject.execute('select * from proposal_witness'))
assert all(x[-1] is None and x[-2] is None for x in expected)
# BNS source-readback (source identity and instrument fields only, no quantities)
a='0000009631-26-000026'; r=read(prior/'archive-extract.json')[a]; b=raw(root/(a+'.txt.gz')); p=gzip.decompress(b)
assert sha(p)==r['sha256'] and len(b)==r['archive_bytes'] and len(p)==r['raw_bytes']
bns=parseString(re.findall(rb'<XML>\s*(.*?)\s*</XML>',p,re.S)[1].strip())
rows=allnodes(bns,'infoTable'); j=json.loads(gzip.decompress(raw(prior/(a+'.json.gz'))))
assert len(rows)==len(j['holdings'])==1412
priorobs={v[0]:v[1:] for v in staged.execute('select source_row,cusip,issuer_name,reported_class,share_type,put_call from observation where accession=?',(a,))}
for i,(v,n) in enumerate(zip(rows,j['holdings']),1):
 pc=allnodes(v,'putCall'); row=(value(v,'cusip'),value(v,'nameOfIssuer'),value(v,'titleOfClass'),value(v,'sshPrnamtType'),txt(pc[0]) if pc else '')
 assert row==(n['cusip'],n['issuer'],n['class'],n['share_type'],n['put_call'] or '')
 if i in priorobs:assert row==priorobs[i]
assert len(priorobs)==277
ub=raw(root/'universe-2026-11-10.json'); ug=hashlib.sha1(f'blob {len(ub)}\0'.encode()+ub).hexdigest();assert ug=='98cd392d01d2624c0da340531e1acdb211d1c37d'
u=json.loads(ub); ss=next(x for x in u['universe_sources'] if x['name']=='S&P1500 proxy')
current={(r['cusip'],r['cik'],r['ticker'],r['name'],r['mapping_status'],u['as_of'],ss['as_of'],u['retrieved_at'],ss['url'],ss['sha256'],ug) for r in u['securities'] if r.get('cusip') in targets}
assert set(subject.execute('select * from current_universe_observation'))==current and len(current)==149
cs={r[0]:r[1] for r in current}
assert not [(c,ci) for c,ci in cs.items() if any(v[2]!=ci for v in by.get(c,[]))]
assert subject.execute('select count(*) from identity_review_search where canonical_issuer_id is not null or canonical_security_id is not null').fetchone()[0]==0
assert report['counts']['canonical_admissions']==0 and report['counts']['proposal_witness_pairs']==len(pairs)
assert sum(x['archive_schedule_members'] for x in scan['assets'])==scan['metrics']['planned']
assert sum(x['raw_hash_verified_members'] for x in scan['assets'])==scan['metrics']['hash_verified']
print(json.dumps({'independent_dom_readonly_replay':'pass','npx_proposals':len(p0),'schedule_original_members':len(actual),'distinct_matched_cusips':len({r[1] for r in actual}),'proposal_witness_pairs':len(pairs),'prior_public_pairs':sum(x[-1] for x in pairs),'statuses':dict(collections.Counter(x[8] for x in expected)),'canonical_admissions':0,'current_universe_observations':len(current),'current_vs_subject_distinct_consistent':len({c for c in cs if by.get(c)}),'bns_raw_identifier_rows':len(rows),'bns_exact_prior_target_rows':len(priorobs),'sqlite_sha256':sha(raw(root/'subject-identity.sqlite'))},indent=2))
