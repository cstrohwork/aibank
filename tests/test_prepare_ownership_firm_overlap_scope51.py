"""No network or private fixtures needed."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import prepare_ownership_firm_overlap_scope51 as s


class AdditiveReview(unittest.TestCase):
    def setUp(self):
        self.old = dict(accession='a',reporter_id='cik:0000000001',form='13F-HR',
                        accepted_at='2026-10-15T17:39:24-04:00',public_filing_date='2026-10-16',holds=[])
        self.new = dict(self.old,accession='b',form='13F-HR/A',amendment_type='NEW HOLDINGS',
                        amendment_number='1',accepted_at='2026-10-21T16:39:52-04:00',
                        public_filing_date='2026-10-21')
        self.x = dict(accession='a',ordinal=1,reporter_id=self.old['reporter_id'],issuer='EXAMPLE',
                      security_id_candidate='cusip:464287432',quantity='5750',value_usd='103500',
                      quantity_unit='SH',investment_discretion='DFND',other_managers=[],put_call='CALL',
                      projected=False,**{'class':'ETF'})
        self.y = dict(self.x,accession='b',put_call='',projected=True)

    def check_pair(self,left=None,right=None):
        return s.pair([(self.old,[self.x] if left is None else left),
                       (self.new,[self.y] if right is None else right)])

    def test_option_omission_outside_projected_join(self):
        c,events = self.check_pair()
        self.assertEqual(c['projected_overlap_groups'],0)
        self.assertEqual(self.y['option_conflict_ordinals'],[1])
        self.assertEqual(events[0]['comparison'],'option_marker_differs')
        self.assertEqual(self.y['put_call'],'')

    def test_filing_hold_propagation(self):
        self.old['holds']=['cover_count_value']
        self.check_pair()
        self.assertIn('cover_count_value',self.y['chain_holds'])

    def test_nonunique(self):
        self.check_pair([self.x,dict(self.x,ordinal=2)])
        self.assertEqual(self.y['comparison'],'multiple_lines')
        self.assertEqual(self.y['option_conflict_ordinals'],[1,2])

    def test_role_or_class(self):
        for k,v in [('class','CL A'),('other_managers',['1']),('investment_discretion','SOLE')]:
            self.assertEqual(s.compare(self.x,dict(self.y,**{k:v})),'identity_or_role_differs')

    def test_economics(self):
        self.y['put_call']='CALL'
        self.assertEqual(s.compare(self.x,self.y),'equal_reported_tuple')
        self.assertEqual(s.compare(self.x,dict(self.y,value_usd='103501')),'different_economics')

    def test_no_removal_inference(self):
        self.check_pair(right=[])
        self.assertEqual(self.x['comparison'],'original_only')
        self.assertIn('additive_scope_unresolved',self.x['chain_holds'])

    def test_no_replacement_or_tie(self):
        for k,v in [('amendment_number','2'),('amendment_type','RESTATEMENT'),
                    ('accepted_at',self.old['accepted_at']),('reporter_id','cik:0000000002')]:
            with self.assertRaises(ValueError):
                s.pair([(self.old,[self.x]),(dict(self.new,**{k:v}),[self.y])])

    def test_bad_identifier(self):
        self.y['security_id_candidate']=None
        with self.assertRaises(ValueError):
            self.check_pair()

    def test_no_overwrite(self):
        with self.assertRaisesRegex(ValueError,'immutable_or_incomplete'):
            s.build(Path('.'),Path('.'))


if __name__=='__main__':
    unittest.main()
