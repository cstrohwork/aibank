import pathlib
import sqlite3
import sys
import unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import security_fundamentals_estimates as estimates


class EstimateTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.db.executescript(estimates.SCHEMA)
        # Synthetic fixture: not source data or a deployable estimate.
        self.r=dict(cik="0000000001",metric="eps_diluted",source_type="issuer_guidance",
                    source_id="fixture",source_url="https://example.invalid",published_date="2026-01-01",
                    period_start="2026-01-01",period_end="2026-12-31",currency="USD",unit="USD/share",
                    basis="GAAP",scope="ordinary share fixture",value=None,low=4,high=5,
                    analyst_count=None,assumptions=None,reuse_evidence="synthetic test only")

    def select(self,**overrides):
        keys=("cik","metric","period_start","period_end","source_type","source_id",
              "currency","unit","basis","scope")
        args={k:self.r[k] for k in keys}
        args.update(asof="2026-05-01")
        args.update(overrides)
        return estimates.latest(self.db,**args)

    def test_vintages_and_replay(self):
        self.assertTrue(estimates.insert(self.db,self.r)["inserted"])
        self.assertFalse(estimates.insert(self.db,self.r)["inserted"])
        newer=dict(self.r,published_date="2026-04-01",low=5,high=6)
        estimates.insert(self.db,newer)
        self.assertEqual(self.select(asof="2026-03-01")["estimate"]["low"],4)
        self.assertEqual(self.select()["estimate"]["low"],5)
        self.assertIsNone(self.select(asof="2025-12-31")["estimate"])
        self.assertIsNone(self.select(source_type="third_party_consensus")["estimate"])
        estimates.insert(self.db,dict(newer,low=6,high=7))
        self.assertEqual(self.select()["status"],"ambiguous_same_day_vintage")

    def test_source_and_range_controls(self):
        for changes in (dict(analyst_count=2),dict(low=6),dict(value=6),
                        dict(source_type="capital_signal_model"),dict(reuse_evidence=""),
                        dict(unit="EUR/share"),dict(published_date="2027-01-01")):
            with self.assertRaises(ValueError):
                estimates.insert(self.db,dict(self.r,**changes))

    def test_forward_pe_never_infers_guidance_midpoint(self):
        self.assertIsNone(estimates.forward_pe(100,self.r,price_currency="USD",share_basis_matches=True))
        point=dict(self.r,value=5)
        self.assertEqual(estimates.forward_pe(100,point,price_currency="USD",share_basis_matches=True),20)
        self.assertIsNone(estimates.forward_pe(100,point,price_currency="EUR",share_basis_matches=True))
        self.assertIsNone(estimates.forward_pe(100,point,price_currency="USD",share_basis_matches=False))
