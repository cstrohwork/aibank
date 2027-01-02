"""R56 freeze candidate and retained artifact readback invariants (source only).
The index refers to a pinned historical inventory; subsequent inventory versions
must not retroactively mutate this review. Cross-check exact snapshot when present.
"""
import hashlib
import json
import re
import unittest
from collections import Counter
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]
RECEIPT = ROOT / "CapitalSignal/docs/evidence/international-jan5-scope-retention-r56-20261226.json"


class TestR56ScopeRetention(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(RECEIPT.read_text())
        cls.rows = cls.d["source_decisions"]
        cls.by = {r["source_id"]: r for r in cls.rows}
        cls.pins = cls.d["retention_review"]["all_artifacts"]

    def test_route_partition(self):
        self.assertEqual(len(self.rows), 175)
        self.assertEqual(len(self.by), 175)
        self.assertEqual([r["source_index"] for r in self.rows], list(range(175)))
        b = [r for r in self.rows if r["stage_state"] == "bounded_source_stage"]
        self.assertEqual(len(b), 26)
        self.assertEqual(Counter(r["license_state"] for r in b), {"conditional": 15, "permitted_attributed": 11})
        self.assertEqual(sum(m["bounded_source_routes"] for m in self.d["market_reviews"].values() if m["priority"]), 21)
        self.assertEqual(sum(m["excluded_routes"] for m in self.d["market_reviews"].values()), 149)
        for market, m in self.d["market_reviews"].items():
            routes = [r for r in self.rows if r["market"] == market]
            excluded = Counter(r["stage_state"] for r in routes if r["stage_state"] != "bounded_source_stage")
            self.assertEqual(m["reviewed_routes"], len(routes))
            self.assertEqual(m["excluded_routes"], sum(excluded.values()))
            self.assertEqual(m["exclusion_reasons"], excluded)
            self.assertIsNone(m["marketwide_denominator"])
        for market in self.d["blocked_priority_markets"]:
            self.assertEqual(self.d["market_reviews"][market]["bounded_source_routes"], 0)
        self.assertEqual(self.by["gb_registrar_monthly"]["stage_state"], "excluded_pending_permission")
        self.assertEqual(self.by["gb_registrar_monthly"]["license_state"], "unverified")

    def test_dates_and_source_only(self):
        targets = set(self.d["priority_quarter_dates"])
        self.assertEqual(targets, {"2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"})
        self.assertTrue(self.d["source_only"])
        self.assertFalse(self.d["canonical_release_verified"])
        self.assertEqual(self.d["canonical_eligible_rows"], 0)
        self.assertEqual(self.d["new_source_positions"], 0)
        self.assertEqual(self.d["source_gets"], 0)
        self.assertIsNone(self.d["marketwide_ownership_denominator"])
        for r in self.rows:
            self.assertIsNone(r["marketwide_denominator"])
            self.assertFalse(r["canonical_release_verified"])
            if r["stage_state"] == "bounded_source_stage":
                self.assertTrue(r["scope_class"])
                self.assertTrue(r["license_conditions"])
                self.assertTrue(set(r["exact_portfolio_vintages"]) <= targets)
                self.assertFalse(set(r["other_actual_portfolio_vintages"]) & targets)
                if r["date_basis"] == "portfolio_as_of_date_only":
                    self.assertEqual(set(r["unrepresented_target_dates"]), targets - set(r["exact_portfolio_vintages"]))
                else:
                    self.assertEqual(r["exact_portfolio_vintages"], [])
                    self.assertIsNone(r["unrepresented_target_dates"])
        raiff = self.by["hu_mnb_raiffeisen_h1_catalogue_fund_securities"]
        self.assertEqual(raiff["exact_portfolio_vintages"], [])
        self.assertEqual(raiff["other_actual_portfolio_vintages"], ["2026-01-05", "2026-07-01"])

    def test_retention_metadata(self):
        self.assertEqual(len(self.pins), 34)
        self.assertEqual(len({p["run"] for p in self.pins}), 34)
        self.assertEqual(len({p["artifact"] for p in self.pins}), 34)
        early = []
        for p in self.pins:
            a = p["readback"]
            self.assertEqual(p["artifact"], a["id"])
            self.assertFalse(a["expired"])
            self.assertGreater(a["size_in_bytes"], 0)
            self.assertRegex(a["digest"], r"^sha256:[0-9a-f]{64}$")
            self.assertTrue(p["url"].endswith(f"/runs/{p['run']}/artifacts/{p['artifact']}"))
            self.assertGreater(a["expires_at"], self.d["as_of_utc"])
            datetime.fromisoformat(a["expires_at"].replace("Z", "+00:00"))
            if a["expires_at"] < self.d["integration_target"]:
                early.append(p["artifact"])
            for s in p["source_dates"]:
                r = self.by[s["source_id"]]
                self.assertIn(p["artifact"], r["retention_artifact_ids"])
                if s["portfolio_as_of_date"] is not None:
                    self.assertIn(s["portfolio_as_of_date"], r["exact_portfolio_vintages"])
                else:
                    self.assertEqual(r["date_basis"], "event_snapshot_or_manual_source_dates_not_portfolio_quarters")
        self.assertEqual(set(early), {17888298670, 17764949201})
        self.assertEqual(set(early), set(self.d["retention_review"]["expire_before_integration_target"]))

    def test_exact_inventory_snapshot_if_present(self):
        ref = self.d["source_inventory"]
        p = ROOT / ref["path"]
        raw = p.read_bytes()
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        if blob != ref["blob"]:
            self.skipTest("Historical R56 inventory ref differs from current inventory; use pinned commit for cross-check")
        inventory = json.loads(raw)
        self.assertEqual(len(inventory["sources"]), len(self.rows))
        for s, r in zip(inventory["sources"], self.rows):
            for key in ("source_id", "jurisdiction", "source_kind", "stage_state", "license_state"):
                self.assertEqual(s[key], r[key])
            self.assertEqual(len(s["coverage_metrics"]), r["metric_count"])
            if s["stage_state"] == "bounded_source_stage":
                self.assertEqual(s["license_conditions"], r["license_conditions"])
                self.assertEqual(set(v["portfolio_as_of_date"] for v in s["vintages"]), set(r["exact_portfolio_vintages"] + r["other_actual_portfolio_vintages"]))
            for m in s["coverage_metrics"]:
                if m["processed"] is not None and m["denominator"] is not None:
                    self.assertLessEqual(m["processed"], m["denominator"])
            self.assertFalse(s["canonical_release_verified"])
            self.assertIsNone(s["marketwide_ownership_denominator"])

    def test_release_queue_covers_each_candidate_once(self):
        source_ids = [s for q in self.d["release_order"] for s in q["sources"]]
        self.assertEqual(Counter(source_ids), Counter({r["source_id"]: 1 for r in self.rows if r["stage_state"] == "bounded_source_stage"}))
        for h in self.d["release_first_r56_handoffs"]:
            self.assertIn(h["source_id"], self.by)
            self.assertEqual(h["canonical_eligible"], 0)
            self.assertRegex(h["commit"], r"^[0-9a-f]{40}$")
            self.assertRegex(h["blob"], r"^[0-9a-f]{40}$")


if __name__ == "__main__":
    unittest.main()
