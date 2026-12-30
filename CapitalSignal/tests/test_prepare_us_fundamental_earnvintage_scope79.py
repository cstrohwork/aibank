import json
import sys
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import prepare_us_fundamental_earnvintage_scope79 as v


class TestVintage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = v.build()
        cls.panels = cls.data["issuers"]

    def test_replay(self):
        self.assertEqual(v.encode(self.data), (ROOT / "validation/2026-12-30-us-earnvintage-scope79.json").read_bytes())
        self.assertEqual(self.data["counts"], dict(exclude=17, no_new_veto=44, parent_held=47))
        self.assertTrue(all(p["prior_ledger_status"] == "absent_from_retained_ledger" for p in self.panels))

    def test_denominator_veto(self):
        for p in self.panels:
            excluded = [r for r in p["rows"] if r["disposition"] == "exclude"]
            margins = [r for r in excluded if r["metric"].startswith("net_margin")]
            self.assertEqual(len(margins), 4 if p["cik"] in ("0001034760", "0001769628") else 0)
            for r in margins:
                self.assertTrue(any(p["controls"][i]["role"] == "revenue" for i in r["blocked_operands"]))
                self.assertFalse(r["metric"] == "net_margin" and r["period_end"].startswith("2026"))

    def test_eps(self):
        self.assertEqual([sum(r["disposition"] == "exclude" and r["metric"].startswith("eps")
                              for r in p["rows"]) for p in self.panels], [2, 2, 3, 0, 0, 0])
        self.assertEqual(self.data["control_counts"]["missing_prior"], 2)
        self.assertEqual(self.data["control_counts"]["eps_basis_review"], 5)

    def test_rational_recalculation(self):
        count = 0
        for p in self.panels:
            def parent(pattern):
                return json.loads(next((ROOT / "validation").glob(pattern + p["cik"] + ".json")).read_bytes())
            earn = parent("*scope64-")
            obs = {o["observation_id"]: o for doc in (earn, parent("*scope62-")) for o in doc["observations"]}
            for row, m in zip(p["rows"], earn["metrics"], strict=True):
                self.assertEqual(row["row_sha256"], v.sha(v.encode(m)))
                if m["value"] is None:
                    self.assertEqual(row["disposition"], "parent_held")
                    continue
                count += 1
                x = [Fraction(str(obs[i]["cache_tuple"]["val"])) for i in m["operand_ids"]]
                if len(x) == 4:
                    expected = 10000 * (x[0]*x[3] - x[1]*x[2]) / (x[1]*x[3])
                else:
                    expected = x[0]/x[1] if m["metric"] == "net_margin" else x[0]-x[1]
                self.assertLess(abs(expected - Fraction(m["value"])), Fraction(1, 10**38))
        self.assertEqual(count, 61)

    def test_ambiguous_or_incompatible_control(self):
        c = next(c for c in self.panels[0]["controls"].values() if c["role"] == "net_income")
        o = dict(role=c["role"], cache_tuple=c["comparative"], missing_reason=None)
        t = c["earlier"]
        self.assertEqual(v.compare(o, {"net_income": [t, t]})[1], "ambiguous_prior")
        self.assertEqual(v.compare(o, {"net_income": [dict(t, unit="shares")]})[1], "different_basis")
        with self.assertRaises(ValueError):
            v.compare(o, {"net_income": [dict(t, filed="2026-11-12")]})

    def test_cache_drift(self):
        v.check_cache(dict(retrieved_at="a"), dict(retrieved_at="b"))
        with self.assertRaises(ValueError):
            v.check_cache(dict(fields={}), dict(fields={"revenue": []}))

    def test_wrong_operand(self):
        p = self.panels[1]
        doc = json.loads(next((ROOT / "validation").glob("*scope64-" + p["cik"] + ".json")).read_bytes())
        obs = {(o["period_type"], o["role"], o["comparative"]): o for o in doc["observations"]}
        m = next(m for m in doc["metrics"] if m["metric"] == "net_income_yoy_delta")
        with self.assertRaisesRegex(ValueError, "dependency mismatch"):
            v.screen(dict(m, operand_ids=m["operand_ids"][::-1]), obs, p["controls"], p["source"])

    def test_pin(self):
        with self.assertRaises(ValueError):
            v.read(Path(__file__), "0"*40)
