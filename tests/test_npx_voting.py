import hashlib
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import npx_voting as n

def filing(report_type="FUND VOTING REPORT",split="40",period="06/30/2026",placeholder=False):
    primary=f'<edgarSubmission xmlns="http://www.sec.gov/edgar/npx"><periodOfReport>{period}</periodOfReport><reportType>{report_type}</reportType></edgarSubmission>'
    votes=f'''<proxyVoteTable xmlns="http://www.sec.gov/edgar/document/npxproxy/informationtable"><proxyTable>
    <issuerName>NVIDIA</issuerName><cusip>67066G104</cusip><meetingDate>06/15/2026</meetingDate>
    <voteDescription>Example proposal</voteDescription><voteCategories><voteCategory><categoryType>COMPENSATION</categoryType></voteCategory>
    <voteCategory><categoryType>CORPORATE GOVERNANCE</categoryType></voteCategory></voteCategories>
    <voteSource>ISSUER</voteSource><sharesVoted>100</sharesVoted><sharesOnLoan>10</sharesOnLoan>
    <vote><voteRecord><howVoted>For</howVoted><sharesVoted>60</sharesVoted><managementRecommendation>FOR</managementRecommendation></voteRecord>
    <voteRecord><howVoted>AGAINST</howVoted><sharesVoted>{split}</sharesVoted><managementRecommendation>AGAINST</managementRecommendation></voteRecord></vote>
    <voteSeries>S000030005</voteSeries></proxyTable></proxyVoteTable>'''
    if placeholder: votes='<proxyVoteTable/>'
    return ('<SEC-HEADER>\nCONFORMED PERIOD OF REPORT: 20260630\n</SEC-HEADER>\n<XML>'+primary+'</XML><XML>'+votes+'</XML>').encode()

class DatabaseTest(unittest.TestCase):
    def setUp(self):
        self.db=n.open_db(":memory:")
        self.a="0000000001-26-000001"
        self.raw=filing()
        self.record={"cik":"1","name":"Example Fund","form":"N-PX","filing_date":"2026-08-20",
          "source":"https://www.sec.gov/Archives/example","status":"archived","sha256":hashlib.sha256(self.raw).hexdigest()}
        n.inventory(self.db,[(self.a,self.record)])
    def tearDown(self): self.db.close()
    def test_load_and_query(self):
        self.assertTrue(n.ingest(self.db,self.a,self.raw))
        self.assertFalse(n.ingest(self.db,self.a,self.raw))
        row=self.db.execute("SELECT voting_year,meeting_year,security_id,reporting_investor_id FROM annual_votes").fetchone()
        self.assertEqual(row,("2026","2026","cusip:67066G104","cik:0000000001"))
        self.assertEqual(self.db.execute("SELECT count(*) FROM annual_topic_summary").fetchone()[0],2)
        self.assertEqual(self.db.execute("SELECT count(*) FROM annual_vote_direction").fetchone()[0],2)
        self.assertEqual(self.db.execute("SELECT series_id FROM annual_fund_proposals").fetchone()[0],"S000030005")
        self.assertEqual(n.manifest(self.db,"fixture")["proposals"],1)
    def test_checksum(self):
        with self.assertRaisesRegex(ValueError,"checksum"): n.ingest(self.db,self.a,self.raw+b"x")
    def test_amendment_holdback(self):
        n.ingest(self.db,self.a,self.raw)
        n.inventory(self.db,[("0000000001-26-000002",dict(self.record,form="N-PX/A",status="discovered",sha256=None))])
        self.assertEqual(self.db.execute("SELECT count(*) FROM annual_votes").fetchone()[0],0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM as_filed_votes").fetchone()[0],1)
    def test_split_mismatch(self):
        with self.assertRaisesRegex(ValueError,"reconcile"):n.parse(filing(split="41"))
    def test_notice_and_empty(self):
        self.assertEqual(n.parse(filing("INSTITUTIONAL MANAGER NOTICE REPORT",placeholder=True))[3],"notice")
        self.assertEqual(n.parse(filing(placeholder=True))[3],"review")
    def test_period_disagreement(self):
        with self.assertRaisesRegex(ValueError,"period disagree"):n.parse(filing(period="06/30/2025"))
    def test_invalid_cusip(self):
        self.assertIsNone(n.cusip_id("000000000"))
        self.assertIsNone(n.cusip_id("67066G105"))
if __name__=="__main__":unittest.main()
