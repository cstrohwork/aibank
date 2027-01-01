#!/usr/bin/env python3
"""Read-only scoped replay of the complete five-accession literal-filer family.
No SEC requests, effective votes, identity admission, shared writes, or production."""
import zlib, collections, gzip, hashlib, io, json, pathlib, re, sqlite3, sys, tarfile, tempfile, time, urllib.request, urllib.error, xml.etree.ElementTree as ET
from verify_retained_atom_roster import need, packed, sha, git, decode, raw_header
from npx_voting import SubmissionScanner
P=pathlib.Path(__file__).parent
pin=decode((P/'pins.json').read_bytes())
TARGETS={x['isin']:x['held_rows'] for x in pin['target_roster']}
TOKENS={i[2:11]:i for i in TARGETS}
def hashpath(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def fetch(url,path,size,digest=None,blob=None):
 need(url.startswith(('https://github.com/cstrohwork/aibank/releases/download/','https://raw.githubusercontent.com/cstrohwork/aibank/')),'unexpected source URL')
 need(0<size<=200_000_000,'compressed bound')
 for attempt in range(2):
  try:
   with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'CapitalSignal-retained-readonly','Accept-Encoding':'identity'}),timeout=35) as resp,path.open('wb') as out:
    n=0
    while b:=resp.read(1048576):
     n+=len(b);need(n<=size,'download exceeds pin');out.write(b)
   need(path.stat().st_size==size,'size pin')
   if digest:need(hashpath(path)==digest,'asset hash pin')
   if blob:need(git(path.read_bytes())==blob,'Git pin')
   return
  except (OSError,urllib.error.URLError) as e:
   if attempt:raise
   time.sleep(2)
def tag(n):return n.tag.rsplit('}',1)[-1]
def fields(n):return {tag(c):(c.text or '').strip() for c in n if not len(c)}
def vals(n,k):return [(x.text or '').strip() for x in n.iter() if tag(x)==k and (x.text or '').strip()]
def tree(n):return [tag(n),dict(sorted(n.attrib.items())),(n.text or '').strip(),[tree(x) for x in n]]
def context_fields(t,n,series,manager):
 # Exact raw source context, no direction/quantity/ISIN/sponsor in key.
 fields=['issuerName','cusip','meetingDate','voteDescription']
 by=collections.defaultdict(list)
 for x in t[3]:by[x[0]].append(x)
 key=None
 if all(len(by[k])==1 and not by[k][0][3] and by[k][0][2] for k in fields) and len(series)==1 and re.fullmatch(r'[0-9A-Z]{9}',by['cusip'][0][2]):
  key=packed([by[k][0][2] for k in fields]+[series,manager])
 # Direct-tag groups preserve all attributes, text, descendants and multiplicity;
 # root/order recorded separately. Extra path groups only inspect literal vote/share/recommendation fields.
 hashes={k:sha(packed(v)) for k,v in by.items()}
 hashes['@root']=sha(packed(t[:3]));hashes['@direct_order']=sha(packed([x[0] for x in t[3]]))
 records=[x for x in n.iter() if tag(x)=='voteRecord']
 for k in ('howVoted','sharesVoted','managementRecommendation'):
  hashes['@split_'+k]=sha(packed([[tag(v),v.attrib,(v.text or '').strip()] for rr in records for v in rr if tag(v)==k]))
  hashes['@split_'+k+'_per_record']=sha(packed([[(v.text or '').strip() for v in rr if tag(v)==k] for rr in records]))
 return (bytes.fromhex(sha(key)) if key is not None else None,zlib.compress(key) if key is not None else None,zlib.compress(packed(hashes)))
