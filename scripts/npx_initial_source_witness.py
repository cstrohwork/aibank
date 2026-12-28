#!/usr/bin/env python3
"""Independent stdlib-only source and relational replay of the bounded #52 slice.
No parser imports, writes to candidate DB, source acquisition, or deployment.
The gzip witness is an exact member of the already retained SEC archive tar.
"""
import argparse, base64, collections, datetime, decimal, gzip, hashlib, json, pathlib, re, sqlite3, tarfile, xml.etree.ElementTree as ET
D=decimal.Decimal
ACC='0001903883-26-000002'; CIK='0001903883'; PERIOD='2026-06-30'
SOURCE='b44bf754cb1027b45716942bbd381aab19a8845334e79ff81f4f4e4a861ab237'
TAR='d0205b190880d625fde0e8bc6a4a7061abcf925adf2952dc3abb17fb1b86a3bf'
MEMBER=f'history/raw/2026/{CIK}/{ACC}.txt.gz'
URL=f'https://www.sec.gov/Archives/edgar/data/{int(CIK)}/{ACC}.txt'
TABLES=('archive_inventory','filings','proposals','vote_splits','proposal_categories','proposal_series','proposal_managers','proposal_vote_metrics','vote_split_classifications','vote_eligibility','ingestion_errors')
def sha(b):return hashlib.sha256(b).hexdigest()
def fsha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def parse(path):return json.loads(path.read_bytes())
def db(path):
    c=sqlite3.connect(path.resolve().as_uri()+'?mode=ro&immutable=1',uri=True);c.row_factory=sqlite3.Row
    assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
    assert not c.execute('PRAGMA foreign_key_check').fetchall()
    return c
def name(e):return e.tag.rsplit('}',1)[-1]
def vals(e,n):return [t.text.strip() for t in e.iter() if name(t)==n and t.text and t.text.strip()]
def one(e,n):
    v=vals(e,n);assert len(v)==1,(n,v);return v[0]
def direct(e):return {name(x):x.text.strip() for x in e if not len(x) and x.text and x.text.strip()}
def iso(s):return datetime.datetime.strptime(s,'%m/%d/%Y').date().isoformat()
def eq_num(actual,expected):
    assert actual is not None and abs(D(str(actual))-D(str(expected)))<= D('0.000000001')*max(D(1),abs(D(str(expected)))),(actual,expected)
