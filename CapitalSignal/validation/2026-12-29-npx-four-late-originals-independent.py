#!/usr/bin/env python3
"""Independent actual source/SQLite replay for Dec28 late-filed reports. No parser imports."""
import argparse, collections, datetime, decimal, gzip, hashlib, json, pathlib, re, sqlite3, tarfile, xml.etree.ElementTree as ET
D=decimal.Decimal
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def local(t):return t.rsplit('}',1)[-1]
def field(node,tag):
    xs=[(x.text or '').strip() for x in node.iter() if local(x.tag)==tag]
    assert len(xs)==1,(tag,xs); return xs[0]
def fieldset(node,tag):return {x.text.strip() for x in node.iter() if local(x.tag)==tag and x.text and x.text.strip()}
def leaf(node):return {local(x.tag):(x.text or '').strip() for x in node if len(x)==0}
def iso(s):return datetime.datetime.strptime(s,'%m/%d/%Y').date().isoformat()
def key(s):
    if not s or not re.fullmatch('[0-9A-Z*@#]{9}',s.upper()) or s=='000000000':return None
    s=s.upper(); digits='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#'
    total=sum(sum(map(int,str(digits.index(c)*(1+i%2)))) for i,c in enumerate(s[:8]))
    return 'cusip:'+s if s[-1]==str(-total%10) else None
def num(x):
    if x is None or x.upper() in ('','N/A','NA','NONE'):return None
    z=D(x);assert z.is_finite() and z>=0;return z