def read_source(gz,row,screen):
 proof=raw_header(gz,row)
 need(proof['raw_date_identity_and_cycle_match'] and proof['cover']['state']=='metadata_exact','literal header/cover gate')
 if screen.get('member_gzip_sha256'):need(proof['member_gzip_sha256']==screen['member_gzip_sha256'],'gzip member hash')
 s=SubmissionScanner(gzip.GzipFile(fileobj=io.BytesIO(gz)));headers=covers=ordinal=0;obs=[];ballots=[];cover_series=[];header_series=[]
 opening=re.compile(rb'<SEC-HEADER>|<XML>',re.I)
 while (marker:=s.until(opening,required=False)) is not None:
  if marker==b'<SEC-HEADER>':
   headers+=1;header=bytearray()
   def take_header(chunk):
    header.extend(chunk);need(len(header)<=2_000_000,'header bound')
   s.until(re.compile(rb'</SEC-HEADER>',re.I),take_header);header_series=sorted(set(x.decode() for x in re.findall(rb'(?m)SERIES-ID:\s*(S[0-9]{9})\b',header)));continue
  with tempfile.TemporaryFile() as doc:
   tail=b'';started=False
   def sink(chunk):
    nonlocal tail,started
    need(not re.search(rb'<!DOCTYPE|<!ENTITY',tail+chunk,re.I),'unsafe XML declaration')
    tail=(tail+chunk)[-16:]
    if not started:chunk=chunk.lstrip();started=bool(chunk)
    doc.write(chunk)
   s.until(re.compile(rb'</XML>',re.I),sink);doc.seek(0)
   stack=[];kind=None
   for ev,n in ET.iterparse(doc,events=('start','end')):
    if ev=='start':
     stack.append(n)
     if len(stack)==1:kind=tag(n);covers+=int(kind=='edgarSubmission')
     continue
    if len(stack)==2 and kind=='proxyVoteTable':
     if tag(n)=='proxyTable':
      ordinal+=1;d=fields(n);ii=d.get('isin');cc=d.get('cusip');targets=set()
      literal_tree=tree(n);digest=sha(packed(literal_tree))
      direct_isin=[child for child in literal_tree[3] if child[0]=='isin'];need(len(direct_isin)<=1,'ambiguous direct ISIN field')
      projection=[*literal_tree[:3],[child for child in literal_tree[3] if child[0]!='isin']]
      projected=sha(packed(projection));series=sorted(vals(n,'voteSeries'));manager=sorted(vals(n,'voteManager'))
      ballots.append((ordinal,bytes.fromhex(digest),packed(series).decode(),packed(manager).decode(),bytes.fromhex(projected),ii,cc,len(direct_isin),*context_fields(literal_tree,n,series,manager)))
      if ii in TARGETS:targets.add(ii)
      if cc in TOKENS:targets.add(TOKENS[cc])
      for i in sorted(targets):
       c=i[2:11];disp='exact_literal_pair' if ii==i and cc==c else 'literal_discordance' if (ii==i and cc not in (None,'',c)) or (cc==c and ii not in (None,'',i)) else 'partial_literal'
       obs.append({'target':i,'accession':row['accession'],'ordinal':ordinal,'reported_isin':ii,'reported_cusip':cc,'issuer':d.get('issuerName'),'disposition':disp,'content_sha256':digest,'series':series,'manager':manager,'mapping':None,'annual_admission':False})
     stack[0].remove(n);n.clear()
    elif len(stack)==2 and kind!='edgarSubmission':stack[0].remove(n);n.clear()
    if len(stack)==1 and kind=='edgarSubmission':
     cover_series=sorted(set((v.text or '').strip() for v in n.iter() if re.fullmatch(r'S[0-9]{9}',(v.text or '').strip())))
    stack.pop()
 notice=proof['cover']['notice_only_report_literal']
 need(type(notice) is bool and ((notice and ordinal==0) or (not notice and ordinal>0)),'notice/voting ordinal contradiction')
 proof['literal_header_series']=header_series;proof['literal_cover_series']=cover_series
 need(headers==covers==1 and ordinal==len(ballots) and s.size==row['raw_bytes'] and s.digest.hexdigest()==row['sha256'],'raw envelope, SHA, or size')
 return proof,ordinal,obs,ballots
