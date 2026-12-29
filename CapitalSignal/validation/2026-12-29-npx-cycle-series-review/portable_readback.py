"""Validate the actual owner-private capsule without relying on producer state."""
import collections,gzip,hashlib,json,pathlib,re,sqlite3,sys,zipfile,xml.etree.ElementTree as ET
P=pathlib.Path; zpath=P(sys.argv[1]); target=P(sys.argv[2]);assert __debug__ and not target.exists();target.mkdir(parents=True)
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
with zipfile.ZipFile(zpath) as z:
 manifest=json.loads(z.read('member-manifest.json')); assert z.testzip() is None and set(z.namelist())==set(manifest)|{'member-manifest.json'} and len(z.namelist())==len(set(z.namelist()))
 for n,m in manifest.items():
  assert not n.startswith('/') and '..' not in P(n).parts and z.getinfo(n).file_size==m['bytes']; b=z.read(n);assert sha(b)==m['sha256']; dest=target/n;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(b)
root=target/'npx-run';run=root/'run30'; cov=json.loads((run/'coverage.json').read_bytes());ser=json.loads((run/'series-review.json').read_bytes());sql=json.loads((run/'series-evidence.json').read_bytes());src=json.loads((run/'series_manifest.json').read_bytes());assert digest(run/'coverage.sqlite')==cov['sqlite_sha256'] and digest(run/'series-evidence.sqlite')==sql['sqlite_sha256']
for f in ['coverage.sqlite','series-evidence.sqlite']:
 with sqlite3.connect((run/f).resolve().as_uri()+'?mode=ro&immutable=1',uri=True) as db:
  assert db.execute('pragma integrity_check').fetchall()==[('ok',)] and not db.execute('pragma foreign_key_check').fetchall()
with sqlite3.connect((run/'coverage.sqlite').resolve().as_uri()+'?mode=ro&immutable=1',uri=True) as db:
 assert db.execute('select count(*),sum(loaded),sum(as_filed),sum(annual_gated),sum(new_admission) from filing_coverage').fetchone()==(12310,11887,20762267,8056120,0)
 assert db.execute("select count(*),sum(review_rows),sum(review_splits),sum(strict_rejected) from filing_coverage where disposition='ingestion_held'").fetchone()==(419,4452732,4713877,100713)
# Verify each raw document in the private capsule, separately comparing exact source XML
# to actual portable SQL evidence rows; no invocation of producer/parser.
n=0;sp=0;categories=0;series=0; managers=0
with sqlite3.connect((run/'series-evidence.sqlite').resolve().as_uri()+'?mode=ro&immutable=1',uri=True) as db:
 for v in src['records']:
  a=v['accession'];x=v['source'];p=run/'originals'/(a+'.txt.gz');b=p.read_bytes();raw=gzip.decompress(b);assert sha(b)==v['gzip_sha256'] and sha(raw)==x['sha256'] and len(raw)==x['raw_bytes']
  docs=[ET.fromstring(e) for e in re.findall(rb'<XML>\s*(.*?)</XML>',raw,re.S|re.I)];cover=docs[0];strip=lambda t:t.split('}')[-1]
  # Source filing scope and exact series page declarations are independently reconstructed.
  ids=[e.text.strip() for e in cover.iter() if strip(e.tag)=='idOfSeries'];row=db.execute('select source_sha256,source_series_json,admission from scope where accession=?',(a,)).fetchone();assert row==(x['sha256'],json.dumps(ids),0)
  pfields=dict(db.execute('select ordinal,raw_fields from evidence_proposals where accession=?',(a,)));sfields=collections.defaultdict(list)
  for i,j,r in db.execute('select ordinal,split_ordinal,raw_fields from evidence_vote_splits where accession=? order by ordinal,split_ordinal',(a,)):sfields[i].append((j,json.loads(r)))
  sets=[]
  for table,col in [('proposal_categories','category'),('proposal_series','series_id'),('proposal_managers','manager_reference')]:
   q=collections.defaultdict(set)
   for i,t in db.execute(f'select ordinal,{col} from evidence_{table} where accession=?',(a,)):q[i].add(t)
   sets.append(q)
  rows=[] if len(docs)==1 else [e for e in docs[1].iter() if strip(e.tag)=='proxyTable'];assert len(rows)==len(pfields)==v['ledger']['as_filed_proposals']
  def direct(e):return {strip(q.tag):(q.text or '').strip() for q in e if len(q)==0}
  for i,e in enumerate(rows,1):
   d=direct(e);q=[direct(r) for r in e.iter() if strip(r.tag)=='voteRecord'];assert d==json.loads(pfields[i]);assert sfields[i]==list(enumerate(q,1));n+=1;sp+=len(q)
   for j,tag in enumerate(('categoryType','voteSeries','voteManager')):assert sets[j][i]=={r.text.strip() for r in e.iter() if strip(r.tag)==tag and r.text and r.text.strip()}
   categories+=len(sets[0][i]);series+=len(sets[1][i]);managers+=len(sets[2][i])
 for v in sql['accession_table_pins']:
  t=v['table'];q=','.join('"'+x[1]+'"' for x in db.execute(f'pragma table_info(evidence_{t})'));h=hashlib.sha256();count=0
  for row in db.execute(f'select {q} from evidence_{t} where accession=? order by {q}',(v['accession'],)):h.update(json.dumps(row,ensure_ascii=True,separators=(',',':')).encode()+b'\n');count+=1
  assert (count,h.hexdigest())==(v['rows'],v['sha256'])
 assert (n,sp,categories,series,managers)==(69511,67720,70383,65593,0)
 assert db.execute('select count(*),sum(admission) from scope').fetchone()==(26,0)
 assert not db.execute("select 1 from sqlite_master where name in ('annual_votes','proposals','filings')").fetchone()
result={'capsule_sha256':digest(zpath),'capsule_bytes':zpath.stat().st_size,'members':len(manifest)+1,'all_member_hashes_crc_pass':True,'coverage_sql_sha256':cov['sqlite_sha256'],'series_sql_sha256':sql['sqlite_sha256'],'raw_originals':len(src['records']),'exact_portable_proposals':n,'exact_portable_splits':sp,'exact_portable_topics':categories,'exact_portable_series':series,'exact_portable_managers':managers,'accession_table_row_hash_rechecks':len(sql['accession_table_pins']),'integrity_fk':'pass','admission':0}
print(json.dumps(result,indent=2))