def run(args):
    assert __debug__,'integrity assertions required'
    raw_gz=base64.b64decode(args.witness.read_bytes(),validate=True)
    if args.tar:
        assert fsha(args.tar)==TAR
        with tarfile.open(args.tar,'r:') as t:
            m=t.getmember(MEMBER);assert m.isfile() and t.extractfile(m).read()==raw_gz
    raw=gzip.decompress(raw_gz);assert len(raw)==174047 and sha(raw)==SOURCE
    assert not re.search(rb'<!DOCTYPE|<!ENTITY',raw,re.I)
    assert b'CONFORMED SUBMISSION TYPE:\tN-PX' in raw and b'FILED AS OF DATE:\t\t20260818' in raw
    roots=[ET.fromstring(s) for s in re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S|re.I)]
    cover,=[x for x in roots if name(x)=='edgarSubmission'];votes,=[x for x in roots if name(x)=='proxyVoteTable']
    assert one(cover,'submissionType')=='N-PX' and one(cover,'cik')==CIK
    assert iso(one(cover,'periodOfReport'))==PERIOD and one(cover,'reportType')=='INSTITUTIONAL MANAGER VOTING REPORT'
    assert one(cover,'yearOrQuarter')=='YEAR' and one(cover,'reportCalendarYear')=='2026' and one(cover,'otherIncludedManagersCount')=='0'
    assert not vals(cover,'amendmentType') and not vals(cover,'amendmentNo') and vals(cover,'isAmendment') in ([],['N'])
    b=list(votes);assert len(b)==205 and all(name(x)=='proxyTable' for x in b)
    receipt=parse(args.receipt)
    assert fsha(args.slice)==receipt['raw_slice_sha256'] and fsha(args.reader)==receipt['reader_sha256']
    s=db(args.slice);r=db(args.reader)
    counts={t:s.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in TABLES};assert counts==receipt['exact_table_counts']
    assert s.execute('SELECT count(*) FROM annual_votes').fetchone()[0]==205
    inventory,=s.execute('SELECT * FROM archive_inventory');filing,=s.execute('SELECT * FROM filings')
    assert tuple(inventory)==(ACC,CIK,'SHELTON WEALTH MANAGEMENT, LLC','N-PX','2026-08-18',URL,'archived',SOURCE)
    assert (filing['accession'],filing['report_period'],filing['report_type'],filing['amendment_type'],filing['raw_sha256'],filing['parse_state'],filing['proposal_count'])==(ACC,PERIOD,one(cover,'reportType'),None,SOURCE,'parsed',205)
    if args.predecessor:
        assert fsha(args.predecessor)==receipt['database_sha256']
        p=db(args.predecessor)
        assert p.execute('SELECT accession FROM archive_inventory WHERE filer_cik=?',(CIK,)).fetchone()[0]==ACC
        assert p.execute('SELECT count(*) FROM archive_inventory WHERE filer_cik=?',(CIK,)).fetchone()[0]==1
        for t in TABLES:
            cols='accession,report_period,report_type,amendment_type,raw_sha256,parse_state,proposal_count' if t=='filings' else '*' # operational parse timestamp is not source evidence
            q='SELECT '+cols+' FROM '+t+' WHERE accession=?'
            assert sorted(map(tuple,p.execute(q,(ACC,))),key=repr)==sorted(map(tuple,s.execute(q,(ACC,))),key=repr),t
        p.close()
    totals=collections.defaultdict(D); directions=collections.Counter();securities=set();issuers={}
    for i,x in enumerate(b,1):
        literal=direct(x); split,=[v for v in x.iter() if name(v)=='voteRecord']; v=direct(split)
        assert not vals(x,'voteSeries') and not vals(x,'voteManager') and not vals(x,'otherManager')
        p,=s.execute('SELECT * FROM proposals WHERE accession=? AND ordinal=?',(ACC,i));sp,=s.execute('SELECT * FROM vote_splits WHERE accession=? AND ordinal=?',(ACC,i));m,=s.execute('SELECT * FROM proposal_vote_metrics WHERE accession=? AND ordinal=?',(ACC,i)); cl,=s.execute('SELECT * FROM vote_split_classifications WHERE accession=? AND ordinal=?',(ACC,i))
        q,=r.execute('SELECT * FROM proposal WHERE accession=? AND ordinal=?',(ACC,i))
        assert json.loads(p['raw_fields'])==literal and json.loads(sp['raw_fields'])==v
        assert (p['issuer_name'],p['cusip'],p['isin'],p['meeting_date'],p['description'],p['shares_voted'],p['shares_loaned'])==(literal['issuerName'],literal['cusip'],literal.get('isin'),iso(literal['meetingDate']),literal['voteDescription'],literal['sharesVoted'],literal['sharesOnLoan'])
        assert (sp['split_ordinal'],sp['how_voted'],sp['shares_voted'],sp['management_alignment'])==(1,v['howVoted'],v['sharesVoted'],v['managementRecommendation'])
        n=D(literal['sharesVoted']);loan=D(literal['sharesOnLoan']);assert n>0 and n==D(v['sharesVoted']) and loan>=0
        direction=v['howVoted'];align=v['managementRecommendation'];classification=direction.replace(' ','_')
        assert direction in ('FOR','ONE YEAR','THREE YEARS') and align in ('FOR','AGAINST') and cl['classification']==classification
        assert m['status']=='reconciled' and m['explicit_no_vote']==0 and all(D(m[k])==n for k in ('reported_voted','split_sum','classified_voted','trusted_voted')) and D(m['reported_loaned'])==loan
        assert m['unresolved_direction_shares'] is None
        cat=vals(x,'categoryType');assert [z[0] for z in s.execute('SELECT category FROM proposal_categories WHERE accession=? AND ordinal=? ORDER BY category',(ACC,i))]==sorted(cat)
        assert [z[0] for z in r.execute('SELECT category FROM category WHERE accession=? AND ordinal=? ORDER BY category',(ACC,i))]==sorted(cat)
        assert (q['security_id'],q['issuer_name'],q['meeting_date'],q['description'],q['report_period'],q['filing_date'],q['source_url'],q['source_raw_sha256'],q['reporting_investor_id'])==('cusip:'+literal['cusip'],literal['issuerName'],iso(literal['meetingDate']),literal['voteDescription'],PERIOD,'2026-08-18',URL,SOURCE,'cik:'+CIK)
        assert q['reconciliation_status']=='reconciled' and q['eligibility_status']=='unavailable' and q['explicit_no_vote']==0
        assert all(q[k] is None for k in ('eligible_shares','eligible_not_voted','participation_rate','eligible_non_vote_rate'))
        expected={'exact_trusted_voted':n,'reconciled_cast_shares':n,'proposal_opposition_denominator':n if direction=='FOR' else 0,'against_proposal_shares':0,'management_alignment_denominator':n,'against_management_shares':n if align=='AGAINST' else 0,'aligned_management_shares':n if align=='FOR' else 0,'no_recommendation_shares':0,'unknown_management_shares':0,'shares_voted':n,'shares_loaned':loan}
        for k,z in expected.items():
            if direction!='FOR' and k in ('proposal_opposition_denominator','against_proposal_shares'):assert q[k] is None and z==0
            else:eq_num(q[k],z)
            totals[k]+=D(z)
        if direction=='FOR':eq_num(q['against_proposal_rate'],0)
        else:assert q['against_proposal_rate'] is None
        eq_num(q['against_management_rate'],int(align=='AGAINST'));eq_num(q['management_alignment_rate'],int(align=='FOR'));eq_num(q['management_alignment_coverage'],1)
        directions[direction+' / '+align]+=1;securities.add(literal['cusip'])
        if literal['cusip'] in ('67066G104','49271V100'):issuers[literal['cusip']]={'ordinal':i,'voted':str(n),'meeting':iso(literal['meetingDate'])}
    summary,=r.execute('SELECT * FROM investor_summary')
    for k in ('proposal_opposition_denominator','management_alignment_denominator','against_proposal_shares','against_management_shares','aligned_management_shares','reconciled_cast_shares'):eq_num(summary[k],totals[k])
    eq_num(summary['against_management_rate'],totals['against_management_shares']/totals['management_alignment_denominator'])
    eq_num(summary['management_alignment_rate'],totals['aligned_management_shares']/totals['management_alignment_denominator'])
    assert r.execute('SELECT count(*) FROM proposal').fetchone()[0]==205 and r.execute('SELECT count(*) FROM classification').fetchone()[0]==410
    assert r.execute('SELECT count(distinct security_id) FROM proposal').fetchone()[0]==len(securities)
    assert not r.execute("SELECT * FROM activism_signal WHERE activism_risk_status!='not_scored'").fetchall()
    assert len(issuers)==2
    result={'scope':'Source vs independently derived SQL/model fields, single accession only, no hosted or production claim','accession':ACC,'source_sha256':SOURCE,'retained_tar_sha256':TAR,'member':MEMBER,'witness_gzip_sha256':sha(raw_gz),'witness_gzip_bytes':len(raw_gz),'source_bytes':len(raw),'archive_tar_replayed':bool(args.tar),'predecessor_sql_replayed':bool(args.predecessor),'slice_sha256':fsha(args.slice),'reader_sha256':fsha(args.reader),'exact_table_counts':counts,'source_ordinals_compared':205,'directions':dict(directions),'distinct_as_filed_cusips':len(securities),'issuer_witnesses':issuers,'aggregate_voting_fields':{k:str(v) for k,v in totals.items()},'eligibility_unknown_rows':205,'source_and_relational_parity':'PASS','canonical_admission':False}
    print(json.dumps(result,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('witness','slice','reader','receipt'):p.add_argument('--'+k,type=pathlib.Path,required=True)
    for k in ('tar','predecessor'):p.add_argument('--'+k,type=pathlib.Path)
    run(p.parse_args())
