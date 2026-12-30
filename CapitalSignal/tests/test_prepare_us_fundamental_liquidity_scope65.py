import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import prepare_us_fundamental_liquidity_scope65 as m


def panel(cik="0000008063"):
    return json.loads((ROOT / "validation" / (m.PREFIX + cik + ".json")).read_bytes())


class Liquidity(unittest.TestCase):
    def test_panels(self):
        receipt = panel("receipt")
        self.assertEqual(len(receipt["panels"]), 6)
        for pin in receipt["panels"]:
            data = (ROOT / "validation" / pin["path"]).read_bytes()
            self.assertEqual(dict(path=pin["path"], **m.o.pin(data)), pin)
            p = json.loads(data)
            self.assertEqual(p["metrics"], m.metrics(p["cik"], p["observations"]))
            self.assertEqual(len(p["metrics"]), 14)
            self.assertFalse(any(x["canonical_eligible"] for x in p["metrics"]))
            self.assertEqual(p["source"]["filing_report_period"], m.dates(p["cik"])[0])

    def test_instant_not_yoy(self):
        rows = panel()["metrics"]
        self.assertEqual(rows[0]["period_end"], "2026-10-03")
        self.assertEqual(Decimal(rows[0]["value"]).quantize(Decimal(".0001")), (Decimal(528898) / 179837).quantize(Decimal(".0001")))
        change = next(r for r in rows if r["metric"] == "working_capital_change_since_fy")
        self.assertEqual(change["comparison_end"], "2025-12-31")
        self.assertEqual(Decimal(change["value"]), (528898-179837-437739+141275)*1000)

    def test_duplicate_or_wrong_vintage(self):
        f = panel()["observations"][0]
        r = f["cache_tuple"]
        for hits in ([], [r, r], [dict(r, fp="Q2")], [dict(r, unit="shares")],
                     [dict(r, start="2026-01-01")], [dict(r, filed="2026-11-13")]):
            with self.assertRaises(ValueError):
                m.select(dict(cik=f["cik"], fields={f["role"]: hits}), f["cik"], f["role"], f["period_end"])

    def test_conflict_propagates(self):
        p = panel("0001899287")
        obs = p["observations"]
        conflict, = [f for f in obs if f["missing_reason"]]
        rows = [r for r in p["metrics"] if conflict["observation_id"] in r["operand_ids"]]
        self.assertEqual({r["metric"] for r in rows}, {"cash_and_equivalents_growth_since_fy",
                                                       "cash_to_current_liabilities"})
        self.assertTrue(all(r["value"] is None and r["missing_reason"] == "original_cache_conflict" for r in rows))
        del conflict["observation_id"]
        conflict.update(status="source_exact_for_review", missing_reason=None)
        conflict["observation_id"] = m.o.sha(conflict)
        with self.assertRaisesRegex(ValueError, "held"):
            m.metrics(p["cik"], obs)

    def test_signed_working_capital(self):
        rows = {r["metric"]: r for r in panel("0001769628")["metrics"]}
        self.assertEqual(rows["working_capital_growth_since_fy"]["missing_reason"], "negative_base")
        self.assertEqual(Decimal(rows["working_capital_change_since_fy"]["value"]), -4631000000)
        self.assertEqual(m.q.y.ratio(-2, 3, True), (None, "sign_change"))
        self.assertEqual(m.q.y.ratio(1, 0), (None, "zero_base"))

    def test_identity_and_balance(self):
        p = panel()
        obs = p["observations"]
        with self.assertRaisesRegex(ValueError, "key"):
            m.metrics(p["cik"], obs + obs[:1])
        f = obs[0]
        f["cache_tuple"]["val"] += 1
        with self.assertRaisesRegex(ValueError, "identity"):
            m.metrics(p["cik"], obs)
        del f["observation_id"]
        for w in f["original_fact_witness"]["occurrences"]:
            w["numeric_value"] = str(f["cache_tuple"]["val"])
        f["observation_id"] = m.o.sha(f)
        with self.assertRaisesRegex(ValueError, "unbalanced"):
            m.metrics(p["cik"], obs)
