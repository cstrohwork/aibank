"""Independent regression gate for the bounded #72 ownership delivery slice."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "CapitalSignal/ownership/data"

class PilotContract(unittest.TestCase):
    def test_bounded_delivery(self):
        expected = {"NVDA": ("67066G104", 6, 1981252695, 452732193097),
                    "KDP": ("49271V100", 2, 236351485, 7185710707),
                    "AAPL": ("037833100", 6, 999032464, 332697791456)}
        for ticker, (cusip, count, shares, value) in expected.items():
            with self.subTest(ticker=ticker):
                d = json.loads((ROOT / (ticker + ".json")).read_text())
                self.assertEqual((d["ticker"], d["cusip"], d["period"]),
                                 (ticker, cusip, "2026-09-30"))
                self.assertIn("partial", d["coverage"].lower())
                selected = set(d["methodology"]["selected_manager_ciks"])
                self.assertEqual(len(selected), 6)
                rows = d["positions"]
                self.assertEqual(len(rows), count)
                self.assertEqual(len({p["manager_cik"] for p in rows}), count)
                for p in rows:
                    self.assertIn(p["manager_cik"], selected)
                    self.assertEqual(p["period"], d["period"])
                    self.assertRegex(p["accession"], r"^\d{10}-\d{2}-\d{6}$")
                    self.assertEqual(p["source_url"], "https://www.sec.gov/Archives/edgar/data/"
                                     + str(int(p["manager_cik"])) + "/" + p["accession"] + ".txt")
                    for key in ("shares", "value_usd"):
                        self.assertIs(type(p[key]), int)
                        self.assertGreater(p[key], 0)
                self.assertEqual(sum(p["shares"] for p in rows), shares)
                self.assertEqual(sum(p["value_usd"] for p in rows), value)

if __name__ == "__main__":
    unittest.main()
