#!/usr/bin/env python3
"""Review-only exact raw field/duplicate census. No SEC request or effective vote admission."""
import collections,gzip,hashlib,io,json,pathlib,re,sqlite3,sys,tarfile,tempfile,time,zlib,xml.etree.ElementTree as ET
from replay import fetch,hashpath,tag,tree,vals,context_fields,raw_header,SubmissionScanner,packed,sha,git,decode,need
P=pathlib.Path(__file__).parent
pin=decode((P/'pins.json').read_bytes())
PAIR=[('0001193125-26-372439','0001193125-26-376631'),('0001193125-26-372440','0001193125-26-376630')]
EXCLUDE={'isin','voteSource','@direct_order'}
def hexsha(x):return bytes.fromhex(sha(packed(x)))
def project_fingerprint(field_groups,order):
 return hexsha([{k:v for k,v in field_groups.items() if k not in EXCLUDE},[x for x in order if x not in EXCLUDE]])
def analyze_node(n,ordinal):
 t=tree(n);d=bytes.fromhex(sha(packed(t)));order=[x[0] for x in t[3]];vs=[x for x in t[3] if x[0]=='voteSource'];ii=[x for x in t[3] if x[0]=='isin']
 k,ctx,f=context_fields(t,n,sorted(vals(n,'voteSeries')),sorted(vals(n,'voteManager')))
 need(k is not None and len(vs)<=1 and len(ii)<=1,'invalid context or ambiguous direct field')
 fg=decode(zlib.decompress(f));need(fg['@direct_order']==hexsha(order).hex(),'order digest')
 return (ordinal,d,k,project_fingerprint(fg,order),packed(order).decode(),packed(vs).decode(),packed(ii).decode())
def scan(gz,row):
 proof=raw_header(gz,row);need(proof['raw_date_identity_and_cycle_match'] and proof['cover']['state']=='metadata_exact' and proof['reporting_cycle_literal']=='2026-06-30' and not proof['cover']['notice_only_report_literal'],'source literal header gate')
 s=SubmissionScanner(gzip.GzipFile(fileobj=io.BytesIO(gz)));headers=covers=ordinal=0;out=[]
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
      ordinal+=1;out.append(analyze_node(n,ordinal))
     stack[0].remove(n);n.clear()
    elif len(stack)==2 and kind!='edgarSubmission':stack[0].remove(n);n.clear()
    stack.pop()
 need(headers==covers==1 and ordinal==len(out) and s.size==row['raw_bytes'] and s.digest.hexdigest()==row['sha256'],'raw size/hash/envelope')
 return proof,out
