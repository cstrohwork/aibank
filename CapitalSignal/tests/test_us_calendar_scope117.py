"""Run python3 CapitalSignal/tests/test_us_calendar_scope117.py ROOT."""
from collections import Counter
import gzip
import json
from pathlib import Path
from datetime import date, timedelta
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import us_calendar_scope117 as app

ROOT = None


class Catalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if ROOT is None:
            raise unittest.SkipTest("Run directly with private Scope117 inputs")
        cls.packet = app.build(ROOT)
        cls.issuers = {b["cik"]: b for b in cls.packet["issuers"]}
        cls.metrics = {tuple(r["key"][:2] + r["key"][3:5]): r
                       for batch in cls.issuers.values() for r in batch["metrics"]}

    def test_frozen(self):
        self.assertEqual(len(self.issuers), 81)
        self.assertEqual(app.base.digest(app.base.reader().encode(self.packet)),
                         "da4b74c583d8b445119c0b06346697038b33c1cb931062dc5824eff1b683ac98")
        self.assertEqual(self.packet["counts"]["statements"]["source_review"], 3781)
        self.assertEqual(self.packet["counts"]["metrics"]["source_review"], 4970)
        self.assertEqual(len(self.metrics), 8748)
        self.assertFalse(self.packet["approved"])
        self.assertFalse(self.packet["admitted"])

    def test_reversible_sets_and_metadata(self):
        for cik, b in self.issuers.items():
            root = ROOT / cik
            inc, old, new = [json.loads(gzip.decompress((root / (k+".gz")).read_bytes()))
                             for k in ("inc", "old", "new")]
            self.assertNotEqual(old["retrieved_at"], new["retrieved_at"])
            self.assertEqual(old["fields"], new["fields"])
            def flatten(d):
                return {(cik, m, p["taxonomy"], p["tag"], p["unit"], p.get("start") or "",
                         p["end"], p["filed"], p["accn"], p["form"], p.get("fy"), p.get("fp"),
                         p.get("frame") or "", p["val"], d["source_url"])
                        for m, series in d["fields"].items() for p in series}
            a, z = flatten(inc), flatten(new)
            def tuples(k):
                return {tuple(p[col] for col in self.packet["columns"]) for p in b[k].values()}
            self.assertEqual(a-z, tuples("prior_only"))
            self.assertEqual(z-a, tuples("next_only"))
            self.assertEqual((z - tuples("next_only")) | tuples("prior_only"), a)
        self.assertEqual(sum(len(b["prior_only"]) for b in self.issuers.values()), 0)
        self.assertEqual(sum(len(b["next_only"]) for b in self.issuers.values()), 172974)

    def test_exact_inputs(self):
        methods = Counter()
        for cik, b in self.issuers.items():
            self.assertEqual(len(b["statements"]), 80)
            facts = json.loads(gzip.decompress((ROOT / cik / "new.gz").read_bytes()))["fields"]
            for ref, p in b["evidence"].items():
                metric, n = ref.split("/")
                source = facts[metric][int(n)-1]
                self.assertEqual((p["value"], p["accession"], p["filed"], p["end_date"], p["tag"]),
                                 tuple(source[k] for k in ("val", "accn", "filed", "end", "tag")))
                self.assertEqual(p["cik"], cik)
            for v in b["normalized"]["new"].values():
                for group in v["statements"].values():
                    for r in group:
                        obs = r["observation"]
                        if obs:
                            methods[obs["method"]] += 1
                            values = [s["value"] for s in obs["inputs"]]
                            self.assertEqual(obs["value"], values[0]-sum(values[1:]))
        self.assertEqual(sum(methods.values()), 3848)
        self.assertGreater(methods["cumulative_difference"], 0)

    def test_no_leakage(self):
        for b in self.issuers.values():
            for r in b["statements"] + b["metrics"]:
                self.assertIsNone(r["value"])
                self.assertFalse(r["exportable"])
                self.assertEqual(bool(r["reason"]), r["review_value"] is None)
                self.assertTrue(set(r["input_ids"]) <= b["evidence"].keys())
                if r["status"] == "source_review":
                    self.assertTrue(r["input_ids"])
                    self.assertFalse(set(r["input_ids"]) & b["conflicts"].keys())
            self.assertEqual(len(b["market_holds"]), 11)
            self.assertEqual(len(b["forward"]), 3)
            for r in b["market_holds"] + b["forward"]:
                self.assertIsNone(r["value"])
                self.assertFalse(r["exportable"])
                self.assertTrue(r.get("reasons") or r.get("reason"))
            self.assertTrue(all(p["taxonomy"] == "dei" and p["unit"] == "shares"
                                for p in b["actual_dei_candidates"]))

    def test_reconstruct_every_review_metric(self):
        # Recompute independently of the production selector and formula dispatcher.
        # Resolve exact fact intervals, then cumulative differences, then FY bridges.
        ratios = {"net_margin": "net_income", "operating_margin": "operating_income",
                  "fcf_margin": "free_cash_flow", "gross_margin": "gross_profit"}
        checked = 0
        for cik, b in self.issuers.items():
            for row in b["metrics"]:
                if row["reason"]:
                    continue
                evidence = [b["evidence"][r] for r in row["input_ids"]]
                def amount(name, key):
                    if name in ratios:
                        return amount(ratios[name], key) / amount("revenue", key)
                    if name == "free_cash_flow":
                        return amount("operating_cash_flow", key) - amount("capital_expenditure", key)
                    lo, hi = b["periods"][key]
                    prev = (date.fromisoformat(lo) - timedelta(days=1)).isoformat()
                    facts = {}
                    for p in evidence:
                        if p["metric"] != name:
                            continue
                        self.assertIn(p["form"].removesuffix("/A"), ("10-K", "10-Q"))
                        self.assertLessEqual(p["filed"], "2026-12-30")
                        interval = p["start_date"], p["end_date"]
                        self.assertEqual(facts.setdefault(interval, p["value"]), p["value"])
                    if (lo, hi) in facts:
                        return facts[lo, hi]
                    self.assertNotEqual(name, "eps_diluted")
                    values = set()
                    for (a, z), val in facts.items():
                        if a < lo and z == hi and (a, prev) in facts:
                            values.add(val - facts[a, prev])
                        if a < lo and lo <= z < hi and (a, prev) in facts:
                            following = (date.fromisoformat(z)+timedelta(days=1)).isoformat()
                            if (following, hi) in facts:
                                values.add(val - facts[a, prev] + facts[following, hi])
                    self.assertEqual(len(values), 1, (cik, name, key, facts))
                    return values.pop()

                m, calc = row["metric"], row["calculation"]
                x = amount(m, row["windows"][0])
                if calc != "actual":
                    y = amount(m, row["windows"][1])
                    n = int(calc[5]) if calc.startswith("cagr") else 1
                    if m in ratios:
                        x = 100*(x-y)
                    else:
                        self.assertTrue(x >= 0 and y > 0)
                        x = (x/y)**(1/n)-1
                self.assertEqual(round(x, 12), row["review_value"])
                checked += 1
        self.assertEqual(checked, 4970)

    def test_quarantine(self):
        rejected = {h["cik"]: h for h in self.packet["quarantined"]}
        self.assertTrue(rejected.keys().isdisjoint(self.issuers))
        self.assertEqual(set(rejected), {
            "0000742278", "0000745732", "0000765880", "0000794170", "0000804328",
            "0000807882", "0000827052", "0000874766", "0000879635", "0000880631",
            "0000886982", "0000910612", "0000922224", "0001013237", "0001020710"})
        self.assertEqual(len(self.packet["git_proof"]), 388)
        self.assertEqual(sum(len(h["errors"]) for h in rejected.values()), 81)
        for cik, held in rejected.items():
            self.assertFalse(held["exportable"])
            self.assertEqual(held["admitted"], 0)
            for e in held["errors"]:
                raw = json.loads(gzip.decompress((ROOT/cik/(e["snapshot"]+".gz")).read_bytes()))
                p = raw["fields"][e["metric"]][e["ordinal"]-1]
                self.assertEqual(e["observation"], p)
                self.assertGreater(p["end"], p["filed"])
        self.assertEqual(len(rejected)+len(self.issuers), 96)
        self.assertEqual(self.packet["pilot_annual_quarterly"], app.period.PILOTS)

    def test_calendar_holds(self):
        short = self.issuers[app.SHORT]["periods"]
        self.assertEqual(app.base.days(*short["q1_0"]), 84)
        self.assertEqual(app.base.days(*short["q4_1"]), 112)
        self.assertEqual(app.base.days(*short["ttm1"]), 364)
        self.assertEqual(sum(r["period_type"] == "ttm" and r["calculation"] == "yoy"
                             and r["review_value"] is not None for r in self.issuers[app.SHORT]["metrics"]), 9)
        for cik in (app.SHORT, app.EXTRA):
            rows = [r for r in self.issuers[cik]["metrics"] if r["calculation"] == "qoq"]
            self.assertEqual(len(rows), 12)
            for row in rows:
                self.assertIsNone(row["review_value"])
        for cik, b in self.issuers.items():
            periods = b["periods"]
            for row in b["metrics"]:
                if cik == app.NO_FY and row["period_type"] != "quarterly":
                    self.assertEqual(row["reason"], "missing_annual_anchor")
                if cik == app.Q4 and row["period_type"] == "quarterly":
                    self.assertEqual(row["reason"], "annual_filing_quarter")
                if row["period_type"] == "ttm" and row["review_value"] is not None:
                    for key in row["windows"]:
                        self.assertIn(app.base.days(*periods[key]), (364, 365, 366))
            if cik in app.TRAILING:
                self.assertEqual(periods["ttm0"], periods["fy0"])
        for cik, i in app.LONG:
            b = self.issuers[cik]
            key = "ttm"+str(i)
            self.assertEqual(app.base.days(*b["periods"][key]), 371)
            self.assertFalse(any(r["review_value"] is not None for r in b["metrics"] if key in r["windows"]))

    def test_invalid_growth_and_pins(self):
        for reason in ("negative_capex", "negative_basis", "sign_change", "53_week_base",
                       "unconfirmed_fiscal_calendar", "53_week_bridge", "zero_base"):
            self.assertGreater(self.packet["counts"]["metrics"][reason], 0)
        with self.assertRaises(ValueError):
            app.base.load(ROOT, app.SHORT+"/new.gz", self.packet["pins"][app.SHORT+"/old.gz"])


if __name__ == "__main__":
    ROOT = Path(sys.argv.pop(1))
    unittest.main(verbosity=2)
