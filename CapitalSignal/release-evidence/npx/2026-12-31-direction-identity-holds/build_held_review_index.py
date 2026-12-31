"""Reproducible standalone review index only; all rows held, no canonical identities/votes."""
import argparse,collections,decimal,gzip,hashlib,json,pathlib,sqlite3
def need(x,msg):
 if not x:raise ValueError(msg)
def pack(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()
def build(archive,dbpath):
 r=json.loads(archive.read_text());rows=r['rows'];need(len(rows)==461 and len({v['ordinal'] for v in rows})==461,'roster count')
 db=sqlite3.connect(dbpath);db.execute('pragma foreign_keys=ON')
 db.executescript("""
 CREATE TABLE source(accession TEXT PRIMARY KEY,raw_sha256 TEXT NOT NULL,source_url TEXT NOT NULL,form TEXT NOT NULL,period TEXT NOT NULL);
 CREATE TABLE held_row(accession TEXT NOT NULL REFERENCES source(accession),ordinal INTEGER NOT NULL,kind TEXT NOT NULL CHECK(kind IN ('direction','identifier')),issuer TEXT NOT NULL,reported_isin TEXT,reported_cusip TEXT,context_sha256 TEXT NOT NULL,content_sha256 TEXT NOT NULL,source_fields_json TEXT NOT NULL,source_splits_json TEXT NOT NULL,metric_status TEXT NOT NULL,reported_proposal_shares TEXT,trusted_voted TEXT,unresolved_quantity TEXT,old_context_count INTEGER NOT NULL,new_context_count INTEGER NOT NULL,exact_old_content_count INTEGER NOT NULL,context_disposition TEXT NOT NULL,canonical_security_id TEXT CHECK(canonical_security_id IS NULL),annual_admission INTEGER NOT NULL CHECK(annual_admission=0),eligible_shares TEXT CHECK(eligible_shares IS NULL),non_voted_shares TEXT CHECK(non_voted_shares IS NULL),PRIMARY KEY(accession,ordinal));
 CREATE TABLE original_context(accession TEXT NOT NULL,ordinal INTEGER NOT NULL,original_accession TEXT NOT NULL REFERENCES source(accession),original_ordinal INTEGER NOT NULL,context_sha256 TEXT NOT NULL,content_sha256 TEXT NOT NULL,source_fields_json TEXT NOT NULL,source_splits_json TEXT NOT NULL,PRIMARY KEY(accession,ordinal,original_accession,original_ordinal),FOREIGN KEY(accession,ordinal) REFERENCES held_row(accession,ordinal));
 CREATE TABLE literal_pair_counts(accession TEXT NOT NULL REFERENCES source(accession),reported_isin TEXT NOT NULL,literal_cusip TEXT NOT NULL CHECK(literal_cusip <> ''),source_count INTEGER NOT NULL CHECK(source_count>0),first_ordinal INTEGER NOT NULL,first_content_sha256 TEXT NOT NULL,PRIMARY KEY(accession,reported_isin,literal_cusip));
 CREATE INDEX held_by_issuer ON held_row(issuer,kind,ordinal);
 CREATE INDEX held_by_isin ON held_row(reported_isin,kind,ordinal);
 CREATE INDEX held_by_context ON held_row(context_sha256,ordinal);
 """)
 a=next(k for k,x in r['raw_proofs'].items() if x['cover']['fields']['submission_type']==['N-PX/A'])
 o=next(k for k,x in r['raw_proofs'].items() if x['cover']['fields']['submission_type']==['N-PX'])
 with db:
  for acc,x in r['raw_proofs'].items():
   db.execute('insert into source values(?,?,?,?,?)',(acc,x['raw_sha256'],x['source'],x['cover']['fields']['submission_type'][0],x['reporting_cycle_literal']))
  for v in rows:
   need(v['annual_admission'] is False and v['eligible_shares'] is None and v['non_voted_shares'] is None,'unsafe source flags')
   d=v['fields'];m=v['metrics'];kind='identifier' if 'identifier_hold' in v else 'direction';need(('identifier_hold' in v)!=('direction_holds' in v),'ambiguous hold kind')
   if kind=='identifier':need(v['security_id'] is None and not d.get('cusip'),'unexpected identity')
   if kind=='direction':need(m['trusted'] is None and m['status']=='unresolved_direction','direction wrongly trusted')
   db.execute('insert into held_row values('+','.join('?' for _ in range(22))+')',(a,v['ordinal'],kind,d['issuerName'],d.get('isin'),d.get('cusip'),v['context_sha256'],v['content_sha256'],pack(d).decode(),pack(v['splits']).decode(),m['status'],m['reported'],m['trusted'],m['unresolved'],v['original_context_count'],v['amendment_context_count'],v['exact_original_content_count'],v['context_disposition'],None,0,None,None))
   for x in v['original_context_candidates']:
    need(x['context_sha256']==v['context_sha256'],'context mismatch')
    db.execute('insert into original_context values(?,?,?,?,?,?,?,?)',(a,v['ordinal'],o,x['ordinal'],x['context_sha256'],x['content_sha256'],pack(x['fields']).decode(),pack(x['splits']).decode()))
  for acc,pairs in r['literal_pair_roster'].items():
   for i,cs in pairs.items():
    for c,x in cs.items():db.execute('insert into literal_pair_counts values(?,?,?,?,?,?)',(acc,i,c,x['count'],x['first_ordinal'],x['first_content_sha256']))
 db.close()
 return proof(dbpath)
def proof(path):
 db=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True);q=lambda s:db.execute(s).fetchall()
 integrity=q('pragma integrity_check')[0][0];fk=q('pragma foreign_key_check');need(integrity=='ok' and not fk,'SQL integrity')
 cnt=q('select kind,count(*) from held_row group by kind');need(cnt==[('direction',41),('identifier',420)],'hold census')
 need(q('select count(*) from held_row where canonical_security_id is not null or annual_admission<>0 or eligible_shares is not null or non_voted_shares is not null')==[(0,)],'admission leak')
 need(q('select count(*) from held_row h where old_context_count != (select count(*) from original_context c where c.accession=h.accession and c.ordinal=h.ordinal) or exact_old_content_count != (select count(*) from original_context c where c.accession=h.accession and c.ordinal=h.ordinal and c.content_sha256=h.content_sha256)')==[(0,)],'physical relation mismatch')
 perkind=q('select kind,context_disposition,exact_old_content_count,count(*) from held_row group by 1,2,3')
 pairs=q('select accession,sum(source_count),count(distinct reported_isin),sum(case when literal_cusip != "[ABSENT]" then source_count else 0 end) from literal_pair_counts group by accession')
 exact=q('select ordinal,unresolved_quantity from held_row where kind="direction" order by ordinal')
 result={'scope':'diagnostic local held review index, not annual or production','integrity':integrity,'foreign_key_errors':len(fk),'counts':{k:q('select count(*) from '+k)[0][0] for k in ('source','held_row','original_context','literal_pair_counts')},'by_kind':cnt,'context_counts':perkind,'literal_pair_counts':pairs,'unresolved_quantity_sum':str(sum(decimal.Decimal(x[1]) for x in exact)),'held_lookup_plan':q('explain query plan select ordinal from held_row where reported_isin="CA1363751027" and kind="identifier"'),'annual_admissions':0,'eligibility_rows':0,'verified_security_ids':0}
 db.close()
 with path.open('rb') as f:result.update(sqlite_sha256=hashlib.file_digest(f,'sha256').hexdigest(),sqlite_bytes=path.stat().st_size)
 return result
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('raw',type=pathlib.Path);p.add_argument('db',type=pathlib.Path);p.add_argument('receipt',type=pathlib.Path);a=p.parse_args()
 out=build(a.raw,a.db);a.receipt.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
