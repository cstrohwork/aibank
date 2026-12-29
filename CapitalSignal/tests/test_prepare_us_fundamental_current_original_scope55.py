import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_current_original_scope55 as p

class TestCurrentOriginal(unittest.TestCase):
    def setUp(self):
        self.meta={"cik":"0001170010","accession":p.SOURCES["0001170010"]["accession"],"official_filing_date":"2026-12-22"}
    def obs(self,role,value,i=0):
        st,en=p.PERIODS[i]
        return {"role":role,"value":str(value),"status":"source_exact_for_review","observation_id":role+str(i),"source_fact":{"unit":"USD","start_date":st,"end_date":en,"cik":self.meta["cik"],"accession":self.meta["accession"]}}
    def yoy(self,a,b):return p.calculation("revenue_yoy","yoy",a,b,None,self.meta,*p.PERIODS[0])
    def test_growth_exact(self):self.assertEqual(self.yoy(self.obs("revenue",120),self.obs("revenue",100,1))["value"],"0.2")
    def test_growth_zero_base(self):self.assertIsNone(self.yoy(self.obs("revenue",120),self.obs("revenue",0,1))["value"])
    def test_growth_sign_change(self):self.assertIsNone(self.yoy(self.obs("revenue",-120),self.obs("revenue",100,1))["value"])
    def test_wrong_period(self):
        with self.assertRaises(ValueError):self.yoy(self.obs("revenue",120),self.obs("revenue",100))
    def test_wrong_role(self):
        with self.assertRaises(ValueError):self.yoy(self.obs("revenue",120),self.obs("contract_revenue_diagnostic",100,1))
    def test_wrong_accession(self):
        q=self.obs("revenue",100,1);q["source_fact"]["accession"]="other"
        with self.assertRaises(ValueError):self.yoy(self.obs("revenue",120),q)
    def test_margin_negative_valid(self):
        z=p.calculation("net_income_margin","margin",self.obs("net_income",-10),None,self.obs("revenue",100),self.meta,*p.PERIODS[0]);self.assertEqual(z["value"],"-0.1");self.assertFalse(z["canonical_admitted"])
    def test_margin_wrong_revenue(self):
        with self.assertRaises(ValueError):p.calculation("net_income_margin","margin",self.obs("net_income",10),None,self.obs("contract_revenue_diagnostic",100),self.meta,*p.PERIODS[0])
    def test_missing_explicit(self):
        z=p.calculation("operating_income_yoy","yoy",None,None,None,self.meta,*p.PERIODS[0],"no_reported_operating_income")
        self.assertIsNone(z["value"]);self.assertEqual(z["operand_ids"],[]);self.assertEqual(z["missing_reason"],"no_reported_operating_income")
    def test_no_proxy_source(self):
        self.assertEqual(p.KMX["revenue"][2],"Revenues");self.assertEqual(p.PAYX["revenue"][2],"Revenues")
        self.assertNotEqual(p.PAYX["net_income_displayed"][2],p.PAYX["net_income"][2])
if __name__=="__main__":unittest.main()
