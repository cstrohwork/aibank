import json,pathlib,unittest
from review import derive,direction,scope_gate,D
class ReviewTests(unittest.TestCase):
 def test_management_not_proposal(self):
  _,_,opp=derive({'sharesVoted':'10'},[{'sharesVoted':'10','howVoted':'FOR','managementRecommendation':'AGAINST'}])
  self.assertEqual(opp,[D(10),D(10),D(0),D(10),D(0),D(10),D(0),D(0)])
 def test_frequency_and_unknown(self):
  _,_,opp=derive({'sharesVoted':'10'},[{'sharesVoted':'10','howVoted':'ONE YEAR'}])
  self.assertEqual(opp,[D(10),None,None,D(0),D(0),D(0),D(0),D(10)])
 def test_zero_and_unresolved(self):
  self.assertEqual(direction('DO NOT VOTE',D(0),True),'NOT_VOTED')
  self.assertEqual(direction('DO NOT VOTE',D(1),False),'UNRESOLVED')
  self.assertEqual(direction('NOT VOTED',D(1),False),'UNRESOLVED')
  v,_,opp=derive({'sharesVoted':'1'},[{'sharesVoted':'1','howVoted':'NOT VOTED'}])
  self.assertEqual(v[0],'unresolved_direction');self.assertEqual(opp,[None]*8)
 def test_mismatch(self):
  v,_,opp=derive({'sharesVoted':'2'},[{'sharesVoted':'1','howVoted':'FOR'}])
  self.assertEqual(v[0],'numeric_mismatch');self.assertEqual(opp,[None]*8)
 def test_cycles(self):
  orig=dict(accession='original',report_period='2026-06-30',form='N-PX',proposals=1,amendment_fields=[])
  old=dict(accession='amended',report_period='2025-06-30',form='N-PX/A',proposals=2,amendment_fields=['Y','1','RESTATEMENT'])
  self.assertEqual(scope_gate([orig,old])['current_cycle_original_only_rows'],1)
  self.assertEqual(scope_gate([orig,old])['decision'],'hold_cross_cycle_amendments_without_same_cycle_original')
  old['report_period']='2026-06-30'
  self.assertEqual(scope_gate([orig,old])['decision'],'hold_amendment_scope_requires_review')
  self.assertEqual(scope_gate([orig,old])['current_cycle_original_only_rows'],0)
 def test_real_scope_decisions(self):
  s=json.loads(pathlib.Path(__file__).with_name('review.json').read_text())
  self.assertEqual(s['canonical_admission'],0)
  self.assertEqual(s['annual_admission'],0)
  dec=s['roster_decisions']
  self.assertEqual(dec['0001556505']['actual_ballot_series_overlaps_notice'],{'S000087591':435})
  self.assertIn('reporting_person_identity_incomplete',dec['0001026144']['reasons'])
  self.assertEqual(sum(a['legacy_sql_omitted_nested_manager_rows'] for a in s['accessions']),11529)
  self.assertEqual(sum(d.get('current_cycle_original_only_rows',0) for d in dec.values()),148)
if __name__=='__main__':unittest.main()
