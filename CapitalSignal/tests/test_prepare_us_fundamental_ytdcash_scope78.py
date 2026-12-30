"""Regression checks for the pinned six-issuer #227 9M cash release exclusions."""
import json
import sys
import unittest
from decimal import Decimal, localcontext
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_us_fundamental_ytdcash_scope78 as mod


class CashTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = mod.build()
        cls.panels = {p["cik"]: p for p in cls.data["issuers"]}

    def test_replay(self):
        artifact = mod.ROOT / "validation/2026-12-30-us-ytdcash-scope78.json"
        with localcontext() as ctx:
            ctx.prec = 7
            self.assertEqual(mod.encode(mod.build()), artifact.read_bytes())

    def test_denominators(self):
        self.assertEqual(len(self.panels), 6)
        self.assertEqual(self.data["parent_counts"], dict(exclude=13, parent_held=42, no_new_veto=41))
        self.assertEqual(self.data["metric_counts"]["numeric"], 27)
        for p in self.panels.values():
            self.assertEqual(len(p["controls"]), 7)
            for m in p["metrics"]:
                self.assertEqual(m["value"] is None, bool(m["missing_reason"]))
                self.assertFalse(m["canonical_eligible"] or m["canonical_admitted"])
                self.assertEqual(m["source_accession"], p["source"]["accession"])

    def test_controls_and_holds(self):
        for cik, n in [("0001034760", 5), ("0001769628", 8)]:
            p = self.panels[cik]
            self.assertEqual(sum(x["disposition"] == "exclude" for x in p["parent_screen"]), n)
            for r in p["metrics"]:
                if r["period_start"].startswith("2025") or r["unit"] == "bps":
                    self.assertEqual(r["missing_reason"], "prior_9m_changed_between_filings")
                else:
                    self.assertIsNotNone(r["value"])
        self.assertEqual(self.panels["0000008063"]["metrics"][2]["missing_reason"], "unequal_duration")
        self.assertEqual(self.panels["0001041024"]["metrics"][0]["missing_reason"],
                         "held_original_exact_context_value_conflict")

    def test_all_numeric_from_raw_operands(self):
        # Separate rational arithmetic on parent facts, no shared ratio helper.
        from fractions import Fraction
        for cik, p in self.panels.items():
            facts = {}
            for path in mod.PINS:
                if path.startswith("validation/") and cik in path:
                    for o in json.loads((mod.ROOT / path).read_bytes())["observations"]:
                        if o["cache_tuple"]:
                            facts[o["observation_id"]] = o["cache_tuple"]["val"]
            for m in p["metrics"]:
                if m["value"] is None:
                    continue
                v = [facts[i] for i in m["operand_ids"]]
                n = 3 if m["metric"].startswith("cfo_less") else 2
                expected = Fraction(v[0] - sum(v[1:n-1]), v[n-1])
                if m["unit"] == "bps":
                    expected = (expected - Fraction(v[n] - sum(v[n+1:-1]), v[-1])) * 10000
                self.assertLess(abs(expected - Fraction(m["value"])), Fraction(1, 10**41))

    def test_control_ambiguity_and_lookahead(self):
        sample = next(iter(self.panels["0001899287"]["controls"].values()))
        o = dict(role=sample["role"], cache_tuple=sample["comparative"], missing_reason=None)
        old = sample["normalized_control"]
        for items in ([], [old, old]):
            self.assertEqual(mod.control(o, {"fields": {o["role"]: items}})[1],
                             "missing_or_ambiguous_prior_vintage")
        with self.assertRaisesRegex(ValueError, "invalid control"):
            mod.control(o, {"fields": {o["role"]: [dict(old, filed="2026-11-13")]}})

    def test_denominator(self):
        for revenue in [0, -1]:
            self.assertEqual(mod.ratio([-1, revenue]), (None, "nonpositive_revenue"))
        self.assertEqual(mod.ratio([-1, 2, 2]), (Decimal("-1.5"), None))

    def test_unpinned(self):
        path = next(iter(mod.PINS))
        with patch.dict(mod.PINS, {path: "0"*40}), self.assertRaises(ValueError):
            mod.read(path)


if __name__ == "__main__":
    unittest.main()
