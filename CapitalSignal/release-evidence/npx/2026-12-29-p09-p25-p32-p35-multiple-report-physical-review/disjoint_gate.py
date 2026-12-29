"""Conservative same-cycle disjoint-series diagnostic; never canonical or annual admission.
A source series ID is not a verified investor identity. This module supplies
review eligibility only for independently verified exact complete CIK rosters.
"""
import collections, datetime, decimal, gzip, hashlib, json, pathlib, re, sqlite3, xml.etree.ElementTree as ET
P=pathlib.Path; CURRENT='2026-06-30'
def require(x,msg):
    if not x:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def canon(v):return json.dumps(v,sort_keys=True,separators=(',',':'))
def local(s):return s.rsplit('}',1)[-1]
def vals(e,k):return [(n.text or '').strip() for n in e.iter() if local(n.tag)==k and (n.text or '').strip()]
def one(e,k):
    v=vals(e,k); require(len(v)==1,'missing/duplicate '+k);return v[0]
def leaf(e):return {local(n.tag):(n.text or '').strip() for n in e if not len(n)}
def quantity(a):
    if not a or a.upper() in ('N/A','NA','NONE'):return None
    return decimal.Decimal(a)
def ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def review_scope(expected, scopes):
    """A strictly narrow diagnostic. No data is admitted; names are not identity.
    Any unknown or additional scope is held, including other managers or notes.
    """
    errors=[]
    ids=[s['accession'] for s in scopes];e=list(expected)
    if len(e)!=len(set(e)) or len(ids)!=len(set(ids)) or not e or set(ids)!=set(e):errors.append('incomplete_or_duplicate_roster')
    if len(scopes)<2:errors.append('multiple_reports_not_established')
    if len({(s['cik'],s['file_number'],s['person'],s['lei']) for s in scopes})!=1 or any(not all(s.get(k) for k in ('cik','file_number','person','lei')) for s in scopes):errors.append('reporting_person_identity_not_consistent')
    seen=set(); overlaps=set(); kinds=set()
    for x in scopes:
        kinds.add(x['report_type']);series=x['series_page'];ids_set=set(series)
        if x['registrant_type']!='RMIC' or x['report_type'] not in ('FUND VOTING REPORT','FUND NOTICE REPORT'):errors.append('not_fund_series_scope')
        if x['period']!=CURRENT or x['form']!='N-PX' or x['amendment_fields']:errors.append('cycle_form_or_amendment_conflict')
        if x['explanatory_choice']!='N' or x['explanatory_notes'] or x['other_manager_count'] not in (None,'0') or x['other_manager_references']:errors.append('manager_or_explanatory_scope_requires_review')
        if not series or len(series)!=len(ids_set) or any(not re.fullmatch(r'S[0-9]{9}',x) for x in series) or len(x['sgml_series'])!=len(ids_set) or set(x['sgml_series'])!=ids_set or len(x['xml_header_series'])!=len(ids_set) or set(x['xml_header_series'])!=ids_set or x['series_count']!=len(series):errors.append('series_declaration_conflict')
        overlaps.update(seen&ids_set);seen.update(ids_set)
        if x['report_type']=='FUND NOTICE REPORT':
            if x['rows']!=0 or x['ballot_series'] or x['splits']!=0 or x['vote_table_present']:errors.append('notice_contains_ballot')
        elif not x['rows'] or x['unscoped_rows'] or set(x['ballot_series'])!=ids_set or not x['vote_table_present']:errors.append('ballot_series_scope_incomplete')
        if x['strict_numeric_conflicts'] or x['source_sql_mismatch']:errors.append('source_row_mismatch')
    if overlaps:errors.append('series_overlap')
    if 'FUND VOTING REPORT' not in kinds:errors.append('no_voting_report')
    errors=sorted(set(errors))
    return {'decision':'review_only_disjoint_series_proof' if not errors else 'hold_for_scope_review','reasons':errors,'overlapping_series':sorted(overlaps),'distinct_declared_series':len(seen),'annual_admission':0}
