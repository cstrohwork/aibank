import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_fy_current_original_scope56 as p
class TestFY(unittest.TestCase):
    def setUp(self):
        self.m={"cik":"0001090872","accession":"0001090872-26-000108","official_filing_date":"2026-12-21"}
        self.ps=p.SOURCES[self.m["cik"]]["periods"]
    def obs(self,role,value,i=0,basis="direct_displayed_and_cache"):
        return dict(role=role,value=str(value),basis=basis,status="source_exact_for_review",observation_id=role+str(i),source_fact=dict(cik=self.m["cik"],accession=self.m["accession"],unit="USD",start_date=self.ps[i][0],end_date=self.ps[i][1]))
    def yoy(self,x,y):
        return p.metric("net_income","yoy",self.obs("net_income",x),self.obs("net_income",y,1),self.m,self.ps[0],self.ps[1])
    def test_fiscal_pair_leap(self):self.assertTrue(p.fiscal_pair(*self.ps[1:]))
    def test_nonconsecutive(self):self.assertFalse(p.fiscal_pair(self.ps[0],self.ps[2]))
    def test_positive_growth(self):self.assertEqual(self.yoy(120,100)["value"],"0.2")
    def test_zero_prior(self):self.assertEqual(self.yoy(12,0)["missing_reason"],"zero_prior")
    def test_two_negative(self):
        r=self.yoy(-20,-10);self.assertIsNone(r["value"]);self.assertEqual(r["missing_reason"],"negative_current_and_prior")
    def test_two_sign_changes(self):
        self.assertEqual(self.yoy(-20,10)["missing_reason"],"sign_change_positive_to_negative")
        self.assertEqual(self.yoy(20,-10)["missing_reason"],"sign_change_negative_to_positive")
    def test_negative_margin(self):
        r=p.metric("net_income","margin",self.obs("net_income",-10),self.obs("revenue",100),self.m,self.ps[0])
        self.assertEqual(r["value"],"-0.1")
    def test_wrong_basis(self):
        with self.assertRaises(ValueError):p.metric("net_income","yoy",self.obs("net_income",20),self.obs("net_income",10,1,"different"),self.m,self.ps[0],self.ps[1])
    def test_currency_mismatch(self):
        b=self.obs("revenue",100);b["source_fact"]["unit"]="EUR"
        with self.assertRaises(ValueError):p.metric("net_income","margin",self.obs("net_income",20),b,self.m,self.ps[0])
    def test_fcf_defined(self):
        r=p.derived_operand("fcf",[self.obs("operating_cash_flow",7),self.obs("ppe_payments",9)],self.m,self.ps[0]);self.assertEqual(r["value"],"-2");self.assertFalse(r["canonical_eligible"])
    def test_fcf_payment_sign(self):
        with self.assertRaises(ValueError):p.derived_operand("fcf",[self.obs("operating_cash_flow",7),self.obs("ppe_payments",-9)],self.m,self.ps[0])
    def test_derived_gross(self):
        r=p.derived_operand("gross_profit",[self.obs("revenue",100),self.obs("cost_of_revenue",60)],self.m,self.ps[0])
        self.assertEqual(r["value"],"40");self.assertEqual(r["basis"],"derived_gross_from_reported_revenue_and_cost")
    def test_wrong_operand(self):
        with self.assertRaises(ValueError):p.derived_operand("gross_profit",[self.obs("revenue",100),self.obs("net_income",60)],self.m,self.ps[0])
if __name__=="__main__":unittest.main()
