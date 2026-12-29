"""Bounded cache-only N-PORT identity observation scan; no ownership quantities or admissions."""
import collections, gzip, hashlib, io, json, re, sqlite3, tarfile, pathlib, xml.etree.ElementTree as ET, datetime
P=pathlib.Path
ROOT=P('run41')
DB=ROOT/'dated-lei-review.sqlite'
def sha(b):return hashlib.sha256(b).hexdigest()
def fsha(p):
 with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def local(e):return e.tag.rsplit('}',1)[-1]
def child(e,n):
 a=[x for x in e if local(x)==n]
 return a[0] if len(a)==1 else None
def v(e,n):
 x=child(e,n)
 return (x.text or '').strip() if x is not None else ''
def valid_lei(s):
 return bool(re.fullmatch('[0-9A-Z]{20}',s)) and int(''.join(str(ord(c)-55) if c.isalpha() else c for c in s))%97==1
def date(s):
 try:return datetime.date.fromisoformat(s).isoformat()
 except ValueError:return ''
def field(s,n):
 m=re.search(rb'^'+re.escape(n.encode())+rb':\s*([^\r\n]+)',s,re.M)
 return m.group(1).strip().decode() if m else ''
def selected(r):
 f=r['filing_date']
 return (r['form'] in ('NPORT-P','NPORT-P/A') and
         (f<'2026-07-01' or ('2026-07-01'<=f<'2026-09-01' and r['raw_bytes']<=1000000)))
def parse(raw,r,target):
 head=raw.split(b'</SEC-HEADER>',1)[0]
 if field(head,'ACCESSION NUMBER')!=r['accession'] or field(head,'CONFORMED SUBMISSION TYPE')!=r['form'] or field(head,'FILED AS OF DATE')!=r['filing_date'].replace('-',''):
  raise ValueError('header identity mismatch')
 blocks=re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S)
 main=[]
 for b in blocks:
  # Only known N-PORT submission namespace
  if b'http://www.sec.gov/edgar/nport' not in b[:3000]:continue
  e=ET.fromstring(b)
  if local(e)=='edgarSubmission':main.append(e)
 if len(main)!=1:raise ValueError('ambiguous structured source')
 e=main[0]; h=child(e,'headerData'); f=child(e,'formData')
 if h is None or f is None or v(h,'submissionType')!=r['form']:raise ValueError('form mismatch')
 g=child(f,'genInfo')
 if g is None:raise ValueError('genInfo missing')
 dt=date(v(g,'repPdDate')); cik=v(g,'regCik'); lei=v(g,'regLei'); name=v(g,'regName')
 if not dt or dt>r['filing_date'] or field(head,'CONFORMED PERIOD OF REPORT')!=dt.replace('-','') or cik.zfill(10)!=r['cik'].zfill(10):raise ValueError('period or registrant mismatch')
 src=(r['accession'],r['form'],r['filing_date'],dt,cik,lei,name,v(g,'seriesId'),v(g,'seriesLei'),r['source'],r['sha256'],r['release_asset_sha256'],r['raw_file'])
 rows=[]
 for n,x in enumerate((x for x in e.iter() if local(x)=='invstOrSec'),1):
  c=v(x,'cusip')
  if c not in target:continue
  ids=child(x,'identifiers')
  isins=[y.attrib.get('value','') for y in ids if local(y)=='isin'] if ids is not None else []
  # retain ambiguity explicitly; never fill missing ISIN from CUSIP
  isin=isins[0] if len(isins)==1 else ''
  rows.append((r['accession'],n,c,isin,v(x,'name'),v(x,'title'),v(x,'lei'),v(x,'assetCat'),v(x,'issuerCat'),v(x,'units'),v(x,'payoffProfile'),int(valid_lei(v(x,'lei'))),len(isins),int(isin in target[c]),int(any('deriv' in local(y).lower() or local(y) in ('debtSec','repurchaseAgrmt') for y in x))))
 return src,rows
