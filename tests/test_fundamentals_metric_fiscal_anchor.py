"""Regression for actual AMZN 10-Q rolling-duration FY misclassification."""
import json
import pathlib
import sqlite3
import sys
import unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import prepare_fundamentals_metric_batch as m
import security_fundamentals_db as sf
import reconcile_fundamentals_metric_candidates as reconcile

class FiscalAnchor(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.db.row_factory=sqlite3.Row
        self.db.executescript(sf.SCHEMA)
        self.cik="0000000001"
        self.db.execute("INSERT INTO issuer VALUES (?,?,?,?,?)",(self.cik,"Fixture","url","2026-12-26","0"))
        self.b=m.Batch("2026-12-26",fiscal_anchor=True)

    def tearDown(self):
        self.db.close()

    def put(self,start,end,filed,form,fp,metric="revenue",n=100,accession="0000000001-26-000001"):
        tag={"revenue":"RevenueFromContractWithCustomerExcludingAssessedTax","operating_cash_flow":"NetCashProvidedByUsedInOperatingActivities","net_income":"NetIncomeLoss"}[metric]
        self.db.execute("INSERT INTO fact VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (self.cik,metric,"us-gaap",tag,"USD",start,end,filed,accession,form,2026,fp,"",n,"https://data.sec.gov/api/xbrl/companyfacts/CIK0000000001.json"))

    def test_actual_failure_shape_rolling_10q_not_fy(self):
        self.put("2025-01-01","2025-12-31","2026-02-20","10-K","FY")
        self.put("2025-10-01","2026-09-30","2026-10-30","10-Q","Q3","operating_cash_flow")
        self.put("2025-10-01","2026-09-30","2026-10-30","10-Q","Q3","net_income")
        self.put("2025-10-01","2026-09-30","2026-10-30","10-Q","Q3")
        self.assertEqual(self.b.fiscal_year_anchors(self.db,self.cik),{"2025-12-31":"2025-01-01"})
        self.assertEqual(self.b.issuer(self.db,self.cik)["annual"]["latest"],"2025-12-31")
        self.assertTrue(all(r["period_end"]=="2025-12-31" for r in self.b.rows if r["period_type"]=="annual"))
        self.assertEqual(self.b.version,m.FISCAL_VERSION)

    def test_52_53_week_and_ambiguous_start_fail_closed(self):
        self.put("2024-09-29","2025-10-04","2025-11-10","10-K","FY")
        self.assertEqual(self.b.fiscal_year_anchors(self.db,self.cik),{"2025-10-04":"2024-09-29"})
        self.put("2024-10-06","2025-10-04","2025-11-11","10-K/A","FY",accession="0000000001-26-000002")
        self.assertEqual(self.b.fiscal_year_anchors(self.db,self.cik),{})

    def test_future_annual_not_eligible(self):
        self.put("2026-01-01","2026-12-31","2027-02-20","10-K","FY")
        self.assertEqual(self.b.fiscal_year_anchors(self.db,self.cik),{})

    def test_reconciliation_holds_changed_value_period_and_lineage(self):
        a={"period_end":"2025-12-31","start_date":"2025-01-01","end_date":"2025-12-31","unit":"USD","currency":"USD","status":"available","value":100}
        for b,expected in [(dict(a,period_end="2026-09-30"),"different_latest_period_hold"),
                           (dict(a,value=101),"value_conflict_hold"),
                           (dict(a,unit="EUR"),"unit_or_duration_conflict_hold"),
                           (dict(a,status="held",value=None),"direct_only_review")]:
            self.assertEqual(reconcile.classify(a,b,[],[]),expected)
        self.assertEqual(reconcile.classify(a,a,["a"],["b"]),"matching_value_different_ordered_raw_lineage_review")
        self.assertEqual(reconcile.classify(a,a,["a"],["a"]),"matching_value_and_ordered_raw_lineage_review")

if __name__=="__main__":unittest.main()
