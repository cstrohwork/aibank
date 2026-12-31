"""Four retained originals, two related restatement families. Diagnostic only.

Physical raw-byte pin and independent literal header/cover proof precede a full
stream of XML source ballots. No canonical rows/admission or inferred linkage.
Local temporary SQL stores only diagnostic source ordinal/fingerprint and
counts; it is not the frozen voting candidate.
"""
import argparse,collections,datetime,decimal,gzip,hashlib,json,pathlib,re,sqlite3,sys,tarfile,tempfile,time,xml.etree.ElementTree as ET
from verify_retained_atom_roster import read_asset,sha,packed,need
from stream_archive_pins import select_json,verify
PAIRS=(('0000814679-26-000086','0000814679-26-000098'),('0001438934-26-002621','0001438934-26-002654'))
def tag(x):return x.rsplit('}',1)[-1]
def plain(n):return {tag(x.tag):(x.text or '').strip() for x in n if not list(x)}
def vals(n,k):return [(a.text or '').strip() for a in n.iter() if tag(a.tag)==k]
def tree(n):return [tag(n.tag),sorted(n.attrib.items()),(n.text or '').strip(),[tree(x) for x in n]]
def number(v):
 if not v or v.upper() in {'N/A','NA','NONE'}:return None
 try:
  d=decimal.Decimal(v)
  return d if d.is_finite() and d>=0 else None
 except decimal.InvalidOperation:return None
def row(n):
 d=plain(n);splits=[plain(x) for x in n.iter() if tag(x.tag)=='voteRecord']
 scope={'series':sorted(vals(n,'voteSeries')),'manager':sorted(vals(n,'voteManager'))}
 # Strict literal identity, not verified mapped security/series identity.
 key=[d.get(k) for k in ('issuerName','cusip','isin','figi','meetingDate','voteDescription','voteSource')]+[scope]
 total=number(d.get('sharesVoted'));amounts=[number(s.get('sharesVoted')) for s in splits]
 status='missing_or_invalid_total' if total is None else 'no_split' if not amounts else 'missing_or_invalid_split' if any(a is None for a in amounts) else 'exact_sum' if sum(amounts)==total else 'numeric_mismatch'
 return d,splits,scope,key,sha(packed(key)),sha(packed(tree(n))),status
def create_db(path):
 db=sqlite3.connect(path);db.execute('PRAGMA journal_mode=DELETE');db.execute('PRAGMA temp_store=FILE')
 db.executescript('CREATE TABLE row_evidence(accession TEXT,ordinal INTEGER,identity_sha TEXT,content_sha TEXT,series_sha TEXT,split_count INTEGER,status TEXT,PRIMARY KEY(accession,ordinal));CREATE INDEX row_identity ON row_evidence(accession,identity_sha,content_sha);')
 return db
def stream(source,record,db,scanner):
 a=record['accession'];counts=collections.Counter();directions=collections.Counter();series=collections.Counter();managers=collections.Counter();scopes=collections.Counter();summary_hash=hashlib.sha256();samples=[];header_count=cover_count=0;ordinal=0
 opening=re.compile(rb'<SEC-HEADER>|<XML>',re.I)
 s=scanner(source)
 with db:
  while (marker:=s.until(opening,required=False)) is not None:
   if marker==b'<SEC-HEADER>':
    header_count+=1;s.until(re.compile(rb'</SEC-HEADER>',re.I));continue
   with tempfile.TemporaryFile() as doc:
    tail=b'';started=False
    def sink(chunk):
     nonlocal tail,started
     need(not re.search(rb'<!DOCTYPE|<!ENTITY',tail+chunk,re.I),'unsafe XML');tail=(tail+chunk)[-16:]
     if not started:chunk=chunk.lstrip();started=bool(chunk)
     doc.write(chunk)
    s.until(re.compile(rb'</XML>',re.I),sink);doc.seek(0)
    stack=[];kind=None
    for event,n in ET.iterparse(doc,events=('start','end')):
     if event=='start':
      stack.append(n)
      if len(stack)==1:kind=tag(n.tag);cover_count+=int(kind=='edgarSubmission')
      continue
     if len(stack)==2 and kind=='proxyVoteTable':
      if tag(n.tag)=='proxyTable':
       ordinal+=1;d,sp,scope,key,ih,ch,status=row(n)
       sc=sha(packed(scope));counts[status]+=1;counts['splits']+=len(sp);scopes[sc]+=1
       series.update(scope['series']);managers.update(scope['manager']);directions.update((v.get('howVoted') or 'UNKNOWN').upper() for v in sp)
       db.execute('INSERT INTO row_evidence VALUES (?,?,?,?,?,?,?)',(a,ordinal,ih,ch,sc,len(sp),status))
       summary_hash.update(packed([ordinal,ih,ch,sc,len(sp),status])+b'\n')
       if status in ('numeric_mismatch','missing_or_invalid_total','missing_or_invalid_split') and len(samples)<8:
        samples.append({'source_ordinal':ordinal,'status':status,'identity_sha':ih,'row_sha':ch,'literal_parent':d.get('sharesVoted'),'literal_splits':[v.get('sharesVoted') for v in sp][:20]})
      stack[0].remove(n);n.clear()
     # Other XML allowed and discarded incrementally except cover.
     elif len(stack)==2 and kind!='edgarSubmission':stack[0].remove(n);n.clear()
     stack.pop()
  need(header_count==cover_count==1,'header or cover count')
  need(s.digest.hexdigest()==record['sha256'] and s.size==record['raw_bytes'],'full raw stream pin')
  need(ordinal==sum(v for k,v in counts.items() if k!='splits'),'raw ordinal counts')
 return {'accession':a,'source_url':record['source'],'raw_sha':record['sha256'],'bytes':record['raw_bytes'],'raw_ordinals':ordinal,'split_count':counts.pop('splits',0),'quantity_status':dict(counts),'direction_counts':dict(directions),'literal_series_reference_counts':dict(series),'literal_manager_reference_counts':dict(managers),'distinct_series_manager_sets':len(scopes),'ordinal_fingerprint_sha256':summary_hash.hexdigest(),'sample_held_quantities':samples,'annual_admission':False}
