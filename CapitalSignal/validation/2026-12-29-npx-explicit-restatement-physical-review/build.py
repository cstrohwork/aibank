"""Review two exact immutable shards + complete source rosters; no production writes."""
import collections,datetime,decimal,gzip,hashlib,json,pathlib,re,sqlite3,sys
from manager_scope import local,read_documents,review_cover,review_ballot
from restatement_guard import tree,val,assess,id_check,valid_isin,valid_cusip,BALLOT_ALLOWED
P=pathlib.Path;root=P('npx-run');run=root/'run33'
sys.path.insert(0,str(root/'run29/patched/scripts'));import npx_voting as parser
TABLES=('archive_inventory','filings','proposals','vote_splits','proposal_categories','proposal_series','proposal_managers','ingestion_errors','proposal_vote_metrics','vote_split_classifications','vote_eligibility','annual_votes')
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def h(b):return hashlib.sha256(b).hexdigest()
def j(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def one(n,k):
 x=val(n,k);assert len(x)==1,(k,x);return x[0]
def simple(n):
 x=[(local(ch),(ch.text or '').strip()) for ch in n if not len(ch)];assert len(x)==len(dict(x));return dict(x)
def conflict(row,ss):
 def num(x):return decimal.Decimal(x) if x and x.upper() not in ('NA','N/A','NONE') else None
 a=num(row.get('sharesVoted'));b=[num(x.get('sharesVoted')) for x in ss]
 return int(bool(b and a is not None and all(x is not None for x in b) and a!=sum(b,decimal.Decimal(0))))
def witness(db,t,a):
 cols=[x[1] for x in db.execute('pragma table_info("'+t+'")')];assert 'accession' in cols
 sql=','.join('"'+x+'"' for x in cols);rows=db.execute(f'select {sql} from "{t}" where accession=? order by {sql}',(a,)).fetchall();return cols,rows

def main():
 assert __debug__;source=json.load((run/'source_manifest.json').open());arc=json.load(gzip.open(run/'archive_state.json.gz'));ledger=json.load((root/'ledger.json').open());assert sha(root/'ledger.json')==source['ledger_sha256'] and sha(run/'archive_state.json.gz')==source['archive']['sha256']
 pbytes=P(parser.__file__).read_bytes();assert hashlib.sha1(f'blob {len(pbytes)}\0'.encode()+pbytes).hexdigest()=='a1ac16ad653324207d48f84b9d71a1d9c8eedd9b'
 pins={p['partition']:p for p in source['partitions']}
 for k,p in pins.items():assert sha(run/f'p{k:02}.sqlite')==p['database_sha256'] and sha(run/f'p{k:02}.json')==p['manifest_sha256']
 out=run/'restatement-review.sqlite';assert not out.exists();scopes={};xml={};rowdata={};deltas=[];pairs=[];witness_count=0
 with sqlite3.connect(out) as outdb:
  outdb.executescript('''PRAGMA foreign_keys=ON;
CREATE TABLE filing_scope(accession TEXT PRIMARY KEY,cik TEXT NOT NULL,period TEXT NOT NULL,form TEXT NOT NULL,source_sha256 TEXT NOT NULL,source_url TEXT NOT NULL,evidence_json TEXT NOT NULL,canonical_admissions INTEGER NOT NULL CHECK(canonical_admissions=0),annual_admissions INTEGER NOT NULL CHECK(annual_admissions=0));
CREATE INDEX filing_cik_period ON filing_scope(cik,period);
CREATE TABLE ballot(accession TEXT NOT NULL REFERENCES filing_scope(accession),ordinal INTEGER NOT NULL,cusip TEXT,isin TEXT,raw_fields TEXT NOT NULL,full_tree TEXT NOT NULL,topics TEXT NOT NULL,series TEXT NOT NULL,manager_literals TEXT NOT NULL,quantity_conflict INTEGER NOT NULL,PRIMARY KEY(accession,ordinal));
CREATE INDEX ballot_cusip ON ballot(cusip);CREATE INDEX ballot_isin ON ballot(isin);
CREATE TABLE vote_split(accession TEXT NOT NULL,ordinal INTEGER NOT NULL,split_ordinal INTEGER NOT NULL,raw_fields TEXT NOT NULL,PRIMARY KEY(accession,ordinal,split_ordinal),FOREIGN KEY(accession,ordinal) REFERENCES ballot(accession,ordinal));
CREATE TABLE legacy_witness(accession TEXT REFERENCES filing_scope(accession),table_name TEXT NOT NULL,columns_json TEXT NOT NULL,row_count INTEGER NOT NULL,row_sha256 TEXT NOT NULL,records_json TEXT NOT NULL,PRIMARY KEY(accession,table_name));
CREATE TABLE restatement_scope(predecessor TEXT REFERENCES filing_scope(accession),successor TEXT REFERENCES filing_scope(accession),mode TEXT,decision TEXT NOT NULL,review_json TEXT NOT NULL,admission INTEGER NOT NULL CHECK(admission=0),PRIMARY KEY(predecessor,successor));
CREATE TABLE ballot_field_delta(predecessor TEXT NOT NULL,successor TEXT NOT NULL,ordinal INTEGER NOT NULL,delta_json TEXT NOT NULL,PRIMARY KEY(predecessor,successor,ordinal),FOREIGN KEY(predecessor,successor) REFERENCES restatement_scope(predecessor,successor));''')
  for rec in source['records']:
   s,r=rec['source'],rec['ledger'];a=s['accession'];cik=s['cik'];p=int(cik)%64;assert s==arc[a] and r in ledger
   z=(run/'originals'/f'{a}.txt.gz').read_bytes();raw=gzip.decompress(z);assert h(z)==rec['gzip_sha256'] and h(raw)==s['sha256'] and len(raw)==s['raw_bytes']
   c,bs=read_documents(raw);period=datetime.datetime.strptime(one(c,'periodOfReport'),'%m/%d/%Y').date().isoformat();rt=one(c,'reportType');am=val(c,'amendmentType')
   assert (one(c,'cik'),one(c,'submissionType'),one(c,'liveTestFlag'))==(cik,s['form'],'LIVE')
   hdr=raw.split(b'<SEC-HEADER>',1)[1].split(b'</SEC-HEADER>',1)[0]
   for k,v in [('ACCESSION NUMBER',a),('CONFORMED SUBMISSION TYPE',s['form']),('CENTRAL INDEX KEY',cik),('CONFORMED PERIOD OF REPORT',period.replace('-','')),('FILED AS OF DATE',s['filing_date'].replace('-',''))]:assert re.findall(rb'(?im)^\s*'+k.encode()+rb':\s*([^\r\n]+)',hdr)==[v.encode()],(a,k)
   scope={'accession':a,'cik':cik,'period':period,'report_type':rt,'amendment_type':am[0] if am else None,'registrant_type':one(c,'registrantType'),'form':s['form'],'date':s['filing_date'],'filer_name':s['name'],'reporting_person':one(c,'reportingPerson'),'file_number':one(c,'fileNumber'),'lei':val(c,'leiNumber'),'explanation':val(c,'explanatoryNotes'),'explanatory_flag':val(c,'explanatoryChoice'),'signature':val(c,'txSignature'),'printed_signature':val(c,'txPrintedSignature'),'signature_date':val(c,'txAsOfDate'),'declared_series':val(c,'idOfSeries'),'xml_header_series':val(c,'seriesId'),'sgml_series':[v.decode().strip() for v in re.findall(rb'<SERIES-ID>\s*([^\r\n<]+)',hdr)],'manager_scope':review_cover(c),'source_sha256':s['sha256'],'source_url':s['source'],'held':r['disposition']=='ingestion_held','ledger_disposition':r['disposition'],'partition':p,'canonical_admissions':0,'annual_admissions':0}
   try:
    per,typ,amend,state,parsed=parser.parse(raw);strict_error=None;assert not scope['held'] and (per,typ,amend,state,len(parsed))==(r['report_period'],r['report_type'],r['amendment_type'],r['parse_state'],r['as_filed_proposals']) and len(parsed)==len(bs)
   except ValueError as e:
    strict_error=str(e);parsed=[];state=None;assert scope['held'] and strict_error in r['source_error'],(a,strict_error)
   scope.update(strict_error=strict_error,parse_state=state)
   ballot=[]
   for i,n in enumerate(bs,1):
    rawf=simple(n);sp=[simple(x) for x in n.iter() if local(x)=='voteRecord'];topics=val(n,'categoryType');series=val(n,'voteSeries');mgr=review_ballot(n,scope['manager_scope']);legacy=sorted(set(val(n,'voteManager')))
    if not scope['held']:
     x=parsed[i-1];assert (rawf,sorted(set(topics)),sorted(set(series)),legacy,sp)==(x[0],x[2],x[3],x[4],x[5]),(a,i)
    ballot.append({'raw':rawf,'splits':sp,'topics':topics,'series':series,'manager_literals':[x['literal'] for x in mgr['references']],'tree':tree(n),'conflict':conflict(rawf,sp),'legacy_manager':legacy})
   with ro(run/f'p{p:02}.sqlite') as d:
    assert d.execute('select accession from archive_inventory where filer_cik=?',(cik,)).fetchall() and {x[0] for x in d.execute('select accession from archive_inventory where filer_cik=?',(cik,))}=={x['accession'] for x in ledger if x['reporting_investor_id']=='cik:'+cik}=={x['source']['accession'] for x in source['records'] if x['source']['cik']==cik}
    recs={t:witness(d,t,a) for t in TABLES}; inv=recs['archive_inventory'][1];assert len(inv)==1 and inv[0][1:]==(cik,s['name'],s['form'],s['filing_date'],s['source'],s['status'],s['sha256'])
    assert not recs['annual_votes'][1] and not recs['vote_eligibility'][1]
    f=recs['filings'][1];er=recs['ingestion_errors'][1]
    if scope['held']:
     assert not f and len(er)==1 and strict_error in er[0][2] and all(not recs[t][1] for t in TABLES if t not in ('archive_inventory','ingestion_errors'))
    else:
     assert not er and len(f)==1 and f[0][:7]==(a,period,rt,scope['amendment_type'],s['sha256'],state,len(bs))
     props={i:json.loads(raw) for i,raw in d.execute('select ordinal,raw_fields from proposals where accession=?',(a,))};splits=collections.defaultdict(list); vv=collections.defaultdict(set)
     for i,k,v in d.execute('select ordinal,split_ordinal,raw_fields from vote_splits where accession=? order by ordinal,split_ordinal',(a,)):splits[i].append((k,json.loads(v)))
     for t,k in [('proposal_categories','category'),('proposal_series','series_id'),('proposal_managers','manager_reference')]:
      for i,v in d.execute(f'select ordinal,{k} from {t} where accession=?',(a,)):vv[t,i].add(v)
     assert len(props)==len(ballot)
     for i,b in enumerate(ballot,1):
      assert props[i]==b['raw'] and splits[i]==list(enumerate(b['splits'],1)) and vv['proposal_categories',i]==set(b['topics']) and vv['proposal_series',i]==set(b['series']) and vv['proposal_managers',i]==set(b['legacy_manager'])
     assert len(recs['proposal_vote_metrics'][1])==len(ballot) and len(recs['vote_split_classifications'][1])==sum(len(b['splits']) for b in ballot)
     scope['physical_metric_statuses']=dict(collections.Counter(x[2] for x in recs['proposal_vote_metrics'][1]))
     scope['physical_split_classifications']=dict(collections.Counter(x[3] for x in recs['vote_split_classifications'][1]))
   scope.update(rows=len(ballot),splits=sum(len(b['splits']) for b in ballot),numeric_conflicts=sum(b['conflict'] for b in ballot),manager_mismatch_rows=sum(set(b['manager_literals'])!=set(b['legacy_manager']) for b in ballot),physical_sql_exact=True,valid_cusip_count=len({b['raw']['cusip'] for b in ballot if parser.cusip_id(b['raw'].get('cusip'))}),series_counts=dict(collections.Counter(x for b in ballot for x in b['series'])),missing_series_rows=sum(not b['series'] for b in ballot),nvda_rows=sum(b['raw'].get('cusip')=='67066G104' for b in ballot),kdp_rows=sum(b['raw'].get('cusip')=='49271V100' for b in ballot),source_eligible_denominator_rows=0)
   scopes[a]=scope;xml[a]=(c,bs);rowdata[a]=ballot
   outdb.execute('insert into filing_scope values(?,?,?,?,?,?,?,0,0)',(a,cik,period,s['form'],s['sha256'],s['source'],j(scope)))
   for i,b in enumerate(ballot,1):
    outdb.execute('insert into ballot values(?,?,?,?,?,?,?,?,?,?)',(a,i,b['raw'].get('cusip'),b['raw'].get('isin'),j(b['raw']),j(b['tree']),j(b['topics']),j(b['series']),j(b['manager_literals']),b['conflict']))
    for k,sp in enumerate(b['splits'],1):outdb.execute('insert into vote_split values(?,?,?,?)',(a,i,k,j(sp)))
   for t,(columns,rs) in recs.items():
    v=j(rs);outdb.execute('insert into legacy_witness values(?,?,?,?,?,?)',(a,t,j(columns),len(rs),h(v.encode()),v));witness_count+=1
  for a,b,mode in [('0001193125-26-346142','0001193125-26-375078','explicit_sponsor_isin_addition'),('0001193125-26-362799','0001193125-26-364635','signatory_only'),('0002000324-26-003515','0002000324-26-004340','unsupported_series_scope_conflicted_source')]:
   x,y=scopes[a],scopes[b];c,br=xml[a];cc,ar=xml[b];roster=[v for v in scopes.values() if v['cik']==x['cik']];p=assess([a,b],roster,x,y,c,cc,br,ar,mode);diffs=[];counts=collections.Counter()
   for i,(s,t) in enumerate(zip(rowdata[a],rowdata[b]),1):
    fd={k:[s['raw'].get(k),t['raw'].get(k)] for k in sorted(s['raw'].keys()|t['raw'].keys()) if s['raw'].get(k)!=t['raw'].get(k)}
    if s['topics']!=t['topics']:fd['topics']=[s['topics'],t['topics']]
    if s['series']!=t['series'] and 'voteSeries' not in fd:fd['series']=[s['series'],t['series']]
    if s['splits']!=t['splits']:fd['splits']=[s['splits'],t['splits']]
    if s['manager_literals']!=t['manager_literals']:fd['manager_literals']=[s['manager_literals'],t['manager_literals']]
    counts.update(fd.keys())
    if fd:diffs.append((i,fd))
   p.update(source_rows_original=len(br),source_rows_successor=len(ar),source_numeric_conflicts_original=x['numeric_conflicts'],source_numeric_conflicts_successor=y['numeric_conflicts'],field_delta_counts=dict(counts),changed_ballot_ordinals=len(diffs),exact_split_ordinals=sum(s['splits']==t['splits'] for s,t in zip(rowdata[a],rowdata[b])),full_exact_ordinals=sum(s['tree']==t['tree'] for s,t in zip(rowdata[a],rowdata[b])),new_quarantined_successor_rows=len(ar),original_and_successor_retained=True)
   pairs.append(p);outdb.execute('insert into restatement_scope values(?,?,?,?,?,0)',(a,b,mode,p['decision'],j(p)))
   for i,fd in diffs:outdb.execute('insert into ballot_field_delta values(?,?,?,?)',(a,b,i,j(fd)))
 with ro(out) as d:
  assert d.execute('pragma integrity_check').fetchall()==[('ok',)] and not d.execute('pragma foreign_key_check').fetchall();tot={t:d.execute('select count(*) from '+t).fetchone()[0] for t in ('filing_scope','ballot','vote_split','legacy_witness','restatement_scope','ballot_field_delta')}
 assert witness_count==72
 result={'scope':'Exact physical p09/p25 source/SQL restatement-scope evidence, quarantine only; not annual or production admission','source_manifest_sha256':sha(run/'source_manifest.json'),'partitions':source['partitions'],'counts':tot,'scopes':list(scopes.values()),'pairs':pairs,'held_source_rows':sum(s['rows'] for s in scopes.values() if s['held']),'loaded_source_rows':sum(s['rows'] for s in scopes.values() if not s['held']),'quantity_conflicts':sum(s['numeric_conflicts'] for s in scopes.values()),'sqlite_sha256':sha(out),'sqlite_bytes':out.stat().st_size,'canonical_admissions':0,'annual_admissions':0}
 (run/'review.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('scopes','partitions')},indent=2))
if __name__=='__main__':main()