def review_filing(record,path,db):
    a=record['accession'];r=record['source'];l=record['ledger']; raw=gzip.decompress(path.read_bytes());require(len(raw)==r['raw_bytes'] and sha(raw)==r['sha256']==l['source_raw_sha256'] and digest(path)==record['gzip_sha256'],'raw pin')
    header=raw.split(b'<SEC-HEADER>',1)[1].split(b'</SEC-HEADER>',1)[0]
    for k,v in [('ACCESSION NUMBER',a),('CONFORMED SUBMISSION TYPE','N-PX'),('CENTRAL INDEX KEY',r['cik']),('CONFORMED PERIOD OF REPORT','20260630'),('FILED AS OF DATE',r['filing_date'].replace('-',''))]:
        require(re.findall(rb'(?im)^\s*'+k.encode()+rb':\s*([^\r\n]+)',header)==[v.encode()],'SEC header '+k)
    docs=[ET.fromstring(m) for m in re.findall(rb'<XML>\s*(.*?)</XML>',raw,re.S|re.I)]; require(local(docs[0].tag)=='edgarSubmission' and len(docs) in (1,2),'document type')
    c=docs[0];require(one(c,'cik')==r['cik'] and one(c,'submissionType')=='N-PX' and one(c,'periodOfReport')=='06/30/2026' and one(c,'yearOrQuarter')=='YEAR' and one(c,'reportCalendarYear')=='2026' and one(c,'liveTestFlag')=='LIVE','cover scope')
    report=one(c,'reportType');require(report==l['report_type'],'report type')
    p=next(x for x in c.iter() if local(x.tag)=='coverPage');person=next(x for x in p if local(x.tag)=='reportingPerson');name=one(person,'name')
    inv=db.execute('select filer_cik,form,filing_date,source_url,raw_sha256 from archive_inventory where accession=?',(a,)).fetchall();require(inv==[(r['cik'],'N-PX',r['filing_date'],r['source'],r['sha256'])],'candidate inventory')
    f=db.execute('select report_period,report_type,amendment_type,parse_state,raw_sha256,proposal_count from filings where accession=?',(a,)).fetchall();require(f==[(CURRENT,report,None,l['parse_state'],r['sha256'],l['as_filed_proposals'])],'candidate cover SQL')
    require(db.execute('select count(*) from ingestion_errors where accession=?',(a,)).fetchone()==(0,),'candidate source hold');require(db.execute('select count(*) from annual_votes where accession=?',(a,)).fetchone()==(0,),'candidate annual gate changed')
    sgml_series=[v.decode().strip() for v in re.findall(rb'<SERIES-ID>\s*([^\r\n<]+)',header)]; owners=re.findall(rb'<OWNER-CIK>\s*([^\r\n<]+)',header);require(len(owners)==len(sgml_series) and all(x.decode().strip()==r['cik'] for x in owners),'SGML series owner')
    series_page=vals(c,'idOfSeries');sc=vals(c,'seriesCount');manager_count=vals(c,'otherIncludedManagersCount');require(len(sc)<=1 and len(manager_count)<=1,'cover count ambiguous')
    spouse={'accession':a,'cik':r['cik'],'form':'N-PX','period':CURRENT,'report_type':report,'registrant_type':one(c,'registrantType'),'file_number':one(c,'fileNumber'),'person':name,'lei':vals(c,'leiNumber')[0] if len(vals(c,'leiNumber'))==1 else None,
            'series_page':series_page,'sgml_series':sgml_series,'xml_header_series':vals(c,'seriesId'),'series_count':int(sc[0]) if sc else None,'explanatory_choice':one(c,'explanatoryChoice'),'explanatory_notes':bool(vals(c,'explanatoryNotes')),'other_manager_count':manager_count[0] if manager_count else None,
            'amendment_fields':{k:vals(c,k) for k in ('isAmendment','amendmentNo','amendmentType') if vals(c,k) and vals(c,k)!=['N']},'vote_table_present':len(docs)==2,'source_url':r['source'],'raw_sha256':r['sha256'],'raw_bytes':r['raw_bytes'],'asset_sha256':r['release_asset_sha256']}
    if len(docs)==2:require(local(docs[1].tag)=='proxyVoteTable','unexpected vote table'); ballots=[n for n in docs[1].iter() if local(n.tag)=='proxyTable']
    else:ballots=[]
    # Read all existing exact proposal/split/topic/series/manager SQL rows by accession.
    sqlrows={i:json.loads(d) for i,d in db.execute('select ordinal,raw_fields from proposals where accession=?',(a,))}; split=collections.defaultdict(list); buckets=[collections.defaultdict(set) for _ in range(3)]
    for i,j,x in db.execute('select ordinal,split_ordinal,raw_fields from vote_splits where accession=? order by ordinal,split_ordinal',(a,)):
        split[i].append((j,json.loads(x)))
    for k,(table,col) in enumerate([('proposal_categories','category'),('proposal_series','series_id'),('proposal_managers','manager_reference')]):
        for i,x in db.execute(f'select ordinal,{col} from {table} where accession=?',(a,)):buckets[k][i].add(x)
    num=0;count=0;splits=0;series=collections.Counter();managers=collections.Counter();unscoped=0;cusips=collections.Counter();raw_fingerprints=collections.Counter();dups=0
    for i,node in enumerate(ballots,1):
        v=leaf(node);sr=[leaf(n) for n in node.iter() if local(n.tag)=='voteRecord']; ss=vals(node,'voteSeries');cats=vals(node,'categoryType');mr=vals(node,'voteManager')
        if v.get('issuerName','').upper() in ('NONE','0','N/A','') and v.get('voteDescription','').upper() in ('NONE','0','N/A',''):
            require(i not in sqlrows,'placeholder became proposal');continue
        require(sqlrows.get(i)==v,'raw SQL proposal ordinal '+a+' '+str(i));require(split[i]==list(enumerate(sr,1)),'raw SQL split ordinal');require([set(cats),set(ss),set(mr)]==[z[i] for z in buckets],'SQL topic/series/manager scope')
        count+=1;splits+=len(sr);series.update(ss);managers.update(mr);unscoped+=not bool(ss);cusips[v.get('cusip')]+=1
        total=quantity(v.get('sharesVoted'));q=[quantity(x.get('sharesVoted')) for x in sr];num+=bool(total is not None and q and all(x is not None for x in q) and sum(q,decimal.Decimal(0))!=total)
        fp=sha(canon([v,sr,sorted(set(cats)),sorted(set(ss)),sorted(set(mr))]).encode());raw_fingerprints[fp]+=1
    require(count==len(sqlrows)==l['as_filed_proposals'] and splits==sum(len(x) for x in split.values()),'full proposal/split counts')
    metric_counts=dict(db.execute('select status,count(*) from proposal_vote_metrics where accession=? group by status',(a,)));require(sum(metric_counts.values())==count,'existing metrics coverage')
    require(db.execute('select count(*) from vote_eligibility where accession=?',(a,)).fetchone()==(0,),'unexpected eligibility evidence')
    spouse.update(rows=count,source_ordinals=len(ballots),splits=splits,ballot_series=dict(series),unscoped_rows=unscoped,other_manager_references=dict(managers),strict_numeric_conflicts=num,source_sql_mismatch=0,metric_status=metric_counts,nvda_rows=cusips['67066G104'],kdp_rows=cusips['49271V100'],raw_fingerprint_sequence_sha256=sha(canon(sorted(raw_fingerprints.items())).encode()),duplicate_looking_rows_within_filing=sum(x-1 for x in raw_fingerprints.values()),known_eligibility_rows=0,annual_gated_rows=0)
    return spouse,raw_fingerprints

