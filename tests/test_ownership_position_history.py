import csv
from datetime import date
from decimal import Decimal
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    from materialize_ownership_d1 import select_positions
    from ownership_store import load_filing, open_store
    from query_ownership_position_history import position_history, write_history_csv
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for ownership history") from error


REPORT = date(2026, 9, 30)
KDP = "49271V100"
NVDA = "67066G104"


class PositionHistoryTests(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(open_store(":memory:"))
        self.db.execute("SET threads=2")

    def load(self, serial, day, positions, *, revision=None, lane="firm", cik="0000000001",
             accepted_at=None, report=REPORT, share_class="COM"):
        accession = f"{cik}-26-{serial:06d}"
        doc = dict(
            accession=accession, filing_date=day, report_date=report.isoformat(),
            source=f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession}.txt",
            accepted_at=accepted_at, holdings=[],
        )
        if lane == "firm":
            doc.update(form="13F-HR" if revision is None else "13F-HR/A", manager_cik=cik,
                       manager_name="Manager", amendment_type=revision)
            for cusip, shares, value in positions:
                doc["holdings"].append(dict(cusip=cusip, shares=shares, value_usd=value, share_type="SH",
                                            **{"class": share_class}))
        else:
            doc.update(form="NPORT-P" if revision is None else "NPORT-P/A", registrant_cik=cik,
                       series_id="S000000043", fund_name="Fund", registrant_name="Registrant")
            for cusip, shares, value in positions:
                doc["holdings"].append(dict(cusip=cusip, balance=shares, reported_value_usd=value,
                                            asset_category="EC", balance_units="NS", currency_code="USD"))
        return load_filing(self.db, doc, sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest())

    def read(self, security=KDP, *, cutoff=None, known=None, lane="firm", report=REPORT):
        reporter = "cik:0000000001" if lane == "firm" else "series:S000000043"
        return position_history(self.db, lane, reporter, "cusip:" + security, report,
                                filed_through=date.fromisoformat(cutoff) if cutoff else None,
                                known_through=date.fromisoformat(known) if known else None)

    def test_csv_preserves_position_and_event_provenance_for_removal(self):
        self.load(1, "2026-11-10", [(KDP, "100", "500.125")],
                  accepted_at="2026-11-10T14:00:00.123456+00:00")
        self.load(2, "2026-11-12", [(KDP, "105", "500.125")], revision="RESTATEMENT",
                  accepted_at="2026-11-13T13:22:21+00:00")
        self.load(3, "2026-11-16", [(NVDA, "105", "500.125")], revision="RESTATEMENT",
                  accepted_at="2026-11-16T13:22:21+00:00")
        stream = StringIO()
        write_history_csv(self.read(known="2026-11-16"), "a" * 64, stream)
        first, update, removed = list(csv.DictReader(StringIO(stream.getvalue())))
        self.assertEqual(first["accepted_at"], "2026-11-10T14:00:00.123456+00:00")
        self.assertEqual(update["manifest_sha256"], "a" * 64)
        self.assertEqual(update["portfolio_date"], "2026-09-30")
        self.assertEqual(update["view"], "knowledge_as_of")
        self.assertEqual(update["knowledge_date"], "2026-11-13")
        self.assertEqual(update["source_public_filing_date"], "2026-11-12")
        self.assertEqual(update["first_public_filing_date"], "2026-11-10")
        self.assertEqual(update["last_position_update_filing_date"], "2026-11-12")
        self.assertEqual(update["value_usd"], "500.125000000000")
        self.assertEqual(update["transaction_date"], "")
        self.assertEqual(update["source_accession"], "0000000001-26-000002")
        self.assertEqual(removed["status"], "no_position_in_effective_filing")
        self.assertEqual(removed["shares"], "")
        self.assertEqual(removed["initial_public_filing_date"], "2026-11-10")
        self.assertEqual(removed["initial_public_filing_accession"], "0000000001-26-000001")
        self.assertEqual(removed["first_public_filing_date"], "")
        self.assertEqual(removed["source_accession"], "")
        trigger, = json.loads(removed["event_filings"])
        self.assertEqual(trigger["accession"], "0000000001-26-000003")
        self.assertEqual(trigger["revision"], "replace")
        self.assertEqual(len(trigger["normalized_sha256"]), 64)

    def test_csv_distinguishes_missing_evidence_from_a_reported_zero(self):
        self.load(1, "2026-11-12", [(KDP, "100", "500")])
        stream = StringIO()
        write_history_csv(self.read(known="2026-11-13"), "b" * 64, stream)
        row, = list(csv.DictReader(StringIO(stream.getvalue())))
        self.assertEqual(row["status"], "no_filing_evidence")
        self.assertEqual(row["cutoff_date"], "2026-11-13")
        self.assertEqual(row["excluded_missing_acceptance"], "1")
        self.assertEqual(row["source_accession"], "")
        self.assertEqual(row["value_usd"], "")
        self.assertEqual(json.loads(row["event_filings"]), [])

    def test_knowledge_cutoff_cannot_see_a_backdated_restatement(self):
        for lane, cik in (("firm", "0000000001"), ("fund", "0000000002")):
            with self.subTest(lane=lane):
                self.load(1, "2026-11-10", [(KDP, "100", "500")], lane=lane, cik=cik,
                          accepted_at="2026-11-11T02:00:00+00:00")
                self.load(2, "2026-11-12", [(KDP, "105", "500")], lane=lane, cik=cik,
                          revision="RESTATEMENT", accepted_at="2026-11-13T13:22:21+00:00")
                self.assertEqual(self.read(lane=lane, known="2026-11-10")["latest"]["filing_date"],
                                 date(2026, 11, 10))
                early = self.read(lane=lane, known="2026-11-12")
                self.assertEqual(len(early["filings"]), 1)
                self.assertEqual(Decimal(early["latest"]["positions"][0]["shares"]), Decimal("100"))
                self.assertEqual(self.read(lane=lane, cutoff="2026-11-12")["latest"]["status"], "amounts_changed")
                late = self.read(lane=lane, known="2026-11-13")
                self.assertEqual(late["latest"]["knowledge_date"], date(2026, 11, 13))
                self.assertEqual(late["latest"]["last_position_update_filing_date"], date(2026, 11, 12))
                self.assertEqual(late["latest"]["positions"], self.read(lane=lane)["latest"]["positions"])

    def test_knowledge_cutoff_requires_acceptance_and_respects_later_official_date(self):
        self.load(1, "2026-11-12", [(KDP, "100", "500")], accepted_at="2026-11-11T02:00:00+00:00")
        self.load(2, "2026-11-15", [(KDP, "105", "500")], revision="RESTATEMENT")
        self.assertEqual(self.read(known="2026-11-11")["filings"], [])
        known = self.read(known="2026-11-16")
        self.assertEqual(known["excluded_missing_acceptance"], 1)
        self.assertEqual(known["latest"]["knowledge_date"], date(2026, 11, 12))
        self.assertEqual(known["latest"]["latest_source_filing_date"], date(2026, 11, 12))
        self.assertEqual(self.read()["latest"]["last_position_update_filing_date"], date(2026, 11, 15))
        with self.assertRaisesRegex(ValueError, "choose either"):
            self.read(cutoff="2026-11-16", known="2026-11-16")

    def test_late_filing_and_daily_knowledge_cutoff_use_the_public_date(self):
        self.load(1, "2026-11-17", [(KDP, "100", "222.125")],
                  accepted_at="2026-11-16T23:59:00.123456+00:00")
        self.assertIsNone(self.read(cutoff="2026-11-16")["latest"])
        self.assertEqual(self.read(cutoff="2026-11-16")["filings"], [])
        output = self.read(cutoff="2026-11-17")
        self.assertEqual(output["portfolio_date"], REPORT)
        self.assertEqual(output["latest"]["first_public_filing_date"], date(2026, 11, 17))
        self.assertIsNone(output["latest"]["last_position_update_filing_date"])
        self.assertIsNone(output["latest"]["transaction_date"])
        self.assertEqual(output["filings"][0]["accepted_at"].isoformat(), "2026-11-16T23:59:00.123456+00:00")
        self.assertEqual(output["latest"]["positions"][0]["value_usd"], "222.125000000000")

    def test_latest_restated_history_keeps_amount_change_and_republication_separate(self):
        self.load(1, "2026-11-10", [(KDP, "100", "500")])
        self.load(2, "2026-11-15", [(KDP, "105", "500")], revision="RESTATEMENT")
        self.load(3, "2026-11-20", [(KDP, "105", "500")], revision="RESTATEMENT")
        prior = self.read(cutoff="2026-11-14")["latest"]
        latest = self.read()["latest"]
        self.assertEqual(prior["status"], "first_disclosed")
        self.assertEqual(prior["positions"][0]["accession"], "0000000001-26-000001")
        self.assertEqual(latest["status"], "unchanged_amounts")
        self.assertEqual(latest["first_public_filing_date"], date(2026, 11, 10))
        self.assertEqual(latest["last_position_update_filing_date"], date(2026, 11, 15))
        self.assertEqual(latest["latest_source_filing_date"], date(2026, 11, 20))
        self.assertEqual([event["status"] for event in self.read()["history"]],
                         ["first_disclosed", "amounts_changed", "unchanged_amounts"])

    def test_addition_does_not_change_other_positions_or_report_periods(self):
        self.load(1, "2026-11-10", [(KDP, "10", "500")])
        self.load(2, "2026-11-20", [(NVDA, "8", "2000")], revision="NEW HOLDINGS")
        self.load(3, "2026-08-10", [(KDP, "5", "100")], report=date(2026, 6, 30))
        result = self.read()["latest"]
        self.assertEqual(result["latest_source_filing_date"], date(2026, 11, 10))
        self.assertIsNone(result["last_position_update_filing_date"])
        self.assertEqual(self.read(NVDA)["latest"]["first_public_filing_date"], date(2026, 11, 20))
        self.assertEqual(self.read(report=date(2026, 6, 30))["latest"]["first_public_filing_date"], date(2026, 8, 10))

    def test_fund_history_and_unrelated_reporter_are_separate(self):
        self.load(1, "2026-11-10", [(KDP, "99", "100")], cik="0000000002")
        self.load(2, "2026-11-12", [(KDP, "9.123456789123456789", "100")], lane="fund")
        self.load(3, "2026-11-20", [(KDP, "9.123456789123456789", "100")], lane="fund", revision="REPLACE")
        self.assertEqual(self.read()["filings"], [])
        result = self.read(lane="fund")["latest"]
        self.assertEqual(result["first_public_filing_date"], date(2026, 11, 12))
        self.assertEqual(result["latest_source_filing_date"], date(2026, 11, 20))
        self.assertEqual(result["positions"][0]["shares"], "9.123456789123456789")
        self.assertIsNone(result["last_position_update_filing_date"])

    def test_additive_filing_that_repeats_economics_and_changes_one_cusip_withholds_lineage(self):
        apple = "037833100"
        self.load(1, "2026-11-10", [(KDP, "100", "500"), (apple, "7", "100")])
        self.load(2, "2026-11-15", [(NVDA, "100", "500"), (apple, "7", "100")],
                  revision="NEW HOLDINGS")
        original = self.read(cutoff="2026-11-14")["latest"]
        self.assertEqual(original["first_public_filing_date"], date(2026, 11, 10))
        self.assertEqual(self.read(NVDA, cutoff="2026-11-14")["latest"]["positions"], [])
        for security in (KDP, NVDA):
            with self.subTest(security=security):
                output = self.read(security)["latest"]
                self.assertEqual(output["status"], "unresolved")
                self.assertIn("ambiguous_additive_identity_change", output["lineage_limits"])
                self.assertIsNone(output["first_public_filing_date"])
                self.assertIsNone(output["last_position_update_filing_date"])
                self.assertEqual(len(output["positions"]), 1)
        self.assertIn("ambiguous_additive_overlap", self.read(apple)["latest"]["lineage_limits"])

    def test_replacements_without_original_do_not_establish_first_disclosure(self):
        for lane, cik in (("firm", "0000000001"), ("fund", "0000000002")):
            with self.subTest(lane=lane):
                self.load(1, "2026-11-12", [(KDP, "9", "100")], lane=lane, cik=cik, revision="RESTATEMENT")
                initial = self.read(lane=lane, cutoff="2026-11-12")["latest"]
                self.assertEqual(initial["status"], "lineage_unresolved")
                self.assertIn("missing_original_filing", initial["lineage_limits"])
                self.assertEqual(initial["latest_source_filing_date"], date(2026, 11, 12))
                self.assertIsNone(initial["first_public_filing_date"])
                self.assertIsNone(initial["last_position_update_filing_date"])

                self.load(2, "2026-11-20", [(KDP, "10", "100")], lane=lane, cik=cik, revision="RESTATEMENT")
                verified_update = self.read(lane=lane)["latest"]
                self.assertEqual(verified_update["status"], "amounts_changed")
                self.assertIn("missing_original_filing", verified_update["lineage_limits"])
                self.assertIsNone(verified_update["first_public_filing_date"])
                self.assertEqual(verified_update["last_position_update_filing_date"], date(2026, 11, 20))

    def test_duplicate_and_ambiguous_same_day_rows_withhold_dates(self):
        self.load(1, "2026-11-10", [(KDP, "20", "50")])
        self.load(2, "2026-11-11", [(KDP, "20", "50")], revision="NEW HOLDINGS")
        self.assertIn("ambiguous_additive_overlap", self.read()["latest"]["lineage_limits"])
        self.assertIsNone(self.read()["latest"]["first_public_filing_date"])
        self.load(3, "2026-11-15", [(KDP, "5", "100")], revision="RESTATEMENT")
        self.assertEqual(self.read()["latest"]["status"], "lineage_unresolved")
        self.load(4, "2026-11-15", [(KDP, "10", "123")], revision="RESTATEMENT")
        self.assertIn("ambiguous_revision", self.read()["latest"]["lineage_limits"])

    def test_verified_acceptance_orders_same_day_revisions(self):
        self.load(1, "2026-11-10", [(KDP, "1", "1")], accepted_at="2026-11-10T13:00:00+00:00")
        self.load(2, "2026-11-10", [(KDP, "2", "2")], revision="RESTATEMENT",
                  accepted_at="2026-11-10T14:00:00+00:00")
        end = self.read(cutoff="2026-11-10")
        self.assertEqual(len(end["history"]), 1)
        self.assertIn("same_day_states_collapsed", end["latest"]["lineage_limits"])
        self.assertEqual(end["latest"]["positions"][0]["accession"], "0000000001-26-000002")
        self.assertEqual([f["accession"] for f in end["filings"]],
                         ["0000000001-26-000001", "0000000001-26-000002"])
        stream = StringIO()
        write_history_csv(end, "c" * 64, stream)
        row, = list(csv.DictReader(StringIO(stream.getvalue())))
        self.assertEqual(row["source_accession"], "0000000001-26-000002")
        self.assertEqual([filing["accession"] for filing in json.loads(row["event_filings"])],
                         ["0000000001-26-000001", "0000000001-26-000002"])

    def test_generic_or_missing_firm_class_is_held_instead_of_removed(self):
        self.load(1, "2026-11-10", [(KDP, "9", "30")], share_class="COM")
        for serial, label in enumerate((" stock ", "", None), 2):
            day = f"2026-11-{serial + 12}"
            with self.subTest(label=label):
                self.load(serial, day, [(KDP, "9", "30")], revision="RESTATEMENT", share_class=label)
                result = self.read(cutoff=day)["latest"]
                self.assertEqual(result["status"], "unresolved")
                self.assertEqual(result["positions"], [])
                self.assertIn("unverified_share_class", result["lineage_limits"])
                self.assertIsNone(result["initial_public_filing_date"])
                self.assertIsNone(result["last_position_update_filing_date"])
        self.assertEqual(self.read(cutoff="2026-11-10")["latest"]["status"], "first_disclosed")

    def test_generic_firm_class_holds_same_accession_sibling(self):
        self.load(1, "2026-11-10", [(KDP, "9", "30"), (KDP, "10", "34")])
        self.db.execute("UPDATE firm_holdings SET reported_class='Stock' WHERE source_row=2")
        positions, counts = select_positions(self.db, "firm", REPORT, ["cusip:" + KDP], 10)
        self.assertEqual(positions, [])
        self.assertEqual({outcome: count for _, outcome, count in counts},
                         {"unverified_share_class": 1, "multiple_same_source_instrument_lines": 1})

    def test_instrument_change_withholds_derived_dates(self):
        self.load(1, "2026-11-10", [(KDP, "9", "30")], share_class="COM")
        self.load(2, "2026-11-15", [(KDP, "9", "30")], revision="RESTATEMENT", share_class="PREFERRED")
        result = self.read()["latest"]
        self.assertIn("instrument_identity_changed", result["lineage_limits"])
        self.assertIsNone(result["first_public_filing_date"])
        self.assertIsNone(result["last_position_update_filing_date"])
        self.assertEqual(result["latest_source_filing_date"], date(2026, 11, 15))

    def test_removal_then_return_starts_new_continuous_disclosure(self):
        self.load(1, "2026-11-10", [(KDP, "3", "90")])
        self.load(2, "2026-11-20", [(NVDA, "10", "200")], revision="RESTATEMENT")
        self.assertEqual(self.read()["latest"]["status"], "no_position_in_effective_filing")
        self.load(3, "2026-11-25", [(KDP, "4", "99")], revision="RESTATEMENT")
        record = self.read()["latest"]
        self.assertEqual(record["first_public_filing_date"], date(2026, 11, 25))
        self.assertIsNone(record["last_position_update_filing_date"])
        self.assertEqual(record["initial_public_filing_date"], date(2026, 11, 10))
        self.assertEqual(record["initial_public_filing_accession"], "0000000001-26-000001")

    def test_reappearance_with_changed_class_cannot_inherit_initial_disclosure(self):
        self.load(1, "2026-11-10", [(KDP, "3", "90")])
        self.load(2, "2026-11-20", [(NVDA, "10", "200")], revision="RESTATEMENT")
        self.load(3, "2026-11-25", [(KDP, "4", "99")], revision="RESTATEMENT",
                  share_class="PREFERRED")
        self.assertEqual(self.read(cutoff="2026-11-20")["latest"]["initial_public_filing_date"],
                         date(2026, 11, 10))
        result = self.read()["latest"]
        self.assertIsNone(result["initial_public_filing_date"])
        self.assertIsNone(result["initial_public_filing_accession"])

    def test_knowledge_replay_holds_initial_if_an_earlier_filing_has_no_acceptance(self):
        self.load(1, "2026-11-10", [(KDP, "3", "90")], lane="fund")
        self.load(2, "2026-11-12", [(KDP, "4", "99")], lane="fund",
                  accepted_at="2026-11-12T17:00:00+00:00")
        result = self.read(lane="fund", known="2026-11-12")
        self.assertEqual(result["excluded_missing_acceptance"], 1)
        self.assertIsNone(result["latest"]["first_public_filing_date"])
        self.assertIsNone(result["latest"]["initial_public_filing_date"])
        self.assertIsNone(result["latest"]["initial_public_filing_accession"])

    def test_intervening_undated_amendment_withholds_cutoff_lineage_in_json_and_csv(self):
        self.load(1, "2026-11-10", [(KDP, "3", "90")], accepted_at="2026-11-10T17:00:00Z")
        self.load(2, "2026-11-12", [(NVDA, "8", "90")], revision="RESTATEMENT")
        self.load(3, "2026-11-15", [(KDP, "4", "105")], revision="RESTATEMENT",
                  accepted_at="2026-11-15T17:00:00Z")
        for cutoff, ordinal in [("2026-11-13", 1), ("2026-11-15", 3)]:
            with self.subTest(cutoff=cutoff):
                result = self.read(known=cutoff)
                latest = result["latest"]
                self.assertEqual(result["excluded_missing_acceptance"], 1)
                self.assertIn("missing_acceptance_in_lineage", latest["lineage_limits"])
                self.assertEqual(latest["positions"][0]["accession"], f"0000000001-26-{ordinal:06d}")
                for field in ("initial_public_filing_date", "initial_public_filing_accession",
                              "first_public_filing_date", "last_position_update_filing_date"):
                    self.assertIsNone(latest[field])
                stream = StringIO()
                write_history_csv(result, "b" * 64, stream)
                last = list(csv.DictReader(StringIO(stream.getvalue())))[-1]
                self.assertIn("missing_acceptance_in_lineage", json.loads(last["lineage_limits"]))
                self.assertEqual(last["last_position_update_filing_date"], "")
                self.assertEqual(last["initial_public_filing_date"], "")
                self.assertEqual(result["history"][0]["initial_public_filing_date"], date(2026, 11, 10))
        self.assertEqual(self.read()["latest"]["first_public_filing_date"], date(2026, 11, 15))

    def test_daily_collapsed_removal_and_reappearance_does_not_assert_continuity(self):
        self.load(1, "2026-11-10", [(KDP, "3", "90")], accepted_at="2026-11-10T17:00:00Z")
        self.load(2, "2026-11-12", [(NVDA, "3", "90")], revision="RESTATEMENT",
                  accepted_at="2026-11-12T16:00:00Z")
        self.load(3, "2026-11-12", [(KDP, "3", "90")], revision="RESTATEMENT",
                  accepted_at="2026-11-12T17:00:00Z")
        self.load(4, "2026-11-15", [(KDP, "4", "99")], revision="RESTATEMENT",
                  accepted_at="2026-11-15T17:00:00Z")
        result = self.read(known="2026-11-15")
        self.assertIn("same_knowledge_day_states_collapsed", result["history"][1]["lineage_limits"])
        self.assertIn("earlier_daily_states_collapsed", result["latest"]["lineage_limits"])
        self.assertEqual(result["latest"]["positions"][0]["accession"], "0000000001-26-000004")
        self.assertIsNone(result["latest"]["first_public_filing_date"])
        self.assertIsNone(result["latest"]["initial_public_filing_date"])
        self.assertIsNone(result["latest"]["last_position_update_filing_date"])


if __name__ == "__main__":
    unittest.main()
