"""Re-open actual retained p35 SQL and both originals to produce pinned review evidence."""
import collections,gzip,hashlib,json,pathlib,sqlite3,sys
from whitespace_scope import narrow_review,PRE,SUC
from manager_scope import read_documents
P=pathlib.Path
PIN={'source_manifest.json':'9bbd8446f6f37b56035d7a88e67aa25b77a395cff4e9f073f547abc4a5e7d542','review.json':'820f94ff0699733200d4b91423ce453093555c10d23c2d201f3e865167438f9b','restatement-review.sqlite':'8c519bb2a215c192cfba36180569e10c63d43edc26efef0cd4b0b80b65a81afa','independent.json':'898cb3bd79e512fc3dc9fb678c309aa13c9bfc032b4c2456103d41951ef76f73','restatement_guard.py':'0285ebc942dbfd1aa91dc78e4956ce7a9eec8c24141d9469578c72b329579ce6','manager_scope.py':'68a38690c47217aeb38a0f7843763c6afd3096131fc9a07cb6b0c17c86f78548'}
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def h(b):return hashlib.sha256(b).hexdigest()
def j(x):return json.dumps(x,ensure_ascii=True,sort_keys=True,separators=(',',':'))
def ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def run(prior,ledgerpath):
 for f,d in PIN.items():assert sha(prior/f)==d,(f,sha(prior/f))
 manifest=json.loads((prior/'source_manifest.json').read_text());review=json.loads((prior/'review.json').read_text())
 pin=next(x for x in manifest['partitions'] if x['partition']==35)
 for f,k in [('p35.json','manifest_sha256'),('p35.sqlite.gz','gzip_sha256'),('p35.sqlite','database_sha256')]:assert sha(prior/f)==pin[k]
 assert sha(ledgerpath)==manifest['ledger_sha256'] and sha(prior/'archive_state.json.gz')==manifest['archive']['sha256']
 arc=json.load(gzip.open(prior/'archive_state.json.gz'));ledger=json.loads(ledgerpath.read_text());cik='0000803747'
 expected={PRE,SUC};assert expected=={a for a,r in arc.items() if r['cik']==cik and r['filing_date'].startswith('2026') and r['form'] in ('N-PX','N-PX/A')}=={r['accession'] for r in ledger if r['reporting_investor_id']=='cik:'+cik}
 records={r['source']['accession']:r for r in manifest['records']};scopes={r['accession']:r for r in review['scopes']}
 parsed={}
 for a in (PRE,SUC):
  s=records[a]['source'];p=prior/'originals'/f'{a}.txt.gz';assert sha(p)==records[a]['gzip_sha256'];r=gzip.decompress(p.read_bytes());assert h(r)==s['sha256'] and len(r)==s['raw_bytes'] and s==arc[a];parsed[a]=read_documents(r)
 with ro(prior/'p35.sqlite') as ph,ro(prior/'restatement-review.sqlite') as side:
  assert ph.execute('pragma quick_check').fetchall()==[('ok',)] and not ph.execute('pragma foreign_key_check').fetchall()
  assert side.execute('pragma quick_check').fetchall()==[('ok',)] and not side.execute('pragma foreign_key_check').fetchall()
  assert {r[0] for r in ph.execute('select accession from archive_inventory where filer_cik=?',(cik,))}==expected
  counts={};digests={}
  for a in (PRE,SUC):
   for tab,col in [('proposals','raw_fields'),('vote_splits','raw_fields')]:
    t2='ballot' if tab=='proposals' else 'vote_split';ks='ordinal' if tab=='proposals' else 'ordinal,split_ordinal';q=f'select {ks},{col} from {{}} where accession=? order by {ks}'
    x=ph.execute(q.format(tab),(a,)).fetchall();y=side.execute(q.format(t2),(a,)).fetchall()
    assert len(x)==len(y)==1005 and [(*z[:-1],json.loads(z[-1])) for z in x]==[(*z[:-1],json.loads(z[-1])) for z in y]
    counts[f'{a}:{tab}']=len(x);digests[f'{a}:{tab}']=h(j(x).encode())
   for tab in ('annual_votes','vote_eligibility','ingestion_errors'):assert ph.execute(f'select count(*) from {tab} where accession=?',(a,)).fetchone()==(0,)
   assert side.execute('select annual_admissions,canonical_admissions from filing_scope where accession=?',(a,)).fetchone()==(0,0)
  old,am=parsed[PRE],parsed[SUC]
  result=narrow_review(sorted(expected),[scopes[PRE],scopes[SUC]],scopes[PRE],scopes[SUC],old[0],am[0],old[1],am[1])
  assert result['review_decision']=='whole_roster_space_collapse_supported_REVIEW_ONLY',result
  actual=[{'ordinal':i,'original':d['voteDescription'][0],'successor':d['voteDescription'][1]} for i,v in side.execute('select ordinal,delta_json from ballot_field_delta where predecessor=? and successor=? order by ordinal',(PRE,SUC)) if 'voteDescription' in (d:=json.loads(v))]
  assert actual==result['exact_deltas']
  assert side.execute('select decision,admission from restatement_scope where successor=?',(SUC,)).fetchone()==('hold_for_restatement_scope',0)
  # Keep scope candidate separate from the actual immutable as-filed and annual views.
  result.update({'physical_partition':pin,'archive_git_blob':manifest['archive']['git_blob'],'ledger_sha256':manifest['ledger_sha256'],
     'source_pins':{a:{'url':records[a]['source']['source'],'raw_sha256':records[a]['source']['sha256'],'gzip_sha256':records[a]['gzip_sha256']} for a in (PRE,SUC)},
     'prior_artifact_pins':PIN,'exact_source_SQL_rows':counts,'exact_SQL_digests':digests,
     'legacy_hold_preserved':True,'candidate_successor_rows_NOT_ADMITTED':1005,'candidate_predecessor_rows_retained':1005,
     'literal_CUSIP_keys_not_security_coverage':ph.execute('select count(distinct security_id) from proposals where accession=?',(SUC,)).fetchone()[0],
     'eligible_denominators':0,'NVDA_source_rows':ph.execute("select count(*) from proposals where accession=? and security_id='cusip:67066G104'",(SUC,)).fetchone()[0],
     'KDP_source_rows':ph.execute("select count(*) from proposals where accession=? and security_id='cusip:49271V100'",(SUC,)).fetchone()[0]})
 return result
if __name__=='__main__':
 print(json.dumps(run(P(sys.argv[1]),P(sys.argv[2])),indent=2))
