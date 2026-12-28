"""Cross-cycle source review only; no canonical admission."""
import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
import npx_cross_cycle_review as r
class CrossCycleReviewTest(unittest.TestCase):
    def setUp(self):
        self.o={'accession':'a','cik':'0000000001','form':'N-PX','report_type':'FUND VOTING REPORT','period':'2026-06-30','reporting_person':'Trust','file_number':'811-1','registrant_type':'RMIC','reporting_lei':None,'year_or_quarter':'YEAR','report_calendar_year':'2026','amendment_header':{'is_amendment':None,'amendment_no':None,'amendment_type':None},'amendment_type':None,'scope_error':None,'cover_series':{'S000000001':{}},'missing_row_series':0,'unknown_row_series':0,'source_vote_series':{'S000000001':2},'duplicate_exact_series_ballot_rows':0,'other_included_managers':0,'row_manager_references':[],'unresolved_manager_references':[],'manager_scope_inconsistent':False,'confidential_treatment':None,'notice_other_persons':False,'explanatory_choice':'N','ballots':2}
        self.a=dict(self.o,accession='b',form='N-PX/A',period='2024-06-30',report_calendar_year='2024',amendment_header={'is_amendment':'Y','amendment_no':'1','amendment_type':'RESTATEMENT'},amendment_type='RESTATEMENT')
    def test_other_cycle_only_is_review_not_admission(self):
        d=r.decision([self.o,self.a],set());self.assertTrue(d['future_review_eligible']);self.assertEqual((d['candidate_rows'],d['historical_source_rows'],d['annual_rows_added']),(2,2,0))
        self.assertFalse(r.decision([self.o,self.a],{'a'})['future_review_eligible'])
    def test_conflicts_hold(self):
        for changes in ({'period':'2026-06-30'},{'report_calendar_year':'2026'},{'amendment_type':'NEW PROXY'},{'file_number':'811-2'},{'year_or_quarter':'QUARTER'},{'amendment_header':{'is_amendment':'N','amendment_no':'1','amendment_type':'RESTATEMENT'}}):
            self.assertFalse(r.decision([self.o,dict(self.a,**changes)],set())['future_review_eligible'],changes)
        for changes in ({'duplicate_exact_series_ballot_rows':1},{'row_manager_references':['1']},{'missing_row_series':1},{'report_type':'FUND NOTICE REPORT'}):
            self.assertFalse(r.decision([dict(self.o,**changes),self.a],set())['future_review_eligible'],changes)
        self.assertFalse(r.decision([self.o,self.a,dict(self.a,accession='c')],set())['future_review_eligible'])
    def test_complete_calendar_roster_gate(self):
        orig={'report_period':'2026-06-30','form':'N-PX','report_type':'FUND VOTING REPORT','as_filed_proposals':2,'same_period_filing_count':1,'parse_state':'parsed','filer_has_amendment':1,'filer_has_unresolved':0,'source_error':None,'annual_proposals':0,'disposition':'amendment_review'}
        am=dict(orig,report_period='2024-06-30',form='N-PX/A',amendment_type='RESTATEMENT')
        self.assertTrue(r.known_roster([orig,am]))
        self.assertFalse(r.known_roster([orig,dict(am,filer_has_unresolved=1)]));self.assertFalse(r.known_roster([orig,dict(am,report_period='2026-08-31')]))
        self.assertFalse(r.known_roster([orig,dict(am,amendment_type='NEW PROXY')]))
    def test_amendment_header_direct_tags(self):
        raw=b'<XML><edgarSubmission><formData><coverPage><amendmentInfo><isAmendment>Y</isAmendment><amendmentNo>1</amendmentNo><amendmentType>RESTATEMENT</amendmentType></amendmentInfo></coverPage></formData></edgarSubmission></XML>'
        self.assertEqual(r.amendment_header(raw),{'is_amendment':'Y','amendment_no':'1','amendment_type':'RESTATEMENT'})
        with self.assertRaises(ValueError):r.amendment_header(raw.replace(b'</amendmentInfo>',b'<amendmentNo>2</amendmentNo></amendmentInfo>'))
if __name__=='__main__':unittest.main()