def same_rate(x,y):
    assert (x is None and y is None) or (x is not None and y is not None and abs(x-y)<1e-12),(x,y)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for a in ('archive','asset','ledger','evidence','output'):p.add_argument('--'+a,type=pathlib.Path,required=True)
    a=p.parse_args(); m=json.loads((a.evidence/'member-manifest.json').read_text()); assert sha(a.asset.read_bytes())==m['asset_sha256']=='a534ee2fe155e6627a6ea001821a52068aa727403cfc15c6dcdb459a1aaf2c74'
    assert sha(a.archive.read_bytes())==m['archive_sha256']=='09e6433a458098ec8e40213ed67d7b54b576e64eb60f8b6e65d1e11b99fc936f'
    ledger=json.loads(a.ledger.read_text());assert sha(canon(ledger))==m['ledger_sha256']=='a757e05fda37863f9e53919f848c05004d0fdfd22d6426eab4957f075882bb60'
    c='0001593547'; index=json.load(gzip.open(a.archive)); src={k:r for k,r in index.items() if r.get('cik')==c and r.get('form') in ('N-PX','N-PX/A') and r['filing_date'].startswith('2026')}
    old={r['accession']:r for r in ledger if r['reporting_investor_id']=='cik:'+c}
    sql=a.evidence/'review.sqlite';db=sqlite3.connect(sql.resolve().as_uri()+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
    assert len(src)==25 and len(old)==21
    assert dict((r['accession'],json.loads(r['receipt_json'])) for r in db.execute('SELECT * FROM predecessor_receipt'))==old
    inventory={r['accession']:dict(r) for r in db.execute('SELECT * FROM archive_inventory')}
    assert set(inventory)==set(src)
    for k,v in src.items():
        assert tuple(inventory[k][f] for f in ('filer_cik','filer_name','form','filing_date','source_url','archive_status','raw_sha256'))==tuple(v[f] for f in ('cik','name','form','filing_date','source','status','sha256'))
    assert len([r for r in old.values() if r['parse_state']])==17 and sum(r['as_filed_proposals'] or 0 for r in old.values())==65824 and sum(r['source_error'] is not None for r in old.values())==4
    forms=collections.Counter(x['form'] for x in src.values());assert forms=={'N-PX':23,'N-PX/A':2}
    cohort=sorted(set(src)-set(old)); assert cohort==['0001135428-26-000240','0001135428-26-000242','0001135428-26-000244','0001135428-26-000246']
    assert set(cohort)=={r['accession'] for r in m['members']}=={r[0] for r in db.execute('SELECT accession FROM filings')}
    assert tuple(db.execute('SELECT count(*),sum(annual_admission),sum(canonical_admission) FROM review_scope').fetchone())==(4,0,0)
    report=[]; allsecurities=set(); conflicts=[]; checked=collections.Counter()
    directions={'FOR':'FOR','AGAINST':'AGAINST','WITHHOLD':'WITHHOLD','ABSTAIN':'ABSTAIN','ONE YEAR':'ONE_YEAR'}
    with tarfile.open(a.asset) as t:
      mf=json.load(t.extractfile('MANIFEST.json'))
      for ac in cohort:
        r=src[ac]; rec=next(x for x in m['members'] if x['accession']==ac); matches=[x for x in mf if x['accession']==ac]
        assert matches==[{f:rec[f] for f in ('accession','member','sha256','source')}]
        assert (rec['member'],rec['sha256'],rec['source'])==(r['raw_file'],r['sha256'],r['source'])
        mem=[z for z in t if z.name==rec['member']];assert len(mem)==1 and mem[0].isfile()
        gz=t.extractfile(mem[0]).read(); raw=gzip.decompress(gz)
        assert gz==(a.evidence/'originals'/(ac+'.txt.gz')).read_bytes()
        assert len(gz)==r['archive_bytes']==rec['archive_bytes'] and len(raw)==r['raw_bytes']==rec['raw_bytes'] and sha(raw)==r['sha256'] and sha(gz)==rec['compressed_sha256']
        scope=db.execute('select * from review_scope where accession=?',(ac,)).fetchone()
        assert json.loads(scope['source_json'])==r and scope['compressed_sha256']==sha(gz) and scope['coverage_state']=='local_source_review_only'
        h=re.findall(rb'<SEC-HEADER>(.*?)</SEC-HEADER>',raw,re.S);assert len(h)==1;h=h[0].decode()
        def hdr(tag):return re.findall(r'^\s*'+re.escape(tag)+r':\s*([^\r\n]+)',h,re.M)
        assert hdr('ACCESSION NUMBER')==[ac] and hdr('CENTRAL INDEX KEY')==[c] and hdr('CONFORMED SUBMISSION TYPE')==[r['form']] and hdr('FILED AS OF DATE')==['20261228']
        period=datetime.datetime.strptime(hdr('CONFORMED PERIOD OF REPORT')[0],'%Y%m%d').date().isoformat()
        # Separate cover series from the header's registrant/class universe.
        assert not re.search(rb'<!DOCTYPE|<!ENTITY',raw,re.I)
        roots=[ET.fromstring(x.strip()) for x in re.findall(rb'<XML>(.*?)</XML>',raw,re.S)]
        cover=[x for x in roots if local(x.tag)=='edgarSubmission'];assert len(cover)==1;cover=cover[0]
        ballots=[n for x in roots if local(x.tag)=='proxyVoteTable' for n in x if local(n.tag)=='proxyTable']
        assert iso(field(cover,'periodOfReport'))==period and field(cover,'cik')==c and field(cover,'submissionType')==r['form']
        kind=field(cover,'reportType'); year=int(field(cover,'reportCalendarYear')); assert period==f'{year}-06-30' and field(cover,'yearOrQuarter')=='YEAR'
        header=fieldset(cover,'seriesId');page=fieldset(cover,'idOfSeries');assert page<=header and int(field(cover,'seriesCount'))==len(page)
        notes=fieldset(cover,'explanatoryNotes'); assert len(notes)<=1
        note=next(iter(notes),None)
        assert tuple(db.execute('SELECT reporting_calendar_year,year_or_quarter,source_type,filer_cik,notes,series_count FROM cover_review WHERE accession=?',(ac,)).fetchone())==(year,'YEAR',r['form'],c,note,len(page))
        assert sorted(tuple(x) for x in db.execute('SELECT series_id,scope FROM cover_series_review WHERE accession=?',(ac,)))==sorted((s,k) for k,ids in [('header',header),('series_page',page)] for s in ids)
        state='notice' if 'NOTICE' in kind else 'parsed'
        assert (not ballots)==(state=='notice')
        assert tuple(db.execute('SELECT report_period,report_type,amendment_type,raw_sha256,parse_state,proposal_count FROM filings WHERE accession=?',(ac,)).fetchone())==(period,kind,None,r['sha256'],state,len(ballots))
        sqlrows=db.execute('SELECT * FROM proposals WHERE accession=? ORDER BY ordinal',(ac,)).fetchall();assert len(sqlrows)==len(ballots)
        counts=collections.Counter();sec=set(); meetings=[]; raw_votes=collections.Counter(); mgmt=collections.Counter()
        for i,(b,row) in enumerate(zip(ballots,sqlrows),1):
            d=leaf(b); meeting=iso(d['meetingDate']);meetings.append(meeting)
            assert f'{year-1}-07-01'<=meeting<=period
            assert (row['ordinal'],row['issuer_name'],row['cusip'],row['isin'],row['figi'],row['security_id'],row['meeting_date'],row['description'],row['sponsor'],row['shares_voted'],row['shares_loaned'],row['other_info'],json.loads(row['raw_fields']))==(i,d['issuerName'],d.get('cusip'),d.get('isin'),d.get('figi'),key(d.get('cusip')),meeting,d['voteDescription'],d.get('voteSource'),str(num(d.get('sharesVoted'))),str(num(d.get('sharesOnLoan'))),d.get('voteOtherInfo'),d)
            if row['security_id']:sec.add(row['security_id'])
            series=fieldset(b,'voteSeries');assert series and series<=page
            for table,col,tag in [('proposal_categories','category','categoryType'),('proposal_series','series_id','voteSeries'),('proposal_managers','manager_reference','voteManager')]:
                assert {x[0] for x in db.execute(f'SELECT {col} FROM {table} WHERE accession=? AND ordinal=?',(ac,i))}==fieldset(b,tag)
                checked[table]+=len(fieldset(b,tag))
            splits=[leaf(n) for n in b.iter() if local(n.tag)=='voteRecord']; assert len(splits)==1
            s=splits[0]; amount=num(s.get('sharesVoted')); total=num(d.get('sharesVoted')); assert total==amount and total>0
            assert tuple(db.execute('SELECT split_ordinal,how_voted,shares_voted,management_alignment,raw_fields FROM vote_splits WHERE accession=? AND ordinal=?',(ac,i)).fetchone())==(1,s['howVoted'].upper(),str(amount),s['managementRecommendation'].upper(),json.dumps(s,sort_keys=True))
            label=s['howVoted'].upper(); align=s['managementRecommendation'].upper();raw_votes[label]+=1;mgmt[align]+=1
            expected=directions.get(label,'UNRESOLVED')
            assert db.execute('SELECT classification FROM vote_split_classifications WHERE accession=? AND ordinal=? AND split_ordinal=1',(ac,i)).fetchone()[0]==expected
            pm=db.execute('SELECT * FROM proposal_vote_metrics WHERE accession=? AND ordinal=?',(ac,i)).fetchone()
            actual=db.execute('SELECT * FROM as_filed_vote_participation WHERE accession=? AND ordinal=?',(ac,i)).fetchone()
            op=db.execute('SELECT * FROM as_filed_proposal_opposition WHERE accession=? AND ordinal=?',(ac,i)).fetchone()
            assert actual['eligible_shares'] is None and actual['eligible_not_voted'] is None and actual['participation_rate'] is None and actual['eligible_non_vote_rate'] is None and actual['eligibility_status']=='unavailable' and actual['amendment_status']=='amendment_review'
            assert (actual['filing_date'],actual['report_period'],actual['source_url'])==(r['filing_date'],period,r['source'])
            assert pm['reported_voted']==pm['split_sum']==str(total)
            if expected=='UNRESOLVED':
                assert (label,align,total)==('DO NOT VOTE','NONE',D(1699))
                assert pm['status']=='unresolved_direction' and pm['trusted_voted'] is None and pm['unresolved_direction_shares']==str(total)
                assert all(op[f] is None for f in ('reconciled_cast_shares','against_proposal_rate','against_management_rate','management_alignment_rate'))
                assert actual['explicit_no_vote'] is None
                assert not db.execute("SELECT 1 FROM as_filed_vote_classifications WHERE accession=? AND ordinal=? AND classification='NOT_VOTED'",(ac,i)).fetchone()
                conflicts.append(dict(accession=ac,ordinal=i,cusip=row['cusip'],issuer=row['issuer_name'],meeting=meeting,raw_vote=s,reported_voted=str(total),status='unresolved_direction',trusted_voted=None,eligible=None,not_voted=None,source_url=r['source']))
            else:
                assert pm['status']=='reconciled' and pm['trusted_voted']==str(total)
                assert op['reconciled_cast_shares']==float(total)
                # Opposition to proposal is distinct from the observed management alignment.
                same_rate(op['against_proposal_rate'],None if label=='ONE YEAR' else float(label=='AGAINST'))
                same_rate(op['against_management_rate'],None if align=='NONE' else float(align=='AGAINST'))
                same_rate(op['management_alignment_rate'],None if align=='NONE' else float(align=='FOR'))
            counts[pm['status']]+=1;checked['proposal_rows']+=1;checked['vote_splits']+=1;checked['participation_rows']+=1;checked['opposition_rows']+=1
        allsecurities.update(sec)
        report.append(dict(accession=ac,source_url=r['source'],sha256=r['sha256'],archive_bytes=rec['archive_bytes'],raw_bytes=rec['raw_bytes'],period=period,filing_date=r['filing_date'],form=r['form'],report_type=kind,state=state,header_series=sorted(header),series_page=sorted(page),header_only_series=sorted(header-page),notes=note,proposals=len(ballots),splits=len(ballots),security_ids=len(sec),first_meeting=min(meetings) if meetings else None,last_meeting=max(meetings) if meetings else None,raw_directions=dict(raw_votes),raw_alignment=dict(mgmt),metrics=dict(counts),annual_gate='held_filer_amendments_and_prior_unresolved',annual_proposals=0))
    assert len(conflicts)==9 and [x['ordinal'] for x in conflicts]==list(range(411,420))
    assert checked['proposal_rows']==checked['vote_splits']==1398 and sum(x['metrics'].get('reconciled',0) for x in report)==1389
    assert [r['proposals'] for r in report]==[0,0,668,730]
    assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok' and not db.execute('PRAGMA foreign_key_check').fetchall()
    for table in ('annual_votes','annual_governance_proposal_opposition','vote_eligibility','ingestion_errors'):
        assert db.execute('SELECT count(*) FROM '+table).fetchone()[0]==0
    assert db.execute("select count(*) from filings where accession not in (select accession from review_scope)").fetchone()[0]==0
    assert db.execute("select count(*) from as_filed_votes where security_id in ('cusip:67066G104','cusip:49271V100')").fetchone()[0]==0
    result=dict(check='Independent SEC header/cover/XML and exact read-only SQLite replay; no parser import',asset_sha256=m['asset_sha256'],asset_bytes=a.asset.stat().st_size,archive_sha256=m['archive_sha256'],ledger_sha256=m['ledger_sha256'],sql_sha256=sha(sql.read_bytes()),sql_bytes=sql.stat().st_size,integrity_check='ok',foreign_key_check=[],filer_inventory=25,prior_filings_loaded=17,prior_source_holds=4,prior_as_filed_proposals=65824,prior_annual_proposals=0,new_source_review_filings=4,new_notices=2,new_voting_reports=2,new_source_review_proposals=1398,new_source_review_splits=1398,distinct_review_security_ids=len(allsecurities),new_reconciled_proposals=1389,new_unresolved_direction_proposals=9,comparisons=dict(checked),reports=report,conflicts=conflicts,new_annual_proposals=0,new_canonical_admissions=0,eligible_denominators=0,nvda_rows=0,kdp_rows=0,retained_candidate_modified=False,production_serving_verified=False,calendar_cutoff_final=False)
    a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('reports','conflicts')},indent=2))
if __name__=='__main__': main()