def summary(db):
 out={'sources':{},'pairs':[],'admission':False}
 for a,n in db.execute('select accession,proposals from source order by accession'):
  modes={v:c for v,c in db.execute('select vote_source,count(*) from ballot where accession=? group by vote_source order by vote_source',(a,))}
  need(sum(modes.values())==n,'voteSource counts')
  h=hashlib.sha256()
  for i,d,k,p,o,v,ii in db.execute('select ordinal,content_sha,context_sha,projection_sha,direct_order,vote_source,isin from ballot where accession=? order by ordinal',(a,)):
   h.update(packed([i,d.hex(),k.hex(),p.hex(),o,v,ii])+b'\n')
  out['sources'][a]={'rows':n,'vote_source_literal_subtrees':modes,'row_vector_sha256':h.hexdigest()}
 for a,b in PAIR:
  sides=[]
  for acc in (a,b):
   by=collections.defaultdict(collections.Counter)
   for k,p in db.execute('select context_sha,projection_sha from ballot where accession=?',(acc,)):by[k][p]+=1
   sides.append(by)
  x,y=sides;both=x.keys()&y.keys();unique=amb=0;u_overlap=d_overlap=0;left_dup=right_dup=0;eqdup=uneqdup=0;one_l=one_r=0;h=hashlib.sha256()
  residual=[]
  for k in sorted(x.keys()|y.keys()):
   l=x.get(k,collections.Counter());r=y.get(k,collections.Counter());ln=sum(l.values());rn=sum(r.values());over=sum((l&r).values())
   if k not in both:one_l+=ln;one_r+=rn
   elif ln==rn==1:unique+=1;u_overlap+=over
   else:
    amb+=1;d_overlap+=over;left_dup+=ln;right_dup+=rn
    if l==r:eqdup+=1
    else:uneqdup+=1
   h.update(packed([k.hex(),[[p.hex(),c] for p,c in sorted(l.items())],[[p.hex(),c] for p,c in sorted(r.items())]])+b'\n')
   if l!=r:residual.append({'context_sha256':k.hex(),'original_rows':ln,'amendment_rows':rn,'overlap':over,'original_only':[[p.hex(),c] for p,c in sorted((l-r).items())],'amendment_only':[[p.hex(),c] for p,c in sorted((r-l).items())]})
  out['pairs'].append({'original':a,'amendment':b,'unique_contexts':unique,'unique_context_projection_overlap':u_overlap,'ambiguous_shared_contexts':amb,'ambiguous_original_rows':left_dup,'ambiguous_amended_rows':right_dup,'ambiguous_projection_multiset_overlap':d_overlap,'ambiguous_equal_multisets':eqdup,'ambiguous_unequal_multisets':uneqdup,'one_sided_original_rows':one_l,'one_sided_amendment_rows':one_r,'original_rows_not_projected_overlap':sum(sum(v.values()) for v in x.values())-u_overlap-d_overlap,'amendment_rows_not_projected_overlap':sum(sum(v.values()) for v in y.values())-u_overlap-d_overlap,'projection_group_vector_sha256':h.hexdigest(),'residual_contexts':residual,'effective_admission':False})
 return out
