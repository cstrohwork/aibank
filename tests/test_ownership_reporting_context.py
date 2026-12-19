from datetime import date
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    from ownership_reporting_context import context_for_filing
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership shadow store") from error


class OwnershipReportingContextTests(unittest.TestCase):
    def make_filing(self, doc, family, reporter, total):
        raw = json.dumps(doc).encode()
        digest = hashlib.sha256(raw).hexdigest()
        filing = (doc["accession"], doc["form"], family, reporter, "cik:0000000001",
                  date(2026, 9, 30), date(2026, 11, 12), doc["source"], digest, len(doc["holdings"]))
        return raw, filing, (digest, len(doc["holdings"]), Decimal(total))

    def test_firm_location_and_filing_total_are_source_linked(self):
        doc = {
            "accession": "0000000001-26-000001", "form": "13F-HR", "manager_cik": "1",
            "source": "https://www.sec.gov/", "report_date": "2026-09-30",
            "filing_date": "2026-11-10", "city": " Boston ", "state_or_country": "MA",
            "legacy_value_thousands_field_contains": "USD", "holdings": [{"value_thousands": 10}],
        }
        raw, filing, totals = self.make_filing(doc, "firm", "cik:0000000001", 10)
        result = context_for_filing(raw, filing, totals)
        self.assertEqual(result["normalized_filing_position_value_usd"], "10")
        self.assertEqual(result["reported_city"], "Boston")
        self.assertEqual(result["reported_state_or_country"], "MA")
        self.assertEqual(result["filed_at"], "2026-11-12")
        self.assertIsNone(result["reported_fund_total_assets_usd"])
        with self.assertRaisesRegex(ValueError, "checksum"):
            context_for_filing(raw + b" ", filing, totals)

    def test_fund_assets_remain_distinct_from_filing_position_values(self):
        doc = {
            "accession": "0000000001-26-000001", "form": "NPORT-P", "registrant_cik": "1",
            "series_id": "S000000001", "report_date": "2026-09-30",
            "source": "https://www.sec.gov/", "total_assets_reported": "520.1",
            "holdings": [{"reported_value_usd": "500.01"}],
        }
        raw, filing, totals = self.make_filing(doc, "fund", "series:S000000001", "500.01")
        result = context_for_filing(raw, filing, totals)
        self.assertEqual(result["reported_fund_total_assets_usd"], "520.1")
        self.assertEqual(result["normalized_filing_position_value_usd"], "500.01")
        self.assertIsNone(result["reported_city"])
        self.assertIsNone(result["reported_state_or_country"])
        with self.assertRaisesRegex(ValueError, "database reconciliation mismatch"):
            context_for_filing(raw, filing, (totals[0], 1, Decimal("520.1")))
