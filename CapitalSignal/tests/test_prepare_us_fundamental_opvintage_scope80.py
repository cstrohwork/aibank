import json
import sys
import unittest
from collections import Counter
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_us_fundamental_opvintage_scope80 as v


class TestOperating(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = v.build()
        cls.panels = cls.result["issuers"]

    def test_replay(self):
        path = v.ROOT / "validation/2026-12-30-us-opvintage-scope80.json"
        self.assertEqual(path.read_bytes(), v.encode(self.result))
        self.assertEqual(self.result["counts"], dict(exclude=18, parent_held=29, no_new_veto=61))
        self.assertEqual(self.result["canonical_admitted"], 0)

    def test_vetoes(self):
        for p in self.panels:
            excluded = [r for r in p["rows"] if r["disposition"] == "exclude"]
            self.assertEqual(len(excluded), {"0001034760": 10, "0001769628": 8}.get(p["cik"], 0))
            for r in excluded:
                self.assertEqual(set(r["blocked_operands"].values()), {"changed_comparative"})
                self.assertFalse(r["canonical_eligible"])
                if r["metric"].endswith("_margin"):
                    self.assertTrue(r["period_end"].startswith("2025"))

    def test_precision_does_not_clear(self):
        bands = Counter((p["cik"], c["precision_review"]["prior_vs_display_band"])
                        for p in self.panels for c in p["controls"].values() if "precision_review" in c)
        self.assertEqual(bands, {("0001034760", "outside"): 2, ("0001769628", "inside"): 4})
        fact = dict(fact_id="test", decimals="-3", numeric_value="1000")
        self.assertEqual(v.precision_review(fact, {"val": 500})["prior_vs_display_band"], "boundary")
        with self.assertRaises(ValueError):
            v.precision_review(dict(fact, numeric_value="999"), {"val": 500})

    def test_rational_recalculation(self):
        count = 0
        for p in self.panels:
            doc = json.loads((v.ROOT / f"validation/2026-12-29-us-q3-scope62-{p['cik']}.json").read_bytes())
            amounts = {o["observation_id"]: Fraction(str(o["cache_tuple"]["val"]))
                       for o in doc["observations"] if o["cache_tuple"]}
            for m, row in zip(doc["metrics"], p["rows"], strict=True):
                self.assertEqual(row["row_sha256"], v.sha(v.encode(m)))
                if m["value"] is None:
                    self.assertEqual(row["disposition"], "parent_held")
                    continue
                x = [amounts[i] for i in m["operand_ids"]]
                expected = x[0] / x[1]
                if len(x) == 4:
                    expected = 10000 * (expected - x[2] / x[3])
                elif "margin" not in m["metric"]:
                    expected -= 1
                self.assertLess(abs(expected - Fraction(m["value"])), Fraction(1, 10**42))
                count += 1
        self.assertEqual(count, 79)

    def test_sign_and_duration(self):
        def point(x, days=91):
            return dict(missing_reason=None, days=days, cache_tuple=dict(val=x))
        for x, y, why in [(1, 0, "zero_base"), (1, -2, "negative_base"), (-1, 1, "sign_change")]:
            self.assertEqual(v.evaluate("revenue_yoy", [point(x), point(y)]), (None, why))
        self.assertEqual(v.evaluate("revenue_yoy", [point(1), point(1, 92)])[1], "unequal_fiscal_duration_days")
        with self.assertRaises(ValueError):
            v.evaluate("gross_margin", [point(-1), point(0)])

    def test_cross_panel(self):
        ref = json.loads((v.ROOT / v.REFERENCE).read_bytes())["issuers"][0]
        for bad in (dict(ref, prior_accession="wrong"), dict(ref, income_sha256="wrong")):
            with self.assertRaises(ValueError):
                v.panel(bad)

    def test_reject_operand_swap_and_wrong_result(self):
        p = self.panels[0]
        doc = json.loads((v.ROOT / f"validation/2026-12-29-us-q3-scope62-{p['cik']}.json").read_bytes())
        obs = {(o["period_type"], o["role"], o["comparative"]): o for o in doc["observations"]}
        m = doc["metrics"][0]
        for bad in (dict(m, operand_ids=m["operand_ids"][::-1]), dict(m, value="0"),
                    dict(m, currency="EUR"), dict(m, canonical_eligible=True)):
            with self.assertRaises(ValueError):
                v.screen(bad, obs, p["controls"], p["source"])


if __name__ == "__main__":
    unittest.main()
