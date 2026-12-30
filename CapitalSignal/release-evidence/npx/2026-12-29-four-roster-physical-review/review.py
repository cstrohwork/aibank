"""Exact raw-to-physical SQL and cycle/series/opposition audit; no annual admission.
Independent source calculation uses Decimal; SQL view's REAL values compared only
within floating-point tolerance. Source identifiers remain as filed, not master IDs."""
import collections,datetime,decimal,gzip,hashlib,json,math,pathlib,re,sqlite3,sys,xml.etree.ElementTree as ET
D=decimal.Decimal;P=pathlib.Path
def j(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def h(b):return hashlib.sha256(b).hexdigest()
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def local(n):return n.tag.rsplit('}',1)[-1]
def vals(e,k):return [(n.text or '').strip() for n in e.iter() if local(n)==k and (n.text or '').strip()]
def direct(e):return {local(n):(n.text or '').strip() for n in e if not len(n)}
def one(e,k):
 v=vals(e,k);assert len(v)==1,(k,v);return v[0]
def dec(s):
 if s is None or not s or s.upper() in ('NA','N/A','NONE'):return None
 v=D(s);assert v.is_finite() and v>=0;return v
CAST={'FOR','AGAINST','ABSTAIN','WITHHOLD','ONE_YEAR','TWO_YEARS','THREE_YEARS'}
DIRECTIONS={x:x for x in ['FOR','AGAINST','ABSTAIN','WITHHOLD']}
DIRECTIONS.update({'ONE YEAR':'ONE_YEAR','1 YEAR':'ONE_YEAR','TWO YEARS':'TWO_YEARS','2 YEARS':'TWO_YEARS','THREE YEARS':'THREE_YEARS','3 YEARS':'THREE_YEARS','NO VOTE':'NOT_VOTED','NOT VOTED':'NOT_VOTED','DID NOT VOTE':'NOT_VOTED'})
def direction(s,q,zero):
 token=' '.join((s or '').upper().split())
 v=DIRECTIONS.get(token,'UNRESOLVED')
 if zero and token in ('DO NOT VOTE','NO SHARES VOTED'):v='NOT_VOTED'
 if v=='NOT_VOTED' and q!=0:v='UNRESOLVED'
 return v
def derive(fields,splits):
 total=dec(fields.get('sharesVoted'));loaned=dec(fields.get('sharesOnLoan'));q=[dec(x.get('sharesVoted')) for x in splits]
 complete=bool(q) and None not in q;ss=sum(q,D(0)) if complete else None;zero=total==0 and complete and ss==0
 cs=[direction(x.get('howVoted'),v,zero) for x,v in zip(splits,q)]
 cast=sum((v for c,v in zip(cs,q) if c in CAST and v is not None),D(0));explicit='NOT_VOTED' in cs
 amb=any(c=='UNRESOLVED' and v!=0 for c,v in zip(cs,q))
 if total is None:status='missing_reported_total'
 elif complete and ss!=total:status='numeric_mismatch'
 elif total==0 and (not q or zero):status='zero_voted'
 elif not complete:status='missing_vote_detail'
 elif amb or cast!=total:status='unresolved_direction'
 else:status='reconciled'
 trusted=total if status in ('reconciled','zero_voted') else None
 result=(status,total,loaned,ss,cast if status in ('reconciled','zero_voted','unresolved_direction') else None,total-cast if status=='unresolved_direction' else None,trusted,int(explicit))
 if status!='reconciled' or total<=0:return result,cs,[None]*8
 frequency=any(c in ('ONE_YEAR','TWO_YEARS','THREE_YEARS') for c in cs)
 against=sum((v for c,v in zip(cs,q) if c=='AGAINST'),D(0))
 # Source explicitly reports alignment in managementRecommendation; distinct from howVoted.
 def mg(kind):return sum((v for s,c,v in zip(splits,cs,q) if c in CAST and ((s.get('managementRecommendation') or '').strip().upper()==kind if kind!='UNKNOWN' else (s.get('managementRecommendation') or '').strip().upper() not in ('FOR','AGAINST','NONE'))),D(0))
 opp,align,none,unknown=(mg(k) for k in ('AGAINST','FOR','NONE','UNKNOWN'))
 assert opp+align+none+unknown==total
 return result,cs,[total,None if frequency else total,None if frequency else against,opp,align,opp+align,none,unknown]
def numeq(a,b):
 if a is None or b is None:return a is None and b is None
 return math.isclose(float(a),float(b),rel_tol=1e-12,abs_tol=1e-10)
def digest_table(db,table,columns,a):
 rows=db.execute(f'SELECT {columns} FROM {table} WHERE accession=? ORDER BY {columns}',(a,)).fetchall()
 return rows,{'count':len(rows),'sha256':h(j(rows).encode())}
def scope_gate(scopes):
 if any(x['form']=='N-PX/A' for x in scopes):
  cycles=collections.defaultdict(list)
  for x in scopes:cycles[x['report_period']].append(x['accession'])
  originals={x['report_period'] for x in scopes if x['form']=='N-PX'};amendments={x['report_period'] for x in scopes if x['form']=='N-PX/A'}
  return {'decision':'hold_amendment_scope_requires_review' if originals&amendments else 'hold_cross_cycle_amendments_without_same_cycle_original','reporting_cycle_rosters':dict(cycles),'amendment_periods_without_original':sorted(amendments-originals),'amendment_fields':[x['amendment_fields'] for x in scopes],'current_cycle_original_only_rows':sum(x['proposals'] for x in scopes if x['form']=='N-PX' and x['report_period']=='2026-06-30' and x['report_period'] not in amendments),'prior_cycle_amendment_rows':sum(x['proposals'] for x in scopes if x['form']=='N-PX/A' and x['report_period']!='2026-06-30'),'annual_admission':0}
 errors=[];seen=set();overlap=set();ids=set();notice_series=set();vote_series=collections.Counter();undeclared={};unused={}
 for x in scopes:
  series=x['cover_series'];s=set(series);overlap|=seen&s;seen|=s
  ids.add((x['cik'],x['file_number'],tuple(x['person']),tuple(x['lei'])))
  if x['form']!='N-PX' or x['report_period']!='2026-06-30' or x['registrant_type']!='RMIC':errors.append('form_or_cycle_or_registrant')
  if x['amendment_fields'] and x['amendment_fields']!=['N']:errors.append('unexpected_amendment')
  if not series or len(s)!=len(series) or set(x['header_series'])!=s or set(x['sgml_series'])!=s or len(x['header_series'])!=len(s) or len(x['sgml_series'])!=len(s) or x['series_count']!=[str(len(s))]:errors.append('series_declaration_conflict')
  if x['manager_count'] not in ([],['0']) or x['manager_refs'] or x['explanation_flag']!=['N'] or x['explanatory_notes']:errors.append('manager_or_explanatory_scope')
  if x['report_type']=='FUND NOTICE REPORT':
   notice_series.update(s)
   if x['proposals'] or x['splits'] or x['ballot_series'] or x['vote_table_present']:errors.append('notice_contains_ballot')
  elif x['report_type']=='FUND VOTING REPORT':
   vote_series.update(x['ballot_series']);undeclared[x['accession']]=sorted(set(x['ballot_series'])-s);unused[x['accession']]=sorted(s-set(x['ballot_series']))
   if not x['proposals'] or x['unscoped_rows'] or set(x['ballot_series'])!=s:errors.append('ballot_scope_incomplete')
  else:errors.append('unexpected_report_type')
  if x['metric_status'].get('numeric_mismatch',0):errors.append('numeric_conflict')
 if len(ids)!=1:errors.append('reporting_person_identity_not_consistent')
 if any(not i[1] or not i[2] or not i[3] for i in ids):errors.append('reporting_person_identity_incomplete')
 ballot_notice_overlap={k:v for k,v in vote_series.items() if k in notice_series}
 if ballot_notice_overlap:errors.append('actual_ballot_series_overlaps_notice')
 if overlap:errors.append('series_overlap')
 if not any(x['report_type']=='FUND VOTING REPORT' for x in scopes):errors.append('no_voting_report')
 return {'decision':'review_only_disjoint_series' if not errors else 'hold_scope_conflict','reasons':sorted(set(errors)),'distinct_series':len(seen),'overlapping_declared_series':sorted(overlap),'actual_ballot_series_overlaps_notice':ballot_notice_overlap,'undeclared_ballot_series_by_accession':undeclared,'declared_without_ballots_by_accession':unused,'annual_admission':0}
def run(root,out):
 if not __debug__:raise RuntimeError('assertions required')
 mp=out/'source_manifest.json';m=json.load(mp.open());assert len(m['records'])==15
 target=out/'review.sqlite';assert not target.exists()
 partitions={x['partition']:x for x in m['partitions']}
 dbs={n:ro(root/p['relative_db_path']) for n,p in partitions.items()}
 scopes=[];total_counts=collections.Counter()
 with sqlite3.connect(target) as w:
  w.executescript('''PRAGMA foreign_keys=ON;
CREATE TABLE accession_scope(accession TEXT PRIMARY KEY,cik TEXT NOT NULL,report_period TEXT NOT NULL,source_sha256 TEXT NOT NULL,source_url TEXT NOT NULL,evidence_json TEXT NOT NULL,annual_admission INTEGER NOT NULL CHECK(annual_admission=0));
CREATE INDEX by_cik ON accession_scope(cik,report_period);
CREATE TABLE ballot_witness(accession TEXT NOT NULL REFERENCES accession_scope(accession),ordinal INTEGER NOT NULL,source_row_sha256 TEXT NOT NULL,cusip TEXT,metric_status TEXT NOT NULL,classifications_json TEXT NOT NULL,opposition_json TEXT NOT NULL,eligible_shares TEXT CHECK(eligible_shares IS NULL),PRIMARY KEY(accession,ordinal));
CREATE INDEX by_cusip ON ballot_witness(cusip);
CREATE TABLE table_witness(accession TEXT NOT NULL REFERENCES accession_scope(accession),table_name TEXT NOT NULL,row_count INTEGER NOT NULL,sha256 TEXT NOT NULL,PRIMARY KEY(accession,table_name));''')
  for record in m['records']:
   r,l=record['source'],record['ledger'];a=r['accession'];cik=r['cik'];db=dbs[int(cik)%64]
   z=(out/'originals'/f'{a}.txt.gz').read_bytes();raw=gzip.decompress(z);assert h(z)==record['gzip_sha256'] and len(raw)==r['raw_bytes'] and h(raw)==r['sha256']==l['source_raw_sha256']
   head=raw.split(b'<SEC-HEADER>',1)[1].split(b'</SEC-HEADER>',1)[0]
   docs=re.findall(rb'<XML>\s*(.*?)</XML>',raw,re.S|re.I);assert len(docs) in (1,2) and not any(re.search(rb'<!DOCTYPE|<!ENTITY',x,re.I) for x in docs)
   roots=[ET.fromstring(x) for x in docs];c=roots[0];assert local(c)=='edgarSubmission'
   period=datetime.datetime.strptime(one(c,'periodOfReport'),'%m/%d/%Y').date().isoformat()
   for key,v in [('ACCESSION NUMBER',a),('CONFORMED SUBMISSION TYPE',r['form']),('CENTRAL INDEX KEY',cik),('CONFORMED PERIOD OF REPORT',period.replace('-','')),('FILED AS OF DATE',r['filing_date'].replace('-',''))]:
    assert re.findall(rb'(?im)^\s*'+key.encode()+rb':\s*([^\r\n]+)',head)==[v.encode()],(a,key)
   report=one(c,'reportType');am=vals(c,'amendmentType');cover=next(x for x in c.iter() if local(x)=='coverPage')
   assert one(c,'cik')==cik and one(c,'submissionType')==r['form'] and one(c,'liveTestFlag')=='LIVE'
   assert (period,report,am[0] if am else None)==(l['report_period'],l['report_type'],l['amendment_type'])
   assert db.execute('select filer_cik,form,filing_date,source_url,raw_sha256 from archive_inventory where accession=?',(a,)).fetchall()==[(cik,r['form'],r['filing_date'],r['source'],r['sha256'])]
   sql={};witness={}
   for t,cols in [('proposals','ordinal,raw_fields'),('vote_splits','ordinal,split_ordinal,raw_fields'),('proposal_categories','ordinal,category'),('proposal_series','ordinal,series_id'),('proposal_managers','ordinal,manager_reference'),('proposal_vote_metrics','ordinal,status,reported_voted,reported_loaned,split_sum,classified_voted,unresolved_direction_shares,trusted_voted,explicit_no_vote'),('vote_split_classifications','ordinal,split_ordinal,classification'),('vote_eligibility','ordinal,eligible_shares'),('annual_votes','ordinal'),('filings','report_period,report_type,amendment_type,parse_state,raw_sha256,proposal_count'),('ingestion_errors','error,attempts')]:
    sql[t],witness[t]=digest_table(db,t,cols,a)
   assert sql['filings']==[(period,report,l['amendment_type'],l['parse_state'],r['sha256'],l['as_filed_proposals'])] and not sql['ingestion_errors'] and not sql['annual_votes'] and not sql['vote_eligibility']
   assert db.execute('select count(*) from as_filed_vote_participation where accession=? and (eligible_shares is not null or eligible_not_voted is not null or participation_rate is not null)',(a,)).fetchone()==(0,)
   opposition={row[0]:row[1:] for row in db.execute('SELECT ordinal,reconciled_cast_shares,proposal_opposition_denominator,against_proposal_shares,against_management_shares,aligned_management_shares,management_alignment_denominator,no_recommendation_shares,unknown_management_shares FROM as_filed_proposal_opposition WHERE accession=?',(a,))}
   proposals={i:json.loads(x) for i,x in sql['proposals']}
   buckets={t:collections.defaultdict(list) for t in ['vote_splits','proposal_categories','proposal_series','proposal_managers','vote_split_classifications']}
   for t,b in buckets.items():
    for i,*x in sql[t]:b[i].append(x)
   metrics={row[0]:row[1:] for row in sql['proposal_vote_metrics']}
   if len(roots)==2:assert local(roots[1])=='proxyVoteTable';ballots=[x for x in roots[1].iter() if local(x)=='proxyTable']
   else:ballots=[]
   seen=set();bs=collections.Counter();counts=collections.Counter();directions=collections.Counter();mgmt=collections.Counter();rows=[];unscoped=0;manager_refs=0;nested_refs=collections.Counter();legacy_omitted_nested=0
   for i,n in enumerate(ballots,1):
    f=direct(n);s=[direct(x) for x in n.iter() if local(x)=='voteRecord'];cats=vals(n,'categoryType');series=vals(n,'voteSeries');mgrs=vals(n,'voteManager');nested=vals(n,'otherManager')
    if f.get('issuerName','').upper() in ('NONE','0','N/A','') and f.get('voteDescription','').upper() in ('NONE','0','N/A',''):
     assert i not in proposals;continue
    seen.add(i);assert proposals[i]==f and [[k,json.loads(x)] for k,x in buckets['vote_splits'][i]]==[[k,x] for k,x in enumerate(s,1)],(a,i,'raw')
    for t,v in [('proposal_categories',cats),('proposal_series',series),('proposal_managers',mgrs)]:
     assert {x[0] for x in buckets[t][i]}==set(v),(a,i,t)
    expected,cs,opp=derive(f,s);actual=metrics[i];assert expected[0]==actual[0] and expected[-1]==actual[-1] and all(x==dec(y) if y is not None else x is None for x,y in zip(expected[1:-1],actual[1:-1])),(a,i,expected,actual)
    assert buckets['vote_split_classifications'][i]==[[k,x] for k,x in enumerate(cs,1)]
    assert all(numeq(x,y) for x,y in zip(opp,opposition[i])),(a,i,opp,opposition[i])
    counts[expected[0]]+=1;counts['splits']+=len(s);counts['positive_voted_no_split']+=int(dec(f.get('sharesVoted')) not in (None,D(0)) and not s)
    counts['historical_management_dissent']+=int(opp[3] is not None and opp[3]>0);counts['against_proposal_rows']+=int(opp[2] is not None and opp[2]>0);counts['frequency_nonbinary']+=int(opp[0] is not None and opp[1] is None)
    counts['nvda']+=int(f.get('cusip')=='67066G104');counts['kdp']+=int(f.get('cusip')=='49271V100')
    directions.update(cs);mgmt.update((x.get('managementRecommendation') or '') for x in s);bs.update(series);unscoped+=not bool(series);manager_refs+=len(mgrs)+len(nested);nested_refs.update(nested);legacy_omitted_nested+=int(bool(set(nested)-{x[0] for x in buckets['proposal_managers'][i]}))
    rows.append((a,i,h(j([f,s,cats,series,mgrs,nested]).encode()),f.get('cusip'),expected[0],j(cs),j([str(x) if x is not None else None for x in opp]),None))
   assert seen==set(proposals)==set(metrics)==set(opposition) and len(seen)==l['as_filed_proposals']
   sgml=[x.decode().strip() for x in re.findall(rb'<SERIES-ID>\s*([^\r\n<]+)',head)]
   definitions=[direct(x) for container in c.iter() if local(container)=='otherManagers2' for x in container if local(x)=='investmentManagers']
   person=next(x for x in cover if local(x)=='reportingPerson')
   scope={'accession':a,'cik':cik,'filer':r['name'],'filing_date':r['filing_date'],'form':r['form'],'report_period':period,'report_type':report,'registrant_type':one(c,'registrantType'),'file_number':one(cover,'fileNumber'),'person':vals(person,'name'),'lei':vals(cover,'leiNumber'),'amendment_fields':vals(c,'isAmendment')+vals(c,'amendmentNo')+am,'explanation_flag':vals(c,'explanatoryChoice'),'explanatory_notes':vals(c,'explanatoryNotes'),'cover_series':vals(c,'idOfSeries'),'header_series':vals(c,'seriesId'),'sgml_series':sgml,'series_count':vals(c,'seriesCount'),'manager_count':vals(c,'otherIncludedManagersCount'),'manager_refs':manager_refs,'nested_manager_refs':dict(nested_refs),'manager_definitions':definitions,'legacy_sql_omitted_nested_manager_rows':legacy_omitted_nested,'notice_reasons':vals(c,'noticeExplanation'),'vote_table_present':len(roots)==2,'proposals':len(rows),'splits':counts['splits'],'ballot_series':dict(bs),'unscoped_rows':unscoped,'metric_status':{k:v for k,v in counts.items() if k in ('reconciled','zero_voted','missing_vote_detail','missing_reported_total','unresolved_direction','numeric_mismatch')},'diagnostics':dict(counts),'direction_literals':dict(directions),'management_literals':dict(mgmt),'source_url':r['source'],'raw_sha256':r['sha256'],'annual_admission':0}
   w.execute('insert into accession_scope values(?,?,?,?,?,?,0)',(a,cik,period,r['sha256'],r['source'],j(scope)));w.executemany('insert into ballot_witness values(?,?,?,?,?,?,?,?)',rows)
   w.executemany('insert into table_witness values(?,?,?,?)',[(a,t,v['count'],v['sha256']) for t,v in witness.items()])
   scopes.append(scope);total_counts.update(counts);print(a,period,report,len(rows),counts['splits'],flush=True)
  assert w.execute('pragma quick_check').fetchall()==[('ok',)] and not w.execute('pragma foreign_key_check').fetchall()
 for d in dbs.values():d.close()
 grouped=collections.defaultdict(list)
 for s in scopes:grouped[s['cik']].append(s)
 summary={'scope':'review only, held; no new annual or canonical admission','source_manifest_sha256':sha(mp),'sqlite_sha256':sha(target),'sqlite_bytes':target.stat().st_size,'filings':len(scopes),'proposals':sum(s['proposals'] for s in scopes),'totals':dict(total_counts),'cycles':dict(collections.Counter(s['report_period'] for s in scopes)),'proposals_by_cycle':dict(collections.Counter({period:sum(s['proposals'] for s in scopes if s['report_period']==period) for period in {s['report_period'] for s in scopes}})),'roster_decisions':{c:scope_gate(ss) for c,ss in grouped.items()},'accessions':scopes,'canonical_admission':0,'annual_admission':0}
 (out/'review.json').write_text(json.dumps(summary,indent=2)+'\n')
 print(json.dumps({k:v for k,v in summary.items() if k!='accessions'},indent=2))
if __name__=='__main__':run(*map(P,sys.argv[1:]))
