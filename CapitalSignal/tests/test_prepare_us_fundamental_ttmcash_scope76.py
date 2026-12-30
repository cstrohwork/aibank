import copy
import gzip
import json
import sys
import unittest
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_us_fundamental_ttmcash_scope76 as m


class CashComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = m.build()
        cls.panels = {i["ticker"]: i for i in cls.data["issuers"]}

    def row(self, ticker, metric, year="2025"):
        row, = [r for r in self.panels[ticker]["metrics"]
                if r["metric"] == metric and r["period_end"].startswith(year)]
        return row

    def test_replay(self):
        path = m.ROOT / "validation/2026-12-30-us-ttmcash-scope76.json"
        self.assertEqual(path.read_bytes(), m.encode(self.data))
        with self.assertRaisesRegex(ValueError, "receipt drift"):
            m.read(path.name, m.INCOME)

    def test_denominator_and_lineage(self):
        self.assertEqual(len(self.panels), 6)
        for ticker, expected in zip(("ATRO","WYY","RMTI","SPCE","CRWV","AMPX"), (0,6,6,22,0,12)):
            panel = self.panels[ticker]
            ids = {o["observation_id"] for o in panel["observations"]}
            self.assertEqual(len(ids), 12)
            self.assertEqual(len(panel["metrics"]), 24)
            self.assertEqual(sum(r["value"] is not None for r in panel["metrics"]), expected)
            for r in panel["metrics"]:
                self.assertFalse(r["canonical_eligible"] or r["canonical_admitted"])
                self.assertEqual(r["independent_review"], "pending")
                self.assertEqual(r["value"] is None, bool(r["missing_reason"]))
                self.assertTrue(r["operand_ids"] and set(r["operand_ids"]) <= ids)
                self.assertEqual(r["source_accession"], panel["source"]["accession"])
                self.assertEqual(r["source_filing_date"], "2026-11-12")

    def test_all_numbers_from_cache(self):
        # Reconstruct both years from independent sets of normalized values.
        count = 0
        for panel in self.panels.values():
            path = m.ROOT / "data/fundamentals/companyfacts" / (panel["cik"]+".json.gz")
            fields = json.loads(gzip.decompress(path.read_bytes()))["fields"]

            def actual(role, year):
                if role == m.FCF:
                    return actual(m.CFO, year) - actual(m.PPE, year)

                # Hold the concept fixed to the latest 9M filing. AMPX
                # reports both consolidated and contract-only annual sales.
                tag, = {r["tag"] for r in fields[role] if r.get("start") == "2026-01-01"
                        and r["end"] == "2026-09-30" and r["accn"] == panel["source"]["accession"]}

                def unique(y, end):
                    values = {r["val"] for r in fields[role] if r.get("start") == f"{y}-01-01"
                              and r["end"] == f"{y}-{end}" and r["unit"] == "USD" and r["tag"] == tag}
                    self.assertEqual(len(values), 1, (panel["ticker"], role, year, values))
                    return Fraction(values.pop())

                return unique(year-1, "12-31") - unique(year-1, "09-30") + unique(year, "09-30")

            for r in panel["metrics"]:
                if r["value"] is None:
                    continue
                self.assertEqual(r["days"], 365)
                name, _, op = r["metric"].partition("_yoy")
                role = name.removesuffix("_to_revenue")

                def amount(y):
                    x = actual(role, y)
                    return x if role == name else x / actual("revenue", y)

                if op == "_bps":
                    expected = 10000 * (amount(2026) - amount(2025))
                elif op == "_delta":
                    expected = amount(2026) - amount(2025)
                elif "_yoy" in r["metric"]:
                    self.assertGreater(amount(2025), 0)
                    self.assertGreaterEqual(amount(2026), 0)
                    expected = amount(2026) / amount(2025) - 1
                else:
                    expected = amount(int(r["period_end"][:4]))
                error = abs(Fraction(r["value"]) - expected)
                self.assertLessEqual(error, 0 if r["unit"] == "USD" else Fraction(1, 10**41))
                count += 1
        self.assertEqual(count, 46)

    def test_vintage_and_implied_quarter_holds(self):
        for ticker, reason in (("AMPX", "negative_ppe_purchase_leg"), ("WYY", "changed_2024_FY_vintage")):
            for role in (m.PPE, m.FCF):
                self.assertEqual(self.row(ticker, role)["missing_reason"], reason)
                self.assertEqual(self.row(ticker, role+"_yoy_delta", "2026")["missing_reason"], reason)
        self.assertEqual(self.row("CRWV", m.CFO)["missing_reason"], "prior_ytd_vintage_disagreement")
        self.assertEqual(self.row("ATRO", m.CFO)["missing_reason"], "non_365_day_bridge")

    def test_current_conflict_not_backfilled(self):
        self.assertEqual(self.row("RMTI", m.CFO)["value"], "-2085000")
        self.assertEqual(self.row("RMTI", m.CFO+"_yoy", "2026")["missing_reason"],
                         "held_original_exact_context_value_conflict")

    def test_sign_rules(self):
        for ticker, reason in (("WYY","sign_change"), ("SPCE","negative_base")):
            self.assertEqual(self.row(ticker, m.CFO+"_yoy", "2026")["missing_reason"], reason)
            self.assertIsNotNone(self.row(ticker, m.CFO+"_yoy_delta", "2026")["value"])

    def test_reject_bad_vintages(self):
        i = self.panels["SPCE"]
        path = m.ROOT / "validation" / f"2026-12-29-us-cash-scope63-{i['cik']}.json"
        legs = {o["leg"]: o for o in json.loads(path.read_bytes())["observations"] if o["role"] == m.CFO}
        history, = [o["evidence"]["history"] for o in i["observations"]
                    if o["role"] == m.CFO and o["period_end"].startswith("2025")]
        for key, value, reason in (("unit","EUR","historical_source_basis"),
                                   ("accn","other","historical_filing_mismatch"),
                                   ("val",0,"changed_2024_Q3_vintage"),
                                   ("fy",2024,"missing_or_ambiguous_2024_vintage")):
            bad = copy.deepcopy(history)
            bad["Q3"][1][key] = value
            self.assertEqual(m.prior(m.CFO, legs, bad, 365), (None, reason))
