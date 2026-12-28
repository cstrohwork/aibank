import copy,unittest
import npx_isolated_cross_cycle_witness as w
class ExactCycleWitness(unittest.TestCase):
    def fixture(self):
        def row(a,year,count):
            return {'accession':a,'cik':w.CIK,'form':'N-PX','source_report_period':year+'-06-30','source_report_type':'INSTITUTIONAL MANAGER VOTING REPORT','amendment_type':None,'source_rows':count,'scope':{'registrantType':'IM','yearOrQuarter':'YEAR','reportCalendarYear':year,'name':'Same manager','fileNumber':'028-12345','reportingCrdNumber':'001','reportingSecFileNumber':'801-1','confidentialTreatment':'N','explanatoryChoice':'N','otherIncludedManagersCount':'0','isAmendment':None,'amendmentNo':None,'amendmentType':None,'series_tokens':[],'manager_tokens':[],'notice_other_reporting_tokens':[]}}
        return [row(w.OLD,'2025',189),row(w.CURRENT,'2026',213)]
    def test_two_originals_witness_never_admits(self):
        d=w.review_scope(self.fixture(),[w.OLD,w.CURRENT])
        self.assertEqual(d['annual_rows_added'],0);self.assertTrue(d['requires_independent_policy_review'])
        self.assertEqual(d['current_original_source_rows'],213)
    def test_incomplete_duplicate_or_new_roster_fails_closed(self):
        for roster in ([w.OLD],[w.OLD,w.CURRENT,w.CURRENT],[w.OLD,w.CURRENT,'unreviewed']):
            with self.subTest(roster=roster),self.assertRaises(ValueError):
                w.review_scope(self.fixture(),roster)
        with self.assertRaises(ValueError):w.review_scope([self.fixture()[0]]*2,[w.OLD,w.CURRENT])
    def test_identity_cycle_form_report_type_rejected(self):
        for key,bad in [('cik','0000000001'),('form','N-PX/A'),('source_report_period','2025-06-30'),('source_report_type','INSTITUTIONAL MANAGER NOTICE REPORT'),('amendment_type','RESTATEMENT')]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                rows=self.fixture();rows[1][key]=bad;w.review_scope(rows,[w.OLD,w.CURRENT])
    def test_manager_scope_and_amendment_mutations_rejected(self):
        for key,bad in [('registrantType','RMIC'),('yearOrQuarter','QTR'),('reportCalendarYear','2025'),('confidentialTreatment','Y'),('explanatoryChoice','Y'),('otherIncludedManagersCount','1'),('isAmendment','Y'),('amendmentNo','1'),('amendmentType','RESTATEMENT'),('series_tokens',['S123']),('manager_tokens',['1']),('notice_other_reporting_tokens',['other']),('name','different'),('fileNumber','028-12346'),('reportingCrdNumber','different'),('reportingSecFileNumber','')]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                rows=self.fixture();rows[1]['scope'][key]=bad;w.review_scope(rows,[w.OLD,w.CURRENT])
    def test_ambiguous_cover_tag_even_same_value_rejected(self):
        import xml.etree.ElementTree as E
        with self.assertRaises(ValueError):w.unique(E.fromstring('<root><x>1</x><x>1</x></root>'),'x')
        self.assertIsNone(w.unique(E.fromstring('<root/>'),'x',False))
if __name__=='__main__':unittest.main()
