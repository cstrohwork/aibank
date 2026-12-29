"""Independent DOM + physical checkpoint replay (no producer/guard/parser import)."""
import collections,datetime,decimal,gzip,hashlib,json,pathlib,re,sqlite3,sys,tempfile,shutil
from xml.dom import minidom,Node
P=pathlib.Path
TABLES=('archive_inventory','filings','proposals','vote_splits','proposal_categories','proposal_series','proposal_managers','ingestion_errors','proposal_vote_metrics','vote_split_classifications','vote_eligibility','annual_votes')
def h(b):return hashlib.sha256(b).hexdigest()
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def j(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def kids(n):return [x for x in n.childNodes if x.nodeType==Node.ELEMENT_NODE]
def txt(n):return ''.join(x.data for x in n.childNodes if x.nodeType in (Node.TEXT_NODE,Node.CDATA_SECTION_NODE)).strip()
def walk(n,k):return list(n.getElementsByTagNameNS('*',k))
def vals(n,k):return [txt(x) for x in walk(n,k) if txt(x)]
def q(n):return '{'+n.namespaceURI+'}'+n.localName if n.namespaceURI else n.localName
def tree(n,omit=()):
 attrs=[]
 for i in range(n.attributes.length):
  a=n.attributes.item(i)
  if a.namespaceURI=='http://www.w3.org/2000/xmlns/':continue
  attrs.append([q(a),a.value])
 return [q(n),sorted(attrs),txt(n),[tree(x) for x in kids(n) if x.localName not in omit]]
def leaf(n):
 pairs=[(x.localName,txt(x)) for x in kids(n) if not kids(x)];assert len(dict(pairs))==len(pairs);return dict(pairs)
def quantity_conflict(f,s):
 # Convert exact decimals to scaled integers, differently from producer Decimal addition.
 def fraction(x):
  if not x or x.upper() in ('N/A','NA','NONE'):return None
  d=decimal.Decimal(x);v=d.as_tuple();return ((-1 if v.sign else 1)*int(''.join(str(c) for c in v.digits)),v.exponent)
 vals=[fraction(f.get('sharesVoted'))]+[fraction(x.get('sharesVoted')) for x in s]
 if len(vals)<2 or any(x is None for x in vals):return 0
 e=min(v[1] for v in vals);v=[x*10**(n-e) for x,n in vals];return int(v[0]!=sum(v[1:]))
def checksum_isin(v):
 if len(v)!=12 or not re.fullmatch('[A-Z]{2}[A-Z0-9]{9}[0-9]',v):return False
 ds=[]
 for c in v:
  ds.extend([int(c)] if c.isdecimal() else list(map(int,str(ord(c)-ord('A')+10))))
 return sum(sum(map(int,str(x* (2 if (len(ds)-i)%2 else 1)))) for i,x in enumerate(ds,1))%10==0

def verify(run,ledgerpath):
 assert __debug__;src=json.load((run/'source_manifest.json').open());receipt=json.load((run/'review.json').open());arcfile=run/'archive_state.json.gz'
 assert sha(arcfile)==src['archive']['sha256'] and sha(ledgerpath)==src['ledger_sha256'];arc=json.load(gzip.open(arcfile));ledger=json.load(ledgerpath.open());assert len(arc)==198133 and len(ledger)==12306
 calendar={a:s for a,s in arc.items() if s['filing_date'].startswith('2026') and s['form'] in ('N-PX','N-PX/A')};assert len(calendar)==12280 and h(j(calendar).encode())==src['archive']['calendar_identity_digest']
 dbfile=run/'restatement-review.sqlite';assert sha(dbfile)==receipt['sqlite_sha256'] and sha(run/'source_manifest.json')==receipt['source_manifest_sha256']
 # Re-decompress each actual release checkpoint independently, never rely on sidecar copies alone.
 totals=collections.Counter();part_docs={};source_data={};cover_data={}
 with tempfile.TemporaryDirectory(prefix='npx-physical-review-',dir=run) as temp, ro(dbfile) as db:
  assert db.execute('pragma integrity_check').fetchall()==[('ok',)] and not db.execute('pragma foreign_key_check').fetchall()
  assert db.execute('select count(*),sum(canonical_admissions),sum(annual_admissions) from filing_scope').fetchone()==(4,0,0)
  assert db.execute('select count(*),sum(admission) from restatement_scope').fetchone()==(2,0)
  assert not db.execute("select name from sqlite_master where name in ('annual_votes','filings','proposals')").fetchone()
  for p in src['partitions']:
   n=p['partition'];m=run/f'p{n:02}.json';g=run/f'p{n:02}.sqlite.gz';raw=P(temp)/f'p{n:02}.sqlite'
   assert sha(m)==p['manifest_sha256'] and sha(g)==p['gzip_sha256'] and g.stat().st_size==p['gzip_bytes']
   with gzip.open(g,'rb') as f,raw.open('xb') as w:shutil.copyfileobj(f,w,2**20)
   assert sha(raw)==p['database_sha256'] and raw.stat().st_size==p['database_bytes'];part_docs[n]=raw
   with ro(raw) as x:
    assert x.execute('pragma quick_check').fetchall()==[('ok',)] and x.execute('pragma foreign_key_check').fetchall()==[]
    assert {t:x.execute(f'select count(*) from {t}').fetchone()[0] for t in TABLES}==p['rows']
    expected={r['accession']:r for r in ledger if int(r['reporting_investor_id'][4:])%64==n}
    got={r[0]:r[1:] for r in x.execute('select accession,filer_cik,form,filing_date,source_url,archive_status,raw_sha256 from archive_inventory')};assert len(got)==p['full_ledger_accessions_checked'] and got.keys()==expected.keys()
    annual=dict(x.execute('select accession,count(*) from annual_votes group by accession'));asfiled=dict(x.execute('select accession,count(*) from proposals group by accession'));err=dict(x.execute('select accession,error from ingestion_errors'))
    for a,r in expected.items():
     assert got[a]==(r['reporting_investor_id'][4:],r['form'],r['filing_date'],r['source_url'],r['archive_status'],r['source_raw_sha256']);assert annual.get(a,0)==(r['annual_proposals'] or 0) and asfiled.get(a,0)==(r['as_filed_proposals'] or 0)
     assert err.get(a)==r['source_error']
    totals['physical_partition_accessions']+=len(got)
  for record in src['records']:
   s,r=record['source'],record['ledger'];a=s['accession'];assert s==calendar[a] and r in ledger
   b=(run/'originals'/f'{a}.txt.gz').read_bytes();raw=gzip.decompress(b);assert h(b)==record['gzip_sha256'] and h(raw)==s['sha256'] and len(raw)==s['raw_bytes']
   roots=[]
   for xml in re.findall(rb'<XML>\s*(.*?)</XML>',raw,re.S|re.I):
    assert not re.search(rb'<!DOCTYPE|<!ENTITY',xml,re.I);roots.append(minidom.parseString(xml).documentElement)
   assert [v.localName for v in roots]==['edgarSubmission','proxyVoteTable'];cover=roots[0];ballots=walk(roots[1],'proxyTable');cover_data[a]=cover;source_data[a]=ballots
   mm,dd,yyyy=vals(cover,'periodOfReport')[0].split('/');period=f'{yyyy}-{mm}-{dd}';row=db.execute('select cik,period,form,source_sha256,source_url,evidence_json from filing_scope where accession=?',(a,)).fetchone();sc=json.loads(row[-1]);assert row[:5]==(s['cik'],period,s['form'],s['sha256'],s['source'])
   assert sc['rows']==len(ballots) and sc['declared_series']==vals(cover,'idOfSeries') and sc['explanation']==vals(cover,'explanatoryNotes') and sc['signature']==vals(cover,'txSignature')
   header=raw.split(b'<SEC-HEADER>',1)[1].split(b'</SEC-HEADER>',1)[0];assert sc['sgml_series']==[q.decode().strip() for q in re.findall(rb'<SERIES-ID>\s*([^\r\n<]+)',header)]
   assert {x['source']['accession'] for x in src['records'] if x['source']['cik']==s['cik']}=={k for k,v in calendar.items() if v['cik']==s['cik']}=={v['accession'] for v in ledger if v['reporting_investor_id']=='cik:'+s['cik']}
   rows=db.execute('select ordinal,raw_fields,full_tree,topics,series,manager_literals,quantity_conflict from ballot where accession=? order by ordinal',(a,)).fetchall();splits=collections.defaultdict(list)
   for i,k,v in db.execute('select ordinal,split_ordinal,raw_fields from vote_split where accession=? order by ordinal,split_ordinal',(a,)):splits[i].append((k,json.loads(v)))
   assert len(rows)==len(ballots);local=collections.Counter();held=sc['held']
   with ro(part_docs[int(s['cik'])%64]) as orig:
    old=dict(orig.execute('select ordinal,raw_fields from proposals where accession=?',(a,)));osp=collections.defaultdict(list);ov=collections.defaultdict(set)
    for i,k,v in orig.execute('select ordinal,split_ordinal,raw_fields from vote_splits where accession=? order by ordinal,split_ordinal',(a,)):osp[i].append((k,json.loads(v)))
    for t,k in [('proposal_categories','category'),('proposal_series','series_id'),('proposal_managers','manager_reference')]:
     for i,v in orig.execute(f'select ordinal,{k} from {t} where accession=?',(a,)):ov[t,i].add(v)
    for idx,(n,sr) in enumerate(zip(ballots,rows),1):
     f=leaf(n);sp=[leaf(v) for v in walk(n,'voteRecord')];topics=vals(n,'categoryType');series=vals(n,'voteSeries');mgr=vals(n,'voteManager')+vals(n,'otherManager');assert not mgr
     assert sr==(idx,j(f),j(tree(n)),j(topics),j(series),j(mgr),quantity_conflict(f,sp)) and splits[idx]==list(enumerate(sp,1));local.update(rows=1,splits=len(sp),quantity_conflicts=sr[-1]);
     if not held:assert json.loads(old[idx])==f and osp[idx]==splits[idx] and ov['proposal_categories',idx]==set(topics) and ov['proposal_series',idx]==set(series) and ov['proposal_managers',idx]==set(mgr)
    if held:assert not old and not osp and orig.execute('select count(*) from ingestion_errors where accession=?',(a,)).fetchone()==(1,)
    else:assert len(old)==len(rows)
    stored=db.execute('select table_name,columns_json,row_count,row_sha256,records_json from legacy_witness where accession=?',(a,)).fetchall();assert set(v[0] for v in stored)==set(TABLES)
    for t,cols,n,hh,js in stored:
     cs=json.loads(cols);assert cs==[v[1] for v in orig.execute(f'pragma table_info("{t}")')];qcols=','.join('"'+x+'"' for x in cs);phys=orig.execute(f'select {qcols} from "{t}" where accession=? order by {qcols}',(a,)).fetchall();assert len(phys)==n and h(j(phys).encode())==hh and j(phys)==js;totals['legacy_table_witnesses']+=1
   assert local['rows']==sc['rows'] and local['splits']==sc['splits'] and local['quantity_conflicts']==sc['numeric_conflicts'];totals.update(local);totals['held_rows' if held else 'loaded_rows']+=len(rows)
  for a,b,expected_mode in [('0001193125-26-360952','0001193125-26-375076','explicit_sponsor_isin_addition'),('0001193125-26-346144','0001193125-26-375673','explicit_sponsor_isin_addition')]:
   x,y=source_data[a],source_data[b];ca,cb=cover_data[a],cover_data[b];assert len(x)==len(y);stored=db.execute('select mode,decision,review_json,admission from restatement_scope where predecessor=? and successor=?',(a,b)).fetchone();p=json.loads(stored[2]);assert stored[0]==expected_mode and stored[3]==0
   diff=[];c=collections.Counter();pair_ids=collections.Counter()
   for i,(u,v) in enumerate(zip(x,y),1):
    s,t=leaf(u),leaf(v);d={k:[s.get(k),t.get(k)] for k in (s.keys()|t.keys()) if s.get(k)!=t.get(k)};assert [leaf(z) for z in walk(u,'voteRecord')]==[leaf(z) for z in walk(v,'voteRecord')]
    assert vals(u,'categoryType')==vals(v,'categoryType')
    if d:diff.append((i,j(d)));c.update(d.keys())
    assert {'isin','voteSource'}<=set(d) and set(d)<= {'isin','voteSource','voteDescription','otherVoteDescription'}
    assert d['isin'][0] is None and d['voteSource'][0] is None and checksum_isin(d['isin'][1]) and d['voteSource'][1] in ('ISSUER','SECURITY HOLDER')
    assert tree(u,('isin','voteSource','voteDescription','otherVoteDescription'))==tree(v,('isin','voteSource','voteDescription','otherVoteDescription'))
    iv=d['isin'][1];key='checksum_consistent_pair' if iv.startswith(('US','CA')) else 'outside_US_CA_comparison'
    if iv.startswith(('US','CA')):assert s['cusip']==iv[2:11]
    pair_ids[key]+=1;pair_ids[d['voteSource'][1]]+=1
    if 'otherVoteDescription' in d:assert a=='0001193125-26-360952' and i==852 and d['otherVoteDescription']==['APPROVE AUDITED ANNUAL REPORT FOR THE FUND','Vote Source']
    if 'voteDescription' in d:assert a=='0001193125-26-346144' and i in [304,*range(899,911)] and ' '.join(d['voteDescription'][0].split())==' '.join(d['voteDescription'][1].split()) and d['voteDescription'][0]!=d['voteDescription'][1]
   assert diff==db.execute('select ordinal,delta_json from ballot_field_delta where predecessor=? and successor=? order by ordinal',(a,b)).fetchall();assert dict(c)==p['field_delta_counts'];assert p['exact_split_ordinals']==len(x)
   assert stored[1]=='hold_for_restatement_scope' and p['annual_admissions']==p['canonical_admissions']==0
   note=vals(cb,'explanatoryNotes')[0];assert a in note and note.endswith(vals(ca,'explanatoryNotes')[0]) and 'solely to disclose' in note
   if a=='0001193125-26-360952':
    assert len(x)==1062 and '08/21/2026' in note and pair_ids=={'checksum_consistent_pair':934,'outside_US_CA_comparison':128,'ISSUER':1053,'SECURITY HOLDER':9} and c=={'isin':1062,'voteSource':1062,'otherVoteDescription':1}
    assert 'EDGAR Accession No. '+a+'  solely' in note
   else:
    assert len(x)==1005 and '08/12/2026' in note and pair_ids=={'checksum_consistent_pair':895,'outside_US_CA_comparison':110,'ISSUER':926,'SECURITY HOLDER':79} and c=={'isin':1005,'voteSource':1005,'voteDescription':13}
  assert totals.get('quantity_conflicts',0)==0 and totals=={'physical_partition_accessions':408,'rows':4134,'splits':4134,'quantity_conflicts':0,'legacy_table_witnesses':48,'loaded_rows':4134}
 return {'method':'Separate DOM source replay; scaled-integer quantity check; exact re-decompressed physical release SQL, 408 full ledger entries and 48 exact full-row table/accession witnesses; not source/SQL producer or guard','totals':dict(totals),'held_successor_scope_rows':2067,'source_ingestion_held_rows':0,'substantive_other_description_changes':1,'whitespace_only_description_changes':13,'all_split_records_exact':2067,'sqlite_sha256':sha(dbfile),'admissions':0,'eligible_denominators':0,'production_release':False}
if __name__=='__main__':
 run=P(sys.argv[1] if len(sys.argv)>1 else 'npx-run/run34');ledger=P(sys.argv[2] if len(sys.argv)>2 else 'npx-run/ledger.json');print(json.dumps(verify(run,ledger),indent=2))
