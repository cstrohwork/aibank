"""Create a read-only sidecar for source-backed issuer observations, with date/conflict gates.
No canonical mapping, annual admission, ownership or campaign inference.
"""
import sqlite3, pathlib,json,hashlib,gzip,re,datetime,collections,sys, xml.etree.ElementTree as ET
P=pathlib.Path; out=P(sys.argv[1] if len(sys.argv)>1 else 'run40')
prior=P(sys.argv[2] if len(sys.argv)>2 else 'run39')
def sha(x):return hashlib.sha256(x).hexdigest()
def ro(p):
 c=sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
 c.row_factory=sqlite3.Row
 assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
 return c
def norm(s):return re.sub('[^A-Z0-9]+','',s.upper())
def cls(s):
 # Class title normalization is intentionally narrow; do not merge named classes,
 # preferred, warrants, units, ADRs, options or convertibles.
 t=s.upper().strip()
 m=re.fullmatch(r'COMMON (?:STOCK|SHARES)(?:,?\s+PAR VALUE\s+\$?[0-9.]+(?:\s+PER SHARE)?)?',t)
 return 'UNSPECIFIED_COMMON' if m else norm(t)
def decide(meeting,observations):
 ciks={o['subject_cik'] for o in observations}
 classes={cls(o['security_class']) for o in observations}
 if not observations:return 'no_direct_cover_observation'
 if len(ciks)!=1:return 'conflicting_subject_cik_hold'
 if len(classes)!=1:return 'class_title_variance_hold'
 if any(o['event_date']==meeting for o in observations):
  return 'exact_event_day_direct_observation_review'
 before=[o for o in observations if o['event_date']<meeting]
 after=[o for o in observations if o['event_date']>meeting]
 if before and after:return 'bracketed_dates_not_effective_interval'
 if before and any(o['filing_date']<=meeting for o in before):return 'prior_public_observation_no_effective_interval'
 if before:return 'prior_event_published_after_meeting'
 return 'later_event_only'
def parse_date(v):
 for fmt in ('%m-%d-%Y','%m/%d/%Y','%Y-%m-%d'):
  try:return datetime.datetime.strptime(v,fmt).date().isoformat()
  except ValueError:pass
 raise ValueError(v)
def leaf(e,k):
 x=[z for z in e.iter() if z.tag.rsplit('}',1)[-1]==k]
 return (x[0].text or '').strip() if len(x)==1 else ''
def bns():
 a='0000009631-26-000026'; ar=json.loads((prior/'archive-extract.json').read_text())[a]
 b=(out/(a+'.txt.gz')).read_bytes();raw=gzip.decompress(b)
 assert len(b)==ar['archive_bytes'] and len(raw)==ar['raw_bytes'] and sha(raw)==ar['sha256']
 n=gzip.decompress((prior/(a+'.json.gz')).read_bytes()); j=json.loads(n)
 pin=json.loads((prior/'input-pins.json').read_text())['normalized_git_shas'][a]
 gz=(prior/(a+'.json.gz')).read_bytes()
 assert hashlib.sha1(f'blob {len(gz)}\0'.encode()+gz).hexdigest()==pin
 docs=[ET.fromstring(x.strip()) for x in re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S)]
 assert len(docs)==2 and leaf(docs[0],'submissionType')=='13F-HR' and leaf(next(x for x in docs[0] if x.tag.rsplit('}',1)[-1]=='headerData'),'cik')==ar['cik']
 assert parse_date(leaf(docs[0],'periodOfReport'))==j['report_date']
 assert leaf(docs[0],'reportType')=='13F COMBINATION REPORT'
 assert len([x for x in docs[1] if x.tag.rsplit('}',1)[-1]=='infoTable'])==len(j['holdings'])==1412
 src=ro(prior/'identity-review.sqlite')
 obs={x['source_row']:x for x in src.execute('select * from observation where accession=?',(a,))}
 verified=[]
 for i,(rawrow,normal) in enumerate(zip(docs[1],j['holdings']),1):
  fields=(leaf(rawrow,'cusip'),leaf(rawrow,'nameOfIssuer'),leaf(rawrow,'titleOfClass'),leaf(rawrow,'sshPrnamtType'),leaf(rawrow,'putCall'))
  assert fields==(normal['cusip'],normal['issuer'],normal['class'],normal['share_type'],normal['put_call'] or ''),(i,fields)
  if i not in obs:continue
  row=obs[i]
  assert fields==(row['cusip'],row['issuer_name'],row['reported_class'],row['share_type'],row['put_call'])
  verified.append({'source_row':i,'cusip':fields[0],'reported_name':fields[1],'reported_class':fields[2],'share_type':fields[3],'put_call':fields[4]})
 assert len(verified)==277
 return {'accession':a,'source_url':ar['source'],'raw_sha256':ar['sha256'],'compressed_sha256':sha(b),'asset_sha256':ar['release_asset_sha256'],'normalized_git_blob':pin,'report_period':j['report_date'],'filed':ar['filing_date'],'source_shape':'13F COMBINATION REPORT; no voting entitlement or manager attribution inferred','verified_all_identifier_rows':1412,'verified_prior_target_observations':277,'NVDA':[x for x in verified if x['cusip']=='67066G104'],'KDP':[x for x in verified if x['cusip']=='49271V100']}
