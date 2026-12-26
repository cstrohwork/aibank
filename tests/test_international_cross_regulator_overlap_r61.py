import unittest
import collections
from scripts.verify_international_cross_regulator_overlap_r61 import cross, isin, lei, overlap

class CrossTests(unittest.TestCase):
    def test_identifier_checks(self):
        self.assertTrue(isin('US0378331005'))
        self.assertFalse(isin('US0378331006'))
        self.assertTrue(lei('549300LI31BD4ZQFYN40'))
        self.assertFalse(lei('549300LI31BD4ZQFYN41'))
    def test_shared_instruments_are_not_holders(self):
        a='US0378331005'; b='SE0000924649'; c='US67066G1040'
        fi=({b:{'local-A'}},{'549300LI31BD4ZQFYN40':{'manager-A'}},collections.Counter({a:2,b:1}),collections.Counter(), {})
        es=({c:{('local','B')}},{('local','manager-A')},[],collections.Counter({a:3,b:1}),collections.Counter({b:1}),1,2,2)
        r=cross(fi,es,[{'reported_security_isin':a,'sole_reported_holder_class_isin':c}])
        self.assertEqual(r['same_period_exact_fund_ISIN_vs_class_ISIN']['all_shared_id_count'],0)
        self.assertIsNone(r['manager_identity_comparison']['same_manager_and_security_count'])
        self.assertEqual(r['all_valid_security_ISIN_overlap']['shared_exact_identifiers'],2)
        self.assertEqual(r['FI_reported_fund_ISIN_appearing_as_CNMV_investment_ISIN']['shared_identifiers'],1)
    def test_identical_holder_is_not_comparable_manager(self):
        a='US0378331005'
        r=cross(({a:{'A'}},{},collections.Counter({a:1}),collections.Counter(),{}),({a:{'B'}},{},[],collections.Counter({a:1}),collections.Counter(),1,2,2),[])
        self.assertEqual(r['same_period_exact_fund_ISIN_vs_class_ISIN']['all_shared_id_count'],1)
        self.assertIsNone(r['manager_identity_comparison']['same_manager_and_security_count'])
if __name__ == '__main__': unittest.main()
