import json
import sys
import unittest
from collections import Counter
from decimal import Decimal as D, localcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import prepare_us_fundamental_q3_scope62 as p


def read(key):
    return json.loads((ROOT/"validation"/(p.PREFIX+key+".json")).read_bytes())


class QuarterlyTest(unittest.TestCase):
    def test_rebuild_and_witnesses(self):
        receipt = read("receipt")
        self.assertEqual((receipt["original_verified"], receipt["observation_holds"],
                          receipt["original_occurrences"]), (64, 8, 108))
        self.assertEqual(len(receipt["panels"]), 6)
        for pin in receipt["panels"]:
            data = (ROOT/"validation"/pin["path"]).read_bytes()
            self.assertEqual(dict(path=pin["path"], **p.o.pin(data)), pin)
            panel = json.loads(data)
            cik = panel["cik"]
            self.assertEqual(panel["metrics"], p.metrics(cik, panel["observations"]))
            for obs in panel["observations"]:
                self.assertFalse(obs["canonical_eligible"])
                if obs["missing_reason"]:
                    self.assertIn(cik, ("0001706946", "0001769628"))
                    self.assertEqual(obs["role"], p.GP)
                    continue
                hits = obs["original_fact_witness"]["occurrences"]
                placement = obs["placement"]
                self.assertEqual(placement["table_serialized_sha256"], p.SOURCES[cik]["sha"])
                self.assertIn(placement["displayed_fact_id"], [x["fact_id"] for x in hits if not x["hidden"]])
                self.assertEqual({D(x["numeric_value"]) for x in hits}, {D(obs["cache_tuple"]["val"])})
                self.assertEqual(obs["cache_tuple"]["accn"], panel["source"]["accession"])

    def test_all_vectors(self):
        counts = Counter()
        for cik in p.SOURCES:
            panel = read(cik)
            amounts = {(f["role"], f["period_type"], f["comparative"]): D(f["cache_tuple"]["val"])
                       for f in panel["observations"] if f["cache_tuple"]}
            for row in panel["metrics"]:
                name, kind = row["metric"], row["period_type"]
                self.assertFalse(row["canonical_admitted"])
                counts[row["missing_reason"]] += 1
                if name.startswith("gross") and cik in ("0001706946", "0001769628"):
                    self.assertEqual(row["missing_reason"], "gross_profit_not_reported_in_statement_or_cache")
                elif kind == "ytd" and cik == "0000008063" and "yoy" in name:
                    self.assertEqual(row["missing_reason"], "unequal_fiscal_duration_days")
                elif name == "operating_income_yoy" and amounts[p.OP, kind, True] < 0:
                    self.assertEqual(row["missing_reason"], "negative_base")
                else:
                    self.assertIsNone(row["missing_reason"])
                    with localcontext() as ctx:
                        ctx.prec = 60
                        if name.endswith("_yoy"):
                            role = name[:-4]
                            expected = amounts[role, kind, False]/amounts[role, kind, True]-1
                        else:
                            role = p.GP if name.startswith("gross") else p.OP
                            margins = [amounts[role, kind, i]/amounts[p.REV, kind, i] for i in (False, True)]
                            expected = ((margins[0]-margins[1])*10000 if name.endswith("bps")
                                        else margins[row["period_end"].startswith("2025")])
                        self.assertLess(abs(expected-D(row["value"])), D("1e-40"))
                    continue
                self.assertIsNone(row["value"])
        self.assertEqual(counts, {None: 79, "negative_base": 8, "unequal_fiscal_duration_days": 5,
                                  "gross_profit_not_reported_in_statement_or_cache": 16})

    def test_fiscal_boundaries(self):
        cik = "0000008063"
        self.assertEqual([p.interval(cik, k, i)[2] for k in p.KINDS for i in (False, True)], [91, 91, 276, 270])

    def test_invalid_tuples(self):
        cik = "0001041024"
        r = read(cik)["observations"][0]["cache_tuple"]
        for rows in [[r, r], [], *[[dict(r, **{key: value})] for key, value in (
                ("start", "2026-01-01"), ("unit", "EUR"), ("accn", "other"), ("fp", "Q2"),
                ("filed", "2026-11-13"), ("tag", "Revenues"), ("val", "NaN"))]]:
            with self.assertRaises(ValueError):
                p.select(dict(cik=cik, fields={p.REV: rows}), cik, p.REV, "quarterly", False)

    def test_tampering(self):
        cik = "0001769628"
        obs = read(cik)["observations"]
        for items in (obs[:-1], obs+[obs[0]], [dict(obs[0], days=91)]+obs[1:]):
            with self.assertRaises(ValueError):
                p.metrics(cik, items)

    def test_signed_growth(self):
        def fact(value):
            return dict(missing_reason=None, days=92, cache_tuple={"val": value})
        for a, b, reason in [(3, 0, "zero_base"), (-3, 2, "sign_change"), (-2, -1, "negative_base")]:
            self.assertEqual(p.calculate("growth", [fact(a), fact(b)]), (None, reason))
        self.assertEqual(p.calculate("margin", [fact(-2), fact(4)]), (D("-0.5"), None))
