import copy,json,pathlib,unittest
import series_scope_review as s
import coverage_review as c
from series_identity import isin_valid
R=pathlib.Path(__file__).parent
class SeriesScope(unittest.TestCase):
    def setUp(self):
        result=json.loads((R/'series-review.json').read_bytes());self.real={x['cik']:x for x in result['groups']};self.sc=self.real['0001627853']['source_scopes'];self.ids=self.real['0001627853']['complete_roster']
    def check_hold(self,fn,reason):
        x=copy.deepcopy(self.sc);fn(x);d=s.review_scope(self.ids,x);self.assertEqual(d['decision'],'hold_for_scope_review');self.assertIn(reason,d['reasons']);self.assertEqual(d['annual_admission'],0)
    def test_actual_all_groups(self):
        for x in self.real.values():self.assertEqual(s.review_scope(x['complete_roster'],x['source_scopes']),x['review_decision'])
        self.assertEqual(sum(x['exact_raw_proposals'] for x in self.real.values() if x['review_decision']['decision']=='review_only_disjoint_series_proof'),39491)
    def test_positive_disjoint(self):self.assertEqual(s.review_scope(self.ids,self.sc)['decision'],'review_only_disjoint_series_proof')
    def test_partial_roster(self):self.check_hold(lambda x:x.pop(),'incomplete_or_duplicate_roster')
    def test_duplicate_roster(self):self.check_hold(lambda x:x.append(copy.deepcopy(x[0])),'incomplete_or_duplicate_roster')
    def test_amended(self):self.check_hold(lambda x:x[0].update(form='N-PX/A'),'cycle_form_or_amendment_conflict')
    def test_different_period(self):self.check_hold(lambda x:x[0].update(period='2025-06-30'),'cycle_form_or_amendment_conflict')
    def test_other_manager(self):self.check_hold(lambda x:x[1].update(other_manager_count='1'),'manager_or_explanatory_scope_requires_review')
    def test_note(self):self.check_hold(lambda x:x[0].update(explanatory_notes=True),'manager_or_explanatory_scope_requires_review')
    def test_identity_unknown(self):self.check_hold(lambda x:x[0].update(lei=None),'reporting_person_identity_not_consistent')
    def test_duplicate_header(self):self.check_hold(lambda x:x[0]['xml_header_series'].append(x[0]['xml_header_series'][0]),'series_declaration_conflict')
    def test_series_overlap(self):
        def f(x):
            for k in ('series_page','sgml_series','xml_header_series'):x[0][k]=copy.deepcopy(x[1][k])
        self.check_hold(f,'series_overlap')
    def test_notice_ballot(self):self.check_hold(lambda x:x[0].update(rows=1),'notice_contains_ballot')
    def test_missing_ballot_scope(self):self.check_hold(lambda x:x[1].update(unscoped_rows=1),'ballot_series_scope_incomplete')
    def test_source_numeric_conflict(self):self.check_hold(lambda x:x[1].update(strict_numeric_conflicts=1),'source_row_mismatch')
    def test_manager_duplicate_no_promotion(self):
        g=self.real['0001997645'];self.assertEqual(g['review_decision']['decision'],'hold_for_scope_review');self.assertEqual(g['cross_accession_exact_payload_overlap'][0]['exact_raw_vote_field_overlap_rows'],1959);self.assertTrue(g['cross_accession_exact_payload_overlap'][0]['whole_multiset_equal'])
class Route(unittest.TestCase):
    def test_current_vs_hold(self):
        a={'disposition':'filer_unresolved','effective_period':'2026-06-30','form':'N-PX'};b={'disposition':'ingestion_held','effective_period':'2025-06-30','form':'N-PX'}
        self.assertEqual(c.route(a,[a,b]),'other_period_source_hold_review_only');b['effective_period']='2026-06-30';self.assertEqual(c.route(a,[a,b]),'same_period_source_hold');b['effective_period']=None;self.assertEqual(c.route(a,[a,b]),'unknown_or_incomplete_hold_scope')
    def test_late_and_amendment(self):
        a={'disposition':'filer_unresolved','effective_period':'2026-06-30','form':'N-PX'};b={'disposition':'ingestion_held','effective_period':'2025-06-30','form':'N-PX'};d={'disposition':'late_review_only','effective_period':'2026-06-30','form':'N-PX'}
        self.assertEqual(c.route(a,[a,b,d]),'other_period_hold_with_late_review');d['form']='N-PX/A';self.assertEqual(c.route(a,[a,b,d]),'other_period_hold_with_amendment')
    def test_cycle(self):self.assertEqual(c.scope('2026-06-30'),'2026_annual_cycle');self.assertEqual(c.scope('2025-06-30'),'prior_annual_cycle');self.assertEqual(c.scope('2026-08-31'),'other_report_period');self.assertEqual(c.scope(None),'unknown')
class Identity(unittest.TestCase):
    def test_explicit_literal_check_only(self):
        self.assertTrue(isin_valid('US67066G1040'));self.assertTrue(isin_valid('US49271V1008'))
        for x in (None,'','US67066G1041','US67066G104','us67066g1040','US67066G104X'):
            self.assertFalse(isin_valid(x))
if __name__=='__main__':unittest.main()
