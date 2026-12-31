"""Run python3 CapitalSignal/tests/test_us_catalog_scope112.py ROOT."""
from collections import Counter
import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import us_catalog_scope112 as app

ROOT = None


class Catalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if ROOT is None:
            raise unittest.SkipTest("Run directly with private Scope112 inputs")
        cls.packet = app.build(ROOT)
        cls.issuers = {b["cik"]: b for b in cls.packet["issuers"]}
        cls.metrics = {tuple(r["key"][:2] + r["key"][3:5]): r
                       for batch in cls.issuers.values() for r in batch["metrics"]}

    def test_frozen(self):
        self.assertEqual(len(self.issuers), 8)
        self.assertEqual(app.digest(app.reader().encode(self.packet)),
                         "0d4d2606d5e634d5054cde14a385fbef5949427d3d6f586f42012a5d7c8327dd")
        self.assertEqual(self.packet["counts"]["statements"]["source_review"], 401)
        self.assertEqual(self.packet["counts"]["metrics"]["source_review"], 493)
        self.assertEqual(len(self.metrics), 864)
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
        self.assertEqual(sum(len(b["prior_only"]) for b in self.issuers.values()), 2)
        self.assertEqual(sum(len(b["next_only"]) for b in self.issuers.values()), 20372)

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
        self.assertEqual(sum(methods.values()), 406)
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

    def test_revenue_scope(self):
        adm = self.issuers["0000007084"]
        for k, expected in (("fy0", {24956000000, 80269000000}),
                            ("q3_0", {6628000000, 22335000000})):
            r, = [r for r in adm["statements"] if r["metric"] == "revenue" and r["period"] == k]
            self.assertEqual(r["reason"], "revenue_scope_conflict")
            ref, = r["input_ids"]
            a = adm["evidence"][ref]
            ids = adm["conflicts"][ref]["alternatives"]
            self.assertEqual({a["value"]} | {adm["evidence"][i]["value"] for i in ids
                                             if adm["evidence"][i]["accession"] == a["accession"]},
                             expected)
        for r in adm["metrics"]:
            if r["metric"] in app.RATIOS or r["metric"] == "revenue":
                self.assertIsNone(r["review_value"])

    def test_duration_and_week(self):
        for cik, why in (("0000314203", "duration_form_mismatch"), ("0000887733", "non_statement_form")):
            self.assertEqual(self.metrics[cik, "annual", "net_income", "actual"]["reason"], why)
            self.assertIsNone(self.metrics[cik, "ttm", "net_income", "actual"]["review_value"])
        self.assertEqual(self.metrics["0000887733", "annual", "gross_profit", "cagr_3y"]["reason"],
                         "53_week_base")
        for cik in app.WEEK:
            r = self.metrics[cik, "ttm", "free_cash_flow", "actual"]
            self.assertEqual(r["period_end"], self.issuers[cik]["periods"]["fy0"][1])
            self.assertEqual(app.days(r["start_date"], r["end_date"]), 364)

    def test_contiguous_bridge(self):
        for cik, b in self.issuers.items():
            if cik in app.WEEK:
                continue
            self.assertEqual(self.metrics[cik, "ttm", "eps_diluted", "actual"]["reason"],
                             "nonadditive_per_share")
            for name in app.BASES:
                r = self.metrics[cik, "ttm", name, "actual"]
                if r["reason"]:
                    continue
                inputs = [b["evidence"][i] for i in r["input_ids"]]
                by_window = {(p["start_date"], p["end_date"]): p["value"] for p in inputs}
                self.assertEqual(by_window["2025-01-01", "2025-12-31"]
                                 - by_window["2025-01-01", "2025-09-30"]
                                 + by_window["2026-01-01", "2026-09-30"], r["review_value"])
        self.assertEqual(self.metrics["0000766421", "ttm", "revenue", "actual"]["review_value"],
                         15305000000)
        self.assertEqual(self.metrics["0000766421", "quarterly", "revenue", "qoq"]["review_value"],
                         round(4308/4065-1, 12))

    def test_immutable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "held"
            path.write_bytes(b"unchanged")
            with self.assertRaises(ValueError):
                app.load(Path(tmp), "held", app.PINS["0000007084/new.gz"])
            run = subprocess.run([sys.executable, app.__file__, ROOT, path], capture_output=True)
            self.assertIn(b"FileExistsError", run.stderr)
            self.assertEqual(path.read_bytes(), b"unchanged")


if __name__ == "__main__":
    ROOT = Path(sys.argv.pop(1))
    unittest.main(verbosity=2)
