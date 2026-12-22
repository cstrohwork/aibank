from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from compare_ownership_d1_audits import compare_audits, compare_periods


PERIOD = "2026-09-30"


def position(ordinal, *, lane="firm", security="cusip:49271V100", value="400.50"):
    return [lane, security, "cik:0000000001", "Reporter", PERIOD, "10.25", value,
            "0000000001-26-000001", ordinal, "2026-11-01",
            "https://www.sec.gov/Archives/edgar/data/1/firm.txt"]


def audit(*rows, period=PERIOD):
    return {"period": period, "rows": rows}


class OwnershipReleaseComparisonTests(unittest.TestCase):
    def test_distinguishes_corrections_coverage_growth_and_removed_source_keys(self):
        before = audit(position(1), position(2), position(3))
        after = audit(position(1, value="400.5000"), position(2, value="400.51"),
                      position(4), position(4, lane="fund"))
        report = compare_audits(before, after)
        firm = report["by_lane"]["firm"]
        self.assertEqual((firm["added"], firm["removed"], firm["changed"], firm["unchanged"]), (1, 1, 1, 1))
        self.assertEqual(firm["changed_fields"], {"value_usd": 1})
        self.assertEqual(firm["after"], {"rows": 3, "distinct_reporters": 1, "distinct_filings": 1})
        fund = report["by_lane"]["fund"]
        self.assertEqual((fund["before"]["rows"], fund["after"]["rows"]), (0, 1))

    def test_security_change_retains_lane_key_and_moves_security_scope(self):
        report = compare_audits(audit(position(1)), audit(position(1, security="cusip:78409V104")))
        self.assertEqual(report["by_lane"]["firm"]["changed_fields"], {"security_id": 1})
        self.assertEqual(report["by_security_and_lane"]["firm:cusip:49271V100"]["removed"], 1)
        self.assertEqual(report["by_security_and_lane"]["firm:cusip:78409V104"]["added"], 1)

    def test_separates_amended_source_rows_from_changes_in_disclosed_totals(self):
        prior = position(1, lane="fund", value="90000000000000.000000000000000001")
        added = position(2, lane="fund", value="0.000000000000000001")
        replacement = prior.copy()
        replacement[7] = "0000000001-26-000023"
        replacement[9] = "2026-11-14"
        report = compare_audits(audit(prior, added), audit(replacement, added, position(1)))
        fund = report["reporter_position_changes"][1]
        self.assertEqual(fund["outcome"], "source_rows_changed")
        self.assertEqual(fund["after"], {"shares": "20.50", "value_usd": "90000000000000.000000000000000002"})
        self.assertEqual(fund["delta"], {"shares": "0.00", "value_usd": "0.000000000000000000"})
        self.assertEqual(report["reporter_position_changes"][0]["outcome"], "coverage_added")
        self.assertIsNone(report["reporter_position_changes"][0]["before"])
        self.assertIsNone(report["reporter_position_changes"][0]["delta"])

        replacement[6] = "90000000000000.000000000000000003"
        change = compare_audits(audit(prior, added), audit(replacement, added))["reporter_position_changes"][0]
        self.assertEqual(change["outcome"], "reported_totals_changed")
        self.assertEqual(change["delta"]["value_usd"], "0.000000000000000002")

    def test_compares_disclosed_periods_without_treating_missing_funds_as_zero(self):
        prior = position(1, lane="fund")
        prior[4] = "2026-06-30"
        prior[7] = "0000000001-26-000009"
        later = position(1, lane="fund")
        fund_only_in_prior = prior.copy()
        fund_only_in_prior[2] = "series:S000000002"
        fund_only_in_prior[8] = 2
        before = dict(audit(prior, fund_only_in_prior, period="2026-06-30"), coverage={"fund:KDP": 2})
        after = dict(audit(later), coverage={"fund:KDP": 1})
        report = compare_periods(before, after)
        matched, missing = report["reporter_position_changes"]
        self.assertEqual(matched["outcome"], "reported_totals_unchanged")
        self.assertEqual(matched["before_accessions"], [prior[7]])
        self.assertEqual(matched["after_accessions"], [later[7]])
        self.assertEqual(matched["delta"], {"shares": "0.00", "value_usd": "0.00"})
        self.assertEqual(missing["outcome"], "coverage_removed")
        self.assertIsNone(missing["after"])
        self.assertIsNone(missing["delta"])
        with self.assertRaisesRegex(ValueError, "earlier baseline"):
            compare_periods(after, before)
        with self.assertRaisesRegex(ValueError, "matching declared issuer and lane scopes"):
            compare_periods(before, dict(after, coverage={"fund:KDP": 1, "firm:KDP": 0}))

    def test_rejects_cross_period_and_duplicate_source_keys(self):
        original = audit(position(1))
        with self.assertRaisesRegex(ValueError, "same reporting period"):
            compare_audits(original, audit(position(1), period="2026-06-30"))
        with self.assertRaisesRegex(ValueError, "unique position keys"):
            compare_audits(original, audit(position(1), position(1, security="cusip:78409V104")))
        altered = position(1)
        altered[4] = "2026-06-30"
        with self.assertRaisesRegex(ValueError, "period differs"):
            compare_audits(original, audit(altered))
