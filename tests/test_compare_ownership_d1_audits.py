from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from compare_ownership_d1_audits import compare_audits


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
