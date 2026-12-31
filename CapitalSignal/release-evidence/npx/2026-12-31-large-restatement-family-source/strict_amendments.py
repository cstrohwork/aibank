"""Strict unchanged parser replay of the two large retained amendments in isolated SQLite databases."""
import pathlib,json,gzip,tarfile,sys,sqlite3,hashlib,time
p=pathlib.Path(sys.argv[1]); sys.path.insert(0,sys.argv[2]); import npx_voting as n
tmp=pathlib.Path(sys.argv[3])
r=json.loads((p/'rows.json').read_text())
out=[]
for a in ('0000814679-26-000098','0001438934-26-002654'):
 t=time.monotonic(); path=tmp/(a+'.sqlite'); db=n.open_db(path); n.inventory(db,[(a,r[a])])
 result={'accession':a,'scope':'isolated strict as-filed diagnostic, no candidate adoption','raw_sha256':r[a]['sha256']}
 try:
  with tarfile.open(p/'retained'/r[a]['release_asset_url'].split('/')[-1]) as tar, gzip.GzipFile(fileobj=tar.extractfile(r[a]['raw_file'])) as raw:
   n.ingest_stream(db,a,raw)
  result['state']='strict_ingest_pass'
 except Exception as e:
  result['state']='strict_ingest_held';result['error']=str(e)
 result['counts']={table:db.execute('SELECT count(*) FROM '+table).fetchone()[0] for table in ('archive_inventory','filings','proposals','vote_splits','proposal_vote_metrics','vote_eligibility','annual_votes')}
 result['metrics']=db.execute('SELECT status,count(*) FROM proposal_vote_metrics GROUP BY 1').fetchall()
 result['filings']=db.execute('SELECT * FROM filings').fetchall()
 result['integrity']=db.execute('PRAGMA integrity_check').fetchone()[0];result['foreign_key_errors']=len(db.execute('PRAGMA foreign_key_check').fetchall())
 db.close()
 with path.open('rb') as f: result['sqlite_sha256']=hashlib.file_digest(f,'sha256').hexdigest()
 result['sqlite_bytes']=path.stat().st_size; result['seconds']=round(time.monotonic()-t,2)
 out.append(result);(p/'evidence'/'strict-amendments.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(result),flush=True)