def compare_family(db):
 # Literal exact content multisets retain duplicate counts; no matching or admission by overlap.
 src={a:{'form':f,'proposal_count':n,'cover':decode(v.encode())} for a,f,n,v in db.execute('SELECT accession,form,source_proposals,cover_json FROM source')}
 allc={}; series={}
 for a,v in src.items():
  counts=collections.Counter()
  sr=collections.Counter();digest=hashlib.sha256()
  for h,s,m in db.execute('SELECT content_sha256,series_json,manager_json FROM ballot WHERE accession=? ORDER BY content_sha256,series_json,manager_json',(a,)):
   counts[(h,s,m)]+=1;sr[s]+=1;digest.update(packed([h.hex(),s,m])+b'\n')
  need(sum(counts.values())==v['proposal_count'],'full ballot fingerprint coverage')
  v['ballot_multiset_sha256']=digest.hexdigest();v['literal_vote_series_counts']=dict(sorted(sr.items()));allc[a]=counts;series[a]=set(s for key in sr for s in decode(key.encode()))
 comparisons=[]
 for a in sorted(src):
  for b in sorted(src):
   if a>=b:continue
   x,y=allc[a],allc[b];same=sum((x&y).values())
   comparisons.append({'left':a,'right':b,'left_form':src[a]['form'],'right_form':src[b]['form'],'left_rows':sum(x.values()),'right_rows':sum(y.values()),'exact_content_series_manager_overlap':same,'left_only':sum((x-y).values()),'right_only':sum((y-x).values()),'literal_vote_series_intersection':sorted(series[a]&series[b]),'effective_amendment_admission':False})
 return {'accessions':src,'comparisons':comparisons,'effective_admission':False}
def compare_projection(db):
 source={a:f for a,f in db.execute('SELECT accession,form FROM source ORDER BY accession')}
 counters={};missing={};present={};proof={}
 for a,f in source.items():
  x=collections.Counter();mi=collections.Counter();pr=collections.Counter();h=hashlib.sha256();counts=collections.Counter()
  for d,s,m,i,c,k in db.execute('SELECT projected_sha256,series_json,manager_json,reported_isin,reported_cusip,direct_isin_count FROM ballot WHERE accession=? ORDER BY projected_sha256,series_json,manager_json,reported_isin,reported_cusip,direct_isin_count',(a,)):
   key=(d,s,m,c);x[key]+=1
   mode='absent' if k==0 else ('blank' if not i else 'present');counts[mode]+=1
   if mode=='absent':mi[key]+=1
   if mode=='present':pr[key]+=1
   h.update(packed([d.hex(),s,m,i,c,k])+b'\n')
  counters[a]=x;missing[a]=mi;present[a]=pr;proof[a]={'projection_multiset_and_identifier_sha256':h.hexdigest(),'direct_isin_field_state_counts':dict(counts)}
 comparisons=[]
 for a,f in source.items():
  if f!='N-PX':continue
  for b,g in source.items():
   if g!='N-PX/A':continue
   x,y=counters[a],counters[b];same=sum((x&y).values())
   comparisons.append({'original':a,'amendment':b,'original_count':sum(x.values()),'amendment_count':sum(y.values()),'same_all_other_literal_content_and_cusip':same,'original_only':sum((x-y).values()),'amendment_only':sum((y-x).values()),'original_absent_isin_and_amendment_present_overlap':sum((missing[a]&present[b]).values()),'admission':False})
 return {'scope':'only direct proxyTable/isin element excluded from literal tree; all other literal structure, values, series/manager/CUSIP preserved; diagnostic only','sources':proof,'comparisons':comparisons}
