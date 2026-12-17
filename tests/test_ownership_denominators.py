from datetime import date
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    from ownership_denominators import class_denominator, issuer_share_facts, reported_ownership_pct
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership shadow store") from error


class OwnershipDenominatorTests(unittest.TestCase):
    def setUp(self):
        self.period = date(2026, 9, 30)
        self.as_of = date(2026, 12, 9)
        self.class_record = {
            "security_id": "cusip:49271V100", "scope": "share_class", "unit": "shares",
            "kind": "outstanding", "date": "2026-09-30", "available_at": "2026-11-09",
            "class_evidence_sha256": "a" * 64, "value": 800,
            "source_url": "https://www.sec.gov/Archives/edgar/data/1418135/example.htm",
        }

    def test_exact_share_class_count_is_required_and_conflicting_values_are_withheld(self):
        wrong = [
            {**self.class_record, "scope": "issuer"},
            {**self.class_record, "date": "2026-09-29"},
            {**self.class_record, "available_at": "2026-12-10"},
            {**self.class_record, "security_id": "cusip:67066G104"},
            {**self.class_record, "class_evidence_sha256": None},
        ]
        selected, status = class_denominator(wrong, "49271V100", self.period, self.as_of)
        self.assertIsNone(selected)
        self.assertEqual(status, "share_class_denominator_unavailable")
        selected, status = class_denominator([self.class_record], "49271V100", self.period, self.as_of)
        self.assertEqual(status, "verified_share_class_denominator")
        self.assertEqual(reported_ownership_pct("20", selected), "2.500000")
        self.assertIsNone(reported_ownership_pct("900", selected))
        self.assertIsNone(reported_ownership_pct(None, selected))
        selected, status = class_denominator(
            [self.class_record, {**self.class_record, "value": 801}], "49271V100", self.period, self.as_of,
        )
        self.assertIsNone(selected)
        self.assertEqual(status, "conflicting_share_class_denominators")

    def test_issuer_observations_keep_latest_filed_period_without_implying_class(self):
        item = dict(unit="shares", val=200, form="10-Q", filed="2026-11-09", end="2026-09-26",
                    accn="0001418135-26-000066", tag="CommonStockSharesOutstanding")
        data = {"cik": "0001418135", "fields": {"shares_outstanding": [
            item, {**item, "val": 201, "end": "2026-09-30", "filed": "2026-12-10"},
            {**item, "val": 202, "end": "2026-10-01"}, {**item, "val": 203, "end": "2026-06-30"},
        ]}}
        [result] = issuer_share_facts(data, "0001418135", self.period, self.as_of)
        self.assertEqual(result["issuer_shares"], "200")
        self.assertEqual(result["date"], "2026-09-26")
        self.assertNotIn("security_id", result)
