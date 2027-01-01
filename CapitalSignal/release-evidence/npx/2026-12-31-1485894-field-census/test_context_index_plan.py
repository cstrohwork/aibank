#!/usr/bin/env python3
"""Index-plan/ambiguity regression: synthetic rows only, not source evidence."""
import sqlite3,hashlib,time
c=sqlite3.connect(':memory:')
c.executescript('CREATE TABLE ballot(accession TEXT,ordinal INT,context_sha BLOB,context BLOB,fields BLOB,content_sha256 BLOB,PRIMARY KEY(accession,ordinal)) WITHOUT ROWID;CREATE INDEX ballot_context ON ballot(accession,context_sha);')
sql="""SELECT l.ordinal,r.ordinal,l.context_sha,l.context,r.context,l.fields,r.fields,l.content_sha256,r.content_sha256
 FROM (SELECT context_sha FROM ballot WHERE accession=? AND context_sha IS NOT NULL GROUP BY context_sha HAVING count(*)=1) al
 CROSS JOIN ballot l INDEXED BY ballot_context ON l.accession=? AND l.context_sha=al.context_sha
 CROSS JOIN ballot r INDEXED BY ballot_context ON r.accession=? AND r.context_sha=al.context_sha
 WHERE (SELECT count(*) FROM ballot AS q INDEXED BY ballot_context WHERE q.accession=? AND q.context_sha=al.context_sha)=1
 ORDER BY l.context_sha"""
params=('a','a','b','b')
def key(i):return hashlib.sha256(str(i).encode()).digest()
def row(a,o,k):return(a,o,k,b'x',b'y',b'z')
with c:
 for a in ('a','b'):
  c.executemany('INSERT INTO ballot VALUES(?,?,?,?,?,?)',(row(a,i,key(i)) for i in range(1,100001)))
 c.executemany('INSERT INTO ballot VALUES(?,?,?,?,?,?)',[row('a',100001,key(1)),row('b',100001,key(2)),row('a',100002,None),row('b',100002,None),row('b',100003,key(999999))])
plan=[x[-1] for x in c.execute('EXPLAIN QUERY PLAN '+sql,params)]
assert any('SEARCH l USING INDEX ballot_context (accession=? AND context_sha=?)' in x for x in plan),plan
assert any('SEARCH r USING INDEX ballot_context (accession=? AND context_sha=?)' in x for x in plan),plan
start=time.monotonic();actual=c.execute(sql,params).fetchall();elapsed=time.monotonic()-start
assert len(actual)==99998 and {x[0] for x in actual}==set(range(3,100001)) and all(x[0]==x[1] for x in actual)
print('synthetic rows=200005 matched=99998 excluded shared duplicates=2 excluded nulls=2 amendment-only=1 seconds=%.3f'%elapsed)
print('\n'.join(plan))
