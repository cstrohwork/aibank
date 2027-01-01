#!/usr/bin/env python3
"""Exact review-only residual source ballot/split witnesses. No effective pairing or admission."""
import base64,collections,gzip,hashlib,io,json,pathlib,re,sqlite3,sys,tarfile,tempfile,time,zlib,xml.etree.ElementTree as ET
from replay import fetch,hashpath,tag,tree,vals,context_fields,raw_header,SubmissionScanner,packed,sha,decode,need
P=pathlib.Path(__file__).parent
pin=decode((P/'pins.json').read_bytes())
def read_prior():
 b=base64.b64decode((P/'residual.json.gz.b64').read_text().strip(),validate=True)
 need(len(b)==8126 and sha(b)=='b2888925be5124abfb968545b8ff3a8fcdcf710b7d6d3a58a3f6d2e827d0973c','prior gzip hash')
 r=gzip.decompress(b);need(len(r)==70255 and sha(r)=='128f002028b181c61d389172ba221753c68f91edd1517e7b4480abd0ba2dcd12','prior ledger hash')
 ledger=decode(r);scope={}
 for pair in ledger:
  for e in pair['contexts']:
   for side,acc in [('original',pair['original']),('amendment',pair['amendment'])]:
    for group in e['sides'][side]['residual_groups']:
     for row in group['candidate_ordinals']:
      k=(acc,row['ordinal']);need(k not in scope,'duplicate witness key')
      scope[k]={'context_sha256':e['context_sha256'],'literal_context':e['sides'][side]['literal_context'],'projection_sha256':group['projection_sha256'],'excess_multiplicity':group['excess_multiplicity'],'source_multiplicity':group['source_multiplicity'],'row':row}
 need(len(scope)==31 and collections.Counter(a for a,o in scope)=={'0001193125-26-372439':11,'0001193125-26-376631':20},'exact residual scope')
 return scope
def scalar_groups(t,names):
 return {k:[x for x in t[3] if x[0]==k] for k in names}
def direct_text(t,name):
 return [x[2] for x in t[3] if x[0]==name and not x[3]]
def records(t):
 if t[0]=='voteRecord':yield t
 for c in t[3]:yield from records(c)
def extract(n,ordinal,w):
 t=tree(n);d=sha(packed(t));need(d==w['row']['content_sha256'],'exact prior content hash')
 series=sorted(vals(n,'voteSeries'));mgr=sorted(vals(n,'voteManager'))
 k,ctx,f=context_fields(t,n,series,mgr);need(k.hex()==w['context_sha256'] and decode(zlib.decompress(ctx))==w['literal_context'],'exact prior context')
 fg=decode(zlib.decompress(f));need(fg==w['row']['group_hashes'],'exact prior literal field hashes')
 order=[c[0] for c in t[3]]
 project=sha(packed([{k:v for k,v in fg.items() if k not in ('isin','voteSource','@direct_order')},[k for k in order if k not in ('isin','voteSource')]]))
 need(project==w['projection_sha256'],'exact prior projection digest')
 direct=scalar_groups(t,['issuerName','cusip','isin','meetingDate','voteDescription','voteSource','sharesVoted','sharesOnLoan','voteSeries','voteCategories'])
 recs=list(records(t));splits=[]
 for i,v in enumerate(recs,1):
  g=scalar_groups(v,['howVoted','sharesVoted','managementRecommendation'])
  literal={k:direct_text(v,k) for k in g}
  splits.append({'ordinal':i,'tree':v,'field_subtrees':g,'literal':literal,'effective_admission':False})
 return {'ordinal':ordinal,'content_sha256':d,'context_sha256':k.hex(),'projection_sha256':project,'context':decode(zlib.decompress(ctx)),'direct':direct,'tree':t,'splits':splits,'eligible_shares':None,'nonvoted_shares':None,'canonical_admission':False,'annual_admission':False}
