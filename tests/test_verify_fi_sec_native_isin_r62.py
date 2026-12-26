import unittest
from collections import defaultdict
from verify_fi_sec_native_isin_r62 import classify,isin_valid,cusip_valid,economic_witness

class WitnessTest(unittest.TestCase):
    def setUp(self):
        self.p={'native_currency':'USD'}
        self.r={'isin_reported':'US0378331005','all_reported_isins':['US0378331005'],'cusip_reported':'037833100','asset_category':'EC','quantity_unit':'NS','payoff_profile':'Long','quantity':'2','value_usd':'5','currency':'USD','holds':[],'isin_attribute_recovery':True,'cached_isin':None}
        self.d=defaultdict(set,{'037833100':{'US0378331005'}})
    def result(self,*r):return classify(self.p,list(r),self.d)[0]
    def test_valid(self):
        self.assertTrue(isin_valid('US0378331005'));self.assertTrue(cusip_valid('037833100'));self.assertFalse(isin_valid('US0378331006'))
        self.assertEqual(self.result(self.r),'same_date_native_isin_currency_equity_witness_only')
    def test_no_witness(self):self.assertEqual(self.result(),'no_recovered_native_isin_witness')
    def test_currency_conflict(self):self.assertEqual(self.result(self.r,dict(self.r,currency='GBP',holds=['x'])),'native_currency_conflict_hold')
    def test_unit_conflict(self):self.assertEqual(self.result(self.r,dict(self.r,quantity_unit='PA')),'sec_category_or_unit_conflict_hold')
    def test_cusip_many(self):self.assertEqual(self.result(self.r,dict(self.r,cusip_reported='00287Y109')),'isin_multiple_valid_cusips_hold')
    def test_reverse_many(self):
        self.d['037833100'].add('US00287Y1091');self.assertEqual(self.result(self.r),'cusip_multiple_native_isins_hold')
    def test_native_multi(self):self.assertEqual(self.result(self.r,dict(self.r,all_reported_isins=['US0378331005','US00287Y1091'])),'multiple_source_isins_hold')
    def test_not_positive_long(self):
        for r in (dict(self.r,quantity='0'),dict(self.r,payoff_profile='Short'),dict(self.r,cached_isin='US0378331005'),dict(self.r,holds=['x'])):
            self.assertEqual(self.result(r),'no_positive_long_raw_recovery_witness_hold')
if __name__=='__main__':unittest.main()
