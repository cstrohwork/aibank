"""Run python3 CapitalSignal/tests/test_us_windows_scope115.py ROOT."""
from collections import Counter
import gzip
import json
from pathlib import Path
from datetime import date, timedelta
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import us_windows_scope115 as app

ROOT = None


class Catalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if ROOT is None:
            raise unittest.SkipTest("Run directly with private Scope115 inputs")
        cls.packet = app.build(ROOT)
        cls.issuers = {b["cik"]: b for b in cls.packet["issuers"]}
        cls.metrics = {tuple(r["key"][:2] + r["key"][3:5]): r
                       for batch in cls.issuers.values() for r in batch["metrics"]}

    def test_frozen(self):
        self.assertEqual(len(self.issuers), 43)
        self.assertEqual(app.base.digest(app.base.reader().encode(self.packet)),
                         "570224ee0ec63b3c993b74cbdfbffb8c704489b28dcaa750b0dc3277dbb28b47")
        self.assertEqual(self.packet["counts"]["statements"]["source_review"], 1979)
        self.assertEqual(self.packet["counts"]["metrics"]["source_review"], 2068)
        self.assertEqual(len(self.metrics), 4644)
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
        self.assertEqual(sum(len(b["next_only"]) for b in self.issuers.values()), 43647)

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
        self.assertEqual(sum(methods.values()), 2063)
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
        self.assertEqual(checked, 2068)

    def test_quarantine(self):
        rejected = {h["cik"]: h for h in self.packet["quarantined"]}
        self.assertTrue(rejected.keys().isdisjoint(self.issuers))
        self.assertEqual(set(rejected), {"0000004977", "0000009092", "0001013871", "0001682745", "0002011514"})
        self.assertEqual(len(self.packet["git_proof"]), 196)
        self.assertEqual(sum(len(h["errors"]) for h in rejected.values()), 30)
        for cik, held in rejected.items():
            self.assertFalse(held["exportable"])
            self.assertEqual(held["admitted"], 0)
            for e in held["errors"]:
                raw = json.loads(gzip.decompress((ROOT/cik/(e["snapshot"]+".gz")).read_bytes()))
                p = raw["fields"][e["metric"]][e["ordinal"]-1]
                self.assertEqual(e["observation"], p)
                self.assertGreater(p["end"], p["filed"])
        self.assertEqual(len(rejected)+len(self.issuers), 48)
        self.assertEqual(self.packet["pilot_annual_quarterly"], app.period.PILOTS)

    def test_unavailable_annual_keeps_quarterly(self):
        accepted = Counter()
        for cik in app.NO_FY:
            b = self.issuers[cik]
            for v in b["normalized"].values():
                self.assertIsNone(v["annual"]["period_end"])
                self.assertEqual(v["annual"]["period_selection_basis"], "unavailable")
                self.assertEqual(v["annual"]["coverage"]["available"], 0)
            for r in b["statements"]:
                if r["period"] == "fy0":
                    self.assertEqual(r["reason"], "missing_annual_anchor")
                    self.assertEqual(r["input_ids"], [])
                elif not r["reason"]:
                    accepted["statement"] += 1
            for r in b["metrics"]:
                if r["period_type"] == "quarterly":
                    accepted["metric"] += int(not r["reason"])
                    self.assertEqual(r["period_end"], "2026-09-30")
                else:
                    self.assertEqual(r["reason"], "missing_annual_anchor")
                    self.assertIsNone(r["review_value"])
                    self.assertIsNone(r["start_date"])
                    if r["period_type"] == "annual":
                        self.assertIsNone(r["period_end"])
        self.assertEqual(accepted, {"statement": 131, "metric": 135})

    def test_fiscal_bridge_limits(self):
        for cik, b in self.issuers.items():
            for r in b["metrics"]:
                self.assertEqual(r["formula_version"], "cs227.us.115.1")
                self.assertEqual(r["key"][-1], r["formula_version"])
                if r["period_type"] == "ttm" and not r["reason"]:
                    self.assertIn(app.base.days(r["start_date"], r["period_end"]), (364, 365, 366))
                if cik == app.CHANGE and (r["period_type"] == "ttm" or
                                          r["calculation"] not in ("actual", "qoq")):
                    self.assertIsNone(r["review_value"])
                if cik == app.IRREGULAR and r["period_type"] == "ttm":
                    self.assertEqual(r["reason"], "irregular_week_bridge")
                if cik in app.ANNUAL_LAST and r["period_type"] == "ttm":
                    self.assertEqual(r["period_end"], "2026-08-31")
        self.assertEqual(self.issuers["0001681622"]["periods"]["q3_1"], ("2025-04-05", "2025-07-04"))
        self.assertEqual(self.issuers["0001546417"]["periods"]["ttm0"], ("2025-09-29", "2026-09-27"))

    def test_invalid_growth(self):
        held = Counter(r["reason"] for r in self.metrics.values() if r["reason"])
        for reason in ("negative_capex", "zero_base", "negative_basis", "sign_change", "53_week_base"):
            self.assertGreater(held[reason], 0)
        with self.assertRaises(ValueError):
            app.base.load(ROOT, "0000900075/new.gz", self.packet["pins"]["0000900075/old.gz"])


if __name__ == "__main__":
    ROOT = Path(sys.argv.pop(1))
    unittest.main(verbosity=2)
