"""Set CS227_Q3BRIDGE and CS227_SHARDS for exact offline replay."""
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_us_fundamental_q3bridge_scope70 as m

PATH = m.VALIDATION / "2026-12-30-us-q3bridge-scope70.json"
DATA = json.loads(PATH.read_bytes())
INDEX = {i["ticker"]: i for i in DATA["issuers"]}


def row(ticker, role, year="2026"):
    item, = [r for r in INDEX[ticker]["metrics"] if r["metric"] == role
             and r["period_end"].startswith(year)]
    return item


class Discrete(unittest.TestCase):
    def test_lineage(self):
        self.assertEqual(len(INDEX), 6)
        for i in INDEX.values():
            refs = {o["observation_id"]: o for o in i["observations"]}
            self.assertEqual(len(refs), 8)
            self.assertEqual(len(i["metrics"]), 20)
            for oid, o in refs.items():
                self.assertEqual(oid, m.fingerprint({k: v for k, v in o.items() if k != "observation_id"}))
            for r in i["metrics"]:
                self.assertFalse(r["canonical_eligible"] or r["canonical_admitted"])
                self.assertEqual(r["value"] is None, bool(r["missing_reason"]))
                for oid in r["operand_ids"]:
                    self.assertEqual(refs[oid]["cik"], i["cik"])
                    if refs[oid]["missing_reason"]:
                        self.assertIsNone(r["value"])

    def test_non_calendar(self):
        a = row("ATRO", m.cash.CFO)
        self.assertEqual((a["period_start"], a["period_end"], a["days"], a["value"]),
                         ("2026-07-05", "2026-10-03", 91, "25849000"))
        self.assertEqual(row("ATRO", m.cash.CFO + "_yoy_delta")["value"], "-8315000")
        self.assertIsNone(row("ATRO", m.cash.FCF)["value"])

    def test_real_zero(self):
        self.assertEqual(row("WYY", m.cash.PPE)["value"], "0")
        self.assertEqual(row("WYY", m.cash.PPE + "_yoy")["value"], "-1")
        self.assertEqual(row("WYY", m.cash.FCF)["value"], "642580")

    def test_vintage(self):
        self.assertEqual(sum(r["missing_reason"] == m.DRIFT for r in INDEX["CRWV"]["metrics"]), 15)
        self.assertEqual(row("CRWV", m.cash.FCF)["value"], "-7466000000")
        self.assertIsNone(row("CRWV", m.cash.FCF, "2025")["value"])
        self.assertEqual(sum(len(i["native_only_gaps"]) for i in INDEX.values()), 16)

    def test_signed_changes(self):
        self.assertEqual(row("SPCE", m.cash.FCF + "_yoy")["missing_reason"], "negative_base")
        self.assertEqual(row("SPCE", m.cash.FCF + "_yoy_delta")["value"], "8646000")
        self.assertEqual(row("SPCE", "investing_cash_flow_yoy")["missing_reason"], "sign_change")

    def test_suppression(self):
        for role in (m.cash.CFO, m.cash.FCF):
            for suffix in ("", "_yoy", "_yoy_delta"):
                self.assertIn("conflict", row("RMTI", role + suffix)["missing_reason"])
        self.assertEqual(row("RMTI", m.cash.CFO, "2025")["value"], "-1307000")

    def test_leg_mismatch(self):
        o = next(o for o in INDEX["WYY"]["observations"] if o["role"] == m.cash.CFO)
        for changes in (dict(cik="other"), dict(tag="other"), dict(unit="EUR"),
                        dict(filed="2026-12-01"), dict(end_date="2026-06-29")):
            with self.assertRaises(ValueError):
                m.subtract(o["nine_month"], dict(o["h1"], **changes), o["period_start"], o["period_end"])

    def test_pin(self):
        with self.assertRaisesRegex(ValueError, "selector"):
            m.producer(PATH)

    @unittest.skipUnless(os.getenv("CS227_Q3BRIDGE") and os.getenv("CS227_SHARDS"), "pinned inputs")
    def test_replay(self):
        result = m.build(Path(os.environ["CS227_Q3BRIDGE"]), Path(os.environ["CS227_SHARDS"]))
        self.assertEqual(json.dumps(result, separators=(",", ":"), sort_keys=True,
                                    allow_nan=False) + "\n", PATH.read_text())
