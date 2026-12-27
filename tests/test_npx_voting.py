import hashlib
import gzip
import io
import tempfile
from unittest.mock import patch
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
    def test_delimiters_and_unsafe_xml_across_chunks(self):
        with patch.object(n, "CHUNK", 3):
            self.assertEqual(len(n.parse(self.raw)[4]), 1)
            dangerous=self.raw.replace(b"<edgarSubmission", b"<!DOCTYPE edgarSubmission [<!ENTITY x 'bad'>]>\n<edgarSubmission", 1)
            with self.assertRaisesRegex(ValueError,"unsafe XML"):
                n.parse(dangerous)

    def test_late_failure_rolls_back_every_row(self):
        corrupt=self.raw.replace(b"</proxyVoteTable>", b"<proxyTable><issuerName>INVALID</issuerName></proxyTable></proxyVoteTable>")
        n.inventory(self.db,[(self.a,dict(self.record,sha256=hashlib.sha256(corrupt).hexdigest()))])
        with self.assertRaisesRegex(ValueError,"proposal 2"):
            n.ingest_stream(self.db,self.a,io.BytesIO(corrupt))
        for table in ("filings","proposals","vote_splits","proposal_categories","proposal_series"):
            self.assertEqual(self.db.execute("SELECT count(*) FROM "+table).fetchone()[0],0)

    def test_stream_hash_failure_rolls_back(self):
        with self.assertRaisesRegex(ValueError, "archive checksum mismatch"):
            n.ingest_stream(self.db,self.a,io.BytesIO(self.raw+b"trailer"))
        self.assertEqual(self.db.execute("SELECT count(*) FROM filings").fetchone()[0],0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM proposals").fetchone()[0],0)

    def test_many_proposals_stream_callback_and_ceiling(self):
        row=self.raw.split(b"<proxyTable>",1)[1].split(b"</proxyTable>",1)[0]
        many=self.raw.replace(b"</proxyVoteTable>",(b"<proxyTable>"+row+b"</proxyTable>")*5000+b"</proxyVoteTable>")
        seen=[]
        result=n.parse_stream(io.BytesIO(many),lambda ordinal, _: seen.append(ordinal))
        self.assertEqual(result[4],5001)
        self.assertEqual(seen,list(range(1,5002)))
        self.assertEqual(result[5],hashlib.sha256(many).hexdigest())
        with patch.object(n,"MAX_RAW",len(many)-1):
            with self.assertRaisesRegex(ValueError,"safety ceiling"):
                n.parse_stream(io.BytesIO(many),lambda *_: None)

    def test_gzip_archive_and_multidocument(self):
        extra=self.raw.replace(b"</XML><XML>",b"</XML><XML><unrelated><x>1</x></unrelated></XML><XML>")
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"source.txt.gz"
            path.write_bytes(gzip.compress(extra))
            record=dict(self.record,raw_file=path.name,sha256=hashlib.sha256(extra).hexdigest())
            n.inventory(self.db,[(self.a,record)])
            with n.original_stream(Path(tmp),record) as source:
                self.assertTrue(n.ingest_stream(self.db,self.a,source))
            self.assertEqual(self.db.execute("SELECT count(*) FROM proposals").fetchone()[0],1)

    def test_unterminated_doc_and_duplicate_cover_fail(self):
        with self.assertRaisesRegex(ValueError,"unterminated"):
            n.parse(self.raw[:-6])
        primary=self.raw.split(b"<XML>",1)[1].split(b"</XML>",1)[0]
        with self.assertRaisesRegex(ValueError,"multiple primary"):
            n.parse(self.raw+b"<XML>"+primary+b"</XML>")

    def test_unambiguous_day_first_meeting_date_preserves_original(self):
        # Exact date spelling observed in SEC original 0002011081-26-000013,
        # row 37; issuer DEF 14A 0001193125-25-191749 confirms Oct 14, 2025.
        self.assertIsNone(n.parse_date("14/10/2025"))  # do not relax reporting period/header
        self.assertEqual(n.parse_meeting_date("14/10/2025"),"2025-10-14")
        self.assertEqual(n.parse_meeting_date("05/11/2026"),"2026-05-11")
        self.assertEqual(n.parse_meeting_date("29/02/2024"),"2024-02-29")
        for invalid in ("29/02/2025","31/04/2026","31/13/2026","32/10/2025","00/10/2025","N/A"):
            self.assertIsNone(n.parse_meeting_date(invalid),invalid)
        actual=self.raw.replace(b"06/15/2026",b"14/10/2025")
        n.inventory(self.db,[(self.a,dict(self.record,sha256=hashlib.sha256(actual).hexdigest()))])
        self.assertTrue(n.ingest(self.db,self.a,actual))
        meeting,raw=self.db.execute("SELECT meeting_date,raw_fields FROM proposals WHERE accession=?",(self.a,)).fetchone()
        import json
        self.assertEqual(meeting,"2025-10-14")
        self.assertEqual(json.loads(raw)["meetingDate"],"14/10/2025")

    def test_invalid_cusip(self):
        self.assertIsNone(n.cusip_id("000000000"))
        self.assertIsNone(n.cusip_id("67066G105"))
if __name__=="__main__":unittest.main()

