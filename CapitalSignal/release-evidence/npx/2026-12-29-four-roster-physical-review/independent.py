"""Independent minidom literal row replay against physical immutable SQL and review witnesses.
No import of producer or parser. Optional physical root verifies every table witness."""
import collections,gzip,hashlib,json,pathlib,re,sqlite3,sys
from xml.dom import minidom,Node
P=pathlib.Path
def h(b):return hashlib.sha256(b).hexdigest()
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def j(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def children(n):return [x for x in n.childNodes if x.nodeType==Node.ELEMENT_NODE]
def text(n):return ''.join(x.data for x in n.childNodes if x.nodeType in (Node.TEXT_NODE,Node.CDATA_SECTION_NODE)).strip()
def vals(n,name):return [text(x) for x in n.getElementsByTagNameNS('*',name) if text(x)]
def direct(n):return {x.localName:text(x) for x in children(n) if not children(x)}
COLS={'proposals':'ordinal,raw_fields','vote_splits':'ordinal,split_ordinal,raw_fields','proposal_categories':'ordinal,category','proposal_series':'ordinal,series_id','proposal_managers':'ordinal,manager_reference','proposal_vote_metrics':'ordinal,status,reported_voted,reported_loaned,split_sum,classified_voted,unresolved_direction_shares,trusted_voted,explicit_no_vote','vote_split_classifications':'ordinal,split_ordinal,classification','vote_eligibility':'ordinal,eligible_shares','annual_votes':'ordinal','filings':'report_period,report_type,amendment_type,parse_state,raw_sha256,proposal_count','ingestion_errors':'error,attempts'}
def run(out,physical=None):
 if not __debug__:raise RuntimeError('assertions required')
 m=json.load((out/'source_manifest.json').open());receipt=json.load((out/'review.json').open());dbp=out/'review.sqlite'
 assert sha(dbp)==receipt['sqlite_sha256'] and sha(out/'source_manifest.json')==receipt['source_manifest_sha256']
 db=ro(dbp);assert db.execute('pragma integrity_check').fetchall()==[('ok',)] and not db.execute('pragma foreign_key_check').fetchall()
 assert db.execute('select count(*) from accession_scope where annual_admission!=0').fetchone()==(0,)
 assert db.execute('select count(*) from ballot_witness where eligible_shares is not null').fetchone()==(0,)
 dbs={p['partition']:ro(physical/p['relative_db_path']) for p in m['partitions']} if physical else {}
 totals=collections.Counter();cycles=collections.Counter();metrics=collections.Counter()
 for rec in m['records']:
  s,l=rec['source'],rec['ledger'];a=s['accession'];z=(out/'originals'/f'{a}.txt.gz').read_bytes();raw=gzip.decompress(z)
  assert h(z)==rec['gzip_sha256'] and h(raw)==s['sha256']==l['source_raw_sha256'] and len(raw)==s['raw_bytes']
  docs=re.findall(rb'<XML>\s*(.*?)</XML>',raw,re.S|re.I);assert len(docs) in (1,2) and not any(re.search(rb'<!DOCTYPE|<!ENTITY',x,re.I) for x in docs)
  roots=[minidom.parseString(b).documentElement for b in docs]
  c=roots[0];period=vals(c,'periodOfReport')[0];mo,day,yr=period.split('/');p=f'{yr}-{mo}-{day}'
  row=db.execute('select cik,report_period,source_sha256,source_url,evidence_json,annual_admission from accession_scope where accession=?',(a,)).fetchone()
  assert row[:4]==(s['cik'],p,s['sha256'],s['source']) and row[-1]==0
  sc=json.loads(row[4]);assert sc['report_type']==vals(c,'reportType')[0] and sc['form']==vals(c,'submissionType')[0]
  assert sc['amendment_fields']==vals(c,'isAmendment')+vals(c,'amendmentNo')+vals(c,'amendmentType')
  assert sc['cover_series']==vals(c,'idOfSeries') and sc['header_series']==vals(c,'seriesId') and sc['explanatory_notes']==vals(c,'explanatoryNotes')
  assert sc['manager_count']==vals(c,'otherIncludedManagersCount') and sc['cik']==vals(c,'cik')[0]
  expected={i:(hh,cusip,status,cl,opp) for i,hh,cusip,status,cl,opp in db.execute('select ordinal,source_row_sha256,cusip,metric_status,classifications_json,opposition_json from ballot_witness where accession=?',(a,))}
  ballots=roots[1].getElementsByTagNameNS('*','proxyTable') if len(roots)==2 else []
  seen=set();nested_counts=collections.Counter();missing_nested=0
  if physical:
   ph=dbs[int(s['cik'])%64]
   props={i:json.loads(v) for i,v in ph.execute('select ordinal,raw_fields from proposals where accession=?',(a,))}
   sp=collections.defaultdict(list)
   for i,k,v in ph.execute('select ordinal,split_ordinal,raw_fields from vote_splits where accession=? order by ordinal,split_ordinal',(a,)):sp[i].append((k,json.loads(v)))
   sq={i:status for i,status in ph.execute('select ordinal,status from proposal_vote_metrics where accession=?',(a,))}
  for i,n in enumerate(ballots,1):
   f=direct(n);splits=[direct(x) for x in n.getElementsByTagNameNS('*','voteRecord')];topics=vals(n,'categoryType');series=vals(n,'voteSeries');mgrs=vals(n,'voteManager');nested=vals(n,'otherManager')
   if f.get('issuerName','').upper() in ('NONE','0','N/A','') and f.get('voteDescription','').upper() in ('NONE','0','N/A',''):assert i not in expected;continue
   nested_counts.update(nested)
   if physical:
    legacy={r[0] for r in ph.execute('select manager_reference from proposal_managers where accession=? and ordinal=?',(a,i))} if nested else set()
    missing_nested+=int(bool(set(nested)-legacy))
   seen.add(i);hh,cusip,status,cl,opp=expected[i];assert hh==h(j([f,splits,topics,series,mgrs,nested]).encode()) and cusip==f.get('cusip')
   if physical:assert props[i]==f and sp[i]==list(enumerate(splits,1)) and sq[i]==status
   assert len(json.loads(cl))==len(splits) and len(json.loads(opp))==8
   totals['proposals']+=1;totals['splits']+=len(splits);cycles[p]+=1;metrics[status]+=1
   totals['nvda']+=int(cusip=='67066G104');totals['kdp']+=int(cusip=='49271V100')
  assert dict(nested_counts)==sc['nested_manager_refs']
  if physical:assert missing_nested==sc['legacy_sql_omitted_nested_manager_rows'];totals['omitted_nested_manager_rows']+=missing_nested
  assert seen==set(expected) and len(seen)==sc['proposals']==l['as_filed_proposals']
  if physical:assert seen==set(props)==set(sq)
  witnesses=db.execute('select table_name,row_count,sha256 from table_witness where accession=?',(a,)).fetchall();assert {x[0] for x in witnesses}==set(COLS)
  for table,count,digest in witnesses:
   if physical:
    col=COLS[table];rs=ph.execute(f'SELECT {col} FROM {table} WHERE accession=? ORDER BY {col}',(a,)).fetchall();assert len(rs)==count and h(j(rs).encode())==digest
   totals['table_hashes_checked' if physical else 'table_hashes_retained_not_replayed']+=1
  totals['accessions']+=1
  for r in roots:r.unlink()
 for b in dbs.values():b.close()
 assert totals['proposals']==13144 and totals['accessions']==15
 result={'physical_sql_reopened':bool(physical),'run_scope':'Independent DOM and SQLite, all raw ballots; not release','totals':dict(totals),'proposals_by_cycle':dict(cycles),'metric_status':dict(metrics),'review_sqlite_sha256':sha(dbp),'canonical_admission':0,'annual_admission':0}
 print(json.dumps(result,indent=2))
if __name__=='__main__':run(P(sys.argv[1]),P(sys.argv[2]) if len(sys.argv)>2 else None)
