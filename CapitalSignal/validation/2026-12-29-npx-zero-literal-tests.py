import unittest
from reconcile_triage import profile

def s(amount, direction='FOR', alignment='FOR'):
    return {'sharesVoted':amount,'howVoted':direction,'managementAlignment':alignment}

class Triaging(unittest.TestCase):
    def test_parent_excess_not_nonvoted(self):
        result=profile('100',[s('60'),s('20','ABSTAIN')])
        self.assertEqual(result['arithmetic_shape'],'positive_parent_excess')
        self.assertEqual(result['split_minus_parent_exact'],'-20')
        self.assertNotIn('non_voted',result)
    def test_split_excess(self):
        self.assertEqual(profile('2',[s('1'),s('2','AGAINST')])['arithmetic_shape'],'positive_split_excess')
    def test_zero_variants(self):
        self.assertEqual(profile('0',[s('2')])['arithmetic_shape'],'zero_parent_positive_splits')
        self.assertEqual(profile('2',[s('0','NOT VOTED')])['arithmetic_shape'],'positive_parent_zero_splits')
        self.assertEqual(profile('0',[s('0','NOT VOTED')])['arithmetic_shape'],'exact_equal')
    def test_exact_decimal_rational_no_rounding(self):
        self.assertEqual(profile('0.3',[s('0.1'),s('0.2')])['arithmetic_shape'],'exact_equal')
        self.assertEqual(profile('100000000000000000000000000000.00000000000000000001',[s('100000000000000000000000000000'),s('0.00000000000000000002')])['split_minus_parent_exact'],'1/100000000000000000000')
    def test_duplicates_are_evidence_not_dedup(self):
        x=profile('1',[s('1'),s('1')])
        self.assertTrue(x['twice_parent']); self.assertTrue(x['repeated_identical_split_fields'])
        self.assertEqual(x['split_exact'],'2')
    def test_missing_not_zero(self):
        self.assertEqual(profile('3',[s(None)])['arithmetic_shape'],'unknown_arithmetic')
        self.assertEqual(profile(None,[s('3')])['arithmetic_shape'],'unknown_arithmetic')
        self.assertEqual(profile('3',[])['arithmetic_shape'],'unknown_arithmetic')
    def test_raw_non_vote_language_not_reclassified(self):
        x=profile('3',[s('3','Do Not Vote')]);self.assertEqual(x['arithmetic_shape'],'exact_equal')
        self.assertEqual(x['labels'],[['DO NOT VOTE','positive',1]])
    def test_invalid(self):
        for raw in ('-1','NaN','Infinity','garbage'):
            with self.assertRaises((ValueError,ArithmeticError)):profile('0',[s(raw)])
if __name__=='__main__':unittest.main()
