"""Independent DOM + read-only SQLite verification of correction overlay.
No imports from the producer or N-PX parser. Exact source paths and counts;
no promotion, no inferred identities. Optional original candidate DBs are
required for this physical run, not mere manifest references.
"""
import collections, datetime, gzip, hashlib, json, pathlib, re, sqlite3, sys
from xml.dom import minidom, Node

P=pathlib.Path
def h(b):return hashlib.sha256(b).hexdigest()
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def j(o):return json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def children(n):return [x for x in n.childNodes if x.nodeType==Node.ELEMENT_NODE]
def txt(n):return ''.join(x.data for x in n.childNodes if x.nodeType in (Node.TEXT_NODE,Node.CDATA_SECTION_NODE)).strip()
def path(n,*components):
 ns=n.namespaceURI;rs=[n]
 for c in components:rs=[y for x in rs for y in children(x) if y.namespaceURI==ns and y.localName==c]
 return rs
def one(n,*components):
 rs=path(n,*components)
 return txt(rs[0]) if len(rs)==1 and not children(rs[0]) and txt(rs[0]) else None
def fields(n):return {x.localName:txt(x) for x in children(n) if not children(x)}
def oldvals(n,name):return sorted(set(txt(x) for x in n.getElementsByTagNameNS('*',name) if txt(x)))
def date(s):
 for fmt in ('%m/%d/%Y','%Y-%m-%d','%Y%m%d'):
  try:return datetime.datetime.strptime(s,fmt).date().isoformat()
  except ValueError:pass
 raise ValueError(s)
