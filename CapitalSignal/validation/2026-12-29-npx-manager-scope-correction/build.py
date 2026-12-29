"""Offline source and exact previously retained SQL review. No admission or write to checkpoints."""
import collections,datetime,decimal,gzip,hashlib,json,pathlib,re,sqlite3,sys
from manager_scope import read_documents,review_cover,review_ballot,local
P=pathlib.Path;root=P('npx-run');run=root/'run32'
sys.path.insert(0,str(root/'run29/patched/scripts'));import npx_voting as parser
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def h(b):return hashlib.sha256(b).hexdigest()
def j(x):return json.dumps(x,sort_keys=True,ensure_ascii=True,separators=(',',':'))
def tree(n,omit_series=False):
    return [n.tag,sorted(n.attrib.items()),(n.text or '').strip(),[tree(c,omit_series) for c in n if not (omit_series and local(c)=='voteSeries')]]
def val(n,k):return [(x.text or '').strip() for x in n.iter() if local(x)==k and (x.text or '').strip()]
def one(n,k):
    x=val(n,k);assert len(x)==1,(k,x);return x[0]
def direct(n):return {local(c):(c.text or '').strip() for c in n if not len(c)}
def ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def iso(s):return datetime.datetime.strptime(s,'%m/%d/%Y').date().isoformat()
def num(v):return decimal.Decimal(v) if v and v.upper() not in ('NA','N/A','NONE') else None
def conflict(row,ss):
    a=num(row.get('sharesVoted'));b=[num(x.get('sharesVoted')) for x in ss]
    return int(bool(a is not None and b and all(v is not None for v in b) and a!=sum(b,decimal.Decimal(0))))
def source_legacy(db,a,scope,ballots):
    ret={}
    for t,cols in [('proposals','ordinal,raw_fields'),('vote_splits','ordinal,split_ordinal,raw_fields'),('proposal_categories','ordinal,category'),('proposal_series','ordinal,series_id'),('proposal_managers','ordinal,manager_reference')]:
        raw=db.execute(f'select {cols} from {t} where accession=? order by {cols}',(a,)).fetchall();ret[t]={'count':len(raw),'sha256':h(j(raw).encode()),'records':raw}
    er=db.execute('select error,attempts from ingestion_errors where accession=?',(a,)).fetchall()
    fil=db.execute('select report_period,report_type,amendment_type,parse_state,raw_sha256,proposal_count from filings where accession=?',(a,)).fetchall()
    assert db.execute('select count(*) from annual_votes where accession=?',(a,)).fetchone()==(0,)
    if scope['held']:
        assert not fil and len(er)==1 and scope['strict_error'] in er[0][0] and all(x['count']==0 for x in ret.values())
    else:
        assert not er and fil==[(scope['report_period'],scope['report_type'],scope['amendment_type'],scope['parse_state'],scope['source_sha256'],len(ballots))]
        pr={i:json.loads(v) for i,v in ret['proposals']['records']};sp=collections.defaultdict(list);vals=collections.defaultdict(set)
        for i,k,v in ret['vote_splits']['records']:sp[i].append((k,json.loads(v)))
        for t in ('proposal_categories','proposal_series','proposal_managers'):
            for i,v in ret[t]['records']:vals[t,i].add(v)
        assert len(pr)==len(ballots)
        for i,b in enumerate(ballots,1):
            assert pr[i]==b['raw'] and sp[i]==list(enumerate(b['splits'],1))
            assert vals['proposal_categories',i]==set(b['topics']) and vals['proposal_series',i]==set(b['series'])
            assert vals['proposal_managers',i]==set(b['legacy_parser_manager_tokens'])
            b['legacy_sql_manager_tokens']=sorted(vals['proposal_managers',i])
    return {'tables':ret,'filings':fil,'errors':er,'annual':0}
def pair(a,b,rows):
    x=rows[a];y=rows[b]
    def mult(k):return sum((collections.Counter(v[k] for v in x)&collections.Counter(v[k] for v in y)).values())
    return {'first':a,'second':b,'first_rows':len(x),'second_rows':len(y),'full_payload_overlap':mult('tree'),'non_series_payload_overlap':mult('without_series'),'exact_full_ordinal':len(x)==len(y) and all(s['tree']==t['tree'] for s,t in zip(x,y)),'exact_non_series_ordinal':len(x)==len(y) and all(s['without_series']==t['without_series'] for s,t in zip(x,y)),'same_split_ordinal':len(x)==len(y) and all(s['splits']==t['splits'] for s,t in zip(x,y)),'same_topic_ordinal':len(x)==len(y) and all(s['topics']==t['topics'] for s,t in zip(x,y)),'source_fields_changed_ordinals':[i for i,(s,t) in enumerate(zip(x,y),1) if s['raw']!=t['raw']],'series_changed_ordinals':[i for i,(s,t) in enumerate(zip(x,y),1) if s['series']!=t['series']], 'canonical_admissions':0,'annual_admissions':0}
