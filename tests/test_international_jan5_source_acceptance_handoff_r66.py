"""R66 bounded source decision handoff: immutable R60 + source-only gates.

No network, data imports, private artifacts, or writer. Private ZIP bytes were
independently checked at creation; this tests their aggregate public-safe pins.
"""
import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "CapitalSignal/docs/evidence/international-jan5-source-acceptance-handoff-r66-20261226.json"


def pinned(ref):
    raw = (ROOT / ref["path"]).read_bytes()
    assert hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == ref["blob"]
    return json.loads(raw)


class TestR66SourceAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(PATH.read_text())
        cls.prev = pinned(cls.d["prior_decision"])
        cls.inv = pinned(cls.prev["inventory"])
        cls.ret = pinned(cls.prev["retention_review"])
        cls.routes = {x["source_id"]: x for x in cls.d["priority_source_handoffs"]}
        cls.old = {x["source_id"]: x for x in cls.prev["rows"]}
        cls.artifacts = {x["artifact"]: x for x in cls.ret["retention_review"]["all_artifacts"]}

    def test_no_scope_or_rights_expansion(self):
        self.assertEqual(self.d["decision_status"], self.prev["decision_status"])
        self.assertEqual(self.d["counts"], self.prev["counts"])
        self.assertEqual(self.d["deadline"], self.prev["deadline"])
        self.assertTrue(self.d["source_review_only"])
        self.assertEqual((self.d["canonical_owner"], self.d["registry_dashboard_owner"]), ("#75", "#21"))
        self.assertEqual([self.d[k] for k in ("source_gets","new_economic_rows","canonical_writes","canonical_eligible_rows")], [0]*4)
        self.assertIsNone(self.d["marketwide_denominator"])
        permitted = {x["source_id"] for x in self.prev["rows"]
                     if x["market"] in self.inv["priority_markets"] and
                     x["freeze_disposition"] == "attributed_retained_source_candidate"}
        self.assertEqual(len(permitted), 6)
        self.assertEqual(set(self.routes), permitted | {"gb_fca_tr1"})
        for sid, r in self.routes.items():
            self.assertEqual(r["permission_state"], self.old[sid]["freeze_disposition"])
            self.assertFalse(r["raw_redistribution_allowed"])
            self.assertFalse(r["commercial_release_allowed"])
            self.assertEqual(r["canonical_admitted"], 0)
            self.assertIsNone(r["market_denominator"])
            self.assertTrue(r["status"].startswith("held_"))
        self.assertEqual(self.routes["gb_fca_tr1"]["permission_state"], "conditional_rights_hold")
        self.assertEqual(self.old["gb_registrar_monthly"]["freeze_disposition"], "excluded")
        self.assertEqual(set(self.d["priority_missing_routes"]), {"UK_monthly_registrar","CA","JP","AU","HK","SG"})

    def test_exact_same_unit_pinned_metric_and_artifacts(self):
        for sid, r in self.routes.items():
            old = self.old[sid]
            self.assertEqual(r["prior_source_index"], old["source_index"])
            self.assertEqual(r["portfolio_dates"], old["exact_portfolio_dates"])
            self.assertEqual([a["artifact"] for a in r["retained_artifacts"]], old["retention_artifact_ids"])
            self.assertTrue(r["historical_denominator_metrics"])
            for m in r["historical_denominator_metrics"]:
                self.assertEqual(m["prior_metric"], self.inv["sources"][old["source_index"]]["coverage_metrics"][m["index"]])
                if "release_accounting_override" in m:
                    self.assertEqual(sid, "gb_fca_tr1")
                    self.assertEqual(m["index"], 0)
            for a in r["retained_artifacts"]:
                old_a = self.artifacts[a["artifact"]]
                self.assertEqual(a["run"], old_a["run"])
                rd = old_a["readback"]
                self.assertEqual(a["sha256"], rd["digest"].removeprefix("sha256:"))
                self.assertEqual(a["bytes"], rd["size_in_bytes"])
                self.assertEqual(a["expires_at"], rd["expires_at"])
                self.assertEqual(a["portfolio_as_of_dates"],
                    [x["portfolio_as_of_date"] for x in old_a["source_dates"] if x["source_id"] == sid])
                self.assertIn("metadata", a["verification"])
        for sid in ("gb_fca_tr1","be_fsma_threshold","fr_dila_oam","nl_afm_substantial"):
            self.assertEqual(self.routes[sid]["portfolio_dates"], [])
        self.assertEqual(len(self.routes["se_fi_ucits"]["portfolio_dates"]), 4)
        self.assertEqual(len(self.routes["gb_eapf_quarterly"]["portfolio_dates"]), 3)
        # Full-export denominator and selected components have different units:
        # the latter must not be converted into a market coverage ratio.
        afm = [m["prior_metric"] for m in self.routes["nl_afm_substantial"]["historical_denominator_metrics"]]
        self.assertEqual([m["unit"] for m in afm], ["export_components","unique_disclosure_components"])
        self.assertEqual((afm[0]["denominator"],afm[0]["processed"],afm[1]["denominator"],afm[1]["processed"]),
                         (313466,None,None,80492))

    def test_fca_accounting_separate_from_portfolio(self):
        m = self.routes["gb_fca_tr1"]["historical_denominator_metrics"][0]
        self.assertEqual(m["prior_metric"]["processed"], 214)
        c = m["release_accounting_override"]
        self.assertEqual(c, {k:self.prev["corrections"]["gb_fca_tr1"][k] for k in c})
        self.assertEqual(c["selected"], c["verified_retained_staged"] + c["unresolved"] + c["legacy_unverified_explicit_hold"])
        self.assertEqual(c["verified_retained_staged"], c["numeric"] + c["censored"])
        self.assertEqual((c["selected"],c["verified_retained_staged"]), (220,213))

    def test_witness_replacement_not_new_rows_or_addition(self):
        w = self.d["corroboration_not_admission"]
        c = w["common_source_witness"]
        self.assertTrue(c["source_only"] and c["nonadditive"])
        self.assertEqual((c["originals"],c["source_ordinals"],c["whole_filings_held"],c["whole_filing_rows_held"]), (618,182419,8,5907))
        fi, ea = w["fi"], w["eapf"]
        for source in (fi, ea):
            self.assertEqual(source["all_held"], source["candidate_rows"])
            self.assertEqual(source["candidate_rows"], sum(source["bounded_disposition"].values()))
            self.assertEqual(source["canonical_eligible"], 0)
            p = source["private_package"]
            self.assertTrue(p["crc_verified"])
            self.assertEqual(p["zip_entries"], p["verified_payloads"] + 1)
            for k in ("sha256","manifest_sha256"):
                self.assertRegex(p[k], r"^[0-9a-f]{64}$")
        self.assertEqual(fi["candidate_rows"],16990)
        self.assertEqual(fi["prior_retained"] + fi["incremental_unique"], 5073)
        self.assertEqual(fi["bounded_disposition"]["same_date_native_isin_currency_equity_witness_only"],5073)
        self.assertEqual(fi["private_package"]["sha256"],"9ada990f91fa700f8c610e248620248ad572cf62416d4686311decdcf81e0fa4")
        self.assertEqual(ea["candidate_rows"],4204)
        self.assertEqual(ea["prior_retained"] + ea["prior_demoted"], 677)
        self.assertEqual(ea["prior_retained"] + ea["incremental_unique"], 685)
        self.assertEqual(ea["bounded_disposition"]["strict_noncanonical_candidate"],685)
        self.assertEqual(ea["private_package"]["sha256"],"50b6b5919e1e6a0ad81a74080673ef6b6a47fbe38da44073e35a9f3951ead499")

    def test_replayed_threshold_and_cross_vintage_scope(self):
        g = self.d["r66_independent_source_gates"]
        fs, afm, ea = (g[k] for k in ("be_fsma_threshold", "nl_afm_substantial", "gb_eapf_quarterly"))
        self.assertEqual(fs["quantified_components"], fs["staged_components"] + fs["numeric_holds"])
        self.assertEqual(fs["staged_components"], fs["attached_rights_components"] + fs["equivalent_rights_components"])
        self.assertEqual(fs["quarantine_entries"], fs["numeric_holds"] + fs["unquantified_layout_holds"] + fs["empty_document_holds"])
        self.assertEqual(fs["prior_typed_stage_only_candidates"] + fs["other_stage_rows_excluded_from_candidate_subset"],fs["staged_components"])
        self.assertEqual(fs["candidate_overlap_repeat_conflict_dual"], 0)
        self.assertEqual(fs["repeat_conflict_dual_union_rows"], 213)
        self.assertEqual(afm["selected_raw_component_rows"],afm["capital_interest_percentage_distribution_rows"]+afm["voting_right_percentage_distribution_rows"])
        self.assertEqual(afm["stage_unique_component_rows"],afm["selected_raw_component_rows"]-afm["duplicate_quarantine"])
        self.assertEqual(afm["stage_unique_component_rows"], 2*afm["matched_capital_vote_role_pairs"])
        self.assertEqual(afm["unmatched_role_rows"], 0)
        self.assertEqual(afm["repeated_aggregate_vectors_groups"],3037)
        self.assertEqual(afm["competing_same_role_aggregate_rows"],4)
        self.assertEqual(afm["known_initial_public_trade_amendment_ordinary_shares_native_currency_rows"],0)
        self.assertEqual(ea["source_observations"], sum(v["observations"] for v in ea["vintages"]))
        self.assertEqual(ea["all_held"], ea["source_observations"])
        self.assertEqual(ea["source_observations"],13998)
        self.assertEqual([v["repeated"]["groups"] for v in ea["vintages"]],[25,0,23])
        self.assertEqual(ea["all_three_exact_reported_identifier_scope"]["distinct_valid_id_intersection"],3056)
        self.assertEqual(ea["all_three_exact_reported_identifier_scope"]["held_ambiguity_pointer_count"],177)
        self.assertNotIn("held_ambiguity_pointers",ea["all_three_exact_reported_identifier_scope"])
        for v,a in zip(ea["vintages"],self.routes["gb_eapf_quarterly"]["retained_artifacts"],strict=True):
            self.assertEqual(v["archive_sha256"],a["sha256"])
            self.assertEqual(v["artifact_id"],str(a["artifact"]))
            self.assertEqual((v["actual_shares_verified"],v["native_currency_verified"]),(0,0))
            self.assertEqual(v["all_held"],v["observations"])
        for source in (fs,afm,ea):
            self.assertEqual(source["canonical_admitted"],0)
            self.assertRegex(source["receipt_sha256"],r"^[0-9a-f]{64}$")

    def test_private_factual_retention_does_not_clear_raw_risk(self):
        r = self.d["pre_integration_retention_correction"]
        self.assertEqual(set(r["previous_expiring_artifact_ids"]), set(self.prev["retention_review"]["expires_before_integration"]))
        self.assertTrue(r["factual_stage_private_copy_verified"])
        self.assertFalse(r["raw_replay_coverage_complete"])
        self.assertEqual(r["package"]["sha256"],"8992bfbe0357ef0496f77d3f7c4bd2ddedbbfdaf222187bad19e7963ba80bcfe")
        self.assertEqual(r["package"]["verified_payloads"],31)
        self.assertEqual(r["package"]["zip_entries"],32)
        self.assertEqual(sum(x["retained_payloads"] for x in r["sources"]),31)
        self.assertEqual({s["artifact"]:s["facts_positions"] for s in r["sources"]},{17764949201:90,17888298670:10})
        for s in r["sources"]:
            self.assertFalse(s["original_raw_replay_survives_expiry"])
            prior = self.artifacts[s["artifact"]]["readback"]
            self.assertEqual(s["original_sha256"],prior["digest"].removeprefix("sha256:"))
            self.assertEqual(s["original_bytes"],prior["size_in_bytes"])
            self.assertEqual(s["expires_at"],prior["expires_at"])
            self.assertLess(s["expires_at"][:10],self.d["deadline"]["integration"])


if __name__ == "__main__":
    unittest.main()