def verify(root,prev,out):
 if not __debug__:raise RuntimeError('assertions required')
 m=json.loads((prev/'source_manifest.json').read_text());receipt=json.loads((out/'overlay-receipt.json').read_text())
 dp=out/'scope-overlay.sqlite';assert sha(dp)==receipt['sqlite_sha256'] and dp.stat().st_size==receipt['sqlite_bytes']
 db=ro(dp);assert db.execute('pragma integrity_check').fetchall()==[('ok',)] and not db.execute('pragma foreign_key_check').fetchall()
 assert db.execute('select count(*) from filing_scope where admitted!=0').fetchone()==(0,)
 assert db.execute('select count(*) from roster_gate where admitted!=0').fetchone()==(0,)
 ph={}
 for part in m['partitions']:
  pp=root/part['relative_db_path'];assert sha(pp)==part['database_sha256'];ph[part['partition']]=ro(pp)
 counts=collections.Counter();known_accessions=set();notice=collections.defaultdict(set);ballot_series=[];cycles=collections.Counter();metrics=collections.Counter()
 for record in m['records']:
  s,l=record['source'],record['ledger'];a=s['accession'];cik=s['cik'];known_accessions.add(a)
  orig=prev/'originals'/(a+'.txt.gz');z=orig.read_bytes();raw=gzip.decompress(z)
  assert h(z)==record['gzip_sha256'] and len(z)==record['gzip_bytes'] and h(raw)==s['sha256']==l['source_raw_sha256'] and len(raw)==s['raw_bytes']
  head=raw.split(b'<SEC-HEADER>',1)[1].split(b'</SEC-HEADER>',1)[0]
  docs=re.findall(rb'<XML>\s*(.*?)</XML>',raw,re.S|re.I);assert len(docs) in (1,2) and not any(re.search(rb'<!DOCTYPE|<!ENTITY',x,re.I) for x in docs)
  roots=[minidom.parseString(x).documentElement for x in docs];cover=roots[0]
  hpath=('headerData','filerInfo');cp=('formData','coverPage');sp=('formData','summaryPage')
  period=date(one(cover,*hpath,'periodOfReport'));kind=one(cover,*cp,'reportInfo','reportType')
  assert (one(cover,*hpath,'filer','issuerCredentials','cik'),one(cover,'headerData','submissionType'),period,kind)==(cik,s['form'],l['report_period'],l['report_type'])
  f=db.execute('select cik,form,report_period,report_type,raw_sha256,source_url,proposal_count,cover_json,admitted from filing_scope where accession=?',(a,)).fetchone()
  assert f[:7]==(cik,s['form'],period,kind,s['sha256'],s['source'],l['as_filed_proposals']) and f[-1]==0
  cv=json.loads(f[7]);assert cv['reporting_lei']==one(cover,*cp,'leiNumber') and cv['reporting_person']==one(cover,*cp,'reportingPerson','name') and cv['file_number']==one(cover,*cp,'fileNumber')
  assert cv['amendment_fields']==[one(cover,*cp,'amendmentInfo',k) for k in ('isAmendment','amendmentNo','amendmentType')]
  declarations=[]
  for i,d in enumerate(path(cover,*sp,'otherManagers2','investmentManagers'),1):
   declarations.append((i,one(d,'serialNo'),[[x.localName,txt(x)] for x in children(d) if not children(x)]))
  actual=[(i,t,json.loads(fj)) for i,t,fj in db.execute('select declaration_ordinal,serial,fields_json from manager_declaration where accession=? order by declaration_ordinal',(a,))]
  assert actual==declarations;counts['manager_declaration']+=len(actual)
  serials=collections.Counter(t for _,t,_ in declarations)
  series_decls={
   'header_xml':[one(x,'seriesId') or '' for x in path(cover,'headerData','seriesClass','reportSeriesClass','rptSeriesClassInfo')],
   'cover_xml':[txt(x) for x in path(cover,'formData','seriesPage','seriesDetails','seriesReports','idOfSeries')],
   'header_sgml':[x.decode().strip() for x in re.findall(rb'<SERIES-ID>\s*([^\r\n<]+)',head)]}
  for loc,ts in series_decls.items():
   actual=db.execute('select declaration_ordinal,series_id from series_declaration where accession=? and location=? order by declaration_ordinal',(a,loc)).fetchall()
   assert actual==list(enumerate(ts,1));counts['series_declaration']+=len(actual)
  if kind=='FUND NOTICE REPORT':notice[(cik,period)].update(series_decls['cover_xml'])
  p=ph[int(cik)%64]
  sql=p.execute('select ordinal,meeting_date,raw_fields from proposals where accession=? order by ordinal',(a,)).fetchall()
  props={i:(mt,json.loads(v)) for i,mt,v in sql}
  def bucket(query):
   b=collections.defaultdict(list)
   for i,*r in p.execute(query,(a,)):b[i].append(r)
   return b
  splits=bucket('select ordinal,split_ordinal,raw_fields from vote_splits where accession=? order by ordinal,split_ordinal')
  cats=bucket('select ordinal,category from proposal_categories where accession=? order by ordinal,category')
  series=bucket('select ordinal,series_id from proposal_series where accession=? order by ordinal,series_id')
  managers=bucket('select ordinal,manager_reference from proposal_managers where accession=? order by ordinal,manager_reference')
  met=dict(p.execute('select ordinal,status from proposal_vote_metrics where accession=?',(a,)))
  assert p.execute('select count(*) from annual_votes where accession=?',(a,)).fetchone()==(0,)
  assert p.execute('select count(*) from vote_eligibility where accession=?',(a,)).fetchone()==(0,)
  seen=set();co=0
  ballots=path(roots[1],'proxyTable') if len(roots)==2 else []
  for source_i,n in enumerate(ballots,1):
   f=fields(n)
   if f.get('issuerName','').upper() in ('NONE','0','N/A','') and f.get('voteDescription','').upper() in ('NONE','0','N/A',''):continue
   co+=1;seen.add(co)
   actual_splits=[fields(x) for x in n.getElementsByTagNameNS('*','voteRecord')]
   category=oldvals(n,'categoryType');oldseries=oldvals(n,'voteSeries');oldmgrs=oldvals(n,'voteManager');meeting=date(f['meetingDate'])
   assert props[co]==(meeting,f) and [(i,json.loads(v)) for i,v in splits[co]]==list(enumerate(actual_splits,1))
   assert [x[0] for x in cats[co]]==category and [x[0] for x in series[co]]==oldseries and [x[0] for x in managers[co]]==oldmgrs
   assert db.execute('select source_ordinal,row_sha256 from source_ballot where accession=? and ordinal=?',(a,co)).fetchone()==(source_i,h(j([f,meeting,category,oldseries,oldmgrs,actual_splits]).encode()))
   ts=[txt(x) for x in path(n,'voteSeries')]
   assert db.execute('select reference_ordinal,series_id from series_reference where accession=? and ordinal=? order by reference_ordinal',(a,co)).fetchall()==list(enumerate(ts,1))
   counts['series_reference']+=len(ts)
   if kind=='FUND VOTING REPORT':ballot_series.extend((cik,period,a,co,t) for t in ts)
   refs=[]
   for mgr in path(n,'voteManager'):
    if txt(mgr):refs.append(('voteManager',txt(mgr)))
    refs.extend(('voteManager/otherManagers/otherManager',txt(x)) for x in path(mgr,'otherManagers','otherManager'))
   expects=[]
   for i,(loc,t) in enumerate(refs,1):
    status='declared_in_this_accession' if re.fullmatch('[1-9][0-9]*',t) and serials[t]==1 else 'ambiguous_source_reference_association' if serials[t]>1 else 'unresolved_source_reference'
    expects.append((i,loc,t,status))
   assert db.execute('select reference_ordinal,xml_path,token,status from manager_reference where accession=? and ordinal=? order by reference_ordinal',(a,co)).fetchall()==expects
   counts['manager_reference']+=len(refs);counts['legacy_omitted_manager_rows']+=int(bool({t for _,t in refs}-set(oldmgrs)))
   if a=='0001438934-26-002348':assert refs==[('voteManager/otherManagers/otherManager','19')] and not oldmgrs
   counts['source_ballot']+=1;counts['vote_splits']+=len(actual_splits);metrics[met[co]]+=1;cycles[period]+=1
  assert seen==set(props)==set(met) and co==l['as_filed_proposals']
  counts['filing_scope']+=1
  for r in roots:r.unlink()
 overlaps={r for r in ballot_series if r[-1] in notice[(r[0],r[1])]}
 actual=set(db.execute('select cik,report_period,accession,ordinal,series_id from ballot_notice_overlap'))
 assert actual==overlaps and len(actual)==435 and {x[-1] for x in actual}=={'S000087591'}
 counts['ballot_notice_overlap']=len(actual)
 assert {x[0] for x in db.execute('select accession from filing_scope')}==known_accessions
 for c,expected,dj in db.execute('select cik,expected_accessions_json,decision_json from roster_gate'):
  assert set(json.loads(expected))=={r['source']['accession'] for r in m['records'] if r['source']['cik']==c}
  assert json.loads(dj)['decision']=='hold_scope' and json.loads(dj)['annual_admission']==0
  counts['roster_gate']+=1
 for t in receipt['counts']:assert counts[t]==receipt['counts'][t]==db.execute('select count(*) from '+t).fetchone()[0]
 assert counts['source_ballot']==13144 and counts['vote_splits']==13064 and counts['legacy_omitted_manager_rows']==11529
 assert dict(metrics)=={'reconciled':13054,'zero_voted':87,'unresolved_direction':3}
 for c in ph.values():c.close()
 result={'scope':'independent DOM + rehashed physical checkpoint + reopened SQLite correction overlay; no release','counts':dict(counts),'proposals_by_cycle':dict(cycles),'metric_status':dict(metrics),'sqlite_sha256':sha(dp),'source_manifest_sha256':sha(prev/'source_manifest.json'),'checkpoint_databases_rehashed':len(ph),'annual_admission':0,'canonical_admission':0}
 print(json.dumps(result,indent=2))
if __name__=='__main__':verify(*map(P,sys.argv[1:]))
