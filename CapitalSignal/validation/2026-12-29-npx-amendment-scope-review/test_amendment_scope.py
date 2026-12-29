import copy,unittest
from amendment_scope import review_pair
class TestReviewOnly(unittest.TestCase):
 def setUp(self):
  s='S000040322';w='S000041894'
  base=dict(cik='0001355064',file_number='811-21872',person='TRUST',lei='5493002ZGLQMLR4QMA96',period='2026-06-30',report_type='FUND VOTING REPORT',registrant_type='RMIC',manager_definitions=[],manager_count='0',explanatory=['N'],declared_series=[s],header_series=[s],sgml_series=[s],series_count=1,held=False,source_sql_mismatch=0)
  self.a=dict(base,accession='original',form='N-PX',date='2026-08-25',amendment=[],ballot_series=[w])
  self.b=dict(base,accession='amendment',form='N-PX/A',date='2026-09-15',amendment=['Y','1','RESTATEMENT'],ballot_series=[s])
  self.x=[dict(series=[w],without_series=['exact'],conflict=False,manager_tokens=[])]
  self.y=[dict(series=[s],without_series=['exact'],conflict=False,manager_tokens=[])]
  self.expected=['original','amendment'];self.roster=[self.a,self.b]
 def decision(self):return review_pair(self.expected,self.roster,self.a,self.b,self.x,self.y)
 def held(self):
  r=self.decision();self.assertEqual(r['decision'],'hold_for_amendment_scope_review');self.assertEqual((r['new_canonical_admissions'],r['new_annual_admissions']),(0,0))
 def test_exact_series_only(self):
  r=self.decision();self.assertEqual(r['decision'],'source_confirmed_series_label_correction_review_only');self.assertEqual((r['new_canonical_admissions'],r['new_annual_admissions']),(0,0))
 def test_missing(self):self.expected.append('missing');self.held()
 def test_duplicate(self):self.roster.append(self.a);self.held()
 def test_multiple_amendments(self):
  self.roster.append(dict(self.b,accession='another'));self.expected.append('another');self.held()
 def test_competing_series(self):
  self.roster.append(dict(self.a,accession='another'));self.expected.append('another');self.held()
 def test_manager_added(self):self.b['manager_definitions']=['manager'];self.held()
 def test_period_changed(self):self.b['period']='2025-06-30';self.held()
 def test_type_changed(self):self.b['form']='N-PX';self.held()
 def test_payload_changed(self):self.y[0]['without_series']=['changed'];self.held()
 def test_no_series_header(self):self.b['header_series']=[];self.held()
 def test_numeric_conflict(self):self.x[0]['conflict']=True;self.held()
 def test_legacy_mismatch(self):self.b['source_sql_mismatch']=1;self.held()
 def test_held_original(self):self.a['held']=True;self.held()
 def test_unknown_series(self):self.y[0]['series']=[];self.held()
if __name__=='__main__':unittest.main(verbosity=2)