def context_compare(db):
 result=[]
 for a,b in [('0001193125-26-372439','0001193125-26-376631'),('0001193125-26-372440','0001193125-26-376630')]:
  ac=dict(db.execute('SELECT context_sha,count(*) FROM ballot WHERE accession=? AND context_sha IS NOT NULL GROUP BY context_sha',(a,)))
  bc=dict(db.execute('SELECT context_sha,count(*) FROM ballot WHERE accession=? AND context_sha IS NOT NULL GROUP BY context_sha',(b,)))
  both=ac.keys()&bc.keys();unique={k for k in both if ac[k]==bc[k]==1};amb=both-unique
  counts=collections.Counter();patterns=collections.Counter();vector=hashlib.sha256();examples=[];target_match=0;sem=collections.Counter()
  # Single source context key proven unique independently on both sides. Exact payload compare before field diff.
  it=db.execute('''SELECT l.ordinal,r.ordinal,l.context_sha,l.context,r.context,l.fields,r.fields,l.content_sha256,r.content_sha256
  FROM (SELECT context_sha FROM ballot WHERE accession=? AND context_sha IS NOT NULL GROUP BY context_sha HAVING count(*)=1) al
  CROSS JOIN ballot l INDEXED BY ballot_context ON l.accession=? AND l.context_sha=al.context_sha
  CROSS JOIN ballot r INDEXED BY ballot_context ON r.accession=? AND r.context_sha=al.context_sha
  WHERE (SELECT count(*) FROM ballot AS q INDEXED BY ballot_context WHERE q.accession=? AND q.context_sha=al.context_sha)=1
  ORDER BY l.context_sha''',(a,a,b,b))
  scoped={x[0] for x in db.execute('SELECT ordinal FROM observation WHERE accession=? AND target=?',(a,pin['target']))}
  seen=0
  for lo,ro,k,lc,rc,lf,rf,ld,rd in it:
   lk=zlib.decompress(lc);rk=zlib.decompress(rc)
   need(lk==rk and sha(lk)==k.hex() and k in unique,'exact unique context binding')
   left=decode(zlib.decompress(lf));right=decode(zlib.decompress(rf))
   changed=sorted(x for x in left.keys()|right.keys() if left.get(x)!=right.get(x))
   counts.update(changed);patterns[packed(changed).decode()]+=1;seen+=1
   vector.update(packed([lo,ro,k.hex(),ld.hex(),rd.hex(),changed])+b'\n')
   # Compare literal direction, split share and recommendation vectors (not economic equivalence).
   sem['direction_vector_equal']+=int(left['@split_howVoted_per_record']==right['@split_howVoted_per_record'])
   sem['split_share_vector_equal']+=int(left['@split_sharesVoted_per_record']==right['@split_sharesVoted_per_record'])
   sem['management_recommendation_vector_equal']+=int(left['@split_managementRecommendation_per_record']==right['@split_managementRecommendation_per_record'])
   sem['proposal_shares_group_equal']+=int(left.get('sharesVoted') is not None and left.get('sharesVoted')==right.get('sharesVoted'))
   sem['loaned_shares_group_equal']+=int(left.get('sharesOnLoan') is not None and left.get('sharesOnLoan')==right.get('sharesOnLoan'))
   if lo in scoped or len(examples)<3:
    examples.append({'original_ordinal':lo,'amendment_ordinal':ro,'context':decode(lk),'context_sha256':k.hex(),'full_original_sha256':ld.hex(),'full_amendment_sha256':rd.hex(),'changed_group_hashes':{x:[left.get(x),right.get(x)] for x in changed},'target':lo in scoped})
   target_match+=int(lo in scoped)
  need(seen==len(unique),'unique key SQL group count')
  result.append({'original':a,'amendment':b,'original_key_rows':sum(ac.values()),'amendment_key_rows':sum(bc.values()),'original_invalid':db.execute('SELECT count(*) FROM ballot WHERE accession=? AND context_sha IS NULL',(a,)).fetchone()[0],'amendment_invalid':db.execute('SELECT count(*) FROM ballot WHERE accession=? AND context_sha IS NULL',(b,)).fetchone()[0],'unique_pairs':seen,'ambiguous_shared_keys':len(amb),'ambiguous_original_rows':sum(ac[k] for k in amb),'ambiguous_amendment_rows':sum(bc[k] for k in amb),'original_only_key_rows':sum(ac[k] for k in ac.keys()-bc.keys()),'amendment_only_key_rows':sum(bc[k] for k in bc.keys()-ac.keys()),'target_unique_matches':target_match,'changed_group_counts':dict(counts),'changed_group_patterns':dict(patterns),'literal_vote_vector_equal_counts':dict(sem),'pair_vector_sha256':vector.hexdigest(),'examples':examples,'annual_admission':False})
 return result