def main():
 scan=json.loads((out/'scan.json').read_text())
 src=ro(prior/'identity-review.sqlite')
 summary=json.loads((prior/'identity-review-summary.json').read_text())
 assert sha((prior/'identity-review.sqlite').read_bytes())==summary['review_sqlite_sha256']
 p=out/'subject-identity.sqlite'
 if p.exists():p.unlink()
 db=sqlite3.connect(p);db.execute('pragma foreign_keys=on');db.executescript("""
 CREATE TABLE source_observation(accession TEXT PRIMARY KEY, cusip TEXT NOT NULL, subject_cik TEXT NOT NULL,
 subject_name TEXT NOT NULL, security_class TEXT NOT NULL, event_date TEXT NOT NULL, filing_date TEXT NOT NULL,
 form TEXT NOT NULL, source_url TEXT NOT NULL, raw_sha256 TEXT NOT NULL, asset_sha256 TEXT NOT NULL, member TEXT NOT NULL);
 CREATE INDEX source_by_cusip_event ON source_observation(cusip,event_date,filing_date);
 CREATE TABLE proposal_review(accession TEXT NOT NULL,ordinal INTEGER NOT NULL,cusip TEXT NOT NULL,isin TEXT NOT NULL,
 as_filed_issuer TEXT NOT NULL,meeting_date TEXT NOT NULL,vote_source_url TEXT NOT NULL,vote_source_sha256 TEXT NOT NULL,
 review_status TEXT NOT NULL,observations INTEGER NOT NULL,prior_public_observations INTEGER NOT NULL,
 canonical_issuer_id TEXT CHECK(canonical_issuer_id IS NULL),canonical_security_id TEXT CHECK(canonical_security_id IS NULL),
 PRIMARY KEY(accession,ordinal));
 CREATE INDEX proposal_by_cusip ON proposal_review(cusip,meeting_date);
 CREATE TABLE proposal_witness(accession TEXT NOT NULL,ordinal INTEGER NOT NULL,source_accession TEXT NOT NULL,
 timing TEXT NOT NULL,public_by_meeting INTEGER NOT NULL CHECK(public_by_meeting IN (0,1)),
 PRIMARY KEY(accession,ordinal,source_accession),FOREIGN KEY(accession,ordinal) REFERENCES proposal_review(accession,ordinal),
 FOREIGN KEY(source_accession) REFERENCES source_observation(accession));
 CREATE INDEX witness_by_source ON proposal_witness(source_accession);
 CREATE TABLE current_universe_observation(cusip TEXT PRIMARY KEY,current_cik TEXT NOT NULL,ticker TEXT NOT NULL,reported_name TEXT NOT NULL,
 mapping_basis TEXT NOT NULL,snapshot_as_of TEXT NOT NULL,source_as_of TEXT NOT NULL,retrieved_at TEXT NOT NULL,
 source_url TEXT NOT NULL,source_sha256_unverified TEXT NOT NULL,normalized_git_blob TEXT NOT NULL);
 CREATE INDEX current_by_issuer ON current_universe_observation(current_cik,ticker);
 CREATE VIEW identity_review_search AS
 SELECT p.*, u.current_cik AS current_observation_cik,u.ticker AS current_observation_ticker,u.snapshot_as_of,u.source_as_of,u.retrieved_at,
 u.mapping_basis AS current_observation_basis,
 CASE WHEN u.cusip IS NULL THEN 'no_current_observation' WHEN NOT EXISTS(SELECT 1 FROM source_observation s WHERE s.cusip=p.cusip) THEN 'current_only'
 WHEN EXISTS(SELECT 1 FROM source_observation s WHERE s.cusip=p.cusip AND s.subject_cik<>u.current_cik) THEN 'conflicting_current_vs_direct_subject'
 ELSE 'current_consistent_with_direct_subject_not_effective_interval' END AS current_comparison
 FROM proposal_review p LEFT JOIN current_universe_observation u USING(cusip);
 CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
 """)
 by=collections.defaultdict(list)
 keys='accession cusip subject_cik subject_name security_class event_date filing_date form source_url raw_sha256 asset_sha256 member'.split()
 for v in scan['cover_observations']:
  db.execute('insert into source_observation values('+','.join('?'*len(keys))+')',[v[k] for k in keys]);by[v['cusip']].append(v)
 statuses=collections.Counter();classnames=collections.Counter()
 for v in src.execute('select * from proposal_identity order by accession,ordinal'):
  obs=by[v['cusip']]; meeting=v['meeting_date']; status=decide(meeting,obs)
  known=lambda o:o['event_date']<=meeting and o['filing_date']<=meeting
  row=[v[k] for k in ('accession','ordinal','cusip','isin','issuer_name','meeting_date','source_url','source_sha256')]+[status,len(obs),sum(known(o) for o in obs)]
  db.execute('insert into proposal_review values('+','.join(['?']*10+['?', 'null','null'])+')',row)
  for o in obs:
   e=o['event_date']; timing='exact_event_day' if e==meeting else 'before_event' if e<meeting else 'after_event'
   db.execute('insert into proposal_witness values(?,?,?,?,?)',(v['accession'],v['ordinal'],o['accession'],timing,int(known(o))))
  statuses[status]+=1
 # Identity-master's own input is independently pinned; dates refer to a current snapshot,
 # not the meeting. IWV source lacks CUSIP; SPTM as-of Nov 11 differs from overall as-of Nov 10.
 ub=(out/'universe-2026-11-10.json').read_bytes();ug=hashlib.sha1(f'blob {len(ub)}\0'.encode()+ub).hexdigest();assert ug=='98cd392d01d2624c0da340531e1acdb211d1c37d'
 u=json.loads(ub); source=[x for x in u['universe_sources'] if x['name']=='S&P1500 proxy'];assert len(source)==1
 source=source[0]; targets={r[0] for r in db.execute('select distinct cusip from proposal_review')}
 for r in u['securities']:
  if r.get('cusip') not in targets:continue
  assert r['mapping_status']=='unique_sec_ticker_match_current' and r['cik'] and r['ticker']
  assert 'S&P1500_proxy' in r['universe_memberships']
  db.execute('insert into current_universe_observation values(?,?,?,?,?,?,?,?,?,?,?)',(r['cusip'],r['cik'],r['ticker'],r['name'],r['mapping_status'],u['as_of'],source['as_of'],u['retrieved_at'],source['url'],source['sha256'],ug))
 db.executemany('insert into metadata values(?,?)',[('scope','direct_source_observations_review_only'),('authority','no effective intervals inferred from event, filing or observed dates'),('ownership','none; 13D/G identity fields only'),('canonical_admissions','0'),('served','0')]);db.commit()
 assert db.execute('pragma integrity_check').fetchone()[0]=='ok' and not db.execute('pragma foreign_key_check').fetchall()
 q=lambda s:db.execute(s).fetchone()[0]
 counts={'source_cover_observations':q('select count(*) from source_observation'),'distinct_cusips':q('select count(distinct cusip) from source_observation'),'distinct_subject_ciks':q('select count(distinct subject_cik) from source_observation'),'proposal_witness_pairs':q('select count(*) from proposal_witness'),'prior_public_pairs':q('select count(*) from proposal_witness where public_by_meeting=1'),'exact_event_day_pairs':q("select count(*) from proposal_witness where timing='exact_event_day'"),'proposals_with_direct_observation':q('select count(*) from proposal_review where observations>0'),'proposals_with_prior_public':q('select count(*) from proposal_review where prior_public_observations>0'),'proposals':q('select count(*) from proposal_review'),'canonical_admissions':q('select count(*) from proposal_review where canonical_issuer_id is not null or canonical_security_id is not null'),'current_snapshot_cusips':q('select count(*) from current_universe_observation'),'current_snapshot_direct_consistent_cusips':q('select count(distinct cusip) from identity_review_search where current_comparison="current_consistent_with_direct_subject_not_effective_interval"'),'current_snapshot_direct_conflicts':q('select count(distinct cusip) from identity_review_search where current_comparison="conflicting_current_vs_direct_subject"'),'current_snapshot_proposals':q('select count(*) from identity_review_search where current_observation_cik is not null')}
 named={}
 for ticker,c in [('NVDA','67066G104'),('KDP','49271V100')]:
  named[ticker]={'proposal_rows':db.execute('select ordinal,as_filed_issuer,meeting_date,review_status,observations,prior_public_observations from proposal_review where cusip=?',(c,)).fetchall(),'direct_source_observations':by[c],'dated_current_universe':db.execute('select * from current_universe_observation where cusip=?',(c,)).fetchall()}
 db.close()
 result={'scope':'review_only_no_admissions','counts':counts,'proposal_statuses':dict(statuses),'scan_metrics':scan['metrics'],'scan_holds':scan['holds_by_reason'],'sample':named,'bns_raw_replay':bns(),'current_snapshot_scope':{'universe_as_of':u['as_of'],'cusip_source_as_of':source['as_of'],'retrieved_at':u['retrieved_at'],'normalized_git_blob':ug,'source_url':source['url'],'raw_source_sha256_unverified':source['sha256'],'mapping_basis':'unique_sec_ticker_match_current; raw provider file not read back; not historical identity'},'sqlite_sha256':sha(p.read_bytes())}
 (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