def build(out,receipt):
    assert not out.exists() and not receipt.exists()
    manifest=json.load((run/'source_manifest.json').open());archive=json.load(gzip.open(root/'run31/archive_state.json.gz'));ledger=json.load((root/'ledger.json').open())
    assert sha(root/'ledger.json')==manifest['ledger_sha256'];assert sha(root/'run31/archive_state.json.gz')==manifest['archive']['sha256']
    pbytes=P(parser.__file__).read_bytes();assert hashlib.sha1(f'blob {len(pbytes)}\0'.encode()+pbytes).hexdigest()=='a1ac16ad653324207d48f84b9d71a1d9c8eedd9b'
    pinned=json.load((root/'run28/pins.json').open())['v2']['partitions'];parts={}
    for p in pinned:
        n=p['partition'];db=root/'run28'/f'p{n:02d}.sqlite';mp=root/'run28'/f'p{n:02d}.json'
        assert sha(db)==p['raw_database_sha256'] and sha(mp)==p['raw_manifest_sha256']
        parts[n]={'database_sha256':sha(db),'manifest_sha256':sha(mp),'bytes':db.stat().st_size}
    scopes={};rows={};new_ciks=set()
    with sqlite3.connect(out) as db:
        db.executescript('''PRAGMA foreign_keys=ON;
CREATE TABLE scope(accession TEXT PRIMARY KEY,cik TEXT NOT NULL,report_period TEXT NOT NULL,source_sha256 TEXT NOT NULL,source_url TEXT NOT NULL,evidence_json TEXT NOT NULL,canonical_admissions INTEGER NOT NULL CHECK(canonical_admissions=0),annual_admissions INTEGER NOT NULL CHECK(annual_admissions=0));
CREATE INDEX scope_cik_period ON scope(cik,report_period);
CREATE TABLE ballot(accession TEXT NOT NULL REFERENCES scope(accession),ordinal INTEGER NOT NULL,cusip TEXT,raw_json TEXT NOT NULL,splits_json TEXT NOT NULL,topics_json TEXT NOT NULL,series_json TEXT NOT NULL,full_payload TEXT NOT NULL,non_series_payload TEXT NOT NULL,manager_review_json TEXT NOT NULL,legacy_parser_refs TEXT NOT NULL,legacy_sql_refs TEXT,quantity_conflict INTEGER NOT NULL,PRIMARY KEY(accession,ordinal));
CREATE INDEX ballot_cusip ON ballot(cusip);
CREATE TABLE manager_definition(accession TEXT REFERENCES scope(accession),definition_ordinal INT,sequence TEXT,source_json TEXT NOT NULL,PRIMARY KEY(accession,definition_ordinal));
CREATE TABLE manager_reference(accession TEXT NOT NULL,ballot_ordinal INT NOT NULL,reference_ordinal INT NOT NULL,sequence TEXT,literal TEXT NOT NULL,source_path TEXT NOT NULL,status TEXT NOT NULL,source_json TEXT NOT NULL,PRIMARY KEY(accession,ballot_ordinal,reference_ordinal),FOREIGN KEY(accession,ballot_ordinal) REFERENCES ballot(accession,ordinal));
CREATE INDEX manager_scope ON manager_reference(accession,sequence);
CREATE TABLE legacy_table_witness(accession TEXT REFERENCES scope(accession),table_name TEXT NOT NULL,rows INTEGER NOT NULL,row_digest TEXT NOT NULL,records_json TEXT NOT NULL,PRIMARY KEY(accession,table_name));
CREATE TABLE pair_review(first_accession TEXT REFERENCES scope(accession),second_accession TEXT REFERENCES scope(accession),evidence_json TEXT NOT NULL,admission INTEGER NOT NULL CHECK(admission=0),PRIMARY KEY(first_accession,second_accession));''')
        for record in manifest['records']:
            src,lg=record['source'],record['ledger'];a=src['accession'];cik=src['cik'];new=record['new_scope']
            if new:new_ciks.add(cik)
            assert src==archive[a] and lg in ledger and lg['source_raw_sha256']==src['sha256']
            z=(run/'originals'/f'{a}.txt.gz').read_bytes();raw=gzip.decompress(z)
            assert h(z)==record['gzip_sha256'] and h(raw)==src['sha256'] and len(raw)==src['raw_bytes']
            c,bs=read_documents(raw);cover=next(x for x in c.iter() if local(x)=='coverPage')
            period=iso(one(c,'periodOfReport'));report=one(c,'reportType');am=val(c,'amendmentType')
            assert (one(c,'cik'),one(c,'submissionType'),one(c,'liveTestFlag'))==(cik,src['form'],'LIVE')
            header=raw.split(b'<SEC-HEADER>',1)[1].split(b'</SEC-HEADER>',1)[0]
            for k,v in [('ACCESSION NUMBER',a),('CONFORMED SUBMISSION TYPE',src['form']),('CENTRAL INDEX KEY',cik),('CONFORMED PERIOD OF REPORT',period.replace('-','')),('FILED AS OF DATE',src['filing_date'].replace('-',''))]:
                assert re.findall(rb'(?im)^\s*'+k.encode()+rb':\s*([^\r\n]+)',header)==[v.encode()],(a,k)
            scope={'accession':a,'cik':cik,'filer_name':src['name'],'date':src['filing_date'],'form':src['form'],'report_period':period,'report_type':report,'year_or_quarter':one(c,'yearOrQuarter'),'report_calendar_year':one(c,'reportCalendarYear'),'amendment_type':am[0] if am else None,'amendment_fields':val(c,'isAmendment')+val(c,'amendmentNo')+am,'registrant_type':one(c,'registrantType'),'file_number':one(cover,'fileNumber'),'lei':val(cover,'leiNumber'),'explanation_flag':val(c,'explanatoryChoice'),'explanation':val(c,'explanatoryNotes'),'declared_series':val(c,'idOfSeries'),'header_series':val(c,'seriesId'),'sgml_series':[x.decode().strip() for x in re.findall(rb'<SERIES-ID>\s*([^\r\n<]+)',header)],'manager_scope':review_cover(c),'source_sha256':src['sha256'],'source_url':src['source'],'held':lg['disposition']=='ingestion_held','new_scope':new,'ledger_disposition':lg['disposition'],'ledger_annual_rows':lg['annual_proposals'],'physical_sql_reopened':not new}
            try:
                per,typ,amend,state,parsed=parser.parse(raw);strict_error=None
                assert not scope['held'] and (per,typ,amend,state,len(parsed))==(lg['report_period'],lg['report_type'],lg['amendment_type'],lg['parse_state'],lg['as_filed_proposals'])
                assert (period,report,scope['amendment_type'])==(per,typ,amend)
                assert len(bs)==len(parsed)
            except ValueError as exc:
                strict_error=str(exc);parsed=[];state=None
                assert scope['held'] and strict_error in lg['source_error'],(a,strict_error)
            scope.update(strict_error=strict_error,parse_state=state)
            ballot=[]
            for i,n in enumerate(bs,1):
                rawfields=direct(n);splits=[direct(x) for x in n.iter() if local(x)=='voteRecord'];topics=val(n,'categoryType');series=val(n,'voteSeries');m=review_ballot(n,scope['manager_scope'])
                legacy=sorted(set(val(n,'voteManager')))
                if not scope['held']:
                    p=parsed[i-1]
                    assert (rawfields, sorted(set(topics)),sorted(set(series)),legacy,splits)==(p[0],p[2],p[3],p[4],p[5]),(a,i)
                b={'raw':rawfields,'splits':splits,'topics':topics,'series':series,'tree':j(tree(n)),'without_series':j(tree(n,True)),'manager_review':m,'legacy_parser_manager_tokens':legacy,'legacy_sql_manager_tokens':None,'conflict':conflict(rawfields,splits)}
                ballot.append(b)
            rows[a]=ballot
            legacy=None
            if not new:
                part=int(cik)%64
                with ro(root/'run28'/f'p{part:02d}.sqlite') as d:
                    inv=d.execute('select filer_cik,form,filing_date,source_url,raw_sha256 from archive_inventory where accession=?',(a,)).fetchall()
                    assert inv==[(cik,src['form'],src['filing_date'],src['source'],src['sha256'])]
                    expected={v['accession'] for v in ledger if v['reporting_investor_id']=='cik:'+cik}
                    assert expected=={x[0] for x in d.execute('select accession from archive_inventory where filer_cik=?',(cik,))}
                    legacy=source_legacy(d,a,scope,ballot)
            scope.update(rows=len(ballot),splits=sum(len(b['splits']) for b in ballot),series_counts=dict(collections.Counter(v for b in ballot for v in b['series'])),unassigned_series_rows=sum(not b['series'] for b in ballot),manager_status_counts=dict(collections.Counter(x['status'] for b in ballot for x in b['manager_review']['references'])),manager_sequences=dict(collections.Counter(x['sequence'] for b in ballot for x in b['manager_review']['references'])),manager_absent_from_legacy_parser_rows=sum(set(x['sequence'] for x in b['manager_review']['references'])!=set(b['legacy_parser_manager_tokens']) for b in ballot),manager_absent_from_actual_legacy_sql_rows=(None if new or scope['held'] else sum(set(x['sequence'] for x in b['manager_review']['references'])!=set(b['legacy_sql_manager_tokens']) for b in ballot)),numeric_conflicts=sum(b['conflict'] for b in ballot),nvda_rows=sum(b['raw'].get('cusip')=='67066G104' for b in ballot),kdp_rows=sum(b['raw'].get('cusip')=='49271V100' for b in ballot))
            assert scope['ledger_annual_rows'] in (0,None)
            scopes[a]=scope;db.execute('insert into scope values(?,?,?,?,?,?,0,0)',(a,cik,period,src['sha256'],src['source'],j(scope)))
            for dd in scope['manager_scope']['definitions']:db.execute('insert into manager_definition values(?,?,?,?)',(a,dd['ordinal'],dd['serial'],j(dd)))
            for i,b in enumerate(ballot,1):
                db.execute('insert into ballot values(?,?,?,?,?,?,?,?,?,?,?,?,?)',(a,i,b['raw'].get('cusip'),j(b['raw']),j(b['splits']),j(b['topics']),j(b['series']),b['tree'],b['without_series'],j(b['manager_review']),j(b['legacy_parser_manager_tokens']),None if b['legacy_sql_manager_tokens'] is None else j(b['legacy_sql_manager_tokens']),b['conflict']))
                for r in b['manager_review']['references']:db.execute('insert into manager_reference values(?,?,?,?,?,?,?,?)',(a,i,r['ordinal'],r['sequence'],r['literal'],j(r['path']),r['status'],j(r)))
            if legacy:
                for t,r in legacy['tables'].items():db.execute('insert into legacy_table_witness values(?,?,?,?,?)',(a,t,r['count'],r['sha256'],j(r['records'])))
                for t,k in [('filings','filings'),('ingestion_errors','errors')]:
                    rr=legacy[k];db.execute('insert into legacy_table_witness values(?,?,?,?,?)',(a,t,len(rr),h(j(rr).encode()),j(rr)))
        pairs=[]
        for a,b in [('0000770200-26-000006','0000770200-26-000008'),('0000770200-26-000006','0000770200-26-000010'),('0000770200-26-000008','0000770200-26-000010'),('0001438934-26-000448','0001438934-26-000469'),('0001754960-26-000486','0001754960-26-000527'),('0002054680-26-000006','0002054680-26-000007'),('0001172661-26-004326','0001172661-26-004330'),('0001580642-26-004508','0001580642-26-005987')]:
            x,y=scopes[a],scopes[b];p=pair(a,b,rows)
            p.update(same_period=x['report_period']==y['report_period'],same_report_type=x['report_type']==y['report_type'],same_manager_declarations=x['manager_scope']==y['manager_scope'],old_form=x['form'],new_form=y['form'],new_amendment=y['amendment_fields'],old_period=x['report_period'],new_period=y['report_period'])
            pairs.append(p);db.execute('insert into pair_review values(?,?,?,0)',(a,b,j(p)))
    with ro(out) as db:
        assert db.execute('pragma integrity_check').fetchall()==[('ok',)] and not db.execute('pragma foreign_key_check').fetchall()
        counts={t:db.execute('select count(*) from '+t).fetchone()[0] for t in ('scope','ballot','manager_definition','manager_reference','legacy_table_witness','pair_review')}
    totals=lambda ss:{k:sum(v[k] for v in ss) for k in ('rows','splits','numeric_conflicts','manager_absent_from_legacy_parser_rows','nvda_rows','kdp_rows')}
    result={'scope':'Review-only source replay of five new complete CIK rosters (p24 ledger; no physical p24 SQL download), and actual retained p13/p56 for two previous rosters. No new candidate, canonical or annual admissions.','archive':manifest['archive'],'asset_count':len(manifest['assets']),'source_manifest_sha256':sha(run/'source_manifest.json'),'parser_git_blob':'a1ac16ad653324207d48f84b9d71a1d9c8eedd9b','prior_sql_partitions':parts,'new_rosters':sorted(new_ciks),'new_totals':totals([s for s in scopes.values() if s['new_scope']]),'prior_totals':totals([s for s in scopes.values() if not s['new_scope']]),'counts':counts,'scopes':list(scopes.values()),'pairs':pairs,'sqlite_sha256':sha(out),'sqlite_bytes':out.stat().st_size,'annual_admissions':0,'canonical_admissions':0}
    receipt.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('scopes','pairs')},indent=2))
if __name__=='__main__':build(run/'manager-scope-review.sqlite',run/'review.json')
