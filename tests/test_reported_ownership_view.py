"""Integrity checks on the public ranking and investor views of the same snapshot."""
import json
from decimal import Decimal
from pathlib import Path
import unittest

DATA = Path(__file__).resolve().parents[1] / "CapitalSignal/ownership/data/reported-holdings.json"


class OwnershipExplorerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = json.loads(DATA.read_text())

    def test_issuer_and_reporter_drilldowns(self):
        snapshot = self.snapshot
        self.assertEqual(set(snapshot["lanes"]), {"firm", "fund"})
        for lane, view in snapshot["lanes"].items():
            self.assertEqual(set(view["securities"]), {"NVDA", "KDP", "AAPL", "SPGI"})
            for ticker, selection in view["securities"].items():
                positions = selection["rows"]
                self.assertEqual(len(positions), min(25, selection["eligible"]))
                self.assertEqual(len({p["reporter"] for p in positions}), len(positions))
                values = [Decimal(p["usd"]) for p in positions]
                self.assertEqual(values, sorted(values, reverse=True))
                for p in positions:
                    self.assertEqual(p["security"], "cusip:" + snapshot["issuers"][ticker][1])
                    self.assertEqual(p["period"], snapshot["period"])
                    self.assertEqual(p["reporter"].startswith("cik:"), lane == "firm")
                    self.assertIn(p["reporter"], view["investors"])
                    self.assertRegex(p["source"], r"^https://www\.sec\.gov/Archives/edgar/data/")
                    self.assertEqual(p["prior_source"] is None, p["share_change"] is None)
                    if p["share_change"] is not None:
                        self.assertEqual(Decimal(p["shares"])-Decimal(p["prior_shares"]), Decimal(p["share_change"]))

    def test_investor_positions(self):
        for view in self.snapshot["lanes"].values():
            for reporter, holdings in view["investors"].items():
                self.assertEqual(len(holdings), min(15, holdings[0]["eligible_securities"]))
                self.assertEqual(len({h["security"] for h in holdings}), len(holdings))
                self.assertTrue(all(h["reporter"] == reporter for h in holdings))
                self.assertTrue(all(h["period"] == self.snapshot["period"] for h in holdings))
