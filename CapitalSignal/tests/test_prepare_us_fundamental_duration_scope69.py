"""Set CS227_POSTHOLD (#420 producer) and CS227_SHARDS (retained originals)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_us_fundamental_duration_scope69 as m

RECEIPT = m.VALIDATION / "2026-12-29-us-duration-scope69.json"
AMPX, RMTI = "0001899287", "0001041024"


class Contract(unittest.TestCase):
    def test_denominators(self):
        r = json.loads(RECEIPT.read_bytes())
        self.assertEqual(r["disposition"], "hold_duration_conflicts")
        self.assertEqual((r["canonical_admitted"], r["production_rows"]), (0, 0))
        self.assertIsNone(r["generation"])
        self.assertIsNone(r["decoded_candidate_sha256"])
        self.assertEqual(sum(r["source_observations"].values()), 240)
        self.assertEqual(sum(r["panel_metrics"].values()), 288)
        self.assertEqual(r["panel_metrics"]["numeric"], 174)
        self.assertEqual(sum(r["native_statement_inputs"].values()), 120)
        self.assertEqual(sum(r["history_checks"].values()), 204)
        exposed = {(i["cik"], d["metric"]) for i in r["issuers"] for d in i["differences"]
                   if d["status"] == "conflict_exposed"}
        self.assertEqual(exposed, m.BLOCK)
        self.assertEqual(sum(len(i["conflicts"]) for i in r["issuers"]), 3)

    def test_bad_source_index(self):
        for bad in (-1, True, 1):
            with self.assertRaisesRegex(ValueError, "history source"):
                m.check_cell([0, "USD", "d", "reported", [bad]],
                             dict(value=0, unit="USD", start_date="d", method="reported",
                                  inputs=[]), "income_statement", [[]])

    def test_manifest_and_candidate_pins(self):
        with tempfile.TemporaryDirectory() as work:
            (Path(work) / "manifest.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "incumbent manifest"):
                m.incumbent(Path(work), RMTI)
            with self.assertRaisesRegex(ValueError, "decoded pin"):
                m.build(None, None, decoded=Path(work))

    def test_ttm_clock(self):
        rows = {"end": {"ttm_revenue": ("derived", {"as_of": m.FILED, "value": 10}, "ok")}}
        with self.assertRaisesRegex(ValueError, "TTM as-of"):
            m.comparable(rows, m.CUTOFF)
        self.assertEqual(m.comparable(rows, m.FILED)["end"]["ttm_revenue"][1], {"value": 10})


@unittest.skipUnless(os.getenv("CS227_POSTHOLD"), "requires pinned selector")
class Duration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.selector = Path(os.environ["CS227_POSTHOLD"])
        cls.native, _ = m.post.load(cls.selector)

    def inputs(self, cik):
        cache, _ = self.native.read(m.CACHE / (cik + ".json.gz"))
        panels = [({}, json.loads((m.VALIDATION / (mod.PREFIX + cik + ".json")).read_bytes()))
                  for mod in m.PINS]
        obs, conflicts, _, _ = m.evidence(cache, panels, None)
        result, _ = m.evaluate(self.native, m.post.Rows(cache), cache, obs, m.CUTOFF)
        bundle, _ = m.incumbent(m.CACHE.parent / "read_projection", cik)
        return result, bundle, conflicts

    def test_exposed_incumbent_blocked(self):
        for cik in (AMPX, RMTI):
            result, bundle, _ = self.inputs(cik)
            with self.assertRaises(ValueError):
                m.check_bundle(bundle, cik, result, successor=True)

    def test_ampx_dependencies(self):
        result, bundle, conflicts = self.inputs(AMPX)
        self.assertEqual(len(conflicts), 2)
        rows = result["2026-09-30"]
        self.assertEqual(rows["net_income"][1]["value"], -3499000)
        self.assertEqual(rows["net_margin"][1]["inputs"][0], rows["net_income"][1]["inputs"][0])
        self.assertIsNone(rows["ttm_net_income"][1])
        self.assertEqual(m.check_bundle(bundle, AMPX, result, successor=False)[0]["incumbent_gap"], 10)

    def test_cash_difference_and_prior_eps(self):
        result, bundle, conflicts = self.inputs(RMTI)
        self.assertEqual(len(conflicts), 1)
        cash = result["2026-09-30"]["operating_cash_flow"][1]
        self.assertEqual([i["value"] for i in cash["inputs"]], [387000, 1913000])
        self.assertEqual(cash["value"], -1526000)
        self.assertIsNone(result["2026-09-30"]["free_cash_flow"][1])
        self.assertEqual(result["2025-09-30"]["eps_diluted"][2], m.OLDER)
        self.assertIsNone(result["2026-09-30"]["eps_diluted"][1])

    def test_masked_history_still_rejects_summary(self):
        result, bundle, _ = self.inputs(RMTI)
        v = bundle["views"]["quarterly"]
        v["statement_history"]["statements"]["cash_flow"]["operating_cash_flow"][0] = None
        with self.assertRaisesRegex(ValueError, "normalized leakage"):
            m.check_bundle(bundle, RMTI, result, successor=True)
        line, = [r for r in v["normalized"]["statements"]["cash_flow"]
                 if r["metric"] == "operating_cash_flow"]
        line.update(status="unavailable", observation=None)
        with self.assertRaisesRegex(ValueError, "summary leakage"):
            m.check_bundle(bundle, RMTI, result, successor=True)
        v["summary"]["observations"]["operating_cash_flow"] = None
        self.assertEqual(m.check_bundle(bundle, RMTI, result, successor=True)[0]["conflict_suppressed"], 1)

    def test_dangling_history_source(self):
        result, bundle, conflicts = self.inputs(RMTI)
        v = bundle["views"]["quarterly"]
        v["statement_history"]["statements"]["cash_flow"]["operating_cash_flow"][0] = None
        for r in v["normalized"]["statements"]["cash_flow"]:
            if r["metric"] == "operating_cash_flow":
                r.update(status="unavailable", observation=None)
        v["summary"]["observations"]["operating_cash_flow"] = None
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / (RMTI + ".json")).write_text(json.dumps(bundle))
            with self.assertRaisesRegex(ValueError, "conflicting history source"):
                m.decoded_checks(Path(tmp), bundle["generation"]["sha256"], RMTI, result, conflicts)

    def test_positive_control_and_wrong_generation(self):
        cik = "0000008063"
        result, bundle, conflicts = self.inputs(cik)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / (cik + ".json")).write_text(json.dumps(bundle))
            check = m.decoded_checks(Path(tmp), bundle["generation"]["sha256"], cik, result, conflicts)
            self.assertEqual(check["checks"].total(), 34)
            with self.assertRaisesRegex(ValueError, "decoded generation"):
                m.decoded_checks(Path(tmp), "0" * 64, cik, result, conflicts)

    @unittest.skipUnless(os.getenv("CS227_SHARDS"), "requires retained 8e403f57 tar")
    def test_end_to_end_replay(self):
        r = m.build(self.selector, Path(os.environ["CS227_SHARDS"]))
        self.assertEqual(json.dumps(r, sort_keys=True, indent=2, allow_nan=False) + "\n",
                         RECEIPT.read_text())


if __name__ == "__main__":
    unittest.main()
