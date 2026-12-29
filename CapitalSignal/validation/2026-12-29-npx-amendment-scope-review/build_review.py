import collections,decimal,gzip,hashlib,json,pathlib,re,sqlite3,xml.etree.ElementTree as ET
from amendment_scope import review_pair
P=pathlib.Path;root=P('npx-run');run=root/'run31';out=run/'amendment-evidence.sqlite'
def req(x,m):
 if not x:raise ValueError(m)
def hashb(b):return hashlib.sha256(b).hexdigest()
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def j(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def l(t):return t.rsplit('}',1)[-1]
def val(n,k):return [(x.text or '').strip() for x in n.iter() if l(x.tag)==k and (x.text or '').strip()]
def single(n,k):v=val(n,k);req(len(v)==1,'missing or duplicate '+k);return v[0]
def direct(n):return {l(x.tag):(x.text or '').strip() for x in n if not len(x)}
def tree(n,skip=False):return [n.tag,sorted(n.attrib.items()),(n.text or '').strip(),[tree(x,skip) for x in n if not(skip and l(x.tag)=='voteSeries')]]
def ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def number(v):
 if not v or v.upper() in ('NA','N/A','NONE'):return None
 return decimal.Decimal(v)
def conflict(row,splits):
 a=number(row.get('sharesVoted'));xs=[number(x.get('sharesVoted')) for x in splits]
 return bool(a is not None and xs and all(x is not None for x in xs) and a!=sum(xs,decimal.Decimal(0)))
req(__debug__ and not out.exists(),'no overwrite')
manifest=json.load((run/'source_manifest.json').open());arc=json.load(gzip.open(run/'archive_state.json.gz'));ledger=json.load((root/'ledger.json').open());prior=root/'CapitalSignal/validation/2026-12-28-npx-held-remaining-review.json'
req(sha(prior)=='138ab5ec6a0d3270c2e1e0009ebbb2299e4c1e283bd69617dfd10501d7f39f35','prior receipt pin')
held={r['accession']:r for r in json.load(prior.open())['records']};pins=json.load((root/'run28/pins.json').open())['v2']['partitions'];groups=collections.defaultdict(list);allrows={};scopes={};part={}
for r in manifest['records']:groups[r['source']['cik']].append(r)
tables=('archive_inventory','filings','proposals','vote_splits','proposal_categories','proposal_series','proposal_managers','ingestion_errors','proposal_vote_metrics','vote_split_classifications','vote_eligibility')
with sqlite3.connect(out) as e:
 e.executescript('''PRAGMA foreign_keys=ON;CREATE TABLE scope(accession TEXT PRIMARY KEY,cik TEXT NOT NULL,report_type TEXT NOT NULL,source_sha256 TEXT NOT NULL,source_url TEXT NOT NULL,scope_json TEXT NOT NULL,admission INT NOT NULL CHECK(admission=0));CREATE INDEX scope_cik ON scope(cik);CREATE TABLE source_ballot(accession TEXT NOT NULL REFERENCES scope(accession),ordinal INT NOT NULL,raw_fields TEXT NOT NULL,splits TEXT NOT NULL,topics TEXT NOT NULL,series TEXT NOT NULL,manager_tokens TEXT NOT NULL,full_tree TEXT NOT NULL,without_series TEXT NOT NULL,quantity_conflict INT NOT NULL,PRIMARY KEY(accession,ordinal));CREATE TABLE pair_review(original TEXT REFERENCES scope(accession),amendment TEXT REFERENCES scope(accession),review_json TEXT NOT NULL,admission INT NOT NULL CHECK(admission=0),PRIMARY KEY(original,amendment));''')
 legacy_pins=[]
 for cik,records in sorted(groups.items()):
  partition=int(cik)%64;pin=next(p for p in pins if p['partition']==partition);p=root/'run28'/f'p{partition:02d}.sqlite';mp=root/'run28'/f'p{partition:02d}.json'
  if partition not in part:
   req(sha(p)==pin['raw_database_sha256'] and sha(mp)==pin['raw_manifest_sha256'],'actual partition pins');part[partition]={'database_sha256':sha(p),'manifest_sha256':sha(mp),'bytes':p.stat().st_size}
  db=ro(p);expected={r['accession'] for r in records};req(expected=={x['accession'] for x in ledger if x['reporting_investor_id']=='cik:'+cik}=={a for a,v in arc.items() if v['cik']==cik and v['form'] in ('N-PX','N-PX/A') and v['filing_date'].startswith('2026-')}=={x[0] for x in db.execute('select accession from archive_inventory where filer_cik=?',(cik,))},'complete roster')
  for r in sorted(records,key=lambda x:x['accession']):
   a=r['accession'];s=r['source'];lg=r['ledger'];req(s==arc[a] and lg['source_raw_sha256']==s['sha256'],'archive exact')
   b=(run/'originals'/(a+'.txt.gz')).read_bytes();raw=gzip.decompress(b);req(hashb(b)==r['gzip_sha256'] and hashb(raw)==s['sha256'] and len(raw)==s['raw_bytes'],'raw pins')
   header=raw.split(b'<SEC-HEADER>',1)[1].split(b'</SEC-HEADER>',1)[0]
   for k,v in [('ACCESSION NUMBER',a),('CONFORMED SUBMISSION TYPE',s['form']),('CENTRAL INDEX KEY',cik),('CONFORMED PERIOD OF REPORT','20260630'),('FILED AS OF DATE',s['filing_date'].replace('-',''))]:req(re.findall(rb'(?im)^\s*'+k.encode()+rb':\s*([^\r\n]+)',header)==[v.encode()],'header '+k)
   docs=[ET.fromstring(x) for x in re.findall(rb'<XML>\s*(.*?)</XML>',raw,re.S|re.I)];c=docs[0];cover=next(x for x in c.iter() if l(x.tag)=='coverPage');person=next(x for x in cover if l(x.tag)=='reportingPerson')
   req(single(c,'cik')==cik and single(c,'submissionType')==s['form'] and single(c,'periodOfReport')=='06/30/2026' and single(c,'yearOrQuarter')=='YEAR' and single(c,'reportCalendarYear')=='2026' and single(c,'liveTestFlag')=='LIVE','cover scope')
   mgr=[tree(x) for x in c.iter() if l(x.tag)=='otherManagers2'];counts=val(c,'otherIncludedManagersCount');seriescount=val(c,'seriesCount')
   sgml=[x.decode().strip() for x in re.findall(rb'<SERIES-ID>\s*([^\r\n<]+)',header)];owners=re.findall(rb'<OWNER-CIK>\s*([^\r\n<]+)',header);req(len(owners)==len(sgml) and all(x.decode().strip()==cik for x in owners),'series owner')
   isheld=lg['disposition']=='ingestion_held';report=single(c,'reportType');amend=[x for k in ('isAmendment','amendmentNo','amendmentType') for x in val(c,k)]
   sc={'accession':a,'cik':cik,'date':s['filing_date'],'form':s['form'],'period':'2026-06-30','report_type':report,'registrant_type':single(c,'registrantType'),'file_number':single(cover,'fileNumber'),'person':single(person,'name'),'lei':single(cover,'leiNumber'),'amendment':amend,'declared_series':val(c,'idOfSeries'),'header_series':val(c,'seriesId'),'sgml_series':sgml,'series_count':int(seriescount[0]) if seriescount else None,'manager_count':counts[0] if counts else None,'manager_definitions':mgr,'explanatory':val(c,'explanatoryChoice')+val(c,'explanatoryNotes'),'held':isheld,'source_sql_mismatch':0,'source_url':s['source'],'source_sha256':s['sha256']}
   inv=db.execute('select filer_cik,form,filing_date,source_url,raw_sha256 from archive_inventory where accession=?',(a,)).fetchall();req(inv==[(cik,s['form'],s['filing_date'],s['source'],s['sha256'])],'inventory')
   filings=db.execute('select report_period,report_type,amendment_type,parse_state,raw_sha256,proposal_count from filings where accession=?',(a,)).fetchall();errors=db.execute('select error from ingestion_errors where accession=?',(a,)).fetchall()
   if isheld:req(not filings and len(errors)==1 and held[a]['strict_first_error'] in errors[0][0],'held SQL witness')
   else:req(not errors and filings==[('2026-06-30',report,lg['amendment_type'],lg['parse_state'],s['sha256'],lg['as_filed_proposals'])],'loaded SQL filing')
   req(db.execute('select count(*) from annual_votes where accession=?',(a,)).fetchone()==(0,),'annual unchanged')
   rawrows=dict(db.execute('select ordinal,raw_fields from proposals where accession=?',(a,)));spl=collections.defaultdict(list);buckets=[collections.defaultdict(set) for _ in range(3)]
   for i,k,x in db.execute('select ordinal,split_ordinal,raw_fields from vote_splits where accession=? order by ordinal,split_ordinal',(a,)):spl[i].append((k,json.loads(x)))
   for k,(t,col) in enumerate([('proposal_categories','category'),('proposal_series','series_id'),('proposal_managers','manager_reference')]):
    for i,x in db.execute(f'select ordinal,{col} from {t} where accession=?',(a,)):buckets[k][i].add(x)
   req(len(docs) in (1,2) and (len(docs)==1)==('NOTICE' in report),'notice document')
   nodes=[] if len(docs)==1 else [x for x in docs[1].iter() if l(x.tag)=='proxyTable'];rows=[]
   for i,n in enumerate(nodes,1):
    row=direct(n);splits=[direct(x) for x in n.iter() if l(x.tag)=='voteRecord'];topics=val(n,'categoryType');series=val(n,'voteSeries');tokens=[v for x in n.iter() if l(x.tag)=='voteManager' for v in ([(x.text or '').strip()] if (x.text or '').strip() else val(x,'otherManager'))]
    cf=conflict(row,splits);rr={'ordinal':i,'raw':row,'splits':splits,'topics':topics,'series':series,'manager_tokens':tokens,'tree':tree(n),'without_series':tree(n,True),'conflict':cf};rows.append(rr)
    if not isheld:
     req(json.loads(rawrows[i])==row and spl[i]==list(enumerate(splits,1)) and [set(topics),set(series)]==[d[i] for d in buckets[:2]],'legacy raw/split/topic/series '+a+' '+str(i))
     if set(tokens)!=buckets[2][i]:sc['source_sql_mismatch']+=1
   sc.update(rows=len(rows),splits=sum(len(x['splits']) for x in rows),topics=sum(len(x['topics']) for x in rows),series_tokens=sum(len(x['series']) for x in rows),manager_tokens=sum(len(x['manager_tokens']) for x in rows),numeric_conflicts=sum(x['conflict'] for x in rows),ballot_series=sorted({v for x in rows for v in x['series']}),series_token_counts=dict(collections.Counter(v for x in rows for v in x['series'])),unscoped_rows=sum(not x['series'] for x in rows),manager_token_counts=dict(collections.Counter(v for x in rows for v in x['manager_tokens'])),nvda_rows=sum(x['raw'].get('cusip')=='67066G104' for x in rows),kdp_rows=sum(x['raw'].get('cusip')=='49271V100' for x in rows))
   if isheld:
    h=held[a];req(not rawrows and not spl and (sc['rows'],sc['splits'],sc['topics'],sc['series_tokens'],sc['manager_tokens'],sc['numeric_conflicts'])==(h['source_rows'],h['counts']['splits'],h['counts']['topics'],h['counts']['series'],h['counts']['scoped_manager_tokens'],h['counts']['strict_row_rejected']),'held receipt count replay')
    sc['held_error']=errors[0][0];sc['numeric_conflict_ordinals']=[x['ordinal'] for x in rows if x['conflict']]
   else:req(len(rows)==len(rawrows)==lg['as_filed_proposals'] and sc['splits']==sum(len(x) for x in spl.values()),'loaded counts')
   allrows[a]=rows;scopes[a]=sc;e.execute('insert into scope values(?,?,?,?,?,?,0)',(a,cik,report,s['sha256'],s['source'],j(sc)))
   e.executemany('insert into source_ballot values(?,?,?,?,?,?,?,?,?,?)',[(a,x['ordinal'],j(x['raw']),j(x['splits']),j(x['topics']),j(x['series']),j(x['manager_tokens']),j(x['tree']),j(x['without_series']),int(x['conflict'])) for x in rows])
   for t in tables:
    cols=[z[1:3] for z in db.execute(f'pragma table_info({t})')];q=','.join('"'+x[0]+'"' for x in cols)
    if not e.execute('select 1 from sqlite_master where name=?',('legacy_'+t,)).fetchone():
     e.execute('create table legacy_'+t+'('+','.join('"'+n+'" '+typ for n,typ in cols)+',FOREIGN KEY(accession) REFERENCES scope(accession))');e.execute(f'create index legacy_{t}_accession on legacy_{t}(accession)')
    rr=list(db.execute(f'select {q} from {t} where accession=? order by {q}',(a,)));e.executemany('insert into legacy_'+t+' values('+','.join('?' for _ in cols)+')',rr)
    legacy_pins.append({'accession':a,'table':t,'rows':len(rr),'sha256':hashb(''.join(j(x)+'\n' for x in rr).encode())})
  db.close()
 pairs=[]
 for a,b in [('0001172661-26-004326','0001172661-26-004330'),('0001580642-26-004508','0001580642-26-005987'),('0001580642-26-005798','0001580642-26-006001')]:
  x,y=scopes[a],scopes[b];before,after=allrows[a],allrows[b];roster=[r for r in scopes.values() if r['cik']==x['cik']];d=review_pair([r[0] for r in ro(root/'run28'/f'p{int(x["cik"])%64:02d}.sqlite').execute('select accession from archive_inventory where filer_cik=?',(x['cik'],))],roster,x,y,before,after);f=lambda rows:collections.Counter(j(z['without_series']) for z in rows)
  d.update(original=a,amendment=b,whole_tree_multiset_overlap=sum((collections.Counter(j(z['tree']) for z in before)&collections.Counter(j(z['tree']) for z in after)).values()),nonseries_multiset_overlap=sum((f(before)&f(after)).values()),nonseries_order_equal=len(before)==len(after) and all(u['without_series']==v['without_series'] for u,v in zip(before,after)),original_rows=len(before),amended_rows=len(after),manager_definitions_equal=x['manager_definitions']==y['manager_definitions'],original_series=x['ballot_series'],amendment_series=y['ballot_series'])
  pairs.append(d);e.execute('insert into pair_review values(?,?,?,0)',(a,b,j(d)))
with ro(out) as db:req(db.execute('pragma integrity_check').fetchall()==[('ok',)] and not db.execute('pragma foreign_key_check').fetchall(),'integrity')
rec={'scope':'Review-only actual raw and exact legacy SQL extraction; full CIK roster with held and notice records, zero admission; parent evidence unchanged.','archive':manifest['archive'],'source_accessions':len(scopes),'partitions':part,'scopes':list(scopes.values()),'pairs':pairs,'source_rows':sum(x['rows'] for x in scopes.values()),'source_splits':sum(x['splits'] for x in scopes.values()),'loaded_rows':sum(x['rows'] for x in scopes.values() if not x['held']),'loaded_splits':sum(x['splits'] for x in scopes.values() if not x['held']),'held_rows':sum(x['rows'] for x in scopes.values() if x['held']),'held_splits':sum(x['splits'] for x in scopes.values() if x['held']),'strict_quantity_conflicts':sum(x['numeric_conflicts'] for x in scopes.values()),'nested_manager_legacy_mismatch_rows':sum(x['source_sql_mismatch'] for x in scopes.values()),'legacy_pins':legacy_pins,'prior_held_receipt_sha256':sha(prior),'sqlite_sha256':sha(out),'sqlite_bytes':out.stat().st_size,'new_admissions':0}
(run/'review.json').write_text(json.dumps(rec,indent=2)+'\n');print({k:v for k,v in rec.items() if k not in ('scopes','legacy_pins')})