def build(work,out):
 start=time.monotonic();work.mkdir(parents=True);out.mkdir(parents=True);a=pin['archive'];ap=work/'archive.gz'
 fetch('https://raw.githubusercontent.com/cstrohwork/aibank/'+pin['current_main']+'/CapitalSignal/data/history/archive_state.json.gz',ap,a['bytes'],blob=a['git_blob'])
 with gzip.open(ap,'rb') as f:raw=f.read(350_000_001)
 need(len(raw)<=350_000_000,'archive bound');archive=decode(raw);del raw
 scope={s['accession']:s for s in pin['sources'] if s['accession'] in {x for p in PAIR for x in p}}
 rows={k:archive[k] for k in scope};npx=[r for r in archive.values() if r.get('form') in ('N-PX','N-PX/A') and str(r.get('filing_date','')).startswith('2026')]
 report={'scope':'four exact previously pinned source filings, voteSource literal and duplicate multiset diagnostics only','main':pin['current_main'],'archive':{'all_metadata':len(archive),'calendar':len(npx),'calendar_pinned':sum(r.get('status')=='archived' and bool(re.fullmatch('[0-9a-f]{64}',str(r.get('sha256')))) and type(r.get('raw_bytes')) is int and r['raw_bytes']>0 for r in npx),'sha256':hashpath(ap),'git_blob':a['git_blob']},'sources':{},'assets':{},'errors':[],'admission':False,'sec_requests':0};del archive,npx
 db=sqlite3.connect(out/'review.sqlite');db.executescript('PRAGMA foreign_keys=ON; CREATE TABLE source(accession TEXT PRIMARY KEY,proposals INTEGER NOT NULL,raw_sha256 TEXT NOT NULL,source_url TEXT NOT NULL); CREATE TABLE ballot(accession TEXT NOT NULL REFERENCES source(accession),ordinal INTEGER NOT NULL,content_sha BLOB NOT NULL CHECK(length(content_sha)=32),context_sha BLOB NOT NULL CHECK(length(context_sha)=32),projection_sha BLOB NOT NULL CHECK(length(projection_sha)=32),direct_order TEXT NOT NULL,vote_source TEXT NOT NULL,isin TEXT NOT NULL,PRIMARY KEY(accession,ordinal)) WITHOUT ROWID;')
 assets={s['asset'] for s in scope.values()};need(len(scope)==4 and len(assets)==2 and sum(pin['assets'][k]['size'] for k in assets)<=200_000_000,'scope bounds')
 for name in sorted(assets):
  a=pin['assets'][name];path=work/name;fetch(a['url'],path,a['size'],digest=a['sha256'])
  with tarfile.open(path,'r:') as t:
   members=collections.defaultdict(list)
   for m in t.getmembers():members[m.name].append(m)
   need(len(members['MANIFEST.json'])==1 and members['MANIFEST.json'][0].size<=4_000_000,'manifest bounds')
   mf=decode(t.extractfile(members['MANIFEST.json'][0]).read());need(isinstance(mf,list) and 0<len(mf)<=10000,'manifest structure')
   report['assets'][name]={'sha256':hashpath(path),'bytes':path.stat().st_size,'manifest_sha256':sha(packed(mf)),'manifest_rows':len(mf),'id':a['id']}
   for k,s in sorted(scope.items()):
    if s['asset']!=name:continue
    r=rows[k];need(r['sha256']==s['raw_sha256'] and r['raw_bytes']==s['raw_bytes'] and r['cik']==s['cik'] and r['form']==s['form'] and r['filing_date']==s['filed'] and r['raw_file']==s['member'] and r['source']==s['source'] and r['release_asset_sha256']==a['sha256'] and r['release_asset_url']==a['url'],'current archive pin mismatch')
    target={'accession':k,'member':s['member'],'sha256':s['raw_sha256'],'source':s['source']};need([x for x in mf if x.get('accession')==k]==[target],'exact manifest member')
    m=members[s['member']];need(len(m)==1 and m[0].isfile() and m[0].size==r['archive_bytes'] and 0<m[0].size<=35_000_000,'member bounds')
    proof,outrows=scan(t.extractfile(m[0]).read(),r)
    need(len(outrows)==pin['expected_counts'][k],'prior exact row count')
    with db:
     db.execute('insert into source values(?,?,?,?)',(k,len(outrows),s['raw_sha256'],s['source']))
     db.executemany('insert into ballot values(?,?,?,?,?,?,?,?)',((k,*row) for row in outrows))
    report['sources'][k]={'raw':s,'proof':proof,'rows':len(outrows)}
  path.unlink()
 need(db.execute('pragma integrity_check').fetchone()==('ok',) and not db.execute('pragma foreign_key_check').fetchall(),'integrity/FK')
 report['result']=summary(db);db.close();report['seconds']=round(time.monotonic()-start,3)
 (out/'report.json').write_bytes(packed(report)+b'\n');manifest={p.name:{'bytes':p.stat().st_size,'sha256':hashpath(p)} for p in sorted(out.iterdir())};(out/'manifest.json').write_bytes(packed(manifest)+b'\n')
 print('NPX_DUP_SUMMARY '+json.dumps({'manifest':manifest,'archive':report['archive'],'seconds':report['seconds'],'result':{**report['result'],'pairs':[{k:v for k,v in x.items() if k!='residual_contexts'} for x in report['result']['pairs']]}},sort_keys=True),flush=True)
def verify(out):
 m=decode((out/'manifest.json').read_bytes())
 for n,p in m.items():need((out/n).stat().st_size==p['bytes'] and hashpath(out/n)==p['sha256'],'artifact checksum')
 r=decode((out/'report.json').read_bytes());db=sqlite3.connect((out/'review.sqlite').resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
 need(db.execute('pragma integrity_check').fetchone()==('ok',) and not db.execute('pragma foreign_key_check').fetchall(),'readback integrity')
 need(summary(db)==r['result'] and db.execute('select count(*) from ballot').fetchone()[0]==358141 and db.execute('select count(*) from source').fetchone()[0]==4,'readback summary/rows')
 print('NPX_DUP_PERSISTED '+json.dumps({'manifest':m,'source_rows':{x:y['rows'] for x,y in r['result']['sources'].items()},'vectors':[x['projection_group_vector_sha256'] for x in r['result']['pairs']]},sort_keys=True),flush=True)
if __name__=='__main__':
 if sys.argv[1]=='build':build(pathlib.Path(sys.argv[2]),pathlib.Path(sys.argv[3]))
 else:verify(pathlib.Path(sys.argv[2]))
