"""Offline checks for the six-issuer comparative income handoff."""
import json
import os
import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_us_fundamental_ttmincome_scope71 as m

PATH = m.VALIDATION / "2026-12-30-us-ttmincome-scope71.json"
DATA = json.loads(PATH.read_bytes())
INDEX = {r["ticker"]: r for r in DATA["issuers"]}


def row(ticker, metric, year="2026"):
    r, = [r for r in INDEX[ticker]["metrics"] if r["metric"] == metric and r["period_end"].startswith(year)]
    return r


class Income(unittest.TestCase):
    def test_dependencies(self):
        self.assertEqual(len(INDEX), 6)
        self.assertEqual(sum(DATA["metric_counts"].values()), 150)
        self.assertEqual(DATA["metric_counts"]["numeric"], 68)
        for item in INDEX.values():
            obs = {o["observation_id"]: o for o in item["observations"]}
            self.assertEqual(len(obs), 8)
            for oid, o in obs.items():
                self.assertEqual(oid, m.fingerprint({k: v for k, v in o.items() if k != "observation_id"}))
                for leg in filter(None, o["legs"].values()):
                    self.assertEqual((leg["cik"], leg["unit"], leg["metric"]), (item["cik"], "USD", o["role"]))
                    self.assertLessEqual(leg["filed"], m.FILED)
            for r in item["metrics"]:
                self.assertFalse(r["canonical_eligible"] or r["canonical_admitted"])
                self.assertEqual(r["value"] is None, bool(r["missing_reason"]))
                if any(obs[k]["holds"] for k in r["operand_ids"]):
                    self.assertIsNone(r["value"])

    def test_revenue_revision(self):
        self.assertEqual(row("WYY", "revenue")["missing_reason"], m.DRIFT)
        self.assertIsNone(row("WYY", "gross_margin_yoy_bps")["value"])
        self.assertEqual(row("WYY", "gross_profit")["value"], "23466930")

    def test_weeks(self):
        self.assertEqual([row("ATRO", "revenue", y)["days"] for y in ("2026", "2025")], [371, 364])
        self.assertTrue(all(not r["value"] for r in INDEX["ATRO"]["metrics"]))
        self.assertEqual(DATA["native_checks"]["native_present_bridge_held"], 4)
        self.assertTrue(any(m.RESTATED in r["holds"] for r in INDEX["ATRO"]["observations"]))

    def test_missing_control(self):
        self.assertTrue(all(r["value"] is None for r in INDEX["CRWV"]["metrics"]))
        self.assertEqual(row("CRWV", "operating_income")["missing_reason"], m.DRIFT)
        self.assertEqual(row("CRWV", "net_income", "2025")["missing_reason"], "missing_same_concept_control")

    def test_earnings_hold_and_tag(self):
        self.assertEqual(row("AMPX", "net_income")["missing_reason"], "original_cache_value_conflict")
        self.assertIsNone(row("AMPX", "net_margin_yoy_bps")["value"])
        self.assertEqual(row("AMPX", "revenue")["value"], str(73011000+101713000-47777000))
        self.assertEqual(row("AMPX", "net_income", "2025")["value"], "-31051000")

    def test_signed_change(self):
        self.assertEqual(row("RMTI", "net_income_yoy_delta")["value"], "-139000")
        self.assertEqual(row("RMTI", "net_income_yoy")["missing_reason"], "negative_base")
        self.assertEqual(row("RMTI", "revenue")["value"], str(69258000+54238000-50912000))
        self.assertAlmostEqual(float(row("RMTI", "gross_margin_yoy_bps")["value"]),
                               10000*(13129000/72584000-11448000/75577000))

    def test_absent_profit(self):
        self.assertIsNone(row("SPCE", "gross_margin")["value"])
        self.assertLess(Decimal(row("SPCE", "net_margin")["value"]), 0)
        self.assertEqual(DATA["native_checks"]["cache_bridge_only"], 21)

    def test_control_rejections(self):
        o = next(i for i in INDEX["RMTI"]["observations"] if i["role"] == "revenue")
        p = o["legs"]["fy25"]
        r = dict(fy=2025, fp="FY", start=p["start_date"], end=p["end_date"], taxonomy="us-gaap",
                 unit="USD", tag=p["tag"], form="10-K", accn=p["accession"], filed=p["filed"], val=p["value"])
        for rows in ([r, r], [dict(r, filed="2026-12-24")], [dict(r, accn="wrong")], [dict(r, form="10-K/A")]):
            with self.assertRaises(ValueError):
                m.control(dict(cik=p["cik"], fields={"revenue": rows}, source_url=p["source_url"]),
                          "revenue", p["tag"], 2025, "FY", 2025)

    @unittest.skipUnless(os.getenv("CS227_Q3BRIDGE") and os.getenv("CS227_SHARDS"), "pinned inputs")
    def test_replay(self):
        data = m.build(Path(os.environ["CS227_Q3BRIDGE"]), Path(os.environ["CS227_SHARDS"]))
        self.assertEqual(PATH.read_bytes(), (json.dumps(data, sort_keys=True, separators=(",", ":"),
                                                       allow_nan=False)+"\n").encode())
