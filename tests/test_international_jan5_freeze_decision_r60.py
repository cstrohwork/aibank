"""Jan 5 source-only freeze decision: fail closed against the exact inventory/receipt.
This is a decision record, not a canonical import or a rights grant.
"""
import hashlib
import json
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OVERLAY = ROOT / "CapitalSignal/docs/evidence/international-jan5-freeze-decision-r60-20261226.json"

def pinned_json(ref):
    raw = (ROOT / ref["path"]).read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    if blob != ref["blob"]:
        raise AssertionError("Historical inventory/retention pin changed; create explicit new decision, do not silently reinterpret")
    return json.loads(raw)

class TestJan5FreezeDecisionR60(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(OVERLAY.read_text(encoding="utf-8"))
        cls.inv = pinned_json(cls.d["inventory"])
        cls.ret = pinned_json(cls.d["retention_review"])
        cls.rows = cls.d["rows"]
        cls.by = {r["source_id"]: r for r in cls.rows}
        cls.priority = set(cls.inv["priority_markets"])

    def test_complete_partition_and_exact_scope(self):
        self.assertEqual(len(self.rows), 175)
        self.assertEqual(len(self.by), 175)
        self.assertEqual(Counter(r["freeze_disposition"] for r in self.rows),
                         {"attributed_retained_source_candidate": 11, "conditional_rights_hold": 15, "excluded": 149})
        for i, (r, s, prior) in enumerate(zip(self.rows, self.inv["sources"], self.ret["source_decisions"], strict=True)):
            self.assertEqual(r["source_index"], i)
            for k in ["source_id", "jurisdiction", "stage_state", "license_state"]:
                self.assertEqual(r[k], s[k])
            self.assertEqual(r["market"], prior["market"])
            self.assertEqual(r["coverage_metric_count"], len(s["coverage_metrics"]))
            bounded = s["stage_state"] == "bounded_source_stage"
            wanted = ("attributed_retained_source_candidate" if s["license_state"] == "permitted_attributed"
                      else "conditional_rights_hold") if bounded else "excluded"
            self.assertEqual(r["freeze_disposition"], wanted)
            if bounded:
                self.assertEqual(r["license_url"], s["license_url"])
                self.assertEqual(r["license_conditions"], s["license_conditions"])
                self.assertEqual(r["exact_portfolio_dates"], prior["exact_portfolio_vintages"])
                self.assertEqual(r["other_actual_portfolio_dates"], prior["other_actual_portfolio_vintages"])
                self.assertEqual(r["source_scope"], prior["scope_class"])
                self.assertEqual(r["retention_artifact_ids"], prior["retention_artifact_ids"])
                self.assertFalse(r["raw_redistribution_allowed"])
                self.assertFalse(r["commercial_release_allowed"])
            self.assertFalse(r["canonical_release_allowed"])
            self.assertIsNone(r["marketwide_denominator"])

    def test_priority_permission_and_exclusion(self):
        admitted = [r for r in self.rows if r["freeze_disposition"] == "attributed_retained_source_candidate"]
        self.assertEqual(len([r for r in admitted if r["market"] in self.priority]), 6)
        self.assertEqual(len([r for r in admitted if r["market"] not in self.priority]), 5)
        self.assertEqual(set(r["source_id"] for r in admitted if r["market"] in self.priority),
                         {"be_fsma_threshold", "fr_dila_oam", "gb_eapf_quarterly", "gb_orkney_pension_top10_direct_equity",
                          "nl_afm_substantial", "se_fi_ucits"})
        for market, m in self.d["market_reviews"].items():
            rr = [r for r in self.rows if r["market"] == market]
            self.assertEqual(m["reviewed_routes"], len(rr))
            for key, v in (("attributed_retained_source_candidates", "attributed_retained_source_candidate"),
                           ("conditional_rights_hold", "conditional_rights_hold"), ("excluded", "excluded")):
                self.assertEqual(m[key], sum(r["freeze_disposition"] == v for r in rr))
            self.assertIsNone(m["marketwide_denominator"])
            self.assertEqual(m["priority"], market in self.priority)
        for country in ("CA", "AU", "HK", "SG", "JP"):
            self.assertEqual(self.d["market_reviews"][country]["attributed_retained_source_candidates"], 0)
        self.assertEqual(self.by["gb_registrar_monthly"]["freeze_disposition"], "excluded")
        self.assertEqual(self.by["jp_edinet_manual"]["freeze_disposition"], "conditional_rights_hold")
        self.assertEqual(self.by["tw_pspf_ranked_domestic_equity"]["independent_permission_evidence_status"],
                         "prior_grant_ledger_only_original_grant_not_retained")

    def test_actual_portfolio_dates_only(self):
        for date, ids in self.d["priority_portfolio_date_route_presence"].items():
            self.assertEqual(ids, [r["source_id"] for r in self.rows
                                  if r["market"] in self.priority and r["freeze_disposition"] == "attributed_retained_source_candidate"
                                  and date in r["exact_portfolio_dates"]])
        self.assertEqual({k: len(v) for k,v in self.d["priority_portfolio_date_route_presence"].items()},
                         {"2025-12-31": 2, "2026-03-31": 3, "2026-06-30": 2, "2026-09-30": 1})
        for r in self.rows:
            if r.get("date_basis") == "event_snapshot_or_manual_source_dates_not_portfolio_quarters":
                self.assertEqual(r["exact_portfolio_dates"], [])

    def test_fca_legacy_current_denominator_override(self):
        c = self.d["corrections"]["gb_fca_tr1"]
        s = self.inv["sources"][self.by["gb_fca_tr1"]["source_index"]]
        self.assertEqual(s["coverage_metrics"][c["metric_index"]]["processed"], c["prior_claimed_staged"])
        self.assertEqual(c["selected"], c["verified_retained_staged"] + c["unresolved"] + c["legacy_unverified_explicit_hold"])
        self.assertEqual(c["verified_retained_staged"], c["numeric"] + c["censored"])
        self.assertEqual((c["selected"], c["verified_retained_staged"], c["numeric"], c["censored"], c["unresolved"], c["legacy_unverified_explicit_hold"]),
                         (220, 213, 198, 15, 6, 1))
        self.assertIsNone(c["marketwide_denominator"])
        self.assertEqual(c["canonical_eligible"], 0)

    def test_jp_tw_evidence_without_inference(self):
        j = self.d["corrections"]["jp_edinet_manual"]
        self.assertEqual((j["selected"], j["held"], j["portfolio_as_of_coverage"], j["raw_pdf_checks"]), (4, 4, 0, 0))
        self.assertEqual((j["submission_not_first_public_aliases"], j["latest_disclosure_date_aliases"],
                          j["funding_currency_not_native_position_aliases"]), (3, 4, 3))
        t = self.d["corrections"]["tw_ranked_target"]
        self.assertEqual(t["independently_checked_disjoint_ranked_observations"], t["blf_dec"] + t["blf_june_npif"] + t["pspf_june"])
        self.assertEqual((t["unchanged_target_blfs"], t["unchanged_separate_pspf"], t["new_rows"]), (240, 30, 0))
        self.assertFalse(t["pspf_independent_grant_recheck"])
        for c in self.d["corrections"].values():
            self.assertRegex(c["receipt"]["commit"], r"^[0-9a-f]{40}$")
            self.assertRegex(c["receipt"]["blob"], r"^[0-9a-f]{40}$")

    def test_no_release_and_retention_deadline(self):
        self.assertEqual(self.d["decision_status"], "planning_inventory_approved_only_formal_source_only_freeze_pending_21_and_75")
        self.assertTrue(self.d["source_only"])
        self.assertEqual((self.d["canonical_owner"],self.d["registry_dashboard_owner"]), ("#75","#21"))
        for k in ("canonically_eligible_rows", "new_source_rows", "new_source_gets"):
            self.assertEqual(self.d[k], 0)
        self.assertIsNone(self.d["marketwide_denominator"])
        self.assertEqual(self.d["deadline"], {"source_inventory":"2027-01-05", "integration":"2027-01-29","owner":"2027-01-31","dec24_missed":True})
        self.assertEqual(set(self.d["retention_review"]["expires_before_integration"]), set(self.ret["retention_review"]["expire_before_integration_target"]))

if __name__ == "__main__":
    unittest.main()
