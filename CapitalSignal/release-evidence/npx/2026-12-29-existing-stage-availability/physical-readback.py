"""Independent original-byte / SQLite witness verification; no writes to DB."""
import argparse,datetime,gzip,hashlib,json,re,sqlite3,xml.etree.ElementTree as E
from pathlib import Path
def sha(b):return hashlib.sha256(b).hexdigest()
def check(stage):
    assert __debug__
    raw=gzip.decompress((stage/'source-original-member.gz').read_bytes())
    assert len(raw)==174047 and sha(raw)=='b44bf754cb1027b45716942bbd381aab19a8845334e79ff81f4f4e4a861ab237'
    specs={'slice.sqlite':'72ed951502fa6a37c5644d20a346fd00842ea6aed8b1c0ccee7c08af87346980','reader.sqlite':'d641989b8581a8b2f8400688ee4518236a9138f960a501c60179593eba6fa204'}
    con={};files={}
    for n,digest in specs.items():
        p=stage/n;b=p.read_bytes();assert sha(b)==digest
        c=sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True);assert c.execute('pragma integrity_check').fetchall()==[('ok',)] and not c.execute('pragma foreign_key_check').fetchall()
        con[n]=c;files[n]={'bytes':len(b),'sha256':digest,'integrity':'ok','foreign_key_errors':0}
    src,reader=con.values()
    documents=[E.fromstring(x.strip()) for x in re.findall(b'<XML>(.*?)</XML>',raw,re.S)]
    assert len(documents)==2
    ns='{http://www.sec.gov/edgar/document/npxproxy/informationtable}'
    ballots=documents[1].findall(ns+'proxyTable');assert len(ballots)==205
    srows=src.execute('select ordinal,issuer_name,cusip,isin,meeting_date,description,shares_voted,shares_loaned from proposals order by ordinal').fetchall()
    rrows=reader.execute('select ordinal,issuer_name,security_id,meeting_date,description,shares_voted,shares_loaned,eligible_shares,eligible_not_voted,participation_rate,source_url from proposal order by ordinal').fetchall()
    splits=src.execute('select ordinal,split_ordinal,how_voted,shares_voted,management_alignment from vote_splits order by ordinal,split_ordinal').fetchall()
    independent_splits=[];source_url='https://www.sec.gov/Archives/edgar/data/1903883/0001903883-26-000002.txt'
    for i,el in enumerate(ballots,1):
        def f(k):return el.findtext(ns+k)
        day=datetime.datetime.strptime(f('meetingDate'),'%m/%d/%Y').date().isoformat()
        expected=(i,f('issuerName'),f('cusip'),f('isin'),day,f('voteDescription'),f('sharesVoted'),f('sharesOnLoan'))
        assert srows[i-1]==expected,(i,srows[i-1],expected)
        assert rrows[i-1]==(i,f('issuerName'),'cusip:'+f('cusip'),day,f('voteDescription'),f('sharesVoted'),f('sharesOnLoan'),None,None,None,source_url)
        for j,v in enumerate(el.findall(ns+'vote/'+ns+'voteRecord'),1):
            independent_splits.append((i,j,v.findtext(ns+'howVoted'),v.findtext(ns+'sharesVoted'),v.findtext(ns+'managementRecommendation')))
    assert splits==independent_splits and len(splits)==205
    assert src.execute('select count(*) from annual_votes').fetchone()==(205,)
    assert src.execute('select count(*) from vote_eligibility').fetchone()==(0,)
    assert src.execute('select accession,report_period,report_type,amendment_type,proposal_count from filings').fetchone()==('0001903883-26-000002','2026-06-30','INSTITUTIONAL MANAGER VOTING REPORT',None,205)
    assert reader.execute("select annual_proposals,filer_has_amendment,filer_has_unresolved,same_period_filing_count from filing_disposition").fetchone()==(205,0,0,1)
    return {'source_bytes':len(raw),'source_sha256':sha(raw),'source_ballots':len(ballots),'source_splits':len(splits),'source_sql_comparisons':205*8+205*5,'reader_sql_comparisons':205*11,'files':files,'eligible_shares_unknown':205,'canonical_admission':False,'hosted_acceptance':False}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('stage',type=Path);p.add_argument('receipt',type=Path);a=p.parse_args();a.receipt.write_text(json.dumps(check(a.stage),indent=2)+'\n')
