import json
import sys
import unittest
from collections import Counter
from copy import deepcopy
from decimal import Decimal as D
from pathlib import Path

CS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CS/"scripts"), str(CS.parent/"scripts")]
import prepare_us_fundamental_returns_scope58 as m


def read(prefix, cik):
    return json.loads((CS/"validation"/(prefix+cik+".json")).read_bytes())


class TestReturns(unittest.TestCase):
    def setUp(self):
        self.a = read(m.P, m.bs.A)
        self.c = read(m.P, m.bs.C)
        self.p = m.fy.SOURCES[m.bs.A]["periods"][:2]

    def test_pins(self):
        for pin in read(m.P, "receipt")["panels"]:
            raw = (CS/"validation"/pin["path"]).read_bytes()
            self.assertEqual(m.o.pin(raw), {k:v for k,v in pin.items() if k != "path"})

    def test_recompute(self):
        for panel in (self.a, self.c):
            meta = panel["source"]
            periods = m.fy.SOURCES[meta["cik"]]["periods"][:2]
            self.assertEqual(panel["derived_rows"], m.metrics(meta, panel["fact_candidates"], periods))

    def test_numbers(self):
        for panel, profit, revenue, assets, equity in (
                (self.a, 1457, 7551, 14353+12727, 7806+6741),
                (self.c, -7735, 57246, 68350+71163, 40819+44551)):
            r = {x["metric"]:float(x["value"]) for x in panel["derived_rows"] if x["value"]}
            self.assertAlmostEqual(r["return_on_average_assets"], 2*profit/assets)
            self.assertAlmostEqual(r["return_on_average_stockholders_equity"], 2*profit/equity)
            self.assertAlmostEqual(r["asset_turnover"], 2*revenue/assets)
        self.assertAlmostEqual(r["net_income_margin_change"], 10000*(-7735/57246+91/58730))

    def test_no_inferred_open(self):
        for panel in (self.a, self.c):
            held = [x for x in panel["derived_rows"] if x["value"] is None]
            self.assertEqual(len(held), 4)
            for x in held:
                self.assertEqual(x["missing_reason"], "opening_close_absent_from_same_filing_panel")
                self.assertIsNone(x["operand_ids"][1])
                self.assertTrue(x["opening_date"].startswith("2024-"))

    def test_exclusions(self):
        self.assertEqual(Counter(x["reason"] for x in self.a["blocked"]+self.c["blocked"]),
                         dict(original_only_no_normalized_tuple=7, held_share_precision_or_visibility=2,
                              excluded_for_balance_sheet_equity_only=2))
        for panel in (self.a, self.c):
            accepted = panel["fact_candidates"]
            self.assertTrue(all(not x["canonical_admitted"] and set(x["fact"]) == set(m.COLUMNS)
                                for x in accepted))
            self.assertTrue(all(x["fact"] is None for x in panel["blocked"]))
            self.assertFalse(any(x["excluded_tuple"] == y["fact"] for x in panel["blocked"]
                                 if "excluded_tuple" in x for y in accepted))
            ids = {x["observation_id"] for x in accepted}
            for row in panel["derived_rows"]:
                self.assertLessEqual(set(row["operand_ids"])-{None}, ids)
                self.assertFalse(row["valuation_eligible"])

    def test_nonpositive(self):
        for v in [0,-1]:
            self.assertIsNone(m.ratio(5, v, 10)[0])
            self.assertIsNone(m.ratio(5, 10, v)[0])
            self.assertIsNone(m.change(4, v, 1, 3)[0])
            self.assertIsNone(m.change(4, 1, 1, v)[0])
        self.assertEqual(m.change(D(1), D(2), D(-1), D(2))[0], 10000)

    def test_wrong_scope(self):
        for key in ("cik","filed","accession","unit"):
            rows = deepcopy(self.a["fact_candidates"])
            rows[0]["fact"][key] = "invalid"
            with self.assertRaisesRegex(ValueError, "cross_scope"):
                m.metrics(self.a["source"], rows, self.p)

    def test_no_duplicate(self):
        rows = self.a["fact_candidates"]
        with self.assertRaisesRegex(ValueError, "nonunique_role"):
            m.metrics(self.a["source"], rows+rows[:1], self.p)

    def test_bad_period(self):
        with self.assertRaisesRegex(ValueError, "period"):
            m.metrics(self.a["source"], self.a["fact_candidates"], self.p[::-1])

    def test_unpinned_code(self):
        with self.assertRaisesRegex(ValueError, "unrecognized_producer"):
            m.capture(Path(__file__), list(m.PRODUCERS.values())[0], None)

    def test_missing_mapping(self):
        a = read(m.fy.P, m.bs.A)
        with self.assertRaisesRegex(ValueError, "missing_or_duplicate"):
            m.split_facts(a["source"], a, read(m.bs.P, m.bs.A), Counter())

    def test_changed_witness(self):
        a = read(m.fy.P, m.bs.A)
        a["source_facts"][0]["value"] = "0"
        with self.assertRaisesRegex(ValueError, "mutated"):
            m.split_facts(a["source"], a, read(m.bs.P, m.bs.A), Counter())