def main(work,out):
 start=time.monotonic();work.mkdir(parents=True);out.mkdir(parents=True)
 need(len(pin['sources'])==6 and len(pin['assets'])==3 and sum(x['size'] for x in pin['assets'].values())<=400_000_000 and len(TARGETS)==24 and sum(TARGETS.values())==420,'exact bounds')
 ap=work/'archive_state.json.gz';a=pin['archive'];fetch('https://raw.githubusercontent.com/cstrohwork/aibank/'+pin['current_main']+'/CapitalSignal/data/history/archive_state.json.gz',ap,a['bytes'],blob=a['git_blob'])
 with gzip.open(ap,'rb') as f:raw=f.read(350_000_001)
 need(len(raw)<=350_000_000,'archive decompressed bound');archive=decode(raw);del raw
 sources={s['accession']:s for s in pin['sources']};rows={k:archive[k] for k in sources}
 roster=[]
 for k,r in archive.items():
  if r.get('form') in ('N-PX','N-PX/A') and str(r.get('filing_date','')).startswith('2026') and r.get('cik') in {s['cik'] for s in sources.values()}:
   roster.append({'accession':k,'cik':r['cik'],'form':r['form'],'filed':r['filing_date'],'sha256':r.get('sha256'),'raw_bytes':r.get('raw_bytes'),'status':r.get('status'),'asset_url':r.get('release_asset_url')})
 archive_count=len(archive);targets=[r for r in archive.values() if r.get('form') in ('N-PX','N-PX/A') and str(r.get('filing_date','')).startswith('2026')]
 npx_archive={'metadata_records':len(targets),'source_pinned':sum(r.get('status')=='archived' and bool(re.fullmatch('[0-9a-f]{64}',str(r.get('sha256')))) and type(r.get('raw_bytes')) is int and r['raw_bytes']>0 for r in targets)}
 need(set(x['accession'] for x in roster if x['cik']=='0001485894')==set(k for k,s in sources.items() if s['cik']=='0001485894') and set(x['accession'] for x in roster if x['cik']=='0001432353')=={'0001135428-26-000170','0001135428-26-000181'},'literal filer roster changed')
 del archive,targets
 report={'scope':'exact complete five-accession literal-filer family diagnostic; no canonical admissions or effective amendment decisions','main':pin['current_main'],'archive':{'sha256':hashpath(ap),'git_blob':a['git_blob'],'bytes':a['bytes'],'all_metadata':archive_count,'npx':npx_archive},'filer_archive_roster':sorted(roster,key=lambda x:(x['cik'],x['filed'],x['accession'])),'assets':{},'sources':{},'errors':[],'target_observations':[],'canonical_admissions':0,'annual_admissions':0,'sec_requests':0}
 db=sqlite3.connect(out/'review.sqlite');db.executescript("PRAGMA foreign_keys=ON; CREATE TABLE source(accession TEXT PRIMARY KEY,cik TEXT NOT NULL,form TEXT NOT NULL,filed TEXT NOT NULL,cycle TEXT NOT NULL,raw_sha256 TEXT NOT NULL,source_url TEXT NOT NULL,source_proposals INTEGER NOT NULL,cover_json TEXT NOT NULL); CREATE TABLE observation(target TEXT NOT NULL,accession TEXT NOT NULL REFERENCES source(accession),ordinal INTEGER NOT NULL,reported_isin TEXT,reported_cusip TEXT,issuer TEXT,disposition TEXT NOT NULL,content_sha256 TEXT NOT NULL,series_json TEXT,manager_json TEXT,canonical_mapping TEXT CHECK(canonical_mapping IS NULL),annual_admission INTEGER CHECK(annual_admission=0),PRIMARY KEY(target,accession,ordinal)); CREATE INDEX target_disposition ON observation(target,disposition,accession,ordinal); CREATE TABLE ballot(accession TEXT NOT NULL REFERENCES source(accession),ordinal INTEGER NOT NULL,content_sha256 BLOB NOT NULL CHECK(length(content_sha256)=32),series_json TEXT NOT NULL,manager_json TEXT NOT NULL,projected_sha256 BLOB NOT NULL CHECK(length(projected_sha256)=32),reported_isin TEXT,reported_cusip TEXT,direct_isin_count INTEGER NOT NULL CHECK(direct_isin_count IN (0,1)),context_sha BLOB CHECK(context_sha IS NULL OR length(context_sha)=32),context BLOB,fields BLOB NOT NULL,PRIMARY KEY(accession,ordinal)) WITHOUT ROWID; CREATE INDEX ballot_context ON ballot(accession,context_sha);")
 for name,asset in pin['assets'].items():
  path=work/name;fetch(asset['url'],path,asset['size'],digest=asset['sha256'])
  with tarfile.open(path,'r:') as t:
   members=collections.defaultdict(list)
   for m in t.getmembers():members[m.name].append(m)
   need(len(members['MANIFEST.json'])==1 and members['MANIFEST.json'][0].size<=4_000_000,'manifest bounds')
   mf=decode(t.extractfile(members['MANIFEST.json'][0]).read());need(isinstance(mf,list) and 0<len(mf)<=10000,'manifest structure');
   if 'manifest_sha256' in asset:need(len(mf)==asset['manifest_entries'] and sha(packed(mf))==asset['manifest_sha256'],'manifest pin')
   report['assets'][name]={'sha256':hashpath(path),'bytes':path.stat().st_size,'manifest_sha256':sha(packed(mf)),'manifest_rows':len(mf),'id':asset['id']}
   for k,s in sources.items():
    if s['asset']!=name:continue
    r=rows[k];need(r['sha256']==s['raw_sha256'] and r['raw_bytes']==s['raw_bytes'] and r['cik']==s['cik'] and r['form']==s['form'] and r['filing_date']==s['filed'] and r['raw_file']==s['member'] and r['source']==s['source'] and r['release_asset_sha256']==asset['sha256'] and r['release_asset_url']==asset['url'],'current archive pin mismatch')
    target={'accession':k,'member':s['member'],'sha256':s['raw_sha256'],'source':s['source']};need([x for x in mf if x.get('accession')==k]==[target],'exact manifest member')
    m=members[s['member']];need(len(m)==1 and m[0].isfile() and m[0].size==r['archive_bytes'] and 0<m[0].size<=35_000_000,'member bound')
    try:
     p,n,obs,ballots=read_source(t.extractfile(m[0]).read(),r,s)
     with db:
      db.execute('INSERT INTO source VALUES(?,?,?,?,?,?,?,?,?)',(k,s['cik'],s['form'],s['filed'],p['reporting_cycle_literal'],s['raw_sha256'],s['source'],n,packed(p['cover']).decode()))
      db.executemany('INSERT INTO ballot VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',[(k,*x) for x in ballots])
      db.executemany('INSERT INTO observation VALUES(?,?,?,?,?,?,?,?,?,?,NULL,0)',[(o['target'],k,o['ordinal'],o['reported_isin'],o['reported_cusip'],o['issuer'],o['disposition'],o['content_sha256'],packed(o['series']).decode(),packed(o['manager']).decode()) for o in obs])
     report['sources'][k]={'source':s,'current_archive_row_sha256':sha(packed(r)),'prior_screen_archive_row_sha256':s.get('archive_row_sha256'),'proof':p,'source_proposals':n,'target_observation_counts':dict(collections.Counter((o['target']+'|'+o['disposition']) for o in obs))}
     report['target_observations'] += [o for o in obs if o['target']==pin['target']]
    except (ValueError,RuntimeError,OSError,ET.ParseError,sqlite3.Error) as e:report['errors'].append({'accession':k,'error':str(e)})
  path.unlink()
 report['sql_counts']={'ballots':db.execute('SELECT count(*) FROM ballot').fetchone()[0],'sources':db.execute('SELECT count(*) FROM source').fetchone()[0],'observations':db.execute('SELECT count(*) FROM observation').fetchone()[0],'disposition':dict(db.execute('SELECT disposition,count(*) FROM observation GROUP BY disposition')),'target_by_accession':db.execute('SELECT accession,disposition,count(*) FROM observation WHERE target=? GROUP BY accession,disposition ORDER BY accession,disposition',(pin['target'],)).fetchall()}
 need(db.execute('PRAGMA integrity_check').fetchone()==('ok',) and not db.execute('PRAGMA foreign_key_check').fetchall(),'SQL integrity')
 report['family_comparison']=compare_family(db)
 need({k:v['ballot_multiset_sha256'] for k,v in report['family_comparison']['accessions'].items() if k in pin['prior_exact_ballot_multiset_sha256']}==pin['prior_exact_ballot_multiset_sha256'],'prior exact full ballot vectors changed')
 report['isin_only_projection']=compare_projection(db)
 report['unique_context_field_comparison']=context_compare(db)
 db.close();report['seconds']=round(time.monotonic()-start,3);(out/'report.json').write_bytes(packed(report)+b'\n')
 manifest={p.name:{'bytes':p.stat().st_size,'sha256':hashpath(p)} for p in sorted(out.iterdir())};(out/'manifest.json').write_bytes(packed(manifest)+b'\n')
 print('NPX_TARGET_SUMMARY '+json.dumps({'sql':report['sql_counts'],'errors':report['errors'],'archive':report['archive'],'seconds':report['seconds'],'manifest':manifest},sort_keys=True),flush=True)