def multiset_compare(db,old,new):
 # Compare exact identity and complete source-field fingerprints as multisets.
 # No automatic one-to-one pairing for duplicate identity groups.
 def query(col):
  return db.execute(f'''WITH o AS (SELECT {col} k,count(*) n FROM row_evidence WHERE accession=? GROUP BY {col}),
   a AS (SELECT {col} k,count(*) n FROM row_evidence WHERE accession=? GROUP BY {col}),
   j AS (SELECT o.k,o.n oldn,coalesce(a.n,0) newn FROM o LEFT JOIN a USING(k)
   UNION ALL SELECT a.k,0,a.n FROM a LEFT JOIN o USING(k) WHERE o.k IS NULL)
   SELECT count(*),coalesce(sum(min(oldn,newn)),0),coalesce(sum(max(0,oldn-newn)),0),coalesce(sum(max(0,newn-oldn)),0),
    coalesce(sum(oldn>1 OR newn>1),0),coalesce(sum(oldn=1 AND newn=1),0) FROM j''',(old,new)).fetchone()
 names=('union_keys','multiset_intersection','old_excess','new_excess','ambiguous_duplicate_keys','unique_pair_keys')
 return {'original':old,'restatement':new,'identity_multiset':dict(zip(names,query('identity_sha'))),'literal_content_multiset':dict(zip(names,query('content_sha'))),'series_manager_scope_multiset':dict(zip(names,query('series_sha'))),'annual_admission':False,'scope':'literal fingerprint counts; not adjudicated effective amendments'}
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--work',type=pathlib.Path,required=True);ap.add_argument('--archive',type=pathlib.Path,required=True);ap.add_argument('--parser',type=pathlib.Path,required=True);ap.add_argument('--db',type=pathlib.Path,required=True);args=ap.parse_args()
 p=args.work;sys.path.insert(0,str(args.parser));import npx_voting as n
 manifest=json.loads((p/'current.json').read_text());rows=json.loads((p/'rows.json').read_text());verify(args.archive,manifest['pins']['archive_state.json.gz']);archive,archive_count=select_json(args.archive,rows);print('archive stream keys',archive_count,flush=True)
 need(set(rows)==set(sum(PAIRS,())) and all(archive[k]==r for k,r in rows.items()),'pinned archive rows')
 assets=json.loads((p/'assets.json').read_text());proofs={}
 for a in assets:proofs.update(read_asset(p/'retained'/a['name'],a,[rows[k] for k in a['accessions']]))
 need(set(proofs)==set(rows) and all(v['raw_date_identity_and_cycle_match'] and v['cover']['state']=='metadata_exact' for v in proofs.values()),'literal raw identity/cover hold')
 for o,a in PAIRS:
  need(rows[o]['cik']==rows[a]['cik'] and proofs[o]['reporting_cycle_literal']==proofs[a]['reporting_cycle_literal']=='2026-06-30' and proofs[a]['cover']['fields']['amendment_type']==['RESTATEMENT'],'not pinned candidate family')
 db=create_db(args.db);summary={}
 for k,r in rows.items():
  start=time.monotonic();url=r['release_asset_url'];path=p/'retained'/url.split('/')[-1]
  with tarfile.open(path,'r:') as tar,gzip.GzipFile(fileobj=tar.extractfile(r['raw_file'])) as raw:
   summary[k]=stream(raw,r,db,n.SubmissionScanner)
  summary[k]['seconds']=round(time.monotonic()-start,3)
  need(db.execute('SELECT count(*) FROM row_evidence WHERE accession=?',(k,)).fetchone()[0]==summary[k]['raw_ordinals'],'readback rows')
  (p/'evidence'/'partial-stream-receipt.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
  print(k,summary[k]['raw_ordinals'],summary[k]['split_count'],summary[k]['quantity_status'],summary[k]['seconds'],flush=True)
 pairs=[multiset_compare(db,*pair) for pair in PAIRS];need(db.execute('PRAGMA integrity_check').fetchone()[0]=='ok','diagnostic SQL integrity')
 db.close()
 with sqlite3.connect('file:'+str(args.db.resolve())+'?mode=ro',uri=True) as reader:
  rebuilt=[multiset_compare(reader,*pair) for pair in PAIRS];need(rebuilt==pairs,'independent SQL readback')
  count=reader.execute('SELECT count(*) FROM row_evidence').fetchone()[0];need(count==sum(s['raw_ordinals'] for s in summary.values()),'total diagnostic readback')
  need(reader.execute('PRAGMA integrity_check').fetchone()[0]=='ok','readback integrity')
 receipt={'source_pins':manifest['pins'],'source_main':manifest['main_commit'],'raw_proofs':proofs,'source_summary':summary,'family_comparisons':pairs,'diagnostic_sql_rows':count,'sqlite_integrity':'ok','sqlite_bytes':args.db.stat().st_size,'sql_sha256':hashlib.file_digest(args.db.open('rb'),'sha256').hexdigest(),'scope':'four retained public originals, two candidate restatements, diagnostic only. No canonical/annual/admission changes.','calendar_close_accepted':False,'annual_admission':False,'production_writes':False}
 (p/'evidence'/'large-family-audit.json').write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n')
 print(json.dumps(pairs,indent=2))
if __name__=='__main__':main()
