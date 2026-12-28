"""Disjoint fund scope is a proposed review gate, not annual admission."""
import pathlib,sys,unittest,xml.etree.ElementTree as ET
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
import npx_series_scope_review as r

class SeriesScopeTest(unittest.TestCase):
    def filing(self,a,s,notice=False):
        return dict(accession=a,cik='0000000001',period=r.PERIOD,reporting_person='Trust',file_number='811-123',reporting_lei=None,form='N-PX',report_type=r.FUND_NOTICE if notice else r.FUND_VOTING,amendment_type=None,registrant_type='RMIC',year_or_quarter='YEAR',report_calendar_year='2026',scope_error=None,cover_series={s:{}},ballots=0 if notice else 1,source_vote_series={} if notice else {s:1},missing_row_series=0,unknown_row_series=0,duplicate_exact_series_ballot_rows=0,other_included_managers=None if notice else 0,row_manager_references=[],unresolved_manager_references=[],manager_scope_inconsistent=False,confidential_treatment=None,notice_other_persons=False,explanatory_choice='N')
    def setUp(self):
        self.a=self.filing('a','S000000001',True);self.b=self.filing('b','S000000002')
    def test_disjoint_notices_and_ballots_not_admitted(self):
        d=r.scope_decision([self.a,self.b])
        self.assertTrue(d['eligible_for_future_review']);self.assertEqual((d['candidate_rows'],d['notice_series'],d['voting_series'],d['canonical_admission']),(1,1,1,0))
        c=self.filing('c','S000000003');self.assertEqual(r.scope_decision([self.b,c])['candidate_rows'],2)
    def test_fail_closed_gate(self):
        for changes in ({'missing_row_series':1},{'unknown_row_series':1},{'source_vote_series':{}},{'duplicate_exact_series_ballot_rows':1},{'other_included_managers':None},{'other_included_managers':1},{'row_manager_references':['1']},{'form':'N-PX/A'},{'registrant_type':'IM'},{'scope_error':'ambiguous'},{'confidential_treatment':'Y'},{'explanatory_choice':'Y'},{'reporting_person':'Other'}):
            with self.subTest(changes=changes):
                d=r.scope_decision([self.a,dict(self.b,**changes)]);self.assertFalse(d['eligible_for_future_review']);self.assertEqual(d['candidate_rows'],0)
    def test_overlap_baseline_and_notice_ballot(self):
        overlap=self.filing('b','S000000001')
        self.assertIn('overlapping_report_series',r.scope_decision([self.a,overlap])['reasons'])
        self.assertIn('protected_baseline_accession',r.scope_decision([self.a,self.b],['b'])['reasons'])
        self.assertIn('notice_contains_ballot',r.scope_decision([dict(self.a,ballots=1),self.b])['reasons'])
        self.assertIn('incomplete_or_duplicate_roster',r.scope_decision([self.b,self.b])['reasons'])
    def test_roster_complete(self):
        x=dict(form='N-PX',report_period=r.PERIOD,parse_state='parsed',source_error=None,filer_has_amendment=False,filer_has_unresolved=False,same_period_filing_count=2,annual_proposals=0,disposition='same_cycle_multiple_reports')
        y=dict(x,parse_state='notice',disposition='notice_no_ballot')
        self.assertTrue(r.base_roster_ok([x,y]))
        for changes in ({'filer_has_amendment':True},{'filer_has_unresolved':True},{'same_period_filing_count':3},{'parse_state':'unparsed'},{'annual_proposals':1},{'disposition':'included'}):
            self.assertFalse(r.base_roster_ok([dict(x,**changes),y]))
    def test_header_summary_exact_class_and_series(self):
        xml='<edgarSubmission><headerData><seriesClass><reportSeriesClass><rptSeriesClassInfo><seriesId>S000000001</seriesId><classInfo><classId>C000000001</classId></classInfo></rptSeriesClassInfo></reportSeriesClass></seriesClass></headerData><formData><seriesPage><seriesCount>1</seriesCount><seriesDetails><seriesReports><idOfSeries>S000000001</idOfSeries><nameOfSeries>Fund</nameOfSeries></seriesReports></seriesDetails></seriesPage></formData></edgarSubmission>'
        self.assertEqual(r.series_scope(ET.fromstring(xml))['S000000001']['class_ids'],['C000000001'])
        for bad in [xml.replace('C000000001','invalid'),xml.replace('<idOfSeries>S000000001','<idOfSeries>S000000002'),xml.replace('<seriesCount>1','<seriesCount>2')]:
            with self.assertRaises(ValueError):r.series_scope(ET.fromstring(bad))
if __name__=='__main__':unittest.main()
