import json
import sys
import unittest
from decimal import Decimal, localcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import prepare_us_fundamental_instant_scope57 as p


def read(cik):
    return json.loads((ROOT/"validation"/(p.P+cik+".json")).read_bytes())


class TestInstant(unittest.TestCase):
    def setUp(self):
        self.a = read(p.A)
        self.c = read(p.C)
        self.m = self.a["source"]
        self.x, self.y = [z for z in self.a["source_facts"] if z["role"] == "assets"]

    def growth(self):
        return p.calculate("assets_yoy", self.x, self.y, self.m, "2026-10-31", "2025-10-31")

    def test_hashes(self):
        for pin in read("receipt")["panels"]:
            self.assertEqual(pin["sha256"], p.o.digest((ROOT/"validation"/pin["path"]).read_bytes()))

    def test_all_numeric(self):
        for doc in (self.a, self.c):
            facts = {x["observation_id"]: x for x in doc["source_facts"]}
            for row in doc["derived_rows"]:
                a, b = [facts[k] for k in row["operand_ids"]]
                self.assertEqual(a["source_fact"]["end_date"], row["period_end"])
                self.assertEqual(b["source_fact"]["end_date"], row["prior_period"] or row["period_end"])
                with localcontext() as ctx:
                    ctx.prec = 50
                    x, y = Decimal(a["value"]), Decimal(b["value"])
                    v = x-y if row["metric"] == "working_capital" else x/y-int(row["metric"].endswith("_yoy"))
                    self.assertEqual(Decimal(row["value"]), v)
                self.assertFalse(row["canonical_eligible"] or row["valuation_eligible"])

    def test_equity_trap(self):
        self.assertEqual([x["residual_if_substituted_usd"] for x in
                          self.a["excluded_alternate_equity_cache_rows"]], ["6967000000", "7982000000"])
        with self.assertRaises(ValueError):
            p.check_identity(dict(assets=self.x, liabilities=self.x, equity=self.y))

    def test_cover_dates(self):
        for doc, date, value in [(self.a, "2026-12-10", "281521821"), (self.c, "2026-12-16", "10178645")]:
            f = doc["source_facts"][-1]["source_fact"]
            self.assertEqual((f["end_date"], f["value"], f["taxonomy"]), (date, value, "dei"))
            self.assertNotEqual(f["end_date"], doc["source"]["filing_report_period"])

    def test_rounded_and_hidden(self):
        shares = [x for x in self.c["source_facts"] if x["role"] == "shares_outstanding"]
        self.assertEqual([x["occurrences"][0]["hidden"] for x in shares], [True, False])
        self.assertTrue(all(x["status"] == "held_share_precision_or_visibility" for x in shares))

    def test_market_holds(self):
        for doc in (self.a, self.c):
            self.assertEqual(len(doc["valuation_holds"]), 2)
            for x in doc["valuation_holds"]:
                self.assertTrue(x["missing_reason"])
                for k in ("value", "price_date", "split_basis"):
                    self.assertIsNone(x[k])

    def test_no_average_shares(self):
        with self.assertRaises(ValueError):
            p.reconcile({"fields":{"shares_outstanding":self.a["source_facts"][-1]["cache_matches"]}},
                        "shares_outstanding", "WeightedAverageNumberOfDilutedSharesOutstanding",
                        "2026-12-10", self.m, "shares", "dei", Decimal(281521821))

    def test_conflicting_cache(self):
        x = self.x["cache_matches"][0]
        with self.assertRaises(ValueError):
            p.reconcile({"fields":{"assets":[x, dict(x, val=0)]}}, "assets", "Assets",
                        "2026-10-31", self.m, "USD", "us-gaap", Decimal(x["val"]))

    def test_wrong_vintage(self):
        self.y["source_fact"]["accession"] = "other"
        with self.assertRaises(ValueError):
            self.growth()

    def test_wrong_date(self):
        self.y["source_fact"]["end_date"] = "2025-12-31"
        with self.assertRaises(ValueError):
            self.growth()

    def test_sign_and_zero(self):
        for x, y, reason in [(1,0,"zero_prior"), (-1,2,"sign_change"), (-1,-2,"negative_basis")]:
            self.x["value"], self.y["value"] = str(x), str(y)
            self.assertIsNone(self.growth()["value"])
            self.assertEqual(self.growth()["missing_reason"], reason)

    def test_no_cross_role(self):
        self.y["role"] = "liabilities"
        with self.assertRaises(ValueError):
            self.growth()

    def test_mixed_units(self):
        self.x["source_fact"]["unit"] = "shares"
        with self.assertRaises(ValueError):
            self.growth()


if __name__ == "__main__":
    unittest.main()
