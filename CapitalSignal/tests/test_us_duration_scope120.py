"""Run python3 CapitalSignal/tests/test_us_duration_scope120.py ROOT."""
from collections import Counter
import gzip
import json
from pathlib import Path
from datetime import date, timedelta
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import us_duration_scope120 as app

ROOT = None


class Catalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if ROOT is None:
            raise unittest.SkipTest("Run directly with private Scope120 inputs")
        cls.packet = app.build(ROOT)
        cls.issuers = {b["cik"]: b for b in cls.packet["issuers"]}
        cls.metrics = {tuple(r["key"][:2] + r["key"][3:5]): r
                       for batch in cls.issuers.values() for r in batch["metrics"]}

    def test_frozen(self):
        self.assertEqual(len(self.issuers), 68)
        self.assertEqual(app.base.digest(app.base.reader().encode(self.packet)),
                         "5cc3c8fdcbb6ef7c985739028f4b350bc1922c1d1172881c450ecf94177b8c6a")
        self.assertEqual(self.packet["counts"]["statements"]["source_review"], 3374)
        self.assertEqual(self.packet["counts"]["metrics"]["source_review"], 4468)
        self.assertEqual(len(self.metrics), 7344)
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
        self.assertEqual(sum(len(b["prior_only"]) for b in self.issuers.values()), 36)
        self.assertEqual(sum(len(b["next_only"]) for b in self.issuers.values()), 189419)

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
        self.assertEqual(sum(methods.values()), 3437)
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
        self.assertEqual(checked, 4468)

    def test_quarantine(self):
        rejected = {h["cik"]: h for h in self.packet["quarantined"]}
        self.assertTrue(rejected.keys().isdisjoint(self.issuers))
        self.assertEqual(set(rejected), {
            "0000070858", "0000073756", "0000076267", "0000078239", "0000091576", "0000091767",
            "0000101538", "0000108516", "0000216228", "0000310764", "0000315709", "0000318154"})
        self.assertEqual(len(self.packet["git_proof"]), 324)
        self.assertEqual(sum(len(h["errors"]) for h in rejected.values()), 77)
        for cik, held in rejected.items():
            self.assertFalse(held["exportable"])
            self.assertEqual(held["admitted"], 0)
            for e in held["errors"]:
                raw = json.loads(gzip.decompress((ROOT/cik/(e["snapshot"]+".gz")).read_bytes()))
                p = raw["fields"][e["metric"]][e["ordinal"]-1]
                self.assertEqual(e["observation"], p)
                self.assertGreater(p["end"], p["filed"])
        self.assertEqual(len(rejected)+len(self.issuers), 80)
        self.assertEqual(self.packet["pilot_annual_quarterly"], app.period.PILOTS)

    def test_bridge_guards(self):
        for cik, batch in self.issuers.items():
            for r in batch["metrics"]:
                if r["period_type"] == "ttm":
                    if cik == app.GAP:
                        self.assertEqual(r["reason"], "missing_intervening_fy")
                    if cik in app.MIXED:
                        self.assertEqual(r["reason"], "irregular_bridge")
                    if r["review_value"] is not None:
                        for w in r["windows"]:
                            self.assertIn(app.base.days(*batch["periods"][w]), (364, 365, 366))
                if r["period_type"] == "quarterly" and cik == app.Q4:
                    self.assertEqual(r["reason"], "annual_filing_quarter")
        gap = self.issuers[app.GAP]
        self.assertEqual(gap["periods"]["fy0"][1], "2026-03-31")
        line, = [r for r in gap["statements"] if r["metric"] == "net_income" and r["period"] == "fy0"]
        self.assertEqual(line["reason"], "non_statement_form")

    def test_quarter_duration(self):
        b = self.issuers["0000067887"]
        self.assertEqual([app.base.days(*b["periods"][f"q{j}_0"]) for j in (1, 2, 3)], [98, 84, 91])
        qoq = [r for r in b["metrics"] if r["calculation"] == "qoq"]
        self.assertEqual(len(qoq), 12)
        self.assertTrue(all(r["reason"] == "unequal_quarter_duration" for r in qoq))
        for b in self.issuers.values():
            for r in b["metrics"]:
                if r["period_type"] == "quarterly" and len(r["windows"]) == 2 and r["review_value"] is not None:
                    x, y = (app.base.days(*b["periods"][w]) for w in r["windows"])
                    self.assertLessEqual(abs(x-y), 3)

    def test_schema_keys(self):
        schema = (ROOT / "db.py").read_text().split("CREATE TABLE IF NOT EXISTS fact (")[1]
        pk = schema.split("PRIMARY KEY(")[1].split(")")[0].split(",")
        self.assertEqual(pk, self.packet["fact_pk"])
        self.assertEqual(sum(len(b["frame_changes"]) for b in self.issuers.values()), 36)
        import hashlib
        for b in self.issuers.values():
            for snap in ("inc", "old", "new"):
                d = json.loads(gzip.decompress((ROOT/b["cik"]/(snap+".gz")).read_bytes()))
                rows = []
                for metric, points in d["fields"].items():
                    for p in points:
                        values = dict(p, cik=b["cik"], metric=metric, start_date=p.get("start") or "",
                                      end_date=p["end"], accession=p["accn"], frame=p.get("frame") or "",
                                      value=float(p["val"]))
                        rows.append(tuple(values[k] for k in pk))
                self.assertEqual(len(rows), len(set(rows)))
                raw = json.dumps(sorted(rows), separators=(",", ":")).encode()
                self.assertEqual(b["fact_keys"][snap], {"rows": len(rows), "sha256": hashlib.sha256(raw).hexdigest()})

    def test_invalid_growth_and_pins(self):
        for b in self.issuers.values():
            for r in b["statements"] + b["metrics"]:
                if r["metric"] == app.base.CAPEX and r["review_value"] is not None and r.get("calculation", "actual") == "actual":
                    self.assertGreaterEqual(r["review_value"], 0)
        for reason in ("negative_basis", "sign_change", "53_week_base",
                       "negative_capex", "53_week_bridge", "missing_intervening_fy"):
            self.assertGreater(self.packet["counts"]["metrics"][reason], 0)
        with self.assertRaises(ValueError):
            app.base.load(ROOT, "0000065270"+"/new.gz", self.packet["pins"]["0000065270"+"/old.gz"])


if __name__ == "__main__":
    ROOT = Path(sys.argv.pop(1))
    unittest.main(verbosity=2)
