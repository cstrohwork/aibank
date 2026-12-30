import copy
import json
import sys
import unittest
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_us_fundamental_q2tie_scope75 as m


class QuarterTie(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = m.build()
        cls.by_name = {i["ticker"]: i for i in cls.data["issuers"]}

    def test_replay(self):
        path = m.h.ROOT / "validation/2026-12-30-us-q2tie-scope75.json"
        self.assertEqual(path.read_bytes(), m.h.encode(self.data))

    def test_denominator_and_lineage(self):
        rows = [r for i in self.by_name.values() for r in i["metrics"]]
        self.assertEqual(len({(r["cik"], r["metric"]) for r in rows}), 108)
        self.assertEqual(sum(r["value"] is not None for r in rows), 43)
        for i in self.by_name.values():
            ids = {o["observation_id"] for o in i["observations"]}
            for r in i["metrics"]:
                self.assertFalse(r["canonical_admitted"] or r["canonical_eligible"])
                self.assertTrue(r["operand_ids"] and set(r["operand_ids"]) <= ids)
                self.assertEqual(r["value"] is None, bool(r["missing_reason"]))
                self.assertEqual(r["value"] is None, r["status"] == "held")
                fp = "Q3" if "_qoq" in r["metric"] else "Q2"
                self.assertEqual((r["source_accession"], r["source_filing_date"]), i["filings"][fp])
                self.assertEqual(r["control_filing_date"], "2026-11-12")

    def test_full_numeric_from_source(self):
        for p in m.h.build()["issuers"]:
            i = self.by_name[p["ticker"]]
            origins = {o["observation_id"]: o for name in p["panels"] for o in m.h.panel(name)["observations"]}
            values = {}
            for o in i["observations"]:
                if o["missing_reason"]:
                    self.assertIsNone(o["q2"])
                    self.assertIsNone(o["q3"])
                    continue
                q1, q2 = [next(r["val"] for r in rows if r["fp"] == fp)
                          for fp, rows in o["controls"].items()]
                nine, q3 = [origins[k]["cache_tuple"]["val"] for k in o["original_ids"]]
                self.assertEqual(q1+q2+q3, nine)
                self.assertEqual((q2, q3), (o["q2"], o["q3"]))
                role = o["role"]
                values[role] = q2
                values[role+"_qoq_delta"] = q3-q2
                if q2 > 0 and q3 >= 0:
                    values[role+"_qoq"] = Fraction(q3-q2, q2)
                if role == "revenue":
                    rev2, rev3 = q2, q3
                else:
                    name = m.h.MARGINS[role]
                    values[name] = Fraction(q2, rev2)
                    values[name+"_qoq_bps"] = 10000*(Fraction(q3, rev3)-values[name])
            for r in i["metrics"]:
                if r["value"] is not None:
                    self.assertLess(abs(Fraction(r["value"])-values[r["metric"]]), Fraction(1,10**43))

    def test_wyy_dual_conflict(self):
        i = self.by_name["WYY"]
        op, net = i["observations"][2:]
        self.assertEqual(net["missing_reason"], "missing_or_ambiguous_h1_control")
        self.assertEqual(op["missing_reason"], "h1_does_not_tie")
        for o in (op, net):
            self.assertEqual(o["bridge_minus_matching_tag_h1_usd"], [1])
        self.assertEqual(sum(r["value"] is not None for r in i["metrics"]), 3)

    def test_duration_and_parent_holds(self):
        for ticker, i in self.by_name.items():
            sequential = [r for r in i["metrics"] if "_qoq" in r["metric"]]
            self.assertEqual(sum(r["value"] is not None for r in sequential), 11 if ticker == "ATRO" else 0)
        self.assertEqual(self.by_name["AMPX"]["observations"][3]["missing_reason"],
                         "original_cache_value_conflict")
        self.assertEqual(self.data["metric_counts"]["reasons"]["unequal_fiscal_duration_days"], 40)

    def test_vintage_fail_closed(self):
        i = self.by_name["RMTI"]
        rows = i["observations"][3]["controls"]["Q1"]
        def check(seq):
            return m.check_vintages(seq, "Q1", "NetIncomeLoss", i["filings"])
        self.assertIsNone(check(rows))
        self.assertEqual(check(rows[1:]), "missing_or_ambiguous_discrete_quarter")
        self.assertEqual(check(rows+rows[:1]), "missing_or_ambiguous_discrete_quarter")
        for field, bad in [("accn", ""), ("unit", "EUR"), ("tag", "ProfitLoss"),
                           ("filed", "2027-01-01"), ("form", "10-Q/A")]:
            changed = copy.deepcopy(rows)
            changed[-1][field] = bad
            self.assertEqual(check(changed), "quarter_source_or_basis")
        self.assertEqual(check([*rows[:-1], dict(rows[-1], val=0)]), "quarter_vintage_change")

    def test_sum_and_chronology(self):
        p = m.h.issuer("0000008063")
        obs = p["observations"][0]
        i = self.by_name["ATRO"]
        origins = {o["observation_id"]: o for name in p["panels"] for o in m.h.panel(name)["observations"]}
        rows = copy.deepcopy(i["observations"][0]["controls"])
        rows["Q2"][0]["val"] += 1
        cache = {"fields": {"revenue": rows["Q1"]+rows["Q2"]}}
        result = m.reconcile(obs, *(origins[k] for k in obs["original_ids"]), cache, i["periods"], i["filings"])
        self.assertEqual(result["missing_reason"], "quarter_sum_or_h1_conflict")
        self.assertIsNone(result["q2"])
        rows["Q1"][0]["filed"] = "2026-01-01"
        cache["fields"]["revenue"].append(origins[obs["original_ids"][1]]["cache_tuple"])
        with self.assertRaisesRegex(ValueError, "chronology"):
            m.reports(cache, i["periods"], i["source"])
