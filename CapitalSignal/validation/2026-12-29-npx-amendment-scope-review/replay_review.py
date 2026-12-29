"""Independent XML-to-portable evidence replay; no producer/parser invocation."""
import collections,decimal,gzip,hashlib,json,pathlib,re,sqlite3,sys,xml.etree.ElementTree as E
P=pathlib.Path;root=P(sys.argv[1] if len(sys.argv)>1 else '.')/'npx-run';run=root/'run31'
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def name(e):return e.tag.split('}')[-1]
def leaf(e):return {name(q):(q.text or '').strip() for q in e if len(q)==0}
def qtree(e,without=False):
 return [e.tag,sorted([list(x) for x in e.attrib.items()]),(e.text or '').strip(),[qtree(c,without) for c in list(e) if not(without and name(c)=='voteSeries')]]
def values(e,tag):return [x.text.strip() for x in e.iter() if name(x)==tag and x.text and x.text.strip()]
def jsonline(row):return json.dumps(row,sort_keys=True,separators=(',',':'),ensure_ascii=True)+'\n'
src=json.load((run/'source_manifest.json').open());r=json.load((run/'review.json').open());arc=json.load(gzip.open(run/'archive_state.json.gz'))
assert __debug__ and digest(run/'amendment-evidence.sqlite')==r['sqlite_sha256'] and digest(run/'archive_state.json.gz')==src['archive']['sha256']==r['archive']['sha256']
assert len(arc)==197749 and sum(x['form'] in ('N-PX','N-PX/A') and x['filing_date'].startswith('2026-') for x in arc.values())==12280
ledger=json.load((root/'ledger.json').open());by=collections.defaultdict(set);tot=collections.Counter()
for rec in src['records']:by[rec['source']['cik']].add(rec['accession'])
for c,ids in by.items():assert ids=={a for a,x in arc.items() if x['cik']==c and x['form'] in ('N-PX','N-PX/A') and x['filing_date'].startswith('2026-')}=={x['accession'] for x in ledger if x['reporting_investor_id']=='cik:'+c}
scopes={x['accession']:x for x in r['scopes']};selected={}
with sqlite3.connect((run/'amendment-evidence.sqlite').resolve().as_uri()+'?mode=ro&immutable=1',uri=True) as db:
 assert db.execute('pragma integrity_check').fetchall()==[('ok',)] and not db.execute('pragma foreign_key_check').fetchall()
 assert db.execute('select count(*),sum(admission) from scope').fetchone()==(13,0) and db.execute('select count(*),sum(admission) from pair_review').fetchone()==(3,0)
 assert not db.execute("select name from sqlite_master where name in ('annual_votes','proposals','filings')").fetchone()
 for m in src['records']:
  a=m['accession'];x=m['source'];sc=scopes[a];assert x==arc[a] and x['sha256']==m['ledger']['source_raw_sha256']
  gz=(run/'originals'/(a+'.txt.gz')).read_bytes();raw=gzip.decompress(gz);assert sha(gz)==m['gzip_sha256'] and sha(raw)==x['sha256'] and len(raw)==x['raw_bytes']
  # Match tag using the source's namespace; compare exact ordered source trees.
  docs=[E.fromstring(i) for i in re.findall(rb'<XML>\s*(.*?)</XML>',raw,re.S|re.I)];cover=docs[0];assert values(cover,'idOfSeries')==sc['declared_series']
  assert db.execute('select source_sha256,source_url,scope_json,admission from scope where accession=?',(a,)).fetchone()==(x['sha256'],x['source'],jsonline(sc).strip(),0)
  ballot=[] if len(docs)==1 else [n for n in docs[1].iter() if name(n)=='proxyTable'];sql=list(db.execute('select ordinal,raw_fields,splits,topics,series,manager_tokens,full_tree,without_series,quantity_conflict from source_ballot where accession=? order by ordinal',(a,)))
  assert len(ballot)==len(sql)==sc['rows'];actual=dict(db.execute('select ordinal,raw_fields from legacy_proposals where accession=?',(a,)));sp=collections.defaultdict(list);topics=collections.defaultdict(set);series=collections.defaultdict(set);man=collections.defaultdict(set)
  for i,k,s in db.execute('select ordinal,split_ordinal,raw_fields from legacy_vote_splits where accession=? order by ordinal,split_ordinal',(a,)):sp[i].append((k,json.loads(s)))
  for t,col,d in [('proposal_categories','category',topics),('proposal_series','series_id',series),('proposal_managers','manager_reference',man)]:
   for i,v in db.execute(f'select ordinal,{col} from legacy_{t} where accession=?',(a,)):d[i].add(v)
  local=collections.Counter()
  for i,(n,row) in enumerate(zip(ballot,sql),1):
   field=leaf(n);splits=[leaf(y) for y in n.iter() if name(y)=='voteRecord'];cat=values(n,'categoryType');se=values(n,'voteSeries')
   manager=[]
   for v in n:
    if name(v)=='voteManager':
     if v.text and v.text.strip():manager.append(v.text.strip())
     else:
      for k in v:
       if name(k)=='otherManagers':manager.extend(c.text.strip() for c in k if name(c)=='otherManager' and c.text and c.text.strip())
   def num(q):return decimal.Decimal(q) if q and q.upper() not in ('NA','N/A','NONE') else None
   parent=num(field.get('sharesVoted'));children=[num(v.get('sharesVoted')) for v in splits];bad=int(bool(children and parent is not None and all(c is not None for c in children) and parent!=sum(children)))
   assert row[0]==i and [json.loads(v) for v in row[1:8]]==[field,splits,cat,se,manager,qtree(n),qtree(n,True)] and row[8]==bad
   local.update(rows=1,splits=len(splits),conflicts=bad,manager_tokens=len(manager),topics=len(cat),series=len(se))
   if not sc['held']:
    assert json.loads(actual[i])==field and sp[i]==list(enumerate(splits,1)) and topics[i]==set(cat) and series[i]==set(se)
    local['manager_mismatch_rows']+=man[i]!=set(manager)
  if sc['held']:assert not actual and not sp and db.execute('select count(*) from legacy_ingestion_errors where accession=?',(a,)).fetchone()==(1,);tot['held_rows']+=len(ballot);tot['held_splits']+=local['splits']
  else:assert len(actual)==len(ballot);tot['loaded_rows']+=len(ballot);tot['loaded_splits']+=local['splits']
  assert local['manager_mismatch_rows']==sc['source_sql_mismatch'] and local['conflicts']==sc['numeric_conflicts']
  tot.update(local);selected[a]=sql
 for pin in r['legacy_pins']:
  t='legacy_'+pin['table'];cols=','.join('"'+x[1]+'"' for x in db.execute(f'pragma table_info({t})'));rows=list(db.execute(f'select {cols} from {t} where accession=? order by {cols}',(pin['accession'],)));assert len(rows)==pin['rows'] and sha(''.join(jsonline(x) for x in rows).encode())==pin['sha256']
 a,b=selected['0001580642-26-005798'],selected['0001580642-26-006001'];assert len(a)==len(b)==356
 assert all(json.loads(x[4])==['S000041894'] and json.loads(y[4])==['S000040322'] for x,y in zip(a,b))
 delta=[];sponsor=0;category=0
 for x,y in zip(a,b):
  if x[7]!=y[7]:
   f,g=json.loads(x[1]),json.loads(y[1]);f.pop('voteSeries',None);g.pop('voteSeries',None);fields={k:[f.get(k),g.get(k)] for k in set(f)|set(g) if f.get(k)!=g.get(k)}
   cats=[json.loads(x[3]),json.loads(y[3])] if x[3]!=y[3] else None
   assert x[2]==y[2] and x[5]==y[5]
   if fields:assert fields=={'voteSource':[None,'SECURITY HOLDER']};sponsor+=1
   if cats:assert cats==[['SECTION 14A SAY-ON-PAY VOTES'],['DIRECTOR ELECTIONS']];category+=1
   assert bool(fields)^bool(cats)
   delta.append({'ordinal':x[0],'nonseries_field_changes':fields,'topic_changes':cats})
 assert (len(delta),sponsor,category)==(19,18,1)
 assert all(x[2]==y[2] for x,y in zip(a,b))
 assert len(selected['0001580642-26-004508'])==len(selected['0001580642-26-005987'])==13 and all(x[6]==y[6] for x,y in zip(selected['0001580642-26-004508'],selected['0001580642-26-005987']))
 assert scopes['0001580642-26-004508']['manager_definitions']!=scopes['0001580642-26-005987']['manager_definitions']
 assert scopes['0001172661-26-004330']['manager_token_counts']=={'1':32,'2':7} and scopes['0001172661-26-004330']['source_sql_mismatch']==39
 assert all(json.loads(x[0])['decision']=='hold_for_amendment_scope_review' for x in db.execute('select review_json from pair_review'))
assert (tot['rows'],tot['splits'],tot['held_rows'],tot['held_splits'],tot['loaded_rows'],tot['loaded_splits'],tot['conflicts'],tot['manager_mismatch_rows'])==(13107,13113,11852,11858,1255,1255,47,39)
print(json.dumps({'scope':'Independent reparse of all portable raw and source SQL, legacy SQL extracted row digests checked; does not re-open all full partitions or serve production.','source_accessions':len(src['records']),'rosters':len(by),'totals':dict(tot),'legacy_table_accession_hash_checks':len(r['legacy_pins']),'series_restatement':{'series_corrected_rows':356,'unchanged_except_series':337,'other_payload_changes':19,'sponsor_field_added':18,'topic_changed':1,'exact_ordinal_split_parity':356,'nonseries_changes':delta,'admission':0},'sqlite_sha256':r['sqlite_sha256'],'integrity_fk':'pass','admission':0},indent=2))
