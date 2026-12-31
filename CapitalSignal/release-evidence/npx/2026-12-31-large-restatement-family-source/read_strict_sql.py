"""Read-only independent reopen of strict parser scratch databases; exact source/SQL count and digest check."""
import json,sqlite3,pathlib,sys,hashlib
p=pathlib.Path(sys.argv[1]); tmp=pathlib.Path(sys.argv[2]); audit=json.loads((p/'large-family-audit.json').read_text()); strict=json.loads((p/'strict-amendments.json').read_text()); results=[]
def need(x,m):
 if not x: raise ValueError(m)
for row in strict:
 a=row['accession']; f=tmp/(a+'.sqlite'); db=sqlite3.connect(f.resolve().as_uri()+'?mode=ro',uri=True)
 q=lambda sql,args=():db.execute(sql,args).fetchall()
 sha=hashlib.file_digest(f.open('rb'),'sha256').hexdigest()
 n=q('SELECT count(*),min(ordinal),max(ordinal) FROM proposals')[0]
 splits=q('SELECT count(*) FROM vote_splits')[0][0]
 need(sha==row['sqlite_sha256'] and n==(audit['source_summary'][a]['raw_ordinals'],1,audit['source_summary'][a]['raw_ordinals']) and splits==audit['source_summary'][a]['split_count'],'source SQL or hash mismatch')
 need(q('SELECT count(*) FROM annual_votes')[0][0]==0 and q('SELECT count(*) FROM vote_eligibility')[0][0]==0,'annual or eligibility inferred')
 source=q('SELECT DISTINCT source_url FROM as_filed_votes');need(source==[(audit['raw_proofs'][a]['source'],)],'source URL mismatch')
 result={'accession':a,'sha256':sha,'bytes':f.stat().st_size,'source_url':source[0][0],'proposals':n[0],'splits':splits,'integrity':q('PRAGMA integrity_check')[0][0],'foreign_key_errors':len(q('PRAGMA foreign_key_check')),'directions':q('SELECT s.how_voted,c.classification,count(*) FROM vote_splits s JOIN vote_split_classifications c USING(accession,ordinal,split_ordinal) GROUP BY 1,2'),'unresolved_split_examples':q("SELECT s.ordinal,s.split_ordinal,s.how_voted,s.shares_voted,p.issuer_name,p.description FROM vote_splits s JOIN vote_split_classifications c USING(accession,ordinal,split_ordinal) JOIN proposals p USING(accession,ordinal) WHERE c.classification='UNRESOLVED' ORDER BY s.ordinal,s.split_ordinal LIMIT 10"),'identifiers':q('SELECT status,count(*) FROM proposal_identifier_exceptions GROUP BY 1'),'issuer_probes':{t:q('SELECT count(*) FROM as_filed_votes WHERE security_id=?',('cusip:'+c,))[0][0] for t,c in [('NVDA','67066G104'),('KDP','49271V100')]},'annual_votes':0,'eligible_rows':0}
 need(result['integrity']=='ok' and not result['foreign_key_errors'],'integrity')
 results.append(result);db.close()
(p/'strict-sql-readback.json').write_text(json.dumps(results,indent=2)+'\n')
