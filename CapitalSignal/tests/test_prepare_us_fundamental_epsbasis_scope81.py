import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_us_fundamental_epsbasis_scope81 as target


class TestBasis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.actual = target.build()
        cls.panels = {p["cik"]: p for p in cls.actual["issuers"]}
        cls.rows = [r for p in cls.panels.values() for r in p["rows"]]
        cls.crwv = cls.panels["0001769628"]
        cls.fact = cls.crwv["controls"]["quarterly"]["earlier"]
        cls.args = [cls.fact[k] for k in ("start", "end", "accn", "filed", "fy")]

    def test_replay(self):
        receipt = target.ROOT / "validation/2026-12-30-us-epsbasis-scope81.json"
        self.assertEqual(receipt.read_bytes(), target.encode(self.actual))
        self.assertEqual(len(set(r["row_sha256"] for r in self.rows)), 24)
        self.assertEqual(self.actual["basis_counts"], {"changed_diluted_denominator": 6, "equal": 6})

    def test_equal_eps_changed_basis(self):
        extra = [r for r in self.rows if r["disposition"] == "additional_exclusion"]
        self.assertEqual([r["held_row"]["cik"] for r in extra], ["0001769628"] * 2)
        for r in extra:
            c = self.crwv["controls"][r["period_type"]]
            self.assertIsNone(c["eps_control_reason"])
            self.assertEqual(r["held_row"]["missing_reason"], "changed_diluted_denominator")
            self.assertNotEqual(c["earlier"]["val"], c["comparative"]["val"])

    def test_no_resurrection(self):
        self.assertEqual(self.actual["counts"], dict(parent_held=14, exclude=2,
                         additional_exclusion=2, no_new_veto=6))
        for r in self.rows:
            h = r["held_row"]
            if h:
                self.assertIsNone(h["value"])
                self.assertFalse(h["canonical_eligible"] or h["canonical_admitted"])
                self.assertTrue(h["missing_reason"])
                self.assertEqual(h["status"], "held")
            else:
                self.assertEqual(r["disposition"], "no_new_veto")

    def test_preserve_parent(self):
        for cik, p in self.panels.items():
            path = target.ROOT / f"validation/2026-12-29-us-earnings-scope64-{cik}.json"
            index = {target.sha(target.encode(m)): m for m in json.loads(path.read_bytes())["metrics"]}
            for r in p["rows"]:
                original = index[r["row_sha256"]]
                self.assertTrue(original["metric"].startswith("eps_diluted_"))
                if original["value"] is None:
                    self.assertEqual(original, r["held_row"])
                elif r["held_row"]:
                    self.assertEqual(set(original), set(r["held_row"]))
                    self.assertEqual({k for k in original if original[k] != r["held_row"][k]},
                                     {"value", "status", "missing_reason"})

    def test_missing_and_ambiguous(self):
        for records, expected in (([], "missing_denominator"),
                                  ([self.fact] * 2, "ambiguous_denominator"),
                                  ([dict(self.fact, start="2025-01-01")], "missing_denominator")):
            self.assertEqual(target.denominator(records, *self.args), (None, expected))

    def test_wrong_source(self):
        for change in (dict(val=0), dict(val=True), dict(unit="USD"), dict(fp="Q2"),
                       dict(tag="CommonStockSharesOutstanding"), dict(filed="2026-12-31")):
            with self.assertRaises(ValueError):
                target.denominator([dict(self.fact, **change)], *self.args)

    def test_row_tampering(self):
        r = next(r for r in self.crwv["rows"] if r["held_row"])
        with self.assertRaisesRegex(ValueError, "row lineage"):
            target.overlay(dict(r["held_row"], value="123"), r, {})
