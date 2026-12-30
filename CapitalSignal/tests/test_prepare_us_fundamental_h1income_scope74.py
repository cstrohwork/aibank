import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_us_fundamental_h1income_scope74 as h


class HalfYear(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = h.build()
        cls.panels = {i["ticker"]: i for i in cls.data["issuers"]}
        cls.rows = {(i["ticker"], r["metric"], int(r["period_end"][:4])): r
                    for i in cls.data["issuers"] for r in i["metrics"]}

    def test_replay(self):
        raw = (h.ROOT / "validation/2026-12-30-us-h1income-scope74.json").read_bytes()
        self.assertEqual(raw, h.encode(self.data))

    def test_denominator(self):
        self.assertEqual(len(self.rows), 150)
        self.assertEqual(sum(r["value"] is not None for r in self.rows.values()), 83)
        for (ticker, name, year), r in self.rows.items():
            self.assertFalse(r["canonical_admitted"] or r["canonical_eligible"])
            self.assertEqual(r["value"] is None, bool(r["missing_reason"]))
            self.assertEqual(r["status"] == "held", r["value"] is None)
            self.assertNotIn("eps", name)
            ids = {o["observation_id"] for o in self.panels[ticker]["observations"]}
            self.assertTrue(r["operand_ids"] and set(r["operand_ids"]) <= ids)

    def test_all_numeric_bridges(self):
        for i in self.panels.values():
            origins = {o["observation_id"]: o for p in i["panels"] for o in h.panel(p)["observations"]}
            for o in i["observations"]:
                y, q = [origins[k] for k in o["original_ids"]]
                if o["value"] is not None:
                    n = int(o["value"])
                    self.assertEqual(n, y["cache_tuple"]["val"] - q["cache_tuple"]["val"])
                    self.assertEqual({r["val"] for r in o["normalized_controls"]}, {n})
                    self.assertEqual({r["fy"] for r in o["normalized_controls"]},
                                     {2025, 2026} if y["comparative"] else {2026})

    def test_income_and_margin(self):
        self.assertEqual(self.rows["RMTI", "operating_income_yoy_delta", 2026]["value"], "168000")
        self.assertEqual(self.rows["RMTI", "operating_income_yoy", 2026]["missing_reason"], "negative_base")
        bps = Decimal(self.rows["RMTI", "gross_margin_yoy_bps", 2026]["value"])
        self.assertLess(abs(bps - (Decimal(6140)/35116 - Decimal(5545)/34985)*10000), Decimal("1e-22"))
        self.assertEqual(self.rows["AMPX", "gross_profit_yoy", 2026]["missing_reason"], "sign_change")
        self.assertEqual(h.calculate("growth", 1, 0), (None, "zero_base"))
        self.assertEqual(h.calculate("margin", -1, -2), (None, "nonpositive_revenue"))

    def test_blocking_vintages(self):
        self.assertEqual(self.rows["CRWV", "operating_margin_yoy_bps", 2026]["missing_reason"],
                         "h1_vintage_change")
        self.assertEqual(self.rows["WYY", "operating_income", 2026]["missing_reason"], "h1_does_not_tie")
        self.assertEqual(self.panels["WYY"]["observations"][2]["control_deltas_usd"], [1])
        self.assertEqual(self.rows["AMPX", "net_margin", 2026]["missing_reason"],
                         "original_cache_value_conflict")

    def test_calendar(self):
        self.assertEqual(self.rows["ATRO", "revenue", 2026]["days"], 185)
        self.assertEqual(self.rows["ATRO", "revenue", 2025]["days"], 179)
        self.assertEqual(sum(r["missing_reason"] == "unequal_fiscal_duration_days"
                             for r in self.panels["ATRO"]["metrics"]), 11)

    def test_corrupted_witness_and_controls(self):
        p = h.panel(next(n for n in self.panels["RMTI"]["panels"] if "scope62" in n))
        cache = json.loads(h.gzip.decompress((h.ROOT / "data/fundamentals/companyfacts" /
                                             (p["cik"]+".json.gz")).read_bytes()))
        y, q = p["observations"][6], p["observations"][0]
        fields = cache["fields"]["revenue"]
        control = next(r for r in fields if r.get("start") == "2026-01-01" and r["end"] == "2026-06-30")
        control["unit"] = "EUR"
        self.assertEqual(h.bridge(y, q, cache, p["source"])["missing_reason"], "h1_control_basis")
        fields.remove(control)
        self.assertEqual(h.bridge(y, q, cache, p["source"])["missing_reason"], "missing_or_ambiguous_h1_control")
        q["original_fact_witness"]["occurrences"][0]["numeric_value"] = "0"
        with self.assertRaisesRegex(ValueError, "witness mismatch"):
            h.bridge(y, q, cache, p["source"])