def scan(gz,row,expected):
 proof=raw_header(gz,row);need(proof['raw_date_identity_and_cycle_match'] and proof['cover']['state']=='metadata_exact' and proof['reporting_cycle_literal']=='2026-06-30' and not proof['cover']['notice_only_report_literal'],'literal source header')
 s=SubmissionScanner(gzip.GzipFile(fileobj=io.BytesIO(gz)));headers=covers=ordinal=0;out={}
 opening=re.compile(rb'<SEC-HEADER>|<XML>',re.I)
 while (marker:=s.until(opening,required=False)) is not None:
  if marker==b'<SEC-HEADER>':
   headers+=1;s.until(re.compile(rb'</SEC-HEADER>',re.I));continue
  with tempfile.TemporaryFile() as doc:
   tail=b'';started=False
   def sink(chunk):
    nonlocal tail,started
    need(not re.search(rb'<!DOCTYPE|<!ENTITY',tail+chunk,re.I),'unsafe XML')
    tail=(tail+chunk)[-16:]
    if not started:chunk=chunk.lstrip();started=bool(chunk)
    doc.write(chunk)
   s.until(re.compile(rb'</XML>',re.I),sink);doc.seek(0);stack=[];kind=None
   for ev,n in ET.iterparse(doc,events=('start','end')):
    if ev=='start':
     stack.append(n)
     if len(stack)==1:kind=tag(n);covers+=int(kind=='edgarSubmission')
     continue
    if len(stack)==2 and kind=='proxyVoteTable':
     if tag(n)=='proxyTable':
      ordinal+=1
      if ordinal in expected:out[ordinal]=extract(n,ordinal,expected[ordinal])
     stack[0].remove(n);n.clear()
    elif len(stack)==2 and kind!='edgarSubmission':stack[0].remove(n);n.clear()
    stack.pop()
 need(headers==covers==1 and s.size==row['raw_bytes'] and s.digest.hexdigest()==row['sha256'] and set(out)==set(expected),'raw envelope, size, selected ordinals')
 return proof,ordinal,out
def summarize(db):
 rows=[];split_count=0;counts=collections.Counter();h=hashlib.sha256()
 for a,o,p in db.execute('select accession,ordinal,payload from ballot order by accession,ordinal'):
  r=decode(p.encode());need(r['ordinal']==o and not r['annual_admission'] and not r['canonical_admission'] and r['eligible_shares'] is None and r['nonvoted_shares'] is None,'no admission or inferred eligible shares')
  s=db.execute('select ordinal,payload from split where accession=? and ballot_ordinal=? order by ordinal',(a,o)).fetchall();need([(v['ordinal'],packed(v).decode()) for v in r['splits']]==s,'exact split rows')
  for i,payload in s:
   sc=decode(payload.encode());counts[(a,packed(sc['literal']).decode())]+=1;split_count+=1
  h.update(packed([a,o,r])+b'\n');rows.append([a,o,r['content_sha256'],len(s)])
 return {'ballots':len(rows),'splits':split_count,'source_rows':rows,'literal_split_vector_counts':[[a,v,n] for (a,v),n in sorted(counts.items())],'row_vector_sha256':h.hexdigest(),'canonical_admissions':0,'annual_admissions':0}