def main():
    root=P('npx-run');run=root/'run30'; out=run/'series-review.json';require(not out.exists(),'no overwrite');manifest=json.load((run/'series_manifest.json').open());records=manifest['records'];pins=json.load((root/'run28/pins.json').open())['v2']['partitions'];ledger=json.load((root/'ledger.json').open());archive=json.load(gzip.open(root/'run29/archive_state.json.gz'));require(sha(canon(ledger).encode())=='a757e05fda37863f9e53919f848c05004d0fdfd22d6426eab4957f075882bb60','ledger SHA')
    require(digest(root/'run29/archive_state.json.gz')=='86f8e6b64331eeeb01750b7cb9211797fb611ab23af56bd1dc2b4e952a503f61','archive SHA')
    by=collections.defaultdict(list)
    for v in records:by[v['source']['cik']].append(v)
    sql={};used=[]
    for pin in pins:
        n=pin['partition'];p=root/'run28'/f'p{n:02d}.sqlite';require(digest(p)==pin['raw_database_sha256'],'partition pin')
        require(digest(root/'run28'/f'p{n:02d}.json')==pin['raw_manifest_sha256'],'partition manifest')
        sql[n]=ro(p);require(not sql[n].execute('select accession from archive_inventory where cast(filer_cik as integer)%64!=?',(n,)).fetchone(),'partition routing');used.append({'partition':n,'database_sha256':pin['raw_database_sha256'],'manifest_sha256':pin['raw_manifest_sha256'],'bytes':p.stat().st_size})
    results=[]
    for cik,vs in sorted(by.items()):
        db=sql[int(cik)%64];expected={x['accession'] for x in ledger if x['reporting_investor_id']=='cik:'+cik};indexed={a for a,x in archive.items() if x['cik']==cik and x['form'] in ('N-PX','N-PX/A') and x['filing_date'].startswith('2026-')};actual={a for a, in db.execute('select accession from archive_inventory where filer_cik=?',(cik,))};require(expected==indexed==actual=={x['accession'] for x in vs},'complete current CIK roster')
        scopes=[]; fingerprints=[]
        for rec in vs:
            require(rec['source']==archive[rec['accession']],'archive full object mismatch')
            s,fp=review_filing(rec,run/'originals'/(rec['accession']+'.txt.gz'),db);scopes.append(s);fingerprints.append((rec['accession'],fp))
        decision=review_scope(expected,scopes);pairs=[]
        for j,(a,x) in enumerate(fingerprints):
            for b,y in fingerprints[j+1:]:
                n=sum((x&y).values())
                if n:pairs.append({'accession_a':a,'accession_b':b,'exact_raw_vote_field_overlap_rows':n,'whole_multiset_equal':x==y})
        results.append({'cik':cik,'partition':int(cik)%64,'complete_roster':sorted(expected),'source_scopes':scopes,'review_decision':decision,'cross_accession_exact_payload_overlap':pairs,'exact_raw_proposals':sum(s['rows'] for s in scopes),'exact_splits':sum(s['splits'] for s in scopes),'nvda_rows':sum(s['nvda_rows'] for s in scopes),'kdp_rows':sum(s['kdp_rows'] for s in scopes),'new_annual_rows':0});print(cik,decision,sum(s['rows'] for s in scopes),pairs,flush=True)
    result={'scope':'Retained source and actual source-vote SQL scoped replay, series-disjointness diagnostic only; no release or admission. Same-cycle original reports only; no policy override.','partitions':used,'source_accessions':len(records),'filer_groups':len(results),'source_rows':sum(g['exact_raw_proposals'] for g in results),'source_splits':sum(g['exact_splits'] for g in results),'review_only_disjoint_filers':sum(g['review_decision']['decision']=='review_only_disjoint_series_proof' for g in results),'review_only_disjoint_rows':sum(g['exact_raw_proposals'] for g in results if g['review_decision']['decision']=='review_only_disjoint_series_proof'),'groups':results,'new_canonical_admissions':0,'new_annual_admissions':0}
    out.write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
