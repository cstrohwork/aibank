import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import prepare_us_fundamental_balance_scope66 as m


def panel(cik="0000749647"):
    return json.loads((ROOT / "validation" / (m.PREFIX + cik + ".json")).read_bytes())


def rehash(f):
    del f["observation_id"]
    f["observation_id"] = m.o.sha(f)


class Balance(unittest.TestCase):
    def test_receipt(self):
        receipt = panel("receipt")
        rows, obs = [], []
        for pin in receipt["panels"]:
            data = (ROOT / "validation" / pin["path"]).read_bytes()
            self.assertEqual(dict(path=pin["path"], **m.o.pin(data)), pin)
            p = json.loads(data)
            self.assertEqual(p["metrics"], m.metrics(p["cik"], p["observations"]))
            self.assertEqual(p["cache_pin"], m.TABLES[p["cik"]]["cache"])
            rows.extend(p["metrics"])
            obs.extend(p["observations"])
        self.assertEqual(len({o["observation_id"] for o in obs}), 84)
        self.assertEqual(sum(o["missing_reason"] is None for o in obs), 77)
        self.assertEqual(len(rows), 98)
        self.assertEqual(sum(r["value"] is not None for r in rows), 89)
        held = {f["observation_id"] for f in obs if f["missing_reason"]}
        for r in rows:
            self.assertFalse(r["canonical_admitted"] or r["canonical_eligible"])
            self.assertEqual(r["value"] is None, bool(held.intersection(r["operand_ids"])))
            self.assertEqual(r["value"] is None, bool(r["missing_reason"]))

    def test_continuation(self):
        p = panel()
        rows = {r["metric"]: r for r in p["metrics"] if r["period_end"] == m.CURRENT}
        self.assertEqual(Decimal(rows["working_capital"]["value"]), 5838149 - 4238612)
        self.assertAlmostEqual(float(rows["current_ratio"]["value"]), 5838149/4238612)
        f = p["observations"][1]
        f["placement"]["table_serialized_sha256"] = m.TABLES[p["cik"]]["sha"]
        rehash(f)
        with self.assertRaisesRegex(ValueError, "display"):
            m.metrics(p["cik"], p["observations"])

    def test_equity_scope(self):
        p = panel("0000894158")
        names = {r["metric"] for r in p["metrics"]}
        self.assertIn("equity_including_nci_growth_since_fy", names)
        self.assertNotIn("equity_growth_since_fy", names)
        f = p["observations"][2]
        f["cache_tuple"]["tag"] = "StockholdersEquity"
        rehash(f)
        with self.assertRaisesRegex(ValueError, "instant_tuple"):
            m.metrics(p["cik"], p["observations"])

    def test_cash_only(self):
        for cik in ("0001799011", "0001831868"):
            p = panel(cik)
            cash = [o for o in p["observations"] if o["role"] == m.CASH]
            self.assertEqual(len(cash), 2)
            for f in cash:
                self.assertIsNone(f["cache_tuple"])
                self.assertEqual(f["original_fact_witness"]["tag"], "Cash")
            cash[0]["status"] = "source_exact_for_review"
            cash[0]["missing_reason"] = None
            rehash(cash[0])
            with self.assertRaisesRegex(ValueError, "held"):
                m.metrics(cik, p["observations"])

    def test_conflicting_occurrences(self):
        for cik, role in (("0000894158", m.CASH), ("0001831868", "assets")):
            f = next(o for o in panel(cik)["observations"] if o["role"] == role)
            self.assertEqual(f["missing_reason"], "original_cache_conflict")
            values = {Decimal(w["numeric_value"]) for w in f["original_fact_witness"]["occurrences"]}
            self.assertEqual(len(values), 2)

    def test_vintage_identity(self):
        p = panel()
        obs = p["observations"]
        with self.assertRaisesRegex(ValueError, "key"):
            m.metrics(p["cik"], obs + obs[:1])
        r = obs[0]["cache_tuple"]
        for hits in ([], [r, r], [dict(r, fp="Q2")], [dict(r, unit="shares")],
                     [dict(r, start="2026-01-01")], [dict(r, filed="2026-11-13")]):
            with self.assertRaises(ValueError):
                m.select(dict(cik=p["cik"], fields={"assets": hits}), p["cik"], "assets", m.CURRENT)

    def test_balance(self):
        p = panel()
        f = p["observations"][0]
        f["cache_tuple"]["val"] += 1
        for w in f["original_fact_witness"]["occurrences"]:
            w["numeric_value"] = str(f["cache_tuple"]["val"])
        rehash(f)
        with self.assertRaisesRegex(ValueError, "unbalanced"):
            m.metrics(p["cik"], p["observations"])
