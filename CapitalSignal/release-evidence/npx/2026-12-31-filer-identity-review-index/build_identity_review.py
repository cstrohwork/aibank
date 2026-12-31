"""Immutable, isolated N-PX review projection; NOT canonical security or annual votes.
Replays only r84 physical held SQLite and r85/r86 exact retained-source receipts.
No source acquisition, release candidate, shared writes or live serving."""
import argparse,collections,hashlib,json,pathlib,re,sqlite3,sys,urllib.parse,time
def require(ok,msg):
 if not ok:raise ValueError(msg)
def sha(path):
 with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def ro(path):return sqlite3.connect(path.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def as_json(x):return json.dumps(x,sort_keys=True,separators=(',',':'))
PINS={'held':'27e4853da7c4c09b20eeb0856a5a2b69766c320a3b94398a96561f6e22569f6e','r85':'81a287cd3f6d3b8049deb8b8173c7ee6f31da0c52877af62f201601e510afb0b','r86':'331a25cc7ac2935e6d3276c14c821804a5f01b36a0abbd1f49dcdb7b6b5086d2'}
SCHEMA="""
PRAGMA foreign_keys=ON;
CREATE TABLE receipt(input TEXT PRIMARY KEY, sha256 TEXT NOT NULL CHECK(length(sha256)=64));
CREATE TABLE source(accession TEXT PRIMARY KEY, filer_cik TEXT NOT NULL, form TEXT NOT NULL CHECK(form IN('N-PX','N-PX/A')), filed_date TEXT NOT NULL, cycle TEXT NOT NULL, raw_sha256 TEXT NOT NULL CHECK(length(raw_sha256)=64), source_url TEXT NOT NULL, tar_sha256 TEXT NOT NULL CHECK(length(tar_sha256)=64), cover_sha256 TEXT NOT NULL CHECK(length(cover_sha256)=64), asset_id INTEGER NOT NULL, source_proposals INTEGER NOT NULL CHECK(source_proposals>0), receipt_input TEXT NOT NULL REFERENCES receipt(input));
CREATE TABLE target(isin TEXT PRIMARY KEY CHECK(length(isin)=12), nested_token TEXT NOT NULL CHECK(nested_token=substr(isin,3,9)), expected_held INTEGER NOT NULL CHECK(expected_held>0), security_mapping TEXT CHECK(security_mapping IS NULL), annual_admission INTEGER NOT NULL CHECK(annual_admission=0), UNIQUE(isin,nested_token));
CREATE TABLE held_ref(accession TEXT NOT NULL, ordinal INTEGER NOT NULL CHECK(ordinal>0), kind TEXT NOT NULL CHECK(kind IN('identifier','direction')), target_isin TEXT REFERENCES target(isin), reported_isin TEXT, reported_cusip TEXT, issuer TEXT NOT NULL, content_sha256 TEXT NOT NULL CHECK(length(content_sha256)=64), context_sha256 TEXT NOT NULL CHECK(length(context_sha256)=64), status TEXT NOT NULL, original_source_sha256 TEXT NOT NULL CHECK(length(original_source_sha256)=64), canonical_security_id TEXT CHECK(canonical_security_id IS NULL), annual_admission INTEGER NOT NULL CHECK(annual_admission=0), eligible_shares TEXT CHECK(eligible_shares IS NULL), non_voted_shares TEXT CHECK(non_voted_shares IS NULL), CHECK((kind='identifier' AND target_isin IS NOT NULL AND reported_isin=target_isin AND reported_cusip IS NULL) OR (kind='direction' AND target_isin IS NULL)),PRIMARY KEY(accession,ordinal));
CREATE TABLE observation(target_isin TEXT NOT NULL REFERENCES target(isin), nested_token TEXT NOT NULL, accession TEXT NOT NULL REFERENCES source(accession), ordinal INTEGER NOT NULL CHECK(ordinal>0), reported_isin TEXT, reported_cusip TEXT, reported_issuer TEXT, content_sha256 TEXT NOT NULL CHECK(length(content_sha256)=64), disposition TEXT NOT NULL CHECK(disposition IN('exact_literal_pair','literal_discordance','partial_literal')), receipt_input TEXT NOT NULL REFERENCES receipt(input), canonical_mapping TEXT CHECK(canonical_mapping IS NULL), annual_admission INTEGER NOT NULL CHECK(annual_admission=0), FOREIGN KEY(target_isin,nested_token) REFERENCES target(isin,nested_token), PRIMARY KEY(target_isin,accession,ordinal), CHECK(CASE WHEN reported_isin=target_isin AND reported_cusip=nested_token THEN disposition='exact_literal_pair' WHEN (reported_isin=target_isin AND coalesce(reported_cusip,'') NOT IN('',nested_token)) OR (reported_cusip=nested_token AND coalesce(reported_isin,'') NOT IN('',target_isin)) THEN disposition='literal_discordance' WHEN reported_isin=target_isin OR reported_cusip=nested_token THEN disposition='partial_literal' ELSE 0 END));
CREATE INDEX obs_target_disposition ON observation(target_isin,disposition,accession,ordinal);
CREATE INDEX obs_issuer_label ON observation(reported_issuer COLLATE NOCASE,target_isin,accession,ordinal);
CREATE INDEX obs_source_target ON observation(accession,target_isin,ordinal);
CREATE INDEX obs_discordance ON observation(disposition,target_isin,accession,ordinal);
CREATE INDEX held_target ON held_ref(target_isin,accession,ordinal);
CREATE INDEX source_filer_cycle ON source(filer_cik,cycle,accession);
CREATE VIEW review_target_summary AS SELECT t.isin,t.nested_token,t.expected_held,(SELECT count(*) FROM held_ref h WHERE h.target_isin=t.isin) held_count,(SELECT count(*) FROM observation o WHERE o.target_isin=t.isin AND o.disposition='exact_literal_pair') literal_pair_count,(SELECT count(DISTINCT s.filer_cik) FROM observation o JOIN source s USING(accession) WHERE o.target_isin=t.isin AND o.disposition='exact_literal_pair') literal_pair_filer_ciks,(SELECT count(*) FROM observation o WHERE o.target_isin=t.isin AND o.disposition='literal_discordance') conflicts,NULL AS canonical_security_id,0 AS annual_admission FROM target t;
CREATE VIEW review_conflicts AS SELECT o.target_isin,o.nested_token,o.reported_isin,o.reported_cusip,o.reported_issuer,o.accession,o.ordinal,o.content_sha256,s.raw_sha256,s.source_url,s.filer_cik,s.form,s.filed_date,s.cycle,NULL AS canonical_security_id,0 AS annual_admission FROM observation o JOIN source s USING(accession) WHERE disposition='literal_discordance';
"""
def build(held,r85,r86,out):
 for k,p in [('held',held),('r85',r85),('r86',r86)]:require(sha(p)==PINS[k],k+' digest pin')
 require(not out.exists(),'refuse overwrite')
 d85=json.loads(r85.read_bytes());d86=json.loads(r86.read_bytes())
 require(d85['canonical_admissions']==d86['canonical_admissions']==d86['annual_admissions']==0,'source hold')
 targets={s['isin']:s['held_count'] for s in d85['target_summary']};require(len(targets)==24 and sum(targets.values())==420,'target roster')
 db=sqlite3.connect(out);db.executescript(SCHEMA)
 try:
  db.executemany('INSERT INTO receipt VALUES (?,?)',PINS.items())
  db.executemany('INSERT INTO target VALUES (?,?,?,NULL,0)',[(i,i[2:11],n) for i,n in sorted(targets.items())])
  old=ro(held);require(old.execute('PRAGMA integrity_check').fetchone()==('ok',) and not list(old.execute('PRAGMA foreign_key_check')),'old database integrity')
  prior_rows=list(old.execute('SELECT accession,ordinal,kind,reported_isin,reported_cusip,issuer,content_sha256,context_sha256,metric_status,raw_sha256,canonical_security_id,annual_admission,eligible_shares,non_voted_shares FROM held_row JOIN source USING(accession) ORDER BY accession,ordinal'))
  require(len(prior_rows)==461 and all(x[10:] == (None,0,None,None) for x in prior_rows),'held projection')
  for a,n,k,i,c,issuer,content,context,status,raw,*_ in prior_rows:
   db.execute('INSERT INTO held_ref VALUES (?,?,?,?,?,?,?,?,?,?,?,NULL,0,NULL,NULL)',(a,n,k,i if k=='identifier' else None,i,c,issuer,content,context,status,raw))
  old.close()
  for label,d,proofkey,countkey,obskey in [('r85',d85,'peer_source_proofs','source_proposal_counts','identity_observations'),('r86',d86,'typed_proofs','typed_counts','observations')]:
   for a,p in sorted(d[proofkey].items()):
    cik=p['header']['CENTRAL INDEX KEY'][0];form=p['header']['CONFORMED SUBMISSION TYPE'][0]
    u=urllib.parse.urlsplit(p['source']);require(u.scheme=='https' and u.netloc=='www.sec.gov' and u.path==f"/Archives/edgar/data/{int(cik)}/{a}.txt",'source literal URL')
    require(p['raw_date_identity_and_cycle_match'] and p['cover']['state']=='metadata_exact' and not p['cover']['notice_only_report_literal'],'source proof')
    db.execute('INSERT INTO source VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',(a,cik,form,p['literal_filed_date'],p['reporting_cycle_literal'],p['raw_sha256'],p['source'],p['tar_sha256'],p['cover']['cover_xml_sha256'],p['asset_id'],d[countkey][a],label))
   for i,obs in sorted(d[obskey].items()):
    nested=i[2:11]
    for o in sorted(obs,key=lambda x:(x['accession'],x['ordinal'])):
     a=o['accession'];p=d[proofkey][a];x=o['reported_isin'];c=o['reported_cusip']
     require(o['mapping'] is None and o['annual_admission'] is False and o['source']==p['source'] and o['raw_sha256']==p['raw_sha256'] and o['filer_cik']==p['header']['CENTRAL INDEX KEY'][0] and o['cycle']==p['reporting_cycle_literal'] and o['form']==p['header']['CONFORMED SUBMISSION TYPE'][0] and 0<o['ordinal']<=d[countkey][a],'source observation exact lineage')
     disposition='exact_literal_pair' if x==i and c==nested else 'literal_discordance' if (x==i and c not in (None,'',nested)) or (c==nested and x not in (None,'',i)) else 'partial_literal'
     db.execute('INSERT INTO observation VALUES (?,?,?,?,?,?,?,?,?,?,NULL,0)',(i,nested,a,o['ordinal'],x,c,o['reported_issuer'],o['content_sha256'],disposition,label))
  db.commit()
 except:
  db.rollback();db.close();out.unlink(missing_ok=True);raise
 db.close()
def verify(dbfile,held,r85,r86):
 for k,p in [('held',held),('r85',r85),('r86',r86)]:require(sha(p)==PINS[k],'input pin '+k)
 d=ro(dbfile);h=ro(held);require(d.execute('PRAGMA integrity_check').fetchone()==('ok',) and not list(d.execute('PRAGMA foreign_key_check')),'review integrity')
 require(dict(d.execute('SELECT input,sha256 FROM receipt'))==PINS,'exact input receipt')
 orig=list(h.execute('SELECT accession,ordinal,kind,reported_isin,reported_cusip,issuer,content_sha256,context_sha256,metric_status,raw_sha256 FROM held_row JOIN source USING(accession) ORDER BY accession,ordinal'))
 got=list(d.execute('SELECT accession,ordinal,kind,reported_isin,reported_cusip,issuer,content_sha256,context_sha256,status,original_source_sha256 FROM held_ref ORDER BY accession,ordinal'))
 require(got==orig and len(got)==461,'all held original projection exact')
 expected=[];sources={}
 for label,p,proofkey,countkey,obskey in [('r85',r85,'peer_source_proofs','source_proposal_counts','identity_observations'),('r86',r86,'typed_proofs','typed_counts','observations')]:
  j=json.loads(p.read_bytes())
  for a,z in j[proofkey].items():
   sources[a]=(a,z['header']['CENTRAL INDEX KEY'][0],z['header']['CONFORMED SUBMISSION TYPE'][0],z['literal_filed_date'],z['reporting_cycle_literal'],z['raw_sha256'],z['source'],z['tar_sha256'],z['cover']['cover_xml_sha256'],z['asset_id'],j[countkey][a],label)
  for i,obs in j[obskey].items():
   for o in obs:expected.append((i,o['accession'],o['ordinal'],o['reported_isin'],o['reported_cusip'],o['reported_issuer'],o['content_sha256'],label))
 actual=list(d.execute('SELECT target_isin,accession,ordinal,reported_isin,reported_cusip,reported_issuer,content_sha256,receipt_input FROM observation ORDER BY target_isin,accession,ordinal'))
 require(actual==sorted(expected,key=lambda x:x[:3]) and list(d.execute('SELECT * FROM source ORDER BY accession'))==[sources[a] for a in sorted(sources)],'complete peer observation and source equality')
 groups=list(d.execute('SELECT * FROM review_target_summary ORDER BY isin'));require(len(groups)==24 and sum(x[3] for x in groups)==420 and all(x[2]==x[3] and x[5]>=2 and x[7:] == (None,0) for x in groups),'held grouped counts')
 kinds=dict(d.execute('SELECT disposition,count(*) FROM observation GROUP BY disposition'));require(kinds=={'exact_literal_pair':2758,'literal_discordance':4,'partial_literal':17},'disposition census')
 conflicts=list(d.execute('SELECT target_isin,accession,ordinal,reported_isin,reported_cusip FROM review_conflicts ORDER BY accession,ordinal'))
 require(len(conflicts)==4 and sum(x[3] for x in groups if x[6])==38,'exact conflict count')
 require(d.execute('SELECT count(*) FROM held_ref WHERE annual_admission<>0 OR canonical_security_id IS NOT NULL OR eligible_shares IS NOT NULL OR non_voted_shares IS NOT NULL').fetchone()==(0,),'no admission/quantity inference')
 # Indexed, bounded review-only routes. No current security ownership or risk score.
 qs=[("target","SELECT accession,ordinal,disposition FROM observation INDEXED BY obs_target_disposition WHERE target_isin=? AND disposition=? ORDER BY accession,ordinal LIMIT 100",('CA8911605092','exact_literal_pair')),("filer","SELECT o.target_isin,o.ordinal FROM source s INDEXED BY source_filer_cycle CROSS JOIN observation o INDEXED BY obs_source_target ON o.accession=s.accession WHERE s.filer_cik=? AND s.cycle=? ORDER BY o.target_isin,o.ordinal LIMIT 100",('0001091439','2026-06-30')),("discordance","SELECT target_isin,accession,ordinal FROM review_conflicts ORDER BY target_isin,accession,ordinal LIMIT 100",())]
 queries={}
 for name,q,args in qs:
  plan=[x[3] for x in d.execute('EXPLAIN QUERY PLAN '+q,args)];t=time.monotonic();rows=d.execute(q,args).fetchall();queries[name]={'rows':len(rows),'plan':plan,'local_ms':round((time.monotonic()-t)*1000,3),'rows_sha256':hashlib.sha256(as_json(rows).encode()).hexdigest()}
 require('obs_target_disposition' in ' '.join(queries['target']['plan']) and 'source_filer_cycle' in ' '.join(queries['filer']['plan']) and 'obs_source_target' in ' '.join(queries['filer']['plan']) and 'obs_discordance' in ' '.join(queries['discordance']['plan']),'review query index')
 h.close();d.close()
 return {'physical_bytes':dbfile.stat().st_size,'sha256':sha(dbfile),'held_projection':len(got),'held_identifier':420,'held_direction':41,'peer_sources':len(sources),'peer_observations':len(actual),'class_counts':kinds,'target_isins':len(groups),'conflict_target_held_rows':38,'conflict_exact_ordinals':conflicts,'canonical_admissions':0,'annual_admissions':0,'queries':queries}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('held',type=pathlib.Path);p.add_argument('r85',type=pathlib.Path);p.add_argument('r86',type=pathlib.Path);p.add_argument('db',type=pathlib.Path);p.add_argument('--verify-only',action='store_true');a=p.parse_args()
 if not a.verify_only:build(a.held,a.r85,a.r86,a.db)
 print(json.dumps(verify(a.db,a.held,a.r85,a.r86),indent=2,sort_keys=True))