def readback(out):
 m=decode((out/'manifest.json').read_bytes())
 for name,p in m.items():need((out/name).stat().st_size==p['bytes'] and hashpath(out/name)==p['sha256'],'retained artifact checksum')
 report=decode((out/'report.json').read_bytes())
 db=sqlite3.connect((out/'review.sqlite').resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
 need(db.execute('pragma integrity_check').fetchone()==('ok',) and not db.execute('pragma foreign_key_check').fetchall(),'retained SQL integrity')
 need(db.execute('select count(*) from source').fetchone()[0]==report['sql_counts']['sources'] and db.execute('select count(*) from observation').fetchone()[0]==report['sql_counts']['observations'],'retained SQL row counts')
 rows=db.execute('SELECT accession,ordinal,reported_isin,reported_cusip,issuer,disposition,content_sha256 FROM observation WHERE target=? ORDER BY accession,ordinal',(pin['target'],)).fetchall()
 expected=sorted([[o['accession'],o['ordinal'],o['reported_isin'],o['reported_cusip'],o['issuer'],o['disposition'],o['content_sha256']] for o in report['target_observations']],key=lambda x:(x[0],x[1]))
 need([list(x) for x in rows]==expected,'target exact reverse readback')
 need(db.execute('select count(*) from ballot').fetchone()[0]==report['sql_counts']['ballots'] and compare_family(db)==report['family_comparison'],'exact full ballot reverse readback')
 need(compare_projection(db)==report['isin_only_projection'],'exact direct ISIN projection reverse readback')
 need(context_compare(db)==report['unique_context_field_comparison'],'exact context field comparison reverse readback')
 need(db.execute('select count(*) from observation where canonical_mapping is not null or annual_admission<>0').fetchone()==(0,),'no admission')
 print('NPX_TARGET_PERSISTED '+json.dumps({'manifest':m,'target_rows':rows,'target_rows_sha256':sha(packed(rows)),'source_cover':[{ 'accession':k,'cover':v['proof']['cover'],'source_proposals':v['source_proposals']} for k,v in report['sources'].items()],'filer_archive_roster':report['filer_archive_roster'],'errors':report['errors']},sort_keys=True),flush=True)
 need(not report['errors'] and report['sql_counts']['sources']==6,'targeted source recovery incomplete')
if __name__=='__main__':
 if sys.argv[1]=='build':main(pathlib.Path(sys.argv[2]),pathlib.Path(sys.argv[3]))
 else:readback(pathlib.Path(sys.argv[2]))
