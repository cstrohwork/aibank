"""Review-only exact selected legacy SQL table evidence extract, not a candidate or serving schema."""
import collections,hashlib,json,pathlib,sqlite3
P=pathlib.Path;root=P('npx-run');run=root/'run30';out=run/'series-evidence.sqlite';assert not out.exists() and __debug__
T=('archive_inventory','filings','proposals','vote_splits','proposal_categories','proposal_series','proposal_managers','ingestion_errors','proposal_vote_metrics','vote_split_classifications','vote_eligibility')
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def canonical(row):return json.dumps(row,ensure_ascii=True,separators=(',',':')).encode()+b'\n'
def ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
j=json.load((run/'series-review.json').open());by=collections.defaultdict(list);r={}
for g in j['groups']:
 for s in g['source_scopes']:r[s['accession']]=(g,s);by[g['partition']].append(s['accession'])
with sqlite3.connect(out) as e:
 e.executescript('''PRAGMA foreign_keys=ON; CREATE TABLE scope(accession TEXT PRIMARY KEY,cik TEXT NOT NULL,partition INT NOT NULL,report_type TEXT NOT NULL,source_url TEXT NOT NULL,source_sha256 TEXT NOT NULL,decision TEXT NOT NULL,source_series_json TEXT NOT NULL,source_scope_json TEXT NOT NULL,admission INT NOT NULL CHECK(admission=0));CREATE INDEX scope_cik ON scope(cik,accession);''')
 e.executemany('insert into scope values(?,?,?,?,?,?,?,?,?,0)',[(a,s['cik'],g['partition'],s['report_type'],s['source_url'],s['raw_sha256'],g['review_decision']['decision'],json.dumps(s['series_page']),json.dumps(s,sort_keys=True)) for a,(g,s) in sorted(r.items())])
 pins={p['partition']:p for p in j['partitions']};checks={}
 for n,ids in sorted(by.items()):
  file=root/'run28'/f'p{n:02d}.sqlite';assert sha(file)==pins[n]['database_sha256']; db=ro(file)
  for table in T:
   cols=[x[1:3] for x in db.execute(f'pragma table_info({table})')];names=[c[0] for c in cols];q=','.join('"'+x+'"' for x in names);assert 'accession' in names
   if not e.execute('select 1 from sqlite_master where name=?',('evidence_'+table,)).fetchone():
    e.execute('create table evidence_'+table+'('+','.join('"'+n+'" '+t for n,t in cols)+', FOREIGN KEY(accession) REFERENCES scope(accession))');e.execute(f'create index evidence_{table}_accession ON evidence_{table}(accession)')
   for a in sorted(ids):
    rows=list(db.execute(f'select {q} from {table} where accession=? order by {q}',(a,)));e.executemany('insert into evidence_'+table+' values('+','.join('?' for _ in names)+')',rows)
    h=hashlib.sha256();[h.update(canonical(row)) for row in rows];checks[a,table]=(len(rows),h.hexdigest())
  db.close()
with ro(out) as e:
 assert e.execute('pragma integrity_check').fetchall()==[('ok',)] and not e.execute('pragma foreign_key_check').fetchall()
 for (a,t),(cnt,expected) in checks.items():
  q=','.join('"'+x[1]+'"' for x in e.execute(f'pragma table_info(evidence_{t})'));h=hashlib.sha256();n=0
  for row in e.execute(f'select {q} from evidence_{t} where accession=? order by {q}',(a,)):h.update(canonical(row));n+=1
  assert (n,h.hexdigest())==(cnt,expected)
 assert e.execute('select count(*) from evidence_proposals').fetchone()==(69511,)
 assert e.execute('select count(*) from evidence_vote_splits').fetchone()==(67720,)
 assert e.execute('select count(*) from scope where admission!=0').fetchone()==(0,)
 rec={'scope':'Actual selected SQL tables copied to non-serving evidence-only names; exact 26 accession roster, zero admission. No canonical or annual table or view.','sqlite_sha256':sha(out),'sqlite_bytes':out.stat().st_size,'accessions':len(r),'table_accession_hash_checks':len(checks),'tables':{t:e.execute('select count(*) from evidence_'+t).fetchone()[0] for t in T},'accession_table_pins':[{'accession':a,'table':t,'rows':n,'sha256':h} for (a,t),(n,h) in sorted(checks.items())],'integrity_fk':'pass','new_admissions':0};(run/'series-evidence.json').write_text(json.dumps(rec,indent=2)+'\n'); print({k:v for k,v in rec.items() if k!='accession_table_pins'})
