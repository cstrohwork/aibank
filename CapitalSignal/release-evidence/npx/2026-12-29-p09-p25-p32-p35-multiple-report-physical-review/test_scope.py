import json,copy,pathlib,unittest
from disjoint_gate import review_scope
R=pathlib.Path(__file__).parent
class Scope(unittest.TestCase):
    def setUp(self):
        self.result=json.loads((R/'scope_review.json').read_bytes())
        self.groups={g['cik']:g for g in self.result['groups']}
        self.scopes=self.groups['0001342947']['scopes']
        self.ids=[x['accession'] for x in self.scopes]
    def test_real(self):
        self.assertEqual(review_scope(self.ids,self.scopes)['decision'],'review_only_disjoint_series_proof')
        self.assertEqual(self.result['review_only_disjoint_rows'],2322)
        self.assertEqual(self.result['review_only_disjoint_rosters'],1)
        self.assertEqual(self.result['notice_reports'],15)
        self.assertTrue(all(g['annual_admissions']==0 for g in self.groups.values()))
    def test_fail_closed(self):
        for field,value,reason in [('form','N-PX/A','cycle_form_or_amendment_conflict'),('period','2025-06-30','cycle_form_or_amendment_conflict'),('lei',None,'reporting_person_identity_not_consistent'),('other_manager_count','1','manager_or_explanatory_scope_requires_review'),('explanatory_notes',True,'manager_or_explanatory_scope_requires_review'),('series_count',0,'series_declaration_conflict'),('strict_numeric_conflicts',1,'source_row_mismatch')]:
            with self.subTest(field=field):
                sc=copy.deepcopy(self.scopes);sc[0][field]=value
                p=review_scope(self.ids,sc);self.assertEqual(p['decision'],'hold_for_scope_review');self.assertIn(reason,p['reasons']);self.assertEqual(p['annual_admission'],0)
    def test_missing_roster(self):
        self.assertIn('incomplete_or_duplicate_roster',review_scope(self.ids,self.scopes[:1])['reasons'])
    def test_frost_not_deduplicated(self):
        p=json.loads((R/'review.json').read_bytes())
        x=next(x for x in p['pairs'] if x['first']=='0001768928-26-000005')
        self.assertEqual((x['first_rows'],x['second_rows'],x['full_payload_overlap']),(397,397,386))
        self.assertEqual(self.groups['0001768928']['diagnostic']['decision'],'hold_for_scope_review')
    def test_notice_cycles(self):
        for cik in ('0002142745','0001356249'):
            scopes=self.groups[cik]['scopes']
            self.assertEqual({s['period'] for s in scopes},{'2024-06-30','2025-06-30','2026-06-30'})
            self.assertTrue(all(s['rows']==0 for s in scopes))
        self.assertEqual({s['period'] for s in self.groups['0002058915']['scopes']},{'2026-06-30'})
        self.assertEqual(self.groups['0002058915']['diagnostic']['decision'],'hold_for_scope_review')
if __name__=='__main__':unittest.main()
