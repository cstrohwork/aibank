"""Run python3 CapitalSignal/tests/test_us_nke_normalized_scope111.py INPUT_DIR."""
import copy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import us_nke_normalized_scope111 as scope


ROOT = None


class Nike(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if ROOT is None:
            raise unittest.SkipTest("Run directly with the private NKE cache directory")
        cls.inputs = scope.checked(ROOT)
        cls.out = scope.build(ROOT)
        cls.binding = cls.out["binding"]
        cls.statements = cls.out["normalized"]
        cls.metrics = {(m["period_type"], m["metric"], m["calculation"]): m
                       for m in cls.binding["metrics"]}

    def test_exact_packet(self):
        self.assertEqual(scope.digest(scope.encode(self.out)),
                         "b18fc7a894b23531b9bd5e89eef173d9ddaccfd92964844b8bd0b3cfec34f49e")
        self.assertEqual(self.out["fact_counts"], [1659, 4834, 4920])
        self.assertFalse(any(self.out[k] for k in ("approved", "admitted", "exportable")))

    def test_archive_and_successor(self):
        for name, counts in (("catalog_delta", (1659, 0, 3175)),
                             ("filing_delta", (4807, 27, 86)),
                             ("net_delta", (1649, 10, 3261))):
            d = self.out[name]
            self.assertEqual((d["identical"], len(d["frame_replacements"]),
                              len(d["new_observations"])), counts)
        changes = self.out["fact_changes"]
        a = scope.Facts(self.inputs["inc.gz"])
        b = scope.Facts(self.inputs["new.gz"])
        rows = lambda key: {tuple(p[k] for k in changes["columns"])
                            for p in changes[key].values()}
        self.assertEqual((set(a.lookup) - rows("prior")) | rows("next"), set(b.lookup))
        for old, new in self.out["net_delta"]["frame_replacements"].items():
            prior, nxt = changes["prior"][old], changes["next"][new]
            self.assertEqual([k for k in prior if prior[k] != nxt[k]], ["frame"])
            self.assertTrue(prior["frame"])
            self.assertEqual(nxt["frame"], "")
        for ref in self.out["filing_delta"]["new_observations"]:
            p = b.by_id[ref]
            self.assertEqual((p["accession"], p["filed"], p["form"], p["fiscal_year"], p["fiscal_period"]),
                             ("0000320187-26-000235", "2026-12-30", "10-Q", 2027, "Q2"))

    def test_selection(self):
        for freq, coverage, ends in (
            ("annual", [6, 26, 26], ["2026-05-31"] * 3),
            ("quarterly", [7, 27, 28], ["2026-08-31", "2026-08-31", "2026-11-30"]),
        ):
            ss = self.statements[freq]["snapshots"]
            self.assertEqual(ss["inc"], self.inputs["view.json"]["views"][freq]["normalized"])
            self.assertEqual([ss[k]["coverage"]["available"] for k in ("inc", "old", "new")], coverage)
            self.assertEqual([ss[k]["period_end"] for k in ("inc", "old", "new")], ends)
            for cell in self.statements[freq]["cells"]:
                self.assertEqual(cell["reason"] is None, cell["new"]["review_value"] is not None)
                self.assertFalse(cell["exportable"])
                self.assertIsNone(cell["value"])

    def test_discrete_and_trailing(self):
        cash = {c["metric"]: c for c in self.statements["quarterly"]["snapshots"]["new"]
                ["statements"]["cash_flow"]}
        for metric, h1, q1 in (("operating_cash_flow", 551, 135), ("capital_expenditure", 325, 199)):
            ob = cash[metric]["observation"]
            self.assertTrue(ob["mixed_filing_vintages"])
            self.assertEqual(ob["start_date"], "2026-09-01")
            self.assertEqual([p["value"] for p in ob["inputs"]], [h1 * 10**6, q1 * 10**6])
            self.assertEqual(ob["value"], (h1-q1) * 10**6)
        self.assertEqual(cash["share_repurchases"]["observation"]["value"], 0)
        self.assertEqual(self.metrics["quarterly", "free_cash_flow", "actual"]["review_value"], 290000000)
        self.assertEqual(self.metrics["quarterly", "free_cash_flow", "qoq"]["reason"], "sign_change")
        for metric, value in (("revenue", 44487), ("operating_cash_flow", 2618),
                              ("capital_expenditure", 609), ("free_cash_flow", 2009)):
            row = self.metrics["ttm", metric, "actual"]
            self.assertEqual(row["review_value"], value * 10**6)
            self.assertEqual((row["start_date"], row["end_date"]), ("2025-12-01", "2026-11-30"))
        self.assertEqual(self.metrics["ttm", "eps_diluted", "actual"]["reason"], "nonadditive_per_share")

    def test_proxy_conflicts(self):
        windows = self.binding["windows"]
        for year in (2025, 2026):
            w = windows[f"net_income/{year-1}-06-01/{year}-05-31"]
            self.assertEqual(w["reason"], "ambiguous_context")
            a, b = [self.inputs["bridge.json"]["evidence"][i] for i in w["conflict_ids"]]
            self.assertEqual((a["form"], b["form"]), ("10-K", "DEF 14A"))
            self.assertEqual((a["filed"], a["val"]), (b["filed"], b["val"]))
            self.assertNotEqual(a["accn"], b["accn"])
        self.assertEqual(windows["net_income/2022-06-01/2023-05-31"]["reason"], "selector_difference")
        changed = [m for m in self.metrics.values() if m["status"] != m["source_status"]]
        self.assertEqual(len(changed), 11)
        for m in changed:
            self.assertIn(m["metric"], ("net_income", "net_margin"))
            self.assertIn(m["period_type"], ("annual", "ttm"))
            self.assertIsNone(m["review_value"])
            self.assertEqual(m["reason"], "ambiguous_context")
        self.assertEqual(self.metrics["quarterly", "net_income", "actual"]["review_value"], 543000000)

    def test_no_promotion(self):
        self.assertEqual(len(self.metrics), 128)
        self.assertEqual(self.binding["counts"], {
            "annual_source_review": 38, "annual_held": 20, "quarterly_source_review": 38,
            "quarterly_held": 4, "ttm_source_review": 16, "ttm_held": 12})
        for m in self.metrics.values():
            self.assertEqual(m["status"] == "held", bool(m["reason"]))
            if m["source_status"] == "held":
                self.assertEqual(m["status"], "held")
        holds = self.binding["market"]["blocked"] + self.binding["forward"]
        self.assertEqual(len(holds), 14)
        for m in list(self.metrics.values()) + holds:
            self.assertIsNone(m["value"])
            self.assertFalse(m["exportable"])

    def test_fail_closed(self):
        facts = scope.Facts(self.inputs["new.gz"])
        with self.assertRaisesRegex(ValueError, "unsupported read"):
            facts.execute("SELECT * FROM fact", [scope.CIK, "assets"])
        corrupted = copy.deepcopy(self.inputs["bridge.json"])
        corrupted["evidence"]["net_income/237"]["val"] += 1
        with self.assertRaisesRegex(ValueError, "evidence"):
            scope.bind_metrics(None, facts, corrupted, self.statements)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "view.json"
            p.write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "digest"):
                scope.checked(Path(tmp))
            result = subprocess.run([sys.executable, scope.__file__, ROOT, p], capture_output=True)
            self.assertIn(b"FileExistsError", result.stderr)
            self.assertEqual(p.read_bytes(), b"{}")


if __name__ == "__main__":
    ROOT = Path(sys.argv.pop(1))
    unittest.main(verbosity=2)