def build(work,out):
 start=time.monotonic();scope=read_prior();work.mkdir(parents=True);out.mkdir(parents=True)
 a=pin['archive'];ap=work/'archive.gz';fetch('https://raw.githubusercontent.com/cstrohwork/aibank/'+pin['current_main']+'/CapitalSignal/data/history/archive_state.json.gz',ap,a['bytes'],blob=a['git_blob'])
 with gzip.open(ap,'rb') as f:raw=f.read(350_000_001)
 need(len(raw)<=350_000_000,'archive bound');archive=decode(raw);del raw
 pins={s['accession']:s for s in pin['sources'] if s['accession'] in {a for a,o in scope}}
 rows={k:archive[k] for k in pins};npx=[r for r in archive.values() if r.get('form') in ('N-PX','N-PX/A') and str(r.get('filing_date','')).startswith('2026')]
 report={'scope':'31 exact residual source ballots, 13 contexts; not effective pairing or vote admission','main':pin['current_main'],'archive':{'all_metadata':len(archive),'calendar':len(npx),'calendar_pinned':sum(r.get('status')=='archived' and bool(re.fullmatch('[0-9a-f]{64}',str(r.get('sha256')))) and type(r.get('raw_bytes')) is int and r['raw_bytes']>0 for r in npx),'sha256':hashpath(ap),'git_blob':a['git_blob']},'sources':{},'assets':{},'errors':[],'sec_requests':0,'admission':False};del archive,npx
 db=sqlite3.connect(out/'review.sqlite');db.executescript('PRAGMA foreign_keys=ON; CREATE TABLE source(accession TEXT PRIMARY KEY,raw_sha256 TEXT NOT NULL,source_proposals INTEGER NOT NULL); CREATE TABLE ballot(accession TEXT NOT NULL REFERENCES source(accession),ordinal INTEGER NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(accession,ordinal)); CREATE TABLE split(accession TEXT NOT NULL,ballot_ordinal INTEGER NOT NULL,ordinal INTEGER NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(accession,ballot_ordinal,ordinal),FOREIGN KEY(accession,ballot_ordinal) REFERENCES ballot(accession,ordinal));')
 assets={s['asset'] for s in pins.values()};need(len(pins)==2 and len(assets)==2 and sum(pin['assets'][k]['size'] for k in assets)<=200_000_000,'source bounds')
 for name in sorted(assets):
  a=pin['assets'][name];path=work/name;fetch(a['url'],path,a['size'],digest=a['sha256'])
  with tarfile.open(path,'r:') as t:
   members=collections.defaultdict(list)
   for m in t.getmembers():members[m.name].append(m)
   need(len(members['MANIFEST.json'])==1 and members['MANIFEST.json'][0].size<=4_000_000,'manifest bound')
   mf=decode(t.extractfile(members['MANIFEST.json'][0]).read());need(isinstance(mf,list) and 0<len(mf)<=10000,'manifest type')
   report['assets'][name]={'sha256':hashpath(path),'bytes':path.stat().st_size,'manifest_sha256':sha(packed(mf)),'manifest_rows':len(mf),'id':a['id']}
   for k,s in sorted(pins.items()):
    if s['asset']!=name:continue
    r=rows[k];need(r['sha256']==s['raw_sha256'] and r['raw_bytes']==s['raw_bytes'] and r['cik']==s['cik'] and r['form']==s['form'] and r['filing_date']==s['filed'] and r['raw_file']==s['member'] and r['source']==s['source'] and r['release_asset_sha256']==a['sha256'] and r['release_asset_url']==a['url'],'current archive pin mismatch')
    target={'accession':k,'member':s['member'],'sha256':s['raw_sha256'],'source':s['source']};need([x for x in mf if x.get('accession')==k]==[target],'exact manifest member')
    m=members[s['member']];need(len(m)==1 and m[0].isfile() and m[0].size==r['archive_bytes'] and 0<m[0].size<=35_000_000,'member bound')
    proof,n,selected=scan(t.extractfile(m[0]).read(),r,{o:w for (a,o),w in scope.items() if a==k})
    need(n==pin['expected_counts'][k],'full source proposal census')
    with db:
     db.execute('insert into source values(?,?,?)',(k,s['raw_sha256'],n))
     for o,p in sorted(selected.items()):
      db.execute('insert into ballot values(?,?,?)',(k,o,packed(p).decode()))
      db.executemany('insert into split values(?,?,?,?)',((k,o,v['ordinal'],packed(v).decode()) for v in p['splits']))
    report['sources'][k]={'pin':s,'proof':proof,'source_proposals':n,'selected':len(selected)}
  path.unlink()
 need(db.execute('pragma integrity_check').fetchone()==('ok',) and not db.execute('pragma foreign_key_check').fetchall(),'native integrity/FK')
 report['result']=summarize(db);need(report['result']['ballots']==31,'exact source rows');db.close();report['seconds']=round(time.monotonic()-start,3)
 (out/'report.json').write_bytes(packed(report)+b'\n');m={p.name:{'bytes':p.stat().st_size,'sha256':hashpath(p)} for p in sorted(out.iterdir())};(out/'manifest.json').write_bytes(packed(m)+b'\n')
 print('NPX_RESIDUAL_SUMMARY '+json.dumps({'manifest':m,'archive':report['archive'],'result':report['result'],'seconds':report['seconds']},sort_keys=True),flush=True)
def verify(out):
 m=decode((out/'manifest.json').read_bytes())
 for n,p in m.items():need((out/n).stat().st_size==p['bytes'] and hashpath(out/n)==p['sha256'],'artifact checksum')
 r=decode((out/'report.json').read_bytes());db=sqlite3.connect((out/'review.sqlite').resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
 need(db.execute('pragma integrity_check').fetchone()==('ok',) and not db.execute('pragma foreign_key_check').fetchall(),'retained integrity/FK')
 need(summarize(db)==r['result'] and r['result']['ballots']==31,'retained exact rows')
 print('NPX_RESIDUAL_PERSISTED '+json.dumps({'manifest':m,'ballots':r['result']['ballots'],'splits':r['result']['splits'],'row_vector_sha256':r['result']['row_vector_sha256']},sort_keys=True),flush=True)
if __name__=='__main__':
 if sys.argv[1]=='build':build(pathlib.Path(sys.argv[2]),pathlib.Path(sys.argv[3]))
 else:verify(pathlib.Path(sys.argv[2]))
