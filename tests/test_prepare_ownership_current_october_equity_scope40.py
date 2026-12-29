import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_current_october_equity_scope40 as m

def row(**changes):
    return dict(source_economic_tuple_verified=True,source_identity_tuple_verified=True,investment_country="US",asset_category="EC",quantity_unit="NS",payoff_profile="Long",reported_native_currency="USD",quantity="1",value_usd="99",pct_nav_reported="0.001",cusip_reported_literal="037833100",isin_reported="US0378331005")|changes

class TestScope40(unittest.TestCase):
    def test_source_screen(self):
        self.assertIsNone(m.row_holds(row(),1,True))
        for change,reason in [
            ({"source_economic_tuple_verified":False},"raw_normalized_economic_tuple_hold"),
            ({"asset_category":"DBT"},"outside_US_EC_NS"),
            ({"investment_country":"GB"},"outside_US_EC_NS"),
            ({"quantity_unit":"PA"},"outside_US_EC_NS"),
            ({"payoff_profile":"Short"},"not_explicit_long"),
            ({"reported_native_currency":"CAD"},"not_explicit_USD"),
            ({"value_usd":"0"},"zero_value_nonzero_pct"),
            ({"quantity":"-1"},"nonpositive_or_missing_quantity_value"),
            ({"cusip_reported_literal":"000000000"},"sentinel_cusip"),
            ({"cusip_reported_literal":"037833101"},"literal_identity_or_cusip_hold"),
            ({"isin_reported":"US67066G1040"},"US_CUSIP_ISIN_conflict")]:
            with self.subTest(change=change):self.assertEqual(m.row_holds(row(**change),1,True),reason)
        self.assertEqual(m.row_holds(row(),2,True),"duplicate_source_CUSIP_not_aggregated")
        self.assertEqual(m.row_holds(row(),1,False),"bounded_lineage_or_comparator_hold")

    def test_lineage_and_index(self):
        q=dict(accession="target",series_id="S000000001",cik="0000000001",portfolio_date="2026-10-31")
        r=dict(accession="previous",fund_id=q["series_id"],series_id=q["series_id"],registrant_cik=q["cik"],identity_basis="sec_series_id",report_date="2026-07-31")
        target=dict(r,accession="target",report_date=q["portfolio_date"],form="NPORT-P")
        indexes={"current":[r],"incumbent":[r]}
        self.assertTrue(m.lineage(q,[target],indexes)["source_lineage_screen_pass"])
        self.assertFalse(m.lineage(q,[target,target|{"accession":"changed","form":"NPORT-P/A"}],indexes)["source_lineage_screen_pass"])
        self.assertFalse(m.lineage(q,[target,target|{"accession":"newer","report_date":"2026-11-30"}],indexes)["source_lineage_screen_pass"])
        self.assertFalse(m.lineage(q,[target],{"current":[target],"incumbent":[r]})["source_lineage_screen_pass"])
        self.assertEqual(m.prior_index([r|{"registrant_cik":"other"}],q)["state"],"held_index_identity")
        self.assertEqual(m.prior_index([r,r],q)["state"],"held_index_cardinality")
        self.assertEqual(m.prior_index([target|{"accession":"other"}],q)["state"],"held_same_period_different_accession")

if __name__=="__main__":unittest.main()