def main():
 s=sqlite3.connect('file:run40/subject-identity.sqlite?mode=ro&immutable=1',uri=True)
 proposals=s.execute('select accession,ordinal,cusip,isin,as_filed_issuer,meeting_date,vote_source_url,vote_source_sha256 from proposal_review').fetchall()
 targ=collections.defaultdict(set)
 for a,n,c,i,*_ in proposals:targ[c].add(i)
 pattern=re.compile(rb'<cusip>\s*(?:'+b'|'.join(re.escape(x.encode()) for x in sorted(targ))+rb')\s*</cusip>')
 idx=json.load(open('run40/cache-index.json')); db=sqlite3.connect(DB);db.execute('pragma foreign_keys=on')
 db.executescript('''
 CREATE TABLE source(accession TEXT PRIMARY KEY,form TEXT,filing_date TEXT,report_date TEXT,registrant_cik TEXT,registrant_lei TEXT,registrant_name TEXT,series_id TEXT,series_lei TEXT,source_url TEXT,raw_sha256 TEXT,asset_sha256 TEXT,member TEXT);
 CREATE TABLE security_observation(accession TEXT REFERENCES source(accession),ordinal INTEGER,cusip TEXT,isin TEXT,issuer_name TEXT,security_title TEXT,issuer_lei TEXT,asset_category TEXT,issuer_category TEXT,units TEXT,payoff_profile TEXT,lei_valid INTEGER,isin_count INTEGER,exact_proposal_isin INTEGER,non_equity_structure INTEGER,PRIMARY KEY(accession,ordinal));
 CREATE TABLE proposal(accession TEXT,ordinal INTEGER,cusip TEXT,isin TEXT,as_filed_issuer TEXT,meeting_date TEXT,vote_source_url TEXT,vote_source_sha256 TEXT,canonical_issuer TEXT CHECK(canonical_issuer IS NULL),canonical_security TEXT CHECK(canonical_security IS NULL),PRIMARY KEY(accession,ordinal));
 CREATE TABLE scan_ledger(accession TEXT PRIMARY KEY,asset TEXT,raw_sha256 TEXT,raw_bytes INTEGER,status TEXT,observations INTEGER);
 CREATE INDEX obs_id ON security_observation(cusip,isin,issuer_lei);
 CREATE INDEX source_date ON source(report_date,filing_date);
 CREATE INDEX proposal_cusip ON proposal(cusip,isin);
 ''')
 db.executemany('insert into proposal values(?,?,?,?,?,?,?,?,NULL,NULL)',proposals)
 counts=collections.Counter(); assets=[]; holds=[]; raw_selected={}; matches={}
 for name,allr in sorted(idx['avail'].items()):
  rr=[r for r in allr if selected(r)]
  if not rr:continue
  path=next(p for p in idx['tar_paths'][name] if P(p).is_file())
  hashes={r['release_asset_sha256'] for r in rr}
  assert len(hashes)==1 and fsha(path)==next(iter(hashes)),name
  a={'asset':name,'sha256':next(iter(hashes)),'bytes':P(path).stat().st_size,'selected':len(rr),'verified':0,'matched':0}
  with tarfile.open(path) as tf:
   mem=collections.defaultdict(list)
   for m in tf:mem[m.name].append(m)
   for r in rr:
    accession=r['accession'];counts['selected']+=1; status='checked_no_literal'; nobs=0
    try:
     mm=mem[r['raw_file']]
     if len(mm)!=1 or not mm[0].isfile() or mm[0].size!=r['archive_bytes']:raise ValueError('member missing or size mismatch')
     if r['raw_bytes']>48*1024**2:raise ValueError('bound exceeded')
     z=tf.extractfile(mm[0]).read()
     with gzip.GzipFile(fileobj=io.BytesIO(z)) as fp: raw=fp.read(48*1024**2+1)
     if len(raw)!=r['raw_bytes'] or sha(raw)!=r['sha256']:raise ValueError('raw size or sha mismatch')
     counts['hash_verified']+=1;a['verified']+=1
     # Parse header/genInfo even without a target only for literal-hit sources; denominator is verified raw checks, not all holdings parsed.
     if pattern.search(raw):
      counts['literal_sources']+=1
      src,rows=parse(raw,r,targ);nobs=len(rows)
      if not rows:raise ValueError('literal not found in structured position')
      db.execute('insert into source values('+','.join('?'*len(src))+')',src)
      db.executemany('insert into security_observation values('+','.join('?'*15)+')',rows)
      status='matched';a['matched']+=1;counts['matched_sources']+=1;counts['observations']+=nobs
      matches[accession]=r
    except (ValueError,ET.ParseError,OSError,EOFError) as exc:
     status='hold:'+str(exc);holds.append({'accession':accession,'reason':status})
    db.execute('insert into scan_ledger values(?,?,?,?,?,?)',(accession,name,r['sha256'],r['raw_bytes'],status,nobs))
   db.commit()
  assets.append(a);print(name,a,flush=True)
 db.commit();assert db.execute('pragma quick_check').fetchone()==('ok',) and not db.execute('pragma foreign_key_check').fetchall()
 (ROOT/'scan-receipt.json').write_text(json.dumps({'policy':'all cached NPORT originals filed before July plus July/August raw<=1,000,000 bytes; no external retrieval; selected denominator not universe','counts':dict(counts),'assets':assets,'holds':holds,'matched_archive_records':matches},indent=2)+'\n')
 print('TOTAL',counts,'holds',len(holds),flush=True)
if __name__=='__main__':main()
