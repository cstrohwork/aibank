import unittest, copy
import prepare_us_fundamental_same_filing_yoy as m

def fixture():
 cik="0000000123";url=f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
 cur=dict(taxonomy="us-gaap",tag="Revenues",unit="USD",start="2025-01-01",end="2025-12-31",filed="2026-02-15",accn="0000000123-26-000001",form="10-K",fy=2025,fp="FY",frame="",val=120)
 prev={**cur,"start":"2024-01-01","end":"2024-12-31","val":100}
 i=dict(zip(m.INPUT,m.key(cur)),metric="revenue",cik=cik,source_url=url)
 obs=dict(method="reported",value=120,unit="USD",start_date=cur["start"],end_date=cur["end"],inputs=[i])
 v=dict(view={"period_end":cur["end"]},fiscal_anchor_start=cur["start"])
 return cik,v,{"metric":"revenue","disposition":"candidate"},obs,cur,prev

class SameFiling(unittest.TestCase):
 def run_case(self,change=None):
  cik,v,d,o,c,p=fixture()
  facts=[c,p]
  if change:change(v,d,o,c,p,facts)
  return m.metric_row(cik,"annual",v,d,o,facts,{})
 def test_available(self):
  r=self.run_case();self.assertAlmostEqual(r["value"],0.2);self.assertEqual(len(r["input_ids"]),2)
 def test_accession_mismatch(self):
  r=self.run_case(lambda v,d,o,c,p,f:p.update(accn="0000000123-25-000001"))
  self.assertEqual(r["status"],"same_filing_comparable_prior_unavailable")
 def test_conflicting_value(self):
  r=self.run_case(lambda v,d,o,c,p,f:f.append({**p,"val":101}))
  self.assertEqual(r["status"],"same_filing_prior_ambiguous")
 def test_duplicate_frame(self):
  r=self.run_case(lambda v,d,o,c,p,f:f.append({**p,"frame":"CY2024"}))
  self.assertEqual(r["status"],"available")
 def test_prior_zero(self):self.assertEqual(self.run_case(lambda v,d,o,c,p,f:p.update(val=0))["status"],"zero_growth_base")
 def test_negative_prior(self):self.assertEqual(self.run_case(lambda v,d,o,c,p,f:p.update(val=-50))["status"],"sign_change_growth_basis")
 def test_source_unit(self):self.assertEqual(self.run_case(lambda v,d,o,c,p,f:p.update(unit="EUR"))["status"],"same_filing_comparable_prior_unavailable")
 def test_wrong_prior_duration(self):self.assertEqual(self.run_case(lambda v,d,o,c,p,f:p.update(start="2024-02-01"))["status"],"same_filing_comparable_prior_unavailable")
 def test_fabricated_current(self):
  with self.assertRaises(ValueError):self.run_case(lambda v,d,o,c,p,f:c.update(val=121))
 def test_hold_preserved(self):
  cik,v,d,o,c,p=fixture();d.update(disposition="review_hold",reason="mixed_ytd_filing_vintages_review")
  self.assertEqual(m.metric_row(cik,"annual",v,d,None,[c,p],{})["status"],"current_statement_mixed_ytd_filing_vintages_review")
 def test_53_week(self):
  c={"start":"2025-01-05","end":"2026-01-10"};p={"start":"2024-01-07","end":"2025-01-04"}
  self.assertTrue(m.compare_period(c,p,"annual"))
 def test_future_filing(self):
  def mutation(v,d,o,c,p,f):
   c["filed"]=o["inputs"][0]["filed"]="2027-01-01"
  with self.assertRaises(ValueError):self.run_case(mutation)
if __name__=="__main__":unittest.main()
