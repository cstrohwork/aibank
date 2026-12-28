"""Cross-cycle evidence rejects changed roster, source, SQL and scope."""
import hashlib,json,pathlib,sys,unittest,xml.etree.ElementTree as ET
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
import npx_cross_cycle_sqlite as p
import npx_cross_cycle_review as r
import npx_voting as v
import test_npx_cross_cycle_review as fixture
class CrossCycleSQLTest(unittest.TestCase):
    def setUp(self):
        f=fixture.CrossCycleReviewTest();f.setUp()
        self.g={'cik':'cik:0000000001','filings':[f.o,f.a],'decision':r.decision([f.o,f.a],set())}
        self.db=v.open_db(':memory:');self.addCleanup(self.db.close)
        self.state={x['accession']:dict(cik=x['cik'],name='Trust',form=x['form'],filing_date='2026-07-31',source='https://www.sec.gov/'+x['accession'],status='archived',sha256='0'*64) for x in self.g['filings']}
        v.inventory(self.db,self.state.items())
        self.ledger=[]
        for x in self.g['filings']:
            self.db.execute('INSERT INTO filings VALUES(?,?,?,?,?,?,?,?)',(x['accession'],x['period'],x['report_type'],x['amendment_type'],'0'*64,'parsed',x['ballots'],'time'))
            self.ledger.append(dict(accession=x['accession'],reporting_investor_id=self.g['cik'],report_period=x['period'],form=x['form'],report_type=x['report_type'],amendment_type=x['amendment_type'],as_filed_proposals=x['ballots'],same_period_filing_count=1,parse_state='parsed',filer_has_amendment=1,filer_has_unresolved=0,source_error=None,annual_proposals=0,disposition='amendment_review'))
    def test_roster_exact_all_sources_and_sql(self):
        self.assertEqual(len(p.guard_roster(self.db,self.g,self.ledger,self.state,set())),2)
        with self.assertRaises(AssertionError):p.guard_roster(self.db,self.g,self.ledger[:1],self.state,set())
        with self.assertRaises(AssertionError):p.guard_roster(self.db,self.g,self.ledger,self.state,{'a'})
        self.state['c']=dict(self.state['b'])
        with self.assertRaises(AssertionError):p.guard_roster(self.db,self.g,self.ledger,self.state,set())
        del self.state['c']
        self.db.execute("UPDATE filings SET report_period='2026-06-30' WHERE accession='b'")
        with self.assertRaises(AssertionError):p.guard_roster(self.db,self.g,self.ledger,self.state,set())
    def test_current_direct_xml_and_split_mutation(self):
        s='S000000001';f=self.g['filings'][0]
        cover=f'<edgarSubmission><cik>{f["cik"]}</cik><reportType>{f["report_type"]}</reportType><otherIncludedManagersCount>0</otherIncludedManagersCount><headerData><seriesClass><reportSeriesClass><rptIncludeAllSeriesFlag>true</rptIncludeAllSeriesFlag></reportSeriesClass></seriesClass></headerData><formData><seriesPage><seriesCount>1</seriesCount><seriesDetails><seriesReports><idOfSeries>{s}</idOfSeries><nameOfSeries>Fund</nameOfSeries></seriesReports></seriesDetails></seriesPage></formData></edgarSubmission>'
        ballot=f'<proxyTable><issuerName>Issuer</issuerName><cusip>67066G104</cusip><meetingDate>06/05/2026</meetingDate><voteDescription>Election</voteDescription><sharesVoted>10</sharesVoted><sharesOnLoan>4</sharesOnLoan><voteSeries>{s}</voteSeries><vote><voteRecord><howVoted>FOR</howVoted><sharesVoted>10</sharesVoted><managementRecommendation>FOR</managementRecommendation></voteRecord></vote></proxyTable>'
        f.update(ballots=1,cover_series={s:{'series_name':'Fund','series_lei':None,'class_ids':None,'class_allocation':'not_enumerated_by_source'}},source_series_ordinal_sha256=hashlib.sha256((p.canon([1,[s]])+'\n').encode()).hexdigest())
        raw=f'<XML>{cover}</XML><XML><proxyVoteTable>{ballot}</proxyVoteTable></XML>'.encode()
        v.insert_proposal(self.db,'a',1,v.proposal(ET.fromstring(ballot),1))
        self.assertEqual(p.direct_xml(self.db,'a',raw,f)['proposal_rows'],1)
        with self.assertRaises(ValueError):p.direct_xml(self.db,'a',raw.replace(b'>true<',b'>false<'),f)
        self.db.execute("UPDATE vote_splits SET raw_fields=? WHERE accession='a'",(json.dumps({'howVoted':'AGAINST'}),))
        with self.assertRaises(AssertionError):p.direct_xml(self.db,'a',raw,f)
    def test_no_changed_identity_or_historical_admission(self):
        self.ledger[1]['annual_proposals']=2
        with self.assertRaises(AssertionError):p.guard_roster(self.db,self.g,self.ledger,self.state,set())
if __name__=='__main__':unittest.main()
